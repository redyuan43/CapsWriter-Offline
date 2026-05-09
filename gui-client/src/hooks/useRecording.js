import { useState, useRef, useCallback } from 'react';
import { useModelStatus } from './useModelStatus';
import { transcribeAudio as backendTranscribe, transcribeAudioStream } from '../services/backendAPI.js';

const ACTIVE_SAMPLE_THRESHOLD = 0.0025;
const SILENCE_PEAK_THRESHOLD = 0.0015;
const SILENCE_RMS_THRESHOLD = 0.00035;
const MIN_ACTIVE_RATIO = 0.003;
const MEDIA_RECORDER_TIMESLICE_MS = 250;
const MEDIA_RECORDER_STOP_DRAIN_MS = 120;
const RECORDING_START_TIMEOUT_MS = 2500;
const STREAMING_PREVIEW_INTERVAL_MS = 700;
const STREAMING_PREVIEW_MIN_CHUNKS = 2;
const STREAMING_PREVIEW_MIN_BLOB_BYTES = 4096;
const DEFAULT_ASR_HOTWORD = 'Ivan';

const BASE_AUDIO_CAPTURE_PROFILES = [
  {
    name: 'browser_default',
    constraints: {
      audio: true,
    },
  },
  {
    name: 'raw_preferred',
    constraints: {
      audio: {
        channelCount: { ideal: 1 },
        echoCancellation: false,
        noiseSuppression: false,
        autoGainControl: false,
      },
    },
  },
];

function roundMetric(value, digits = 6) {
  return Number.isFinite(value) ? Number(value.toFixed(digits)) : 0;
}

function computeAudioStats(samples, sampleRate) {
  const totalSamples = samples.length;
  if (!totalSamples) {
    return {
      sampleRate,
      chunkCount: 0,
      totalSamples: 0,
      durationMs: 0,
      durationSec: 0,
      bufferSize: null,
      peakAbs: 0,
      rms: 0,
      activeSamples: 0,
      activeRatio: 0,
    };
  }

  let peakAbs = 0;
  let sumSquares = 0;
  let activeSamples = 0;
  for (let i = 0; i < totalSamples; i += 1) {
    const abs = Math.abs(samples[i]);
    if (abs > peakAbs) {
      peakAbs = abs;
    }
    sumSquares += samples[i] * samples[i];
    if (abs >= ACTIVE_SAMPLE_THRESHOLD) {
      activeSamples += 1;
    }
  }

  const durationSec = totalSamples / sampleRate;
  const rms = Math.sqrt(sumSquares / totalSamples);
  return {
    sampleRate,
    chunkCount: 0,
    totalSamples,
    durationMs: Math.round(durationSec * 1000),
    durationSec: roundMetric(durationSec, 3),
    bufferSize: null,
    peakAbs: roundMetric(peakAbs),
    rms: roundMetric(rms),
    activeSamples,
    activeRatio: roundMetric(activeSamples / totalSamples),
  };
}

function isSilentRecording(stats) {
  if (!stats || stats.totalSamples === 0) {
    return true;
  }
  return (
    stats.peakAbs < SILENCE_PEAK_THRESHOLD &&
    stats.rms < SILENCE_RMS_THRESHOLD &&
    stats.activeRatio < MIN_ACTIVE_RATIO
  );
}

function isChineseDominantText(text) {
  const source = String(text || '');
  const nonSpaceChars = Array.from(source).filter((char) => !/\s/.test(char));
  if (!nonSpaceChars.length) {
    return false;
  }

  const cjkCount = nonSpaceChars.filter((char) => char >= '\u4e00' && char <= '\u9fff').length;
  return cjkCount >= 4 && (cjkCount / nonSpaceChars.length) >= 0.4;
}

function looksLikeStutterOrFillerText(text) {
  const source = String(text || '').trim();
  if (!source) {
    return false;
  }

  if (/(嗯|呃|额|啊|那个|这个|就是|然后|然后那个|内个)/.test(source)) {
    return true;
  }

  if (/(.)\1{2,}/.test(source)) {
    return true;
  }

  if (/([\u4e00-\u9fff]{1,3})\1{1,}/.test(source)) {
    return true;
  }

  return false;
}

async function listAudioInputDevices() {
  if (!navigator.mediaDevices?.enumerateDevices) {
    return [];
  }

  const devices = await navigator.mediaDevices.enumerateDevices();
  return devices
    .filter((device) => device.kind === 'audioinput')
    .map((device) => ({
      deviceId: device.deviceId,
      groupId: device.groupId || '',
      label: device.label || '',
    }));
}

function selectPreferredAudioInput(devices) {
  const actualInputs = devices.filter((device) => !['default', 'communications'].includes(device.deviceId));
  if (!actualInputs.length) {
    return null;
  }

  const ranked = actualInputs.slice().sort((a, b) => {
    const aLabel = (a.label || '').toLowerCase();
    const bLabel = (b.label || '').toLowerCase();
    const aMonitor = aLabel.includes('monitor');
    const bMonitor = bLabel.includes('monitor');
    if (aMonitor !== bMonitor) {
      return aMonitor ? 1 : -1;
    }
    return aLabel.localeCompare(bLabel);
  });

  return ranked[0];
}

function buildAudioCaptureProfiles(preferredInput) {
  const explicitProfiles = [];
  if (preferredInput?.deviceId) {
    explicitProfiles.push({
      name: 'explicit_device_default',
      constraints: {
        audio: {
          deviceId: { exact: preferredInput.deviceId },
        },
      },
    });
    explicitProfiles.push({
      name: 'explicit_device_raw',
      constraints: {
        audio: {
          deviceId: { exact: preferredInput.deviceId },
          channelCount: { ideal: 1 },
          echoCancellation: false,
          noiseSuppression: false,
          autoGainControl: false,
        },
      },
    });
  }
  return [...BASE_AUDIO_CAPTURE_PROFILES, ...explicitProfiles];
}

async function requestMicrophoneStream() {
  const availableInputs = await listAudioInputDevices();
  const preferredInput = selectPreferredAudioInput(availableInputs);
  const profiles = buildAudioCaptureProfiles(preferredInput);
  const failures = [];

  for (const profile of profiles) {
    try {
      const stream = await navigator.mediaDevices.getUserMedia(profile.constraints);
      return {
        stream,
        profile: profile.name,
        availableInputs,
        preferredInput,
      };
    } catch (error) {
      failures.push({
        profile: profile.name,
        error: error?.message || String(error),
      });
    }
  }

  const detail = failures.map((item) => `${item.profile}: ${item.error}`).join('; ');
  throw new Error(detail || '无法获取麦克风输入流');
}

function withTimeout(promise, timeoutMs, timeoutMessage) {
  let timeoutId = null;
  const timeoutPromise = new Promise((_, reject) => {
    timeoutId = window.setTimeout(() => {
      reject(new Error(timeoutMessage));
    }, timeoutMs);
  });

  return Promise.race([promise, timeoutPromise]).finally(() => {
    if (timeoutId !== null) {
      window.clearTimeout(timeoutId);
    }
  });
}

function getPreferredMediaRecorderMimeType() {
  if (typeof MediaRecorder === 'undefined') {
    return '';
  }
  const candidates = [
    'audio/webm;codecs=opus',
    'audio/webm',
    'audio/ogg;codecs=opus',
    'audio/ogg',
  ];
  return candidates.find((mimeType) => MediaRecorder.isTypeSupported?.(mimeType)) || '';
}

async function decodeAudioBlobStats(blob) {
  if (!blob || blob.size === 0) {
    return computeAudioStats(new Float32Array(0), 0);
  }

  const AudioContextCtor = window.AudioContext || window.webkitAudioContext;
  if (!AudioContextCtor) {
    return {
      sampleRate: 0,
      chunkCount: 0,
      totalSamples: 0,
      durationMs: 0,
      durationSec: 0,
      bufferSize: null,
      peakAbs: 0,
      rms: 0,
      activeSamples: 0,
      activeRatio: 0,
      decodeError: 'AudioContext unavailable',
    };
  }

  const arrayBuffer = await blob.arrayBuffer();
  const audioContext = new AudioContextCtor();
  try {
    const audioBuffer = await audioContext.decodeAudioData(arrayBuffer.slice(0));
    const channelData = audioBuffer.numberOfChannels > 0
      ? audioBuffer.getChannelData(0)
      : new Float32Array(0);
    return computeAudioStats(channelData, audioBuffer.sampleRate);
  } catch (error) {
    return {
      sampleRate: 0,
      chunkCount: 0,
      totalSamples: 0,
      durationMs: 0,
      durationSec: 0,
      bufferSize: null,
      peakAbs: 0,
      rms: 0,
      activeSamples: 0,
      activeRatio: 0,
      decodeError: error?.message || String(error),
    };
  } finally {
    await audioContext.close().catch(() => {});
  }
}

class StreamRecorder {
  constructor(stream, options = {}) {
    this.stream = stream;
    this.mimeType = options.mimeType || '';
    this.mediaRecorder = null;
    this.audioChunks = [];
    this.dataEventCount = 0;
    this.isRecording = false;
  }

  async start() {
    this.audioChunks = [];
    this.dataEventCount = 0;
    this.isRecording = true;
    this.mediaRecorder = this.mimeType
      ? new MediaRecorder(this.stream, { mimeType: this.mimeType })
      : new MediaRecorder(this.stream);
    this.mediaRecorder.ondataavailable = (event) => {
      this.dataEventCount += 1;
      if (event.data && event.data.size > 0) {
        this.audioChunks.push(event.data);
      }
    };
    this.mediaRecorder.start(MEDIA_RECORDER_TIMESLICE_MS);
  }

  async stop() {
    this.isRecording = false;
    if (!this.mediaRecorder) {
      return {
        audioBlob: new Blob([], { type: this.mimeType || 'application/octet-stream' }),
        stats: await decodeAudioBlobStats(new Blob([], { type: this.mimeType || 'application/octet-stream' })),
      };
    }

    const recorder = this.mediaRecorder;
    const blob = await new Promise((resolve, reject) => {
      recorder.onstop = () => {
        window.setTimeout(() => {
          resolve(new Blob(this.audioChunks, { type: recorder.mimeType || this.mimeType || 'audio/webm' }));
        }, MEDIA_RECORDER_STOP_DRAIN_MS);
      };
      recorder.onerror = (event) => {
        reject(event?.error || new Error('MediaRecorder failed'));
      };
      if (recorder.state === 'inactive') {
        resolve(new Blob(this.audioChunks, { type: recorder.mimeType || this.mimeType || 'audio/webm' }));
        return;
      }
      if (typeof recorder.requestData === 'function') {
        try {
          recorder.requestData();
        } catch {
          // 某些 Electron/Chromium 组合在 stop 前 requestData 可能抛错，忽略即可。
        }
      }
      recorder.stop();
    });

    const stats = await decodeAudioBlobStats(blob);
    return {
      audioBlob: blob,
      stats: {
        ...stats,
        chunkCount: this.audioChunks.length,
        dataEventCount: this.dataEventCount,
      },
    };
  }

  snapshot() {
    if (!this.audioChunks.length) {
      return null;
    }
    const mediaRecorder = this.mediaRecorder;
    return new Blob(
      this.audioChunks,
      { type: mediaRecorder?.mimeType || this.mimeType || 'audio/webm' }
    );
  }
}

export const useRecording = ({
  translateMode = 'transcribe',
  translateTarget = 'zh',
  enableChineseStutterCleanup = false,
} = {}) => {
  const [isRecording, setIsRecording] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const isOptimizing = false;
  const [error, setError] = useState(null);
  const [audioData, setAudioData] = useState(null);

  const wavRecorderRef = useRef(null);
  const streamRef = useRef(null);
  const recordingSessionRef = useRef(0);
  const recordStartAtRef = useRef(0);
  const captureDiagnosticsRef = useRef(null);
  const isRecordingRef = useRef(false);
  const isStartingRef = useRef(false);
  const pendingStartRef = useRef(null);
  const streamingPreviewTimerRef = useRef(null);
  const streamingPreviewAbortRef = useRef(null);
  const streamingPreviewActiveRef = useRef(false);
  const streamingPreviewInFlightRef = useRef(false);
  const streamingPreviewDirtyRef = useRef(false);
  const streamingPreviewLastBlobSizeRef = useRef(0);
  const streamingPreviewLastTextRef = useRef('');
  const modelStatus = useModelStatus();

  const emitTranscriptionProgress = useCallback((payload) => {
    if (window.onTranscriptionProgress) {
      window.onTranscriptionProgress(payload);
    }
  }, []);

  const logRecordingDebug = useCallback((level, message, data = null) => {
    if (window.electronAPI?.log) {
      window.electronAPI.log(level, message, data).catch(() => {});
      return;
    }
    const logger = console[level] || console.log;
    logger(message, data ?? '');
  }, []);

  const stopMediaStream = useCallback((stream) => {
    if (!stream) {
      return;
    }
    stream.getTracks().forEach((track) => track.stop());
  }, []);

  const clearStreamingPreviewTimer = useCallback(() => {
    if (streamingPreviewTimerRef.current !== null) {
      window.clearTimeout(streamingPreviewTimerRef.current);
      streamingPreviewTimerRef.current = null;
    }
  }, []);

  const stopStreamingPreview = useCallback((reason = 'stop') => {
    clearStreamingPreviewTimer();
    streamingPreviewActiveRef.current = false;
    streamingPreviewDirtyRef.current = false;
    if (streamingPreviewAbortRef.current) {
      try {
        streamingPreviewAbortRef.current.abort();
      } catch {
        // Ignore abort errors.
      }
      streamingPreviewAbortRef.current = null;
    }
    streamingPreviewLastBlobSizeRef.current = 0;
    streamingPreviewLastTextRef.current = '';
    streamingPreviewInFlightRef.current = false;
    logRecordingDebug('info', 'Streaming input preview stopped', { reason });
  }, [clearStreamingPreviewTimer, logRecordingDebug]);

  const runStreamingPreviewPass = useCallback(async (recorder, sessionId) => {
    if (
      !streamingPreviewActiveRef.current ||
      !isRecordingRef.current ||
      recordingSessionRef.current !== sessionId
    ) {
      return;
    }
    if (!recorder || recorder.dataEventCount < STREAMING_PREVIEW_MIN_CHUNKS) {
      return;
    }

    const snapshot = recorder.snapshot();
    if (!snapshot || snapshot.size < STREAMING_PREVIEW_MIN_BLOB_BYTES) {
      return;
    }
    if (snapshot.size === streamingPreviewLastBlobSizeRef.current) {
      return;
    }

    streamingPreviewInFlightRef.current = true;
    streamingPreviewLastBlobSizeRef.current = snapshot.size;
    const controller = new AbortController();
    streamingPreviewAbortRef.current = controller;
    const requestStartedAt = Date.now();

    try {
      const streamDonePayload = await transcribeAudioStream(snapshot, {
        useVad: true,
        usePunc: true,
        hotword: DEFAULT_ASR_HOTWORD,
        optimizeMode: 'none',
        onEvent: (event) => {
          const stage = (event?.stage || '').toLowerCase();
          if (stage !== 'asr_complete') {
            return;
          }
          const text = String(event?.text || event?.asr_text || '').trim();
          if (!text || text === streamingPreviewLastTextRef.current) {
            return;
          }
          streamingPreviewLastTextRef.current = text;
          emitTranscriptionProgress({
            stage: 'recognizing',
            message: '识别中...',
            text,
            streaming: true,
          });
          logRecordingDebug('info', 'Streaming input partial', {
            sessionId,
            textLength: text.length,
            elapsedMs: Date.now() - requestStartedAt,
          });
        },
        signal: controller.signal,
      });

      const text = String(
        streamDonePayload?.asr_text ||
        streamDonePayload?.text ||
        streamDonePayload?.final_text ||
        ''
      ).trim();
      if (text && text !== streamingPreviewLastTextRef.current) {
        streamingPreviewLastTextRef.current = text;
        emitTranscriptionProgress({
          stage: 'recognizing',
          message: '识别中...',
          text,
          streaming: true,
        });
        logRecordingDebug('info', 'Streaming input partial', {
          sessionId,
          textLength: text.length,
          elapsedMs: Date.now() - requestStartedAt,
          source: 'done',
        });
      }
    } catch (error) {
      if (controller.signal.aborted || !streamingPreviewActiveRef.current) {
        return;
      }
      logRecordingDebug('warn', 'Streaming input fallback', {
        sessionId,
        error: error?.message || String(error),
      });
    } finally {
      if (streamingPreviewAbortRef.current === controller) {
        streamingPreviewAbortRef.current = null;
      }
      streamingPreviewInFlightRef.current = false;
    }
  }, [emitTranscriptionProgress, logRecordingDebug]);

  const scheduleStreamingPreview = useCallback((recorder, sessionId, delayMs = STREAMING_PREVIEW_INTERVAL_MS) => {
    if (!streamingPreviewActiveRef.current) {
      return;
    }
    clearStreamingPreviewTimer();
    streamingPreviewTimerRef.current = window.setTimeout(async () => {
      if (!streamingPreviewActiveRef.current) {
        return;
      }
      if (streamingPreviewInFlightRef.current) {
        streamingPreviewDirtyRef.current = true;
        scheduleStreamingPreview(recorder, sessionId, STREAMING_PREVIEW_INTERVAL_MS);
        return;
      }

      await runStreamingPreviewPass(recorder, sessionId);
      if (!streamingPreviewActiveRef.current) {
        return;
      }
      const nextDelay = streamingPreviewDirtyRef.current ? 80 : STREAMING_PREVIEW_INTERVAL_MS;
      streamingPreviewDirtyRef.current = false;
      scheduleStreamingPreview(recorder, sessionId, nextDelay);
    }, delayMs);
  }, [clearStreamingPreviewTimer, runStreamingPreviewPass]);

  const abortPendingStart = useCallback((reason) => {
    const pending = pendingStartRef.current;
    if (!pending) {
      return false;
    }

    stopStreamingPreview(reason);
    pending.canceled = true;
    stopMediaStream(pending.stream);
    if (streamRef.current === pending.stream) {
      streamRef.current = null;
    }
    if (wavRecorderRef.current === pending.recorder) {
      wavRecorderRef.current = null;
    }
    pendingStartRef.current = null;
    isStartingRef.current = false;
    isRecordingRef.current = false;

    logRecordingDebug('info', 'Pending recording start aborted', { reason });
    return true;
  }, [logRecordingDebug, stopMediaStream, stopStreamingPreview]);

  const startRecording = useCallback(async () => {
    if (isStartingRef.current || isRecordingRef.current) {
      logRecordingDebug('warn', 'Ignore duplicate recording start request', {
        isStarting: isStartingRef.current,
        isRecording: isRecordingRef.current,
      });
      return;
    }

    const pendingStart = {
      canceled: false,
      stream: null,
      recorder: null,
    };

    try {
      setError(null);

      if (!modelStatus.isReady) {
        if (modelStatus.isLoading) {
          throw new Error('服务正在启动中，请稍候...');
        } else if (modelStatus.error) {
          throw new Error('服务未就绪，请检查后端配置');
        } else {
          throw new Error('正在准备服务，请稍候...');
        }
      }

      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        throw new Error('当前浏览器不支持录音功能');
      }
      if (typeof MediaRecorder === 'undefined') {
        throw new Error('当前浏览器不支持 MediaRecorder 录音');
      }

      isStartingRef.current = true;
      isRecordingRef.current = true;
      pendingStartRef.current = pendingStart;
      setIsRecording(true);

      logRecordingDebug('info', 'Request microphone stream started', {
        timeoutMs: RECORDING_START_TIMEOUT_MS,
      });

      const { stream, profile, availableInputs, preferredInput } = await withTimeout(
        requestMicrophoneStream(),
        RECORDING_START_TIMEOUT_MS,
        `麦克风启动超时（>${RECORDING_START_TIMEOUT_MS}ms）`
      );
      pendingStart.stream = stream;
      if (pendingStart.canceled || pendingStartRef.current !== pendingStart) {
        stopMediaStream(stream);
        return;
      }

      logRecordingDebug('info', 'Request microphone stream resolved', {
        captureProfile: profile,
        preferredInputLabel: preferredInput?.label || null,
      });

      const [track] = stream.getAudioTracks();
      const trackSettings = typeof track?.getSettings === 'function' ? track.getSettings() : {};
      const trackConstraints = typeof track?.getConstraints === 'function' ? track.getConstraints() : {};
      const mimeType = getPreferredMediaRecorderMimeType();

      captureDiagnosticsRef.current = {
        captureProfile: profile,
        preferredInputDeviceId: preferredInput?.deviceId || null,
        preferredInputLabel: preferredInput?.label || null,
        availableAudioInputs: availableInputs,
        recorderMimeType: mimeType || 'browser-default',
        trackLabel: track?.label || 'unknown',
        trackMutedAtStart: Boolean(track?.muted),
        trackReadyState: track?.readyState || 'unknown',
        trackSettings,
        trackConstraints,
      };

      streamRef.current = stream;

      const recorder = new StreamRecorder(stream, { mimeType });
      pendingStart.recorder = recorder;
      wavRecorderRef.current = recorder;
      await recorder.start();
      if (pendingStart.canceled || pendingStartRef.current !== pendingStart) {
        try {
          await recorder.stop();
        } catch {
          // 录音器可能尚未进入可停止状态，忽略即可。
        }
        stopMediaStream(stream);
        if (wavRecorderRef.current === recorder) {
          wavRecorderRef.current = null;
        }
        if (streamRef.current === stream) {
          streamRef.current = null;
        }
        return;
      }

      recordingSessionRef.current += 1;
      recordStartAtRef.current = Date.now();
      streamingPreviewActiveRef.current = true;
      streamingPreviewDirtyRef.current = false;
      streamingPreviewLastBlobSizeRef.current = 0;
      streamingPreviewLastTextRef.current = '';
      scheduleStreamingPreview(recorder, recordingSessionRef.current, STREAMING_PREVIEW_INTERVAL_MS);
      logRecordingDebug('info', 'Recording started', {
        sessionId: recordingSessionRef.current,
        streamingPreview: true,
        ...captureDiagnosticsRef.current,
      });
    } catch (err) {
      abortPendingStart('start_failed');
      setError(`无法开始录音：${err.message}`);
      setIsRecording(false);
      isRecordingRef.current = false;
    }
    finally {
      if (pendingStartRef.current === pendingStart) {
        pendingStartRef.current = null;
      }
      isStartingRef.current = false;
    }
  }, [abortPendingStart, logRecordingDebug, modelStatus.isReady, modelStatus.isLoading, modelStatus.error, scheduleStreamingPreview, stopMediaStream]);

  const processAudio = useCallback(async (audioBlob, localAudioStats) => {
    try {
      setAudioData(audioBlob);
      emitTranscriptionProgress({ stage: 'uploading_or_starting', message: '处理中...' });

      if (!audioBlob || audioBlob.size === 0) {
        const captureProfile = captureDiagnosticsRef.current?.captureProfile || 'unknown';
        const explicitDeviceProfile = captureProfile.startsWith('explicit_device_');
        const message = explicitDeviceProfile
          ? '录音为空，当前直连麦克风模式没有产出音频。请优先把目标麦克风设为系统默认输入后重试。'
          : '录音为空，未检测到可用麦克风输入，请检查输入设备和权限。';
        logRecordingDebug('warn', 'Skip ASR for empty recording', {
          message,
          localAudioStats,
          ...captureDiagnosticsRef.current,
        });
        throw new Error(message);
      }

      let transcriptionResult = null;
      const currentMode = translateMode === 'translate' ? 'translate' : 'transcribe';
      const currentTarget = translateTarget || 'zh';
      const lastPreviewText = String(streamingPreviewLastTextRef.current || '').trim();
      const shouldUseChineseCleanup =
        enableChineseStutterCleanup &&
        currentMode === 'transcribe' &&
        isChineseDominantText(lastPreviewText) &&
        looksLikeStutterOrFillerText(lastPreviewText);
      const finalOptimizeMode = currentMode === 'translate'
        ? 'translate'
        : (shouldUseChineseCleanup ? 'translate' : 'none');
      const finalTranslateTarget = currentMode === 'translate' ? currentTarget : 'zh';

      try {
        const streamDonePayload = await transcribeAudioStream(audioBlob, {
          useVad: true,
          usePunc: true,
          hotword: DEFAULT_ASR_HOTWORD,
          optimizeMode: finalOptimizeMode,
          translateTarget: finalTranslateTarget,
          onEvent: (event) => {
            const stage = (event?.stage || '').toLowerCase();
            if (stage === 'start' || stage === 'asr_started') {
              emitTranscriptionProgress({ stage: 'recognizing', message: event?.message || '识别中...' });
            } else if (stage === 'asr_complete') {
              emitTranscriptionProgress({
                stage: 'preview_ready',
                message: '识别完成',
                text: event?.text || event?.asr_text || '',
              });
            } else if (stage === 'cleaning_up') {
              emitTranscriptionProgress({
                stage: 'cleaning_up',
                message: event?.message || '正在轻度清理...',
                text: lastPreviewText,
              });
            } else if (stage === 'cleanup_complete') {
              emitTranscriptionProgress({
                stage: 'cleanup_complete',
                message: event?.message || '轻度清理完成',
                text: event?.text || event?.translated_text || '',
              });
            }
          },
        });

        transcriptionResult = {
          success: streamDonePayload?.success !== false,
          text:
            streamDonePayload?.final_text ||
            streamDonePayload?.translated_text ||
            streamDonePayload?.optimized_text ||
            streamDonePayload?.asr_text ||
            streamDonePayload?.text ||
            '',
          asr_text:
            streamDonePayload?.asr_text ||
            streamDonePayload?.text ||
            '',
          duration: streamDonePayload?.duration || streamDonePayload?.timing?.audio_duration_s || 0,
          language: streamDonePayload?.language || 'zh-CN',
          confidence: streamDonePayload?.confidence || 0.95,
          request_id: streamDonePayload?.request_id,
          audio_stats: streamDonePayload?.audio_stats || null,
          postprocess_mode: streamDonePayload?.postprocess_mode || 'none',
          translation_success: streamDonePayload?.translation_success,
          translation_error: streamDonePayload?.translation_error,
        };
      } catch (streamErr) {
        console.warn('Streaming transcription failed, fallback to normal API:', streamErr);
        emitTranscriptionProgress({ stage: 'recognizing', message: '识别中...' });
        if (finalOptimizeMode === 'translate') {
          emitTranscriptionProgress({ stage: 'mode_warning', message: '翻译链路异常，已回退为识别文本' });
        }

        transcriptionResult = await backendTranscribe(audioBlob, {
          useVad: true,
          usePunc: true,
          hotword: DEFAULT_ASR_HOTWORD,
        });
        transcriptionResult = {
          ...transcriptionResult,
          asr_text: transcriptionResult?.text || '',
          audio_stats: transcriptionResult?.audio_stats || null,
        };
      }

      const ok = transcriptionResult && transcriptionResult.success !== false;
      if (!ok) {
        const message = transcriptionResult?.error || '语音识别失败';
        throw new Error(message);
      }

      const rawText = transcriptionResult.text || transcriptionResult.transcript || '';
      const durationSec = transcriptionResult.duration || 0;
      const language = transcriptionResult.language || 'zh-CN';
      const confidence = transcriptionResult.confidence || 0;
      const serverAudioStats = transcriptionResult.audio_stats || null;

      logRecordingDebug('info', 'Transcription completed', {
        mode: currentMode,
        durationSec,
        textLength: rawText.length,
        asrTextLength: (transcriptionResult.asr_text || '').length,
        resultTail: rawText.slice(-20),
        asrTail: (transcriptionResult.asr_text || '').slice(-20),
        localAudioStats,
        serverAudioStats,
      });

      if (!rawText.trim()) {
        const silentInput = isSilentRecording(localAudioStats);
        const message = silentInput
          ? '未检测到麦克风输入，请检查系统默认输入设备或麦克风权限'
          : 'ASR 返回空文本，请查看日志中的录音统计和 audio_stats';
        logRecordingDebug('warn', 'ASR returned empty text', {
          message,
          silentInput,
          localAudioStats,
          serverAudioStats,
          ...captureDiagnosticsRef.current,
        });
        throw new Error(message);
      }

      emitTranscriptionProgress({
        stage: 'preview_ready',
        message: '识别完成',
        text: rawText,
      });

      const transcriptionData = {
        raw_text: rawText,
        text: rawText,
        confidence,
        language,
        duration: durationSec,
        file_size: audioBlob.size,
      };

      if (window.onTranscriptionComplete) {
        window.onTranscriptionComplete({
          ...transcriptionResult,
          enhanced_by_ai:
            !!transcriptionResult?.postprocess_mode &&
            transcriptionResult.postprocess_mode !== 'none',
        });
      }

      if (window.electronAPI) {
        window.electronAPI.saveTranscription(transcriptionData).catch(() => {});
      }
    } catch (err) {
      setError(`音频处理失败：${err.message}`);
    } finally {
      setIsProcessing(false);
    }
  }, [emitTranscriptionProgress, enableChineseStutterCleanup, logRecordingDebug, translateMode, translateTarget]);

  const stopRecording = useCallback(() => {
    if (isStartingRef.current && !wavRecorderRef.current) {
      abortPendingStart('stop_before_recorder_ready');
      setError('音频处理失败：录音尚未真正开始就已结束，请按住稍久一点后再松开');
      setIsRecording(false);
      setIsProcessing(false);
      return;
    }

      if (wavRecorderRef.current && isRecordingRef.current) {
        isRecordingRef.current = false;
        const finalPreviewText = String(streamingPreviewLastTextRef.current || '').trim();
        emitTranscriptionProgress({
          stage: 'finalizing',
          message: finalPreviewText ? '收尾中...' : '识别中...',
          text: finalPreviewText,
          hasPreviewText: !!finalPreviewText,
        });
        stopStreamingPreview('finalize');
        setIsRecording(false);
        setIsProcessing(true);
      (async () => {
        const stopAt = Date.now();
        const recorder = wavRecorderRef.current;
        wavRecorderRef.current = null;
        const { audioBlob, stats } = await recorder.stop();

        if (streamRef.current) {
          stopMediaStream(streamRef.current);
          streamRef.current = null;
        }

        const localAudioStats = {
          ...stats,
        };

        logRecordingDebug('info', 'Recording stopped and WAV finalized', {
          sessionId: recordingSessionRef.current,
          holdMs: recordStartAtRef.current ? (stopAt - recordStartAtRef.current) : null,
          wavSize: audioBlob.size,
          blobType: audioBlob.type || 'unknown',
          wavDurationMs: localAudioStats?.durationMs,
          chunkCount: localAudioStats?.chunkCount,
          dataEventCount: localAudioStats?.dataEventCount,
          totalSamples: localAudioStats?.totalSamples,
          bufferSize: localAudioStats?.bufferSize,
          peakAbs: localAudioStats?.peakAbs,
          rms: localAudioStats?.rms,
          activeRatio: localAudioStats?.activeRatio,
          ...captureDiagnosticsRef.current,
        });

        processAudio(audioBlob, localAudioStats);
      })().catch((err) => {
        setError(`音频处理失败：${err.message}`);
        setIsProcessing(false);
      });
    }
  }, [abortPendingStart, logRecordingDebug, processAudio, stopMediaStream, stopStreamingPreview]);

  const cancelRecording = useCallback(() => {
    abortPendingStart('cancel');
    stopStreamingPreview('cancel');
    if (wavRecorderRef.current) {
      wavRecorderRef.current.stop();
      wavRecorderRef.current = null;
    }

    if (streamRef.current) {
      stopMediaStream(streamRef.current);
      streamRef.current = null;
    }

    captureDiagnosticsRef.current = null;
    isRecordingRef.current = false;
    setIsRecording(false);
    setIsProcessing(false);
    setError(null);
  }, [abortPendingStart, stopMediaStream, stopStreamingPreview]);

  const checkPermissions = useCallback(async () => {
    try {
      const result = await navigator.permissions.query({ name: 'microphone' });
      return result.state;
    } catch {
      return 'unknown';
    }
  }, []);

  return {
    isRecording,
    isProcessing,
    isOptimizing,
    error,
    audioData,
    startRecording,
    stopRecording,
    cancelRecording,
    checkPermissions,
  };
};
