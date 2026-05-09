import React, { useState, useEffect, useRef, useCallback } from "react";
import "../../floating-ball.css";
import { useRecording } from "../../hooks/useRecording";
import { useModelStatus } from "../../hooks/useModelStatus";
import { planTtsChunks, speakText, translateText, loadTtsModel, unloadTtsModel, loadService, unloadService } from "../../services/backendAPI.js";

const SETTING_VOICE_TRANSLATE_MODE = "voice_translate_mode";
const SETTING_VOICE_TRANSLATE_TARGET = "voice_translate_target";
const SETTING_VOICE_TTS_ENABLED = "voice_tts_enabled";
const SETTING_VOICE_TTS_SPEED = "voice_tts_speed";
const SETTING_VOICE_TTS_SPEAKER = "voice_tts_speaker";
const SETTING_VOICE_TTS_INSTRUCTION = "voice_tts_instruction";
const SETTING_VOICE_RELEASE_GRACE_MS = "voice_release_grace_ms";
const SETTING_VOICE_FAST_INPUT_MODE = "voice_fast_input_mode";
const SETTING_VOICE_EXPERIMENTAL_OPTIMISTIC_PASTE_ENABLED = "voice_experimental_optimistic_paste_enabled";
const SETTING_VOICE_CLEANUP_CHINESE_STUTTER_ENABLED = "voice_cleanup_chinese_stutter_enabled";
const DEFAULT_VOICE_RELEASE_GRACE_MS = 300;
const SETTING_CAPS_MIN_HOLD_MS = "caps_min_hold_ms";
const DEFAULT_CAPS_MIN_HOLD_MS = 300;
const DEFAULT_TTS_SPEED = 1.0;
const DEFAULT_TTS_SPEAKER = "";
const DEFAULT_TTS_INSTRUCTION = "";
const CLIPBOARD_SELF_WRITE_SUPPRESS_MS = 1800;
const DEFAULT_TTS_PREFETCH_WINDOW = Math.max(1, Number(import.meta.env.VITE_TTS_PREFETCH_WINDOW || 2));
const REMOTE_TTS_PREFETCH_WINDOW = Math.max(
  1,
  Number(import.meta.env.VITE_TTS_REMOTE_PREFETCH_WINDOW || 1)
);
const DEFAULT_TTS_PLAN_MAX_CHARS = Math.max(10, Number(import.meta.env.VITE_TTS_PLAN_MAX_CHARS || 60));
const REMOTE_TTS_PLAN_MAX_CHARS = Math.max(
  10,
  Math.min(DEFAULT_TTS_PLAN_MAX_CHARS, Number(import.meta.env.VITE_TTS_REMOTE_PLAN_MAX_CHARS || 45))
);
const TYPEWRITER_DELETE_STEP_MS = 22;
const TYPEWRITER_TYPE_STEP_MS = 17;
const TYPEWRITER_MIN_STEP_MS = 9;
const TYPEWRITER_MAX_STEP_MS = 36;
const TYPEWRITER_DELETE_SPEED_RATIO = 0.72;
const TYPEWRITER_FAST_DELETE_MULTIPLIER = 0.5;
const TYPEWRITER_FAST_DELETE_THRESHOLD = 6;
const REVISION_STEP_SPEED_RATIO = 2;
const REVISION_MAX_TOKENS = 420;

function segmentRevisionText(text) {
  const normalized = String(text || "");
  if (!normalized) return [];

  if (typeof Intl !== "undefined" && typeof Intl.Segmenter === "function") {
    try {
      const segmenter = new Intl.Segmenter("zh", { granularity: "word" });
      const segments = Array.from(segmenter.segment(normalized), item => item.segment);
      if (segments.length > 0) return segments;
    } catch {
      // Fall through to the regex segmenter when Intl.Segmenter is unavailable or unsupported.
    }
  }

  return normalized.match(/[\u3400-\u9fff]|[A-Za-z0-9_]+(?:[-'][A-Za-z0-9_]+)*|\s+|[^\s]/gu) || [];
}

function buildRevisionParts(previousText, nextText, revisionId) {
  const oldTokens = segmentRevisionText(previousText);
  const newTokens = segmentRevisionText(nextText);
  if (
    oldTokens.length === 0 ||
    newTokens.length === 0 ||
    oldTokens.length + newTokens.length > REVISION_MAX_TOKENS
  ) {
    return null;
  }

  const rows = oldTokens.length + 1;
  const cols = newTokens.length + 1;
  const table = Array.from({ length: rows }, () => Array(cols).fill(0));
  for (let i = oldTokens.length - 1; i >= 0; i -= 1) {
    for (let j = newTokens.length - 1; j >= 0; j -= 1) {
      table[i][j] = oldTokens[i] === newTokens[j]
        ? table[i + 1][j + 1] + 1
        : Math.max(table[i + 1][j], table[i][j + 1]);
    }
  }

  const parts = [];
  let oldIndex = 0;
  let newIndex = 0;
  while (oldIndex < oldTokens.length || newIndex < newTokens.length) {
    if (
      oldIndex < oldTokens.length &&
      newIndex < newTokens.length &&
      oldTokens[oldIndex] === newTokens[newIndex]
    ) {
      parts.push({ text: oldTokens[oldIndex], type: "stable" });
      oldIndex += 1;
      newIndex += 1;
    } else if (
      newIndex >= newTokens.length ||
      (oldIndex < oldTokens.length && table[oldIndex + 1][newIndex] >= table[oldIndex][newIndex + 1])
    ) {
      parts.push({ text: oldTokens[oldIndex], type: "removed" });
      oldIndex += 1;
    } else {
      parts.push({ text: newTokens[newIndex], type: "added" });
      newIndex += 1;
    }
  }

  const hasLocalRevision = parts.some(part => part.type !== "stable");
  if (!hasLocalRevision) return null;

  return parts.map((part, index) => ({
    ...part,
    displayText: part.type === "added" ? "" : part.text,
    key: `${revisionId}-${index}-${part.type}`,
  }));
}

function sliceByCharacters(text, count) {
  return Array.from(String(text || "")).slice(0, Math.max(0, count)).join("");
}

export default function FloatingBallApp() {
  const [realtimeText, setRealtimeText] = useState("");
  const [displayedRealtimeText, setDisplayedRealtimeText] = useState("");
  const [revisionParts, setRevisionParts] = useState([]);
  const [status, setStatus] = useState("idle");
  const [message, setMessage] = useState("");
  const [translateMode, setTranslateMode] = useState("transcribe");
  const [translateTarget, setTranslateTarget] = useState("zh");
  const [ttsEnabled, setTtsEnabled] = useState(false);
  const [, setTtsSpeed] = useState(DEFAULT_TTS_SPEED);
  const [, setTtsSpeaker] = useState(DEFAULT_TTS_SPEAKER);
  const [, setTtsInstruction] = useState(DEFAULT_TTS_INSTRUCTION);
  const [ttsControlSyncReady, setTtsControlSyncReady] = useState(false);
  const [voiceReleaseGraceMs, setVoiceReleaseGraceMs] = useState(DEFAULT_VOICE_RELEASE_GRACE_MS);
  const [optimisticPasteEnabled, setOptimisticPasteEnabled] = useState(false);
  const [cleanupChineseStutterEnabled, setCleanupChineseStutterEnabled] = useState(true);
  const [, setFastInputMode] = useState(true);
  const wrapperRef = useRef(null);
  const lastStatusAtRef = useRef(Date.now());
  const MIN_STAGE_DURATION_MS = 180;
  const lastClipboardTextRef = useRef("");
  const ttsEnabledRef = useRef(false);
  const ttsSpeedRef = useRef(DEFAULT_TTS_SPEED);
  const ttsSpeakerRef = useRef(DEFAULT_TTS_SPEAKER);
  const ttsInstructionRef = useRef(DEFAULT_TTS_INSTRUCTION);
  const ttsAudioRef = useRef(null);
  const ttsObjectUrlRef = useRef(null);
  const ttsRequestIdRef = useRef(0);
  const ttsAbortControllersRef = useRef(new Set());
  const ttsControlEffectInitializedRef = useRef(false);
  const translateModeRef = useRef("transcribe");
  const fastInputModeRef = useRef(true);
  const optimisticPasteEnabledRef = useRef(false);
  const cleanupChineseStutterEnabledRef = useRef(true);
  const pendingStopTimerRef = useRef(null);
  const isRecordingRef = useRef(false);
  const stopRequestSeqRef = useRef(0);
  const statusTransitionSeqRef = useRef(0);
  const finalizationWindowRef = useRef(false);
  const suppressClipboardUntilRef = useRef(0);
  const displayedRealtimeTextRef = useRef("");
  const displayTargetTextRef = useRef("");
  const typewriterTimerRef = useRef(null);
  const revisionTimerRef = useRef(null);
  const revisionSeqRef = useRef(0);
  const typewriterStepMsRef = useRef(TYPEWRITER_TYPE_STEP_MS);
  const lastAnimatedTargetAtRef = useRef(0);
  const lastAnimatedTargetTextRef = useRef("");
  const finalDecisionRef = useRef("none");
  const finalSubmitRef = useRef({ state: "idle", text: "", source: "" });
  const TTS_CHUNK_RETRY = 1;
  const TTS_FAIL_STOP_THRESHOLD = 3;

  const modelStatus = useModelStatus();
  const isRemoteTts = modelStatus.ttsRemoteService === true;
  const ttsPrefetchWindow = isRemoteTts ? REMOTE_TTS_PREFETCH_WINDOW : DEFAULT_TTS_PREFETCH_WINDOW;
  const ttsPlanMaxChars = isRemoteTts ? REMOTE_TTS_PLAN_MAX_CHARS : DEFAULT_TTS_PLAN_MAX_CHARS;

  const {
    isRecording,
    isProcessing: isRecordingProcessing,
    isOptimizing,
    startRecording,
    stopRecording,
    error: recordingError
  } = useRecording({
    translateMode,
    translateTarget,
    enableChineseStutterCleanup: cleanupChineseStutterEnabled,
  });

  const lastPasteRef = useRef({ text: '', timestamp: 0 });
  const PASTE_DEBOUNCE_TIME = 1000;

  const normalizeReleaseGraceMs = useCallback((value) => {
    const parsed = Number(value);
    if (!Number.isFinite(parsed)) return DEFAULT_VOICE_RELEASE_GRACE_MS;
    return Math.min(1000, Math.max(0, Math.round(parsed)));
  }, []);

  const normalizeTtsSpeed = useCallback((value) => {
    const parsed = Number(value);
    if (!Number.isFinite(parsed)) return DEFAULT_TTS_SPEED;
    return Math.min(2, Math.max(0.5, Math.round(parsed * 10) / 10));
  }, []);

  const transitionStatus = useCallback((nextStatus, options = {}) => {
    const { force = false } = options;
    const transitionSeq = ++statusTransitionSeqRef.current;
    const now = Date.now();
    const elapsed = now - lastStatusAtRef.current;
    const delay = Math.max(0, MIN_STAGE_DURATION_MS - elapsed);

    return new Promise((resolve) => {
      setTimeout(() => {
        if (transitionSeq !== statusTransitionSeqRef.current || (!force && finalDecisionRef.current !== "none")) {
          resolve();
          return;
        }
        setStatus(nextStatus);
        lastStatusAtRef.current = Date.now();
        resolve();
      }, delay);
    });
  }, []);

  const safePaste = useCallback(async (text) => {
    const now = Date.now();
    const lastPaste = lastPasteRef.current;

    if (lastPaste.text === text && (now - lastPaste.timestamp) < PASTE_DEBOUNCE_TIME) {
      return { ok: true, mode: "skipped" };
    }

    lastPasteRef.current = { text, timestamp: now };
    suppressClipboardUntilRef.current = now + CLIPBOARD_SELF_WRITE_SUPPRESS_MS;

    try {
      if (window.electronAPI) {
        await window.electronAPI.pasteText(text);
        return { ok: true, mode: "pasted" };
      } else {
        await navigator.clipboard.writeText(text);
        return { ok: true, mode: "copied" };
      }
    } catch (error) {
      console.error("粘贴失败:", error);
      return { ok: false, mode: "failed" };
    }
  }, []);

  const resetFinalDecisionState = useCallback(() => {
    finalDecisionRef.current = "none";
    finalizationWindowRef.current = false;
    finalSubmitRef.current = { state: "idle", text: "", source: "" };
    statusTransitionSeqRef.current += 1;
  }, []);

  const hideFloatingBall = useCallback(() => {
    if (window.electronAPI && window.electronAPI.hideFloatingBall) {
      window.electronAPI.hideFloatingBall().catch(() => { });
    }
  }, []);

  const resizeFloatingBall = useCallback((width, height) => {
    if (window.electronAPI && window.electronAPI.resizeFloatingBall) {
      window.electronAPI.resizeFloatingBall(width, height).catch(() => { });
    }
  }, []);

  const stopTypewriterAnimation = useCallback(() => {
    if (typewriterTimerRef.current) {
      clearTimeout(typewriterTimerRef.current);
      typewriterTimerRef.current = null;
    }
    if (revisionTimerRef.current) {
      clearTimeout(revisionTimerRef.current);
      revisionTimerRef.current = null;
    }
  }, []);

  const freezeAnimatedRealtimeText = useCallback((text = "") => {
    const normalized = String(text || "");
    stopTypewriterAnimation();
    displayTargetTextRef.current = normalized;
    lastAnimatedTargetTextRef.current = normalized;
    displayedRealtimeTextRef.current = normalized;
    setRealtimeText(normalized);
    setDisplayedRealtimeText(normalized);
    setRevisionParts([]);
  }, [stopTypewriterAnimation]);

  const setAnimatedRealtimeTarget = useCallback((nextText, options = {}) => {
    const { immediate = false } = options;
    const normalized = String(nextText || "");
    const now = Date.now();
    const previousTarget = lastAnimatedTargetTextRef.current;
    const elapsedSinceLastTarget = lastAnimatedTargetAtRef.current
      ? Math.max(1, now - lastAnimatedTargetAtRef.current)
      : 0;
    const changedChars = Math.max(1, Math.abs(normalized.length - previousTarget.length));
    const adaptiveStepMs = elapsedSinceLastTarget > 0
      ? Math.min(
        TYPEWRITER_MAX_STEP_MS,
        Math.max(TYPEWRITER_MIN_STEP_MS, Math.round(elapsedSinceLastTarget / changedChars))
      )
      : TYPEWRITER_TYPE_STEP_MS;

    lastAnimatedTargetAtRef.current = now;
    lastAnimatedTargetTextRef.current = normalized;
    typewriterStepMsRef.current = adaptiveStepMs;
    displayTargetTextRef.current = normalized;
    setRealtimeText(normalized);

    if (immediate) {
      stopTypewriterAnimation();
      displayedRealtimeTextRef.current = normalized;
      setDisplayedRealtimeText(normalized);
      setRevisionParts([]);
      return;
    }

    stopTypewriterAnimation();
    setRevisionParts([]);

    const currentDisplayed = displayedRealtimeTextRef.current;
    if (
      currentDisplayed &&
      normalized &&
      !normalized.startsWith(currentDisplayed) &&
      currentDisplayed !== normalized
    ) {
      const revisionId = revisionSeqRef.current + 1;
      const nextRevisionParts = buildRevisionParts(currentDisplayed, normalized, revisionId);
      if (nextRevisionParts) {
        revisionSeqRef.current = revisionId;
        displayedRealtimeTextRef.current = normalized;
        setDisplayedRealtimeText(normalized);
        let animatedParts = nextRevisionParts;
        let partIndex = 0;
        setRevisionParts(animatedParts);

        const updatePart = (index, displayText) => {
          animatedParts = animatedParts.map((part, currentIndex) => (
            currentIndex === index ? { ...part, displayText } : part
          ));
          setRevisionParts(animatedParts);
        };

        const finishRevision = () => {
          if (revisionSeqRef.current !== revisionId) return;
          revisionTimerRef.current = null;
          setRevisionParts([]);
        };

        const stepRevision = () => {
          if (revisionSeqRef.current !== revisionId) return;

          while (partIndex < animatedParts.length && animatedParts[partIndex].type === "stable") {
            partIndex += 1;
          }

          if (partIndex >= animatedParts.length) {
            finishRevision();
            return;
          }

          const part = animatedParts[partIndex];
          const fullText = part.text || "";
          const currentText = part.displayText ?? (part.type === "added" ? "" : fullText);
          const currentLength = Array.from(currentText).length;

          if (part.type === "removed") {
            if (currentLength > 0) {
              updatePart(partIndex, sliceByCharacters(currentText, currentLength - 1));
              revisionTimerRef.current = setTimeout(stepRevision, Math.max(
                TYPEWRITER_MIN_STEP_MS,
                Math.round(TYPEWRITER_DELETE_STEP_MS * TYPEWRITER_FAST_DELETE_MULTIPLIER)
              ) * REVISION_STEP_SPEED_RATIO);
              return;
            }
            partIndex += 1;
            revisionTimerRef.current = setTimeout(stepRevision, 0);
            return;
          }

          if (part.type === "added") {
            const fullLength = Array.from(fullText).length;
            if (currentLength < fullLength) {
              updatePart(partIndex, sliceByCharacters(fullText, currentLength + 1));
              revisionTimerRef.current = setTimeout(stepRevision, typewriterStepMsRef.current * REVISION_STEP_SPEED_RATIO);
              return;
            }
            partIndex += 1;
            revisionTimerRef.current = setTimeout(stepRevision, 0);
            return;
          }

          partIndex += 1;
          revisionTimerRef.current = setTimeout(stepRevision, 0);
        };

        revisionTimerRef.current = setTimeout(stepRevision, 0);
        return;
      }
    }

    const tick = () => {
      const current = displayedRealtimeTextRef.current;
      const target = displayTargetTextRef.current;

      if (current === target) {
        typewriterTimerRef.current = null;
        return;
      }

      let prefixLength = 0;
      const sharedLength = Math.min(current.length, target.length);
      while (prefixLength < sharedLength && current[prefixLength] === target[prefixLength]) {
        prefixLength += 1;
      }

      if (prefixLength < current.length) {
        const rollbackChars = current.length - prefixLength;
        const nextDisplayed = current.slice(0, current.length - 1);
        displayedRealtimeTextRef.current = nextDisplayed;
        setDisplayedRealtimeText(nextDisplayed);
        const baseDeleteStepMs = Math.max(
          TYPEWRITER_DELETE_STEP_MS,
          Math.round(typewriterStepMsRef.current * TYPEWRITER_DELETE_SPEED_RATIO)
        );
        const deleteStepMs = rollbackChars >= TYPEWRITER_FAST_DELETE_THRESHOLD
          ? Math.max(TYPEWRITER_MIN_STEP_MS, Math.round(baseDeleteStepMs * TYPEWRITER_FAST_DELETE_MULTIPLIER))
          : baseDeleteStepMs;
        typewriterTimerRef.current = setTimeout(tick, deleteStepMs);
        return;
      }

      const nextDisplayed = target.slice(0, current.length + 1);
      displayedRealtimeTextRef.current = nextDisplayed;
      setDisplayedRealtimeText(nextDisplayed);
      typewriterTimerRef.current = setTimeout(tick, typewriterStepMsRef.current);
    };

    typewriterTimerRef.current = setTimeout(tick, 0);
  }, [stopTypewriterAnimation]);

  const resetUI = useCallback(() => {
    resetFinalDecisionState();
    setAnimatedRealtimeTarget("", { immediate: true });
    setStatus("idle");
    lastStatusAtRef.current = Date.now();
    setMessage("");
    resizeFloatingBall(400, 72);
  }, [resetFinalDecisionState, resizeFloatingBall, setAnimatedRealtimeTarget]);

  const stopCurrentTtsPlayback = useCallback(() => {
    if (ttsAudioRef.current) {
      try {
        ttsAudioRef.current.pause();
        ttsAudioRef.current.currentTime = 0;
      } catch (_) { }
      ttsAudioRef.current = null;
    }
    if (ttsObjectUrlRef.current) {
      URL.revokeObjectURL(ttsObjectUrlRef.current);
      ttsObjectUrlRef.current = null;
    }
  }, []);

  const logRuntime = useCallback((level, message, data = null) => {
    if (window.electronAPI?.log) {
      window.electronAPI.log(level, message, data).catch(() => { });
      return;
    }
    const logger = console[level] || console.log;
    logger(message, data || "");
  }, []);

  const makeTraceId = useCallback(() => {
    const ts = Date.now().toString(36);
    const rand = Math.random().toString(36).slice(2, 8);
    return `tts-${ts}-${rand}`;
  }, []);

  const isAbortLikeError = useCallback((err) => {
    const messageText = String(err?.message || '').toLowerCase();
    return err?.name === 'AbortError' || messageText.includes('aborted');
  }, []);

  const abortActiveTtsRequests = useCallback(() => {
    for (const controller of ttsAbortControllersRef.current) {
      try {
        controller.abort();
      } catch (_) { }
    }
    ttsAbortControllersRef.current.clear();
  }, []);

  const splitTextForTtsFallback = useCallback((rawText, maxChars = 60) => {
    const normalized = String(rawText || '')
      .replace(/\r\n/g, '\n')
      .replace(/\r/g, '\n')
      .replace(/[ \t]+/g, ' ')
      .trim();
    if (!normalized) return [];

    const hardLimit = Math.max(20, Number(maxChars) || 60);
    const splitWithDelims = (input, delims) => {
      const pieces = [];
      let buf = '';
      for (const ch of input) {
        buf += ch;
        if (delims.has(ch)) {
          const value = buf.trim();
          if (value) pieces.push(value);
          buf = '';
        }
      }
      const tail = buf.trim();
      if (tail) pieces.push(tail);
      return pieces;
    };

    const strong = new Set(['。', '！', '？', '!', '?', '；', ';', '…', '\n']);
    const weak = new Set(['，', ',', '、', '：', ':']);
    const level1 = splitWithDelims(normalized, strong);
    const level2 = [];
    for (const seg of (level1.length ? level1 : [normalized])) {
      if (seg.length <= hardLimit) {
        level2.push(seg);
        continue;
      }
      const weakSplit = splitWithDelims(seg, weak);
      for (const piece of (weakSplit.length ? weakSplit : [seg])) {
        if (piece.length <= hardLimit) {
          level2.push(piece);
          continue;
        }
        for (let i = 0; i < piece.length; i += hardLimit) {
          const part = piece.slice(i, i + hardLimit).trim();
          if (part) level2.push(part);
        }
      }
    }
    return level2.filter(Boolean);
  }, []);

  const syncClipboardWatchState = useCallback(() => {
    const shouldWatch = ttsEnabledRef.current || translateModeRef.current === 'translate';
    if (window.electronAPI?.setClipboardWatchEnabled) {
      window.electronAPI.setClipboardWatchEnabled(shouldWatch).catch(() => { });
    }
    return shouldWatch;
  }, []);

  const syncTtsEnabledState = useCallback((enabled) => {
    const next = !!enabled;
    ttsEnabledRef.current = next;
    setTtsEnabled(next);
    logRuntime("info", "TTS enabled state changed", { enabled: next });

    if (next || translateModeRef.current === 'translate') {
      if (window.electronAPI?.readClipboard) {
        window.electronAPI.readClipboard()
          .then((result) => {
            if (result?.success) {
              lastClipboardTextRef.current = String(result.text || "").trim();
            }
          })
          .catch(() => { })
          .finally(() => {
            syncClipboardWatchState();
          });
      } else {
        syncClipboardWatchState();
      }
    } else {
      lastClipboardTextRef.current = "";
      syncClipboardWatchState();
      stopCurrentTtsPlayback();
      abortActiveTtsRequests();
    }
  }, [abortActiveTtsRequests, logRuntime, stopCurrentTtsPlayback, syncClipboardWatchState]);

  // Synchronize translateMode with ref
  useEffect(() => {
    translateModeRef.current = translateMode;
    syncClipboardWatchState();
  }, [translateMode, syncClipboardWatchState]);

  const playClipboardText = useCallback(async (text, source = 'clipboard', options = {}) => {
    const content = (text || '').trim();
    if (!content) return;
    const { skipTranslate = false } = options;
    const shouldProcess = ttsEnabledRef.current || translateMode === 'translate';
    if (!shouldProcess) return;
    const pipelineStartedAt = performance.now();
    const traceId = makeTraceId();
    logRuntime("info", "TTS trigger accepted", {
      traceId,
      source,
      textLength: content.length,
      translateMode,
      translateTarget
    });

    if (source === 'clipboard') {
      lastClipboardTextRef.current = content;
    }

    const requestId = ++ttsRequestIdRef.current;
    stopCurrentTtsPlayback();
    abortActiveTtsRequests();

    const registerAbortController = () => {
      const controller = new AbortController();
      ttsAbortControllersRef.current.add(controller);
      return {
        controller,
        cleanup: () => {
          ttsAbortControllersRef.current.delete(controller);
        }
      };
    };

    const playAudioBlob = async ({ audioBlob, chunkIndex, chunkTotal }) => {
      const objectUrl = URL.createObjectURL(audioBlob);
      const audio = new Audio(objectUrl);
      ttsObjectUrlRef.current = objectUrl;
      ttsAudioRef.current = audio;

      setMessage(chunkTotal > 1 ? `语音播报中（${chunkIndex + 1}/${chunkTotal}）...` : '语音播报中...');
      const playStartedAt = performance.now();
      await audio.play();
      logRuntime("info", "TTS audio playback started", {
        traceId,
        source,
        chunkIndex: chunkIndex + 1,
        chunkTotal,
        startupMs: Math.round(performance.now() - playStartedAt),
        totalMs: Math.round(performance.now() - pipelineStartedAt)
      });

      try {
        await new Promise((resolve, reject) => {
          audio.onended = () => resolve();
          audio.onerror = () => reject(new Error('Audio playback failed'));
        });
      } finally {
        if (ttsAudioRef.current === audio) {
          ttsAudioRef.current = null;
        }
        if (ttsObjectUrlRef.current === objectUrl) {
          URL.revokeObjectURL(objectUrl);
          ttsObjectUrlRef.current = null;
        }
      }
      logRuntime("info", "TTS audio playback ended", {
        traceId,
        source,
        chunkIndex: chunkIndex + 1,
        chunkTotal,
        totalMs: Math.round(performance.now() - pipelineStartedAt)
      });
    };

    const fetchChunkAudioWithRetry = async (chunkText, chunkIndex) => {
      let attempt = 0;
      while (attempt <= TTS_CHUNK_RETRY) {
        const ttsStartedAt = performance.now();
        const { controller, cleanup } = registerAbortController();
        try {
          logRuntime("info", "TTS backend request started", {
            traceId,
            source,
            chunkIndex: chunkIndex + 1,
            textLength: chunkText.length,
            attempt: attempt + 1
          });
          const audioBlob = await speakText(chunkText, {
            speed: ttsSpeedRef.current,
            speaker: ttsSpeakerRef.current,
            instruction: ttsInstructionRef.current,
            traceId: `${traceId}-c${chunkIndex + 1}-a${attempt + 1}`,
            signal: controller.signal
          });
          logRuntime("info", "TTS backend response received", {
            traceId,
            source,
            chunkIndex: chunkIndex + 1,
            textLength: chunkText.length,
            audioBytes: audioBlob?.size || 0,
            ms: Math.round(performance.now() - ttsStartedAt)
          });
          return audioBlob;
        } catch (ttsErr) {
          if (isAbortLikeError(ttsErr) || requestId !== ttsRequestIdRef.current) {
            throw ttsErr;
          }
          const canRetry = attempt < TTS_CHUNK_RETRY;
          logRuntime(canRetry ? "warn" : "error", canRetry ? "TTS chunk request failed, retrying" : "TTS chunk request failed", {
            traceId,
            source,
            chunkIndex: chunkIndex + 1,
            attempt: attempt + 1,
            error: ttsErr?.message || String(ttsErr),
            ms: Math.round(performance.now() - ttsStartedAt)
          });
          if (!canRetry) {
            throw ttsErr;
          }
          attempt += 1;
        } finally {
          cleanup();
        }
      }
      throw new Error('Unexpected chunk retry state');
    };

    try {
      let contentForSpeak = content;
      const shouldTranslateBeforeSpeak = translateMode === 'translate' && !skipTranslate;
      if (shouldTranslateBeforeSpeak) {
        const translateStartedAt = performance.now();
        logRuntime("info", "TTS translate started", {
          traceId,
          source,
          inputLength: content.length,
          target: translateTarget || 'zh'
        });
        setMessage('翻译中...');
        try {
          const { controller, cleanup } = registerAbortController();
          let translated;
          try {
            translated = await translateText(content, translateTarget || 'zh', {
              traceId,
              signal: controller.signal
            });
          } finally {
            cleanup();
          }
          if (requestId !== ttsRequestIdRef.current) return;
          contentForSpeak = (translated?.translated_text || '').trim() || content;
          logRuntime("info", "TTS translate finished", {
            traceId,
            source,
            fallback: !!translated?.fallback,
            fallbackError: translated?.error || "",
            inputLength: content.length,
            outputLength: contentForSpeak.length,
            ms: Math.round(performance.now() - translateStartedAt)
          });
          if (translated?.fallback) {
            const fallbackError = (translated?.error || '').trim();
            setMessage(fallbackError ? `翻译失败，已回退原文：${fallbackError}` : '翻译失败，已回退原文播报');
            logRuntime("warn", "TTS translate returned fallback source text", {
              traceId,
              source,
              error: fallbackError || undefined
            });
          } else if (contentForSpeak !== content && window.electronAPI?.saveTranslatedClipboard) {
            window.electronAPI.saveTranslatedClipboard(content, contentForSpeak).catch(err => {
              logRuntime("warn", "Failed to save translated clipboard history", {
                error: err?.message || String(err)
              });
            });
            if (source === 'clipboard' && window.electronAPI?.writeClipboard) {
              lastClipboardTextRef.current = contentForSpeak;
              window.electronAPI.writeClipboard(contentForSpeak).then(() => {
                logRuntime("info", "Translated clipboard text written back to clipboard", {
                  traceId,
                  target: translateTarget || 'zh',
                  textLength: contentForSpeak.length
                });
              }).catch((err) => {
                logRuntime("warn", "Failed to write translated text back to clipboard", {
                  traceId,
                  error: err?.message || String(err)
                });
              });
            }
          }
        } catch (translateErr) {
          logRuntime("warn", "TTS translate failed, fallback to source", {
            traceId,
            source,
            error: translateErr?.message || String(translateErr),
            ms: Math.round(performance.now() - translateStartedAt)
          });
          setMessage(`翻译失败，已回退原文：${translateErr.message}`);
          contentForSpeak = content;
        }
      }

      // Если text-to-speech is completely disabled, then we just exit immediately
      // after saving the translation to the clipboard history.
      if (!ttsEnabledRef.current) {
        logRuntime("info", "TTS is disabled, skipping audio playback pipeline");
        return;
      }

      const planStartedAt = performance.now();
      let chunks = splitTextForTtsFallback(contentForSpeak, ttsPlanMaxChars);
      if (!chunks.length) {
        chunks = [contentForSpeak];
      }
      try {
        const { controller, cleanup } = registerAbortController();
        let planResult;
        try {
          planResult = await planTtsChunks(contentForSpeak, {
            traceId,
            maxCharsPerChunk: ttsPlanMaxChars,
            signal: controller.signal
          });
        } finally {
          cleanup();
        }
        if (requestId !== ttsRequestIdRef.current) return;
        const planned = Array.isArray(planResult?.chunks)
          ? planResult.chunks.map((item) => String(item?.text || '').trim()).filter(Boolean)
          : [];
        if (planned.length > 0) {
          chunks = planned;
        }
        logRuntime("info", "TTS chunk plan ready", {
          traceId,
          source,
          provider: "backend",
          remote: isRemoteTts,
          inputLength: contentForSpeak.length,
          chunks: chunks.length,
          longestChunk: Math.max(...chunks.map((item) => item.length)),
          planMaxChars: ttsPlanMaxChars,
          ms: Math.round(performance.now() - planStartedAt)
        });
      } catch (planErr) {
        if (isAbortLikeError(planErr) || requestId !== ttsRequestIdRef.current) return;
        logRuntime("warn", "TTS chunk plan failed, fallback to local chunks", {
          traceId,
          source,
          provider: "local",
          remote: isRemoteTts,
          error: planErr?.message || String(planErr),
          fallbackChunks: chunks.length,
          planMaxChars: ttsPlanMaxChars,
          ms: Math.round(performance.now() - planStartedAt)
        });
      }

      if (!chunks.length) {
        throw new Error('No TTS chunk generated');
      }

      const inFlightChunkMap = new Map();
      const ensureChunkInFlight = (index) => {
        if (index < 0 || index >= chunks.length) return;
        if (inFlightChunkMap.has(index)) return;
        inFlightChunkMap.set(index, fetchChunkAudioWithRetry(chunks[index], index));
      };
      for (let i = 0; i < Math.min(chunks.length, ttsPrefetchWindow); i += 1) {
        ensureChunkInFlight(i);
      }

      let consecutiveFailures = 0;
      for (let index = 0; index < chunks.length; index += 1) {
        if (requestId !== ttsRequestIdRef.current) return;
        for (let lookahead = index; lookahead < index + ttsPrefetchWindow; lookahead += 1) {
          ensureChunkInFlight(lookahead);
        }

        const currentPromise = inFlightChunkMap.get(index);
        if (!currentPromise) {
          throw new Error(`TTS chunk promise missing at index ${index}`);
        }

        let audioBlob;
        try {
          audioBlob = await currentPromise;
        } catch (chunkErr) {
          if (isAbortLikeError(chunkErr) || requestId !== ttsRequestIdRef.current) return;
          consecutiveFailures += 1;
          logRuntime("warn", "TTS chunk skipped after retries", {
            traceId,
            source,
            chunkIndex: index + 1,
            chunkTotal: chunks.length,
            error: chunkErr?.message || String(chunkErr),
            consecutiveFailures
          });
          if (consecutiveFailures >= TTS_FAIL_STOP_THRESHOLD) {
            throw new Error(`连续 ${consecutiveFailures} 句播报失败，已停止`);
          }
          inFlightChunkMap.delete(index);
          ensureChunkInFlight(index + ttsPrefetchWindow);
          continue;
        }

        consecutiveFailures = 0;
        inFlightChunkMap.delete(index);
        ensureChunkInFlight(index + ttsPrefetchWindow);
        await playAudioBlob({
          audioBlob,
          chunkIndex: index,
          chunkTotal: chunks.length
        });
      }

      logRuntime("info", "TTS queue playback finished", {
        traceId,
        source,
        chunks: chunks.length,
        totalMs: Math.round(performance.now() - pipelineStartedAt)
      });
    } catch (err) {
      if (isAbortLikeError(err) || requestId !== ttsRequestIdRef.current) return;
      logRuntime("error", "TTS pipeline failed", {
        traceId,
        source,
        error: err?.message || String(err),
        totalMs: Math.round(performance.now() - pipelineStartedAt)
      });
      if (requestId === ttsRequestIdRef.current) {
        setMessage(`播报失败：${err.message}`);
      }
    } finally {
      if (requestId === ttsRequestIdRef.current) {
        abortActiveTtsRequests();
      }
    }
  }, [
    abortActiveTtsRequests,
    isAbortLikeError,
    isRemoteTts,
    logRuntime,
    makeTraceId,
    splitTextForTtsFallback,
    stopCurrentTtsPlayback,
    ttsPlanMaxChars,
    ttsPrefetchWindow,
    translateMode,
    translateTarget
  ]);

  const handleRecordingComplete = useCallback(async (transcriptionResult) => {
    if (finalDecisionRef.current === "confirmed" || finalDecisionRef.current === "cancelled") {
      finalizationWindowRef.current = false;
      logRuntime("info", "Ignoring transcription completion after manual decision", {
        decision: finalDecisionRef.current,
      });
      return;
    }

    if (transcriptionResult.success && transcriptionResult.text) {
      finalizationWindowRef.current = false;
      const completionStartedAt = performance.now();
      const recognizedText = (transcriptionResult.text || '').trim();
      const postprocessMode = (transcriptionResult.postprocess_mode || 'none').toLowerCase();
      const fastMode = fastInputModeRef.current;

      if (!fastMode) {
        setAnimatedRealtimeTarget(recognizedText, { immediate: true });
      }

      const triggerVoiceTts = () => {
        if (!ttsEnabledRef.current || !recognizedText) return;
        lastClipboardTextRef.current = recognizedText;
        const skipTranslate = postprocessMode === 'cleanup';
        logRuntime("info", "TTS trigger from voice recognition", {
          textLength: recognizedText.length,
          postprocessMode,
          skipTranslate,
          fastInputMode: fastMode,
        });
        playClipboardText(recognizedText, 'voice', { skipTranslate }).catch(() => { });
      };

      if (fastMode) {
        if (finalDecisionRef.current === "confirmed" || finalDecisionRef.current === "cancelled") {
          finalizationWindowRef.current = false;
          logRuntime("info", "Skipped final auto-paste because manual decision already exists", {
            decision: finalDecisionRef.current,
            textLength: recognizedText.length,
          });
          return;
        }

        if (finalSubmitRef.current.state !== "idle") {
          logRuntime("info", "Skipped final auto-paste because submit lock is already owned", {
            submitState: finalSubmitRef.current.state,
            submitSource: finalSubmitRef.current.source,
            textLength: recognizedText.length,
          });
          return;
        }

        finalSubmitRef.current = {
          state: "pasting",
          text: recognizedText,
          source: "auto",
        };
        finalizationWindowRef.current = false;
        const pasteStartedAt = performance.now();
        const pasteResult = await safePaste(recognizedText);
        const pasteMs = Math.round(performance.now() - pasteStartedAt);
        finalSubmitRef.current = pasteResult.ok
          ? { state: "submitted", text: recognizedText, source: "auto" }
          : { state: "idle", text: "", source: "" };

        logRuntime("info", "Fast input paste completed", {
          fastInputMode: true,
          textLength: recognizedText.length,
          pasteMs,
          totalMs: Math.round(performance.now() - completionStartedAt),
          pasteMode: pasteResult.mode,
          pasteOk: pasteResult.ok,
        });

        triggerVoiceTts();

        if (pasteResult.ok) {
          setStatus("completed");
          const messageMap = {
            copied: "已复制",
            pasted: "已粘贴",
            skipped: "已粘贴",
          };
          setMessage(messageMap[pasteResult.mode] || "已粘贴");
          setTimeout(() => {
            resetUI();
            hideFloatingBall();
          }, 350);
          return;
        }

        if (window.electronAPI?.writeClipboard) {
          window.electronAPI.writeClipboard(recognizedText).catch(() => { });
        }
        await transitionStatus("error", { force: true });
        setMessage("粘贴失败（文本已复制）");
        setTimeout(() => {
          resetUI();
          hideFloatingBall();
        }, 1800);
        return;
      }

      // 语音输入完成后直接触发播报；同时写入去重缓存，避免剪贴板轮询重复播报同一文本。
      triggerVoiceTts();

      const pasteTask = safePaste(recognizedText);
      await transitionStatus("preview_ready");
      setMessage("识别完成");
      await transitionStatus("pasting");
      setMessage("正在粘贴...");
      const pasteResult = await pasteTask;

      await transitionStatus(pasteResult.ok ? "completed" : "error");
      if (pasteResult.ok) {
        const messageMap = {
          pasted: "已粘贴",
          copied: "已复制",
          skipped: "已粘贴",
        };
        setMessage(messageMap[pasteResult.mode] || "已粘贴");
      } else {
        setMessage("粘贴失败（文本已复制）");
      }

      setTimeout(() => {
        resetUI();
        hideFloatingBall();
      }, pasteResult.ok ? 1500 : 2200);
      return;
    }

    finalizationWindowRef.current = false;
    await transitionStatus("error");
    setMessage("未识别到内容");
    setTimeout(() => {
      resetUI();
      hideFloatingBall();
    }, 1200);
  }, [hideFloatingBall, logRuntime, playClipboardText, resetUI, safePaste, setAnimatedRealtimeTarget, transitionStatus]);

  const handleTranscriptionProgress = useCallback((payload) => {
    if (finalDecisionRef.current !== "none") {
      return;
    }

    const stage = (payload?.stage || '').toLowerCase();
    const incomingText = String(payload?.text || '').trim();

    if (stage === 'finalizing') {
      finalizationWindowRef.current = true;
      if (incomingText) {
        setAnimatedRealtimeTarget(incomingText, { immediate: true });
      }
      transitionStatus('finalizing');
      setMessage(incomingText ? '' : (payload?.message || '识别中...'));
      return;
    }

    if (stage === 'cleaning_up') {
      finalizationWindowRef.current = true;
      if (incomingText) {
        setAnimatedRealtimeTarget(incomingText, { immediate: true });
      }
      transitionStatus('finalizing');
      setMessage(incomingText ? '' : (payload?.message || ''));
      return;
    }

    if (stage === 'cleanup_complete') {
      finalizationWindowRef.current = true;
      if (incomingText) {
        setAnimatedRealtimeTarget(incomingText);
      }
      transitionStatus('finalizing');
      setMessage(incomingText ? '' : (payload?.message || ''));
      return;
    }

    if (stage === 'mode_warning') {
      const isCleanupFallback = cleanupChineseStutterEnabledRef.current && translateModeRef.current !== 'translate';
      setMessage(payload?.message || (isCleanupFallback ? '轻度清理异常，已回退识别文本' : '翻译链路异常，已回退识别文本'));
      return;
    }

    if (stage === 'uploading_or_starting') {
      if (status !== 'finalizing') {
        transitionStatus('processing');
      }
      setMessage(status === 'finalizing' ? '' : (payload?.message || '处理中...'));
      return;
    }

    if (stage === 'recognizing') {
      if (incomingText) {
        setAnimatedRealtimeTarget(incomingText);
      }
      if (status !== 'finalizing') {
        transitionStatus('processing');
      }
      setMessage(status === 'finalizing' ? '' : (payload?.message || '识别中...'));
      return;
    }

    if (stage === 'preview_ready') {
      if (!fastInputModeRef.current && incomingText) {
        setAnimatedRealtimeTarget(incomingText, { immediate: true });
      }
      if (!fastInputModeRef.current && status !== 'finalizing') {
        transitionStatus('preview_ready');
        setMessage(payload?.message || '识别完成');
      }
    }
  }, [cleanupChineseStutterEnabledRef, setAnimatedRealtimeTarget, status, transitionStatus]);

  const handleAIOptimizationComplete = useCallback(() => {
  }, []);

  useEffect(() => {
    window.onTranscriptionComplete = handleRecordingComplete;
    window.onAIOptimizationComplete = handleAIOptimizationComplete;
    window.onTranscriptionProgress = handleTranscriptionProgress;

    return () => {
      window.onTranscriptionComplete = null;
      window.onAIOptimizationComplete = null;
      window.onTranscriptionProgress = null;
    };
  }, [handleRecordingComplete, handleAIOptimizationComplete, handleTranscriptionProgress]);

  useEffect(() => {
    isRecordingRef.current = isRecording;
  }, [isRecording]);

  useEffect(() => {
    let cancelled = false;
    const loadRuntimeSettings = async () => {
      if (!window.electronAPI?.getSetting) {
        setTtsControlSyncReady(true);
        return;
      }
      try {
        const [
          savedMode,
          savedTarget,
          savedTtsEnabled,
          savedTtsSpeed,
          savedTtsSpeaker,
          savedTtsInstruction,
          savedReleaseGraceMs,
          savedFastInputMode,
          savedCapsMinHoldMs,
          savedOptimisticPasteEnabled,
          savedCleanupChineseStutterEnabled,
        ] = await Promise.all([
          window.electronAPI.getSetting(SETTING_VOICE_TRANSLATE_MODE, "transcribe"),
          window.electronAPI.getSetting(SETTING_VOICE_TRANSLATE_TARGET, "zh"),
          window.electronAPI.getSetting(SETTING_VOICE_TTS_ENABLED, false),
          window.electronAPI.getSetting(SETTING_VOICE_TTS_SPEED, DEFAULT_TTS_SPEED),
          window.electronAPI.getSetting(SETTING_VOICE_TTS_SPEAKER, ""),
          window.electronAPI.getSetting(SETTING_VOICE_TTS_INSTRUCTION, DEFAULT_TTS_INSTRUCTION),
          window.electronAPI.getSetting(SETTING_VOICE_RELEASE_GRACE_MS, DEFAULT_VOICE_RELEASE_GRACE_MS),
          window.electronAPI.getSetting(SETTING_VOICE_FAST_INPUT_MODE, true),
          window.electronAPI.getSetting(SETTING_CAPS_MIN_HOLD_MS, DEFAULT_CAPS_MIN_HOLD_MS),
          window.electronAPI.getSetting(SETTING_VOICE_EXPERIMENTAL_OPTIMISTIC_PASTE_ENABLED, false),
          window.electronAPI.getSetting(SETTING_VOICE_CLEANUP_CHINESE_STUTTER_ENABLED, true),
        ]);
        if (cancelled) return;
        setTranslateMode(savedMode === "translate" ? "translate" : "transcribe");
        setTranslateTarget(savedTarget === "en" ? "en" : "zh");
        syncTtsEnabledState(!!savedTtsEnabled);
        const nextTtsSpeed = normalizeTtsSpeed(savedTtsSpeed);
        setTtsSpeed(nextTtsSpeed);
        ttsSpeedRef.current = nextTtsSpeed;
        const nextTtsSpeaker = String(savedTtsSpeaker || "").trim();
        setTtsSpeaker(nextTtsSpeaker);
        ttsSpeakerRef.current = nextTtsSpeaker;
        const nextTtsInstruction = String(savedTtsInstruction || DEFAULT_TTS_INSTRUCTION).trim();
        setTtsInstruction(nextTtsInstruction);
        ttsInstructionRef.current = nextTtsInstruction;
        setVoiceReleaseGraceMs(normalizeReleaseGraceMs(savedReleaseGraceMs));
        const nextFastInputMode = savedFastInputMode !== false;
        setFastInputMode(nextFastInputMode);
        fastInputModeRef.current = nextFastInputMode;
        const nextOptimisticPasteEnabled = savedOptimisticPasteEnabled === true;
        setOptimisticPasteEnabled(nextOptimisticPasteEnabled);
        optimisticPasteEnabledRef.current = nextOptimisticPasteEnabled;
        const nextCleanupChineseStutterEnabled = savedCleanupChineseStutterEnabled !== false;
        setCleanupChineseStutterEnabled(nextCleanupChineseStutterEnabled);
        cleanupChineseStutterEnabledRef.current = nextCleanupChineseStutterEnabled;
        const holdMs = Number.isFinite(Number(savedCapsMinHoldMs))
          ? Math.max(0, Number(savedCapsMinHoldMs))
          : DEFAULT_CAPS_MIN_HOLD_MS;
        window.electronAPI?.setCapsMinHoldMs?.(holdMs);
        setTtsControlSyncReady(true);
      } catch (error) {
        logRuntime("warn", "Failed to load runtime settings, fallback to defaults", {
          error: error?.message || String(error)
        });
        setTtsControlSyncReady(true);
      }
    };

    loadRuntimeSettings();
    return () => {
      cancelled = true;
    };
  }, [logRuntime, normalizeReleaseGraceMs, normalizeTtsSpeed, syncTtsEnabledState]);

  useEffect(() => {
    if (!ttsControlSyncReady) return;

    // 首次完成设置同步后，仅在开关为开时触发预加载；避免启动默认 false 时多余卸载请求。
    if (!ttsControlEffectInitializedRef.current) {
      ttsControlEffectInitializedRef.current = true;
      if (!ttsEnabled) return;
    }

    let cancelled = false;
    const syncTtsModelLifecycle = async () => {
      try {
        if (ttsEnabled) {
          const payload = await loadTtsModel({ wait: true, require_warmed: true });
          if (!cancelled) {
            logRuntime("info", "TTS model load requested", payload || {});
          }
          return;
        }
        const payload = await unloadTtsModel();
        if (!cancelled) {
          logRuntime("info", "TTS model unload requested", payload || {});
        }
      } catch (error) {
        if (!cancelled) {
          logRuntime("warn", ttsEnabled ? "Failed to request TTS model load" : "Failed to request TTS model unload", {
            error: error?.message || String(error)
          });
        }
      }
    };

    syncTtsModelLifecycle();
    return () => {
      cancelled = true;
    };
  }, [logRuntime, ttsControlSyncReady, ttsEnabled]);

  useEffect(() => {
    let cancelled = false;
    const syncTranslateLifecycle = async () => {
      const shouldKeepTranslateReady = translateMode === 'translate' || cleanupChineseStutterEnabled;
      try {
        if (shouldKeepTranslateReady) {
          const payload = await loadService('translate');
          if (!cancelled) {
            logRuntime("info", "Translate/Cleanup service load requested", {
              mode: translateMode,
              cleanupChineseStutterEnabled,
              ...(payload || {}),
            });
          }
          return;
        }

        const payload = await unloadService('translate');
        if (!cancelled) {
          logRuntime("info", "Translate/Cleanup service unload requested", payload || {});
        }
      } catch (error) {
        if (!cancelled) {
          logRuntime("warn", shouldKeepTranslateReady ? "Failed to request translate/cleanup service load" : "Failed to request translate/cleanup service unload", {
            error: error?.message || String(error)
          });
        }
      }
    };

    syncTranslateLifecycle();
    return () => {
      cancelled = true;
    };
  }, [cleanupChineseStutterEnabled, logRuntime, translateMode]);

  useEffect(() => {
    if (!window.electronAPI?.onSettingsUpdate) return undefined;

    const unsubscribe = window.electronAPI.onSettingsUpdate((eventOrPayload, maybePayload) => {
      const payload = maybePayload && typeof maybePayload === "object"
        ? maybePayload
        : eventOrPayload;

      if (!payload || typeof payload !== "object") return;

      if (payload.reset) {
        setTranslateMode("transcribe");
        setTranslateTarget("zh");
        syncTtsEnabledState(false);
        setTtsSpeed(DEFAULT_TTS_SPEED);
        ttsSpeedRef.current = DEFAULT_TTS_SPEED;
        setTtsSpeaker(DEFAULT_TTS_SPEAKER);
        ttsSpeakerRef.current = DEFAULT_TTS_SPEAKER;
        setTtsInstruction(DEFAULT_TTS_INSTRUCTION);
        ttsInstructionRef.current = DEFAULT_TTS_INSTRUCTION;
        setVoiceReleaseGraceMs(DEFAULT_VOICE_RELEASE_GRACE_MS);
        setFastInputMode(true);
        fastInputModeRef.current = true;
        setOptimisticPasteEnabled(false);
        optimisticPasteEnabledRef.current = false;
        setCleanupChineseStutterEnabled(true);
        cleanupChineseStutterEnabledRef.current = true;
        window.electronAPI?.setCapsMinHoldMs?.(DEFAULT_CAPS_MIN_HOLD_MS);
        return;
      }

      if (payload.key === SETTING_VOICE_TRANSLATE_MODE) {
        setTranslateMode(payload.value === "translate" ? "translate" : "transcribe");
      } else if (payload.key === SETTING_VOICE_TRANSLATE_TARGET) {
        setTranslateTarget(payload.value === "en" ? "en" : "zh");
      } else if (payload.key === SETTING_VOICE_TTS_ENABLED) {
        syncTtsEnabledState(!!payload.value);
      } else if (payload.key === SETTING_VOICE_TTS_SPEED) {
        const nextSpeed = normalizeTtsSpeed(payload.value);
        setTtsSpeed(nextSpeed);
        ttsSpeedRef.current = nextSpeed;
      } else if (payload.key === SETTING_VOICE_TTS_SPEAKER) {
        const nextSpeaker = String(payload.value || "").trim();
        setTtsSpeaker(nextSpeaker);
        ttsSpeakerRef.current = nextSpeaker;
      } else if (payload.key === SETTING_VOICE_TTS_INSTRUCTION) {
        const nextInstruction = String(payload.value || DEFAULT_TTS_INSTRUCTION).trim();
        setTtsInstruction(nextInstruction);
        ttsInstructionRef.current = nextInstruction;
      } else if (payload.key === SETTING_VOICE_RELEASE_GRACE_MS) {
        setVoiceReleaseGraceMs(normalizeReleaseGraceMs(payload.value));
      } else if (payload.key === SETTING_VOICE_FAST_INPUT_MODE) {
        const nextFastInputMode = payload.value !== false;
        setFastInputMode(nextFastInputMode);
        fastInputModeRef.current = nextFastInputMode;
      } else if (payload.key === SETTING_VOICE_EXPERIMENTAL_OPTIMISTIC_PASTE_ENABLED) {
        const nextOptimisticPasteEnabled = payload.value === true;
        setOptimisticPasteEnabled(nextOptimisticPasteEnabled);
        optimisticPasteEnabledRef.current = nextOptimisticPasteEnabled;
      } else if (payload.key === SETTING_VOICE_CLEANUP_CHINESE_STUTTER_ENABLED) {
        const nextCleanupChineseStutterEnabled = payload.value !== false;
        setCleanupChineseStutterEnabled(nextCleanupChineseStutterEnabled);
        cleanupChineseStutterEnabledRef.current = nextCleanupChineseStutterEnabled;
      } else if (payload.key === SETTING_CAPS_MIN_HOLD_MS) {
        const holdMs = Number.isFinite(Number(payload.value))
          ? Math.max(0, Number(payload.value))
          : DEFAULT_CAPS_MIN_HOLD_MS;
        window.electronAPI?.setCapsMinHoldMs?.(holdMs);
      }
    });

    return () => {
      if (unsubscribe) unsubscribe();
    };
  }, [normalizeReleaseGraceMs, normalizeTtsSpeed, syncTtsEnabledState]);

  const startRecordingWithCheck = useCallback(() => {
    if (pendingStopTimerRef.current) {
      clearTimeout(pendingStopTimerRef.current);
      pendingStopTimerRef.current = null;
      logRuntime("info", "Canceled pending stop on CapsLock down");
    }

    if (modelStatus.stage === 'need_download') {
      setMessage("请先下载模型");
      return;
    }

    if (modelStatus.stage === 'downloading' || modelStatus.stage === 'loading') {
      setMessage("模型加载中");
      return;
    }

    if (modelStatus.stage === 'error') {
      setMessage("模型错误");
      return;
    }

    if (!modelStatus.isReady) {
      setMessage("模型未就绪");
      return;
    }

    resetFinalDecisionState();
    setAnimatedRealtimeTarget("", { immediate: true });
    setMessage("");
    transitionStatus("recording");
    startRecording();
  }, [logRuntime, modelStatus, resetFinalDecisionState, setAnimatedRealtimeTarget, startRecording, transitionStatus]);

  const stopRecordingWithCheck = useCallback(() => {
    if (pendingStopTimerRef.current) {
      clearTimeout(pendingStopTimerRef.current);
      pendingStopTimerRef.current = null;
    }

    if (isRecording) {
      finalizationWindowRef.current = true;
      transitionStatus("finalizing");
      setMessage(realtimeText ? "" : "识别中...");
      stopRecording();
      return;
    }

    // 非录音状态下松开按键，直接收起悬浮球
    resetUI();
    hideFloatingBall();
  }, [hideFloatingBall, isRecording, realtimeText, resetUI, stopRecording, transitionStatus]);

  const scheduleStopRecordingAfterRelease = useCallback(() => {
    if (pendingStopTimerRef.current) {
      clearTimeout(pendingStopTimerRef.current);
      pendingStopTimerRef.current = null;
    }

    const delayMs = normalizeReleaseGraceMs(voiceReleaseGraceMs);
    const stopSeq = ++stopRequestSeqRef.current;
    const requestedAt = Date.now();

    if (delayMs <= 0) {
      logRuntime("info", "CapsLock released, stopping recording immediately", {
        stopSeq,
        releaseGraceMs: 0
      });
      stopRecordingWithCheck();
      return;
    }

    logRuntime("info", "CapsLock released, schedule delayed stop", {
      stopSeq,
      releaseGraceMs: delayMs,
      isRecording: isRecordingRef.current
    });

    pendingStopTimerRef.current = setTimeout(() => {
      pendingStopTimerRef.current = null;
      logRuntime("info", "Executing delayed stop after release grace", {
        stopSeq,
        releaseGraceMs: delayMs,
        waitedMs: Date.now() - requestedAt,
        isRecording: isRecordingRef.current
      });
      stopRecordingWithCheck();
    }, delayMs);
  }, [logRuntime, normalizeReleaseGraceMs, stopRecordingWithCheck, voiceReleaseGraceMs]);

  useEffect(() => {
    if (window.electronAPI) {
      const unsubscribeDown = window.electronAPI.onCapsLockDown(() => {
        startRecordingWithCheck();
      });

      const unsubscribeUp = window.electronAPI.onCapsLockUp(() => {
        scheduleStopRecordingAfterRelease();
      });

      return () => {
        if (unsubscribeDown) unsubscribeDown();
        if (unsubscribeUp) unsubscribeUp();
      };
    }
  }, [scheduleStopRecordingAfterRelease, startRecordingWithCheck]);

  const handleManualConfirm = useCallback(async () => {
    const canConfirm = finalizationWindowRef.current || status === "finalizing" || status === "processing" || status === "preview_ready";
    if (!canConfirm || finalDecisionRef.current !== "none") {
      return;
    }

    const acceptedText = String(
      displayTargetTextRef.current ||
      realtimeText ||
      displayedRealtimeTextRef.current ||
      ""
    ).trim();

    if (!acceptedText) {
      return;
    }

    finalDecisionRef.current = "confirmed";
    finalizationWindowRef.current = false;
    statusTransitionSeqRef.current += 1;
    freezeAnimatedRealtimeText(acceptedText);
    const submitState = finalSubmitRef.current;
    const canOwnSubmit = submitState.state === "idle";
    if (canOwnSubmit) {
      finalSubmitRef.current = {
        state: "pasting",
        text: acceptedText,
        source: "manual",
      };
    }
    const shouldSkipPaste = !canOwnSubmit;
    if (shouldSkipPaste) {
      logRuntime("info", "Manual confirm skipped paste because submit lock is already owned", {
        submitState: submitState.state,
        submitSource: submitState.source,
        textLength: acceptedText.length,
      });
    }
    const pasteResult = shouldSkipPaste
      ? { ok: true, mode: "skipped" }
      : await safePaste(acceptedText);

    if (!shouldSkipPaste) {
      finalSubmitRef.current = pasteResult.ok
        ? { state: "submitted", text: acceptedText, source: "manual" }
        : { state: "idle", text: "", source: "" };
    }

    if (pasteResult.ok) {
      setStatus("completed");
      setMessage("已确认");
      setTimeout(() => {
        hideFloatingBall();
      }, 300);
      return;
    }

    if (window.electronAPI?.writeClipboard) {
      window.electronAPI.writeClipboard(acceptedText).catch(() => { });
    }
    await transitionStatus("error", { force: true });
    setMessage("确认失败（文本已复制）");
    setTimeout(() => {
      hideFloatingBall();
    }, 1200);
  }, [freezeAnimatedRealtimeText, hideFloatingBall, logRuntime, realtimeText, safePaste, status, transitionStatus]);

  const handleManualCancel = useCallback(() => {
    const canCancel = finalizationWindowRef.current || status === "finalizing" || status === "processing" || status === "preview_ready";
    if (!canCancel || finalDecisionRef.current !== "none") {
      return;
    }
    finalDecisionRef.current = "cancelled";
    finalizationWindowRef.current = false;
    statusTransitionSeqRef.current += 1;
    freezeAnimatedRealtimeText("");
    setStatus("completed");
    setMessage("已取消");
    setTimeout(() => {
      hideFloatingBall();
    }, 220);
  }, [freezeAnimatedRealtimeText, hideFloatingBall, status]);

  useEffect(() => {
    if (!window.electronAPI?.onDictationConfirmRequested || !window.electronAPI?.onDictationCancelRequested) {
      return undefined;
    }

    const unsubscribeConfirm = window.electronAPI.onDictationConfirmRequested(() => {
      handleManualConfirm();
    });
    const unsubscribeCancel = window.electronAPI.onDictationCancelRequested(() => {
      handleManualCancel();
    });

    return () => {
      if (unsubscribeConfirm) unsubscribeConfirm();
      if (unsubscribeCancel) unsubscribeCancel();
    };
  }, [handleManualCancel, handleManualConfirm]);

  useEffect(() => {
    return () => {
      if (pendingStopTimerRef.current) {
        clearTimeout(pendingStopTimerRef.current);
        pendingStopTimerRef.current = null;
      }
    };
  }, []);

  useEffect(() => {
    if (!window.electronAPI?.onClipboardTextChanged) return undefined;
    const unsubscribe = window.electronAPI.onClipboardTextChanged((payload) => {
      const normalized = String(payload?.text || '').trim();
      if (!normalized) return;
      if (Date.now() < suppressClipboardUntilRef.current) {
        logRuntime("info", "Clipboard change ignored during self-write suppression window", {
          textLength: normalized.length,
          suppressMsRemaining: suppressClipboardUntilRef.current - Date.now()
        });
        return;
      }
      const shouldProcess = ttsEnabledRef.current || translateModeRef.current === 'translate';
      if (!shouldProcess) {
        logRuntime("info", "Clipboard change ignored because TTS and Translate are disabled", {
          textLength: normalized.length
        });
        return;
      }
      if (normalized === lastClipboardTextRef.current) return;
      lastClipboardTextRef.current = normalized;
      logRuntime("info", "Clipboard change accepted for TTS/Translate", { textLength: normalized.length });
      playClipboardText(normalized, 'clipboard').catch(() => { });
    });
    return () => {
      if (unsubscribe) unsubscribe();
    };
  }, [logRuntime, playClipboardText]);

  useEffect(() => {
    return () => {
      stopTypewriterAnimation();
      if (window.electronAPI?.setClipboardWatchEnabled) {
        window.electronAPI.setClipboardWatchEnabled(false).catch(() => { });
      }
      ttsEnabledRef.current = false;
      setTtsEnabled(false);
      stopCurrentTtsPlayback();
      abortActiveTtsRequests();
    };
  }, [abortActiveTtsRequests, stopCurrentTtsPlayback, stopTypewriterAnimation]);

  useEffect(() => {
    if (recordingError) {
      setMessage(recordingError);
      transitionStatus("error");
      setTimeout(() => {
        resetUI();
        hideFloatingBall();
      }, 2000);
    }
  }, [recordingError, transitionStatus, hideFloatingBall, resetUI]);

  useEffect(() => {
    if (isRecordingProcessing && status !== "finalizing") {
      transitionStatus("processing");
    }
  }, [isRecordingProcessing, status, transitionStatus]);

  useEffect(() => {
    if (isOptimizing) {
      transitionStatus("optimizing");
    }
  }, [isOptimizing, transitionStatus]);

  const syncFloatingBallSize = useCallback(() => {
    if (!wrapperRef.current) return;
    const rect = wrapperRef.current.getBoundingClientRect();
    const contentHeight = Math.max(wrapperRef.current.scrollHeight, rect.height);
    const width = Math.ceil(rect.width + 20);
    const height = Math.ceil(contentHeight + 18);
    resizeFloatingBall(width, height);
  }, [resizeFloatingBall]);

  useEffect(() => {
    const timer = setTimeout(syncFloatingBallSize, 0);
    return () => clearTimeout(timer);
  }, [syncFloatingBallSize, displayedRealtimeText, realtimeText, status, message]);

  useEffect(() => {
    if (!wrapperRef.current || typeof ResizeObserver === "undefined") return undefined;
    const observer = new ResizeObserver(() => syncFloatingBallSize());
    observer.observe(wrapperRef.current);
    return () => observer.disconnect();
  }, [syncFloatingBallSize]);

  useEffect(() => {
    const container = document.querySelector('.floating-ball-container');
    if (!container) return;

    let isDragging = false;
    let startX = 0;
    let startY = 0;

    const handleMouseDown = (e) => {
      if (e.button !== 0) return;
      isDragging = true;
      startX = e.screenX;
      startY = e.screenY;
      container.style.cursor = 'grabbing';
      e.preventDefault();
    };

    const handleMouseMove = (e) => {
      if (!isDragging) return;

      const deltaX = e.screenX - startX;
      const deltaY = e.screenY - startY;

      if (window.electronAPI && window.electronAPI.moveWindow) {
        window.electronAPI.moveWindow(deltaX, deltaY);
      }

      startX = e.screenX;
      startY = e.screenY;
    };

    const handleMouseUp = () => {
      if (isDragging) {
        isDragging = false;
        container.style.cursor = 'move';
      }
    };

    container.addEventListener('mousedown', handleMouseDown);
    window.addEventListener('mousemove', handleMouseMove);
    window.addEventListener('mouseup', handleMouseUp);

    return () => {
      container.removeEventListener('mousedown', handleMouseDown);
      window.removeEventListener('mousemove', handleMouseMove);
      window.removeEventListener('mouseup', handleMouseUp);
    };
  }, []);

  const getStatusText = () => {
    if (message) return message;

    switch (status) {
      case "recording":
        return "录音中";
      case "finalizing":
        return realtimeText ? "" : "识别中";
      case "processing":
        return realtimeText ? "" : "识别中";
      case "preview_ready":
        return "识别完成";
      case "pasting":
        return "正在粘贴";
      case "optimizing":
        return "AI优化中";
      case "completed":
        return "完成";
      case "error":
        return "错误";
      default:
        return "就绪";
    }
  };

  const getStatusClass = () => {
    switch (status) {
      case "recording":
        return "status-recording";
      case "finalizing":
      case "processing":
      case "preview_ready":
      case "pasting":
        return "status-processing";
      case "completed":
        return "status-completed";
      case "error":
        return "status-error";
      default:
        return "";
    }
  };

  const isWaitingStatus = status === "finalizing" || status === "processing";
  const showStatusDots = isWaitingStatus && (!message || !getStatusText());
  const shouldShowCompactRealtimeDots = displayedRealtimeText.length > 0 &&
    displayedRealtimeText.length <= 5 &&
    (status === "recording" || status === "processing" || status === "finalizing");

  return (
    <div className="floating-ball-container">
      <div className="floating-ball-wrapper" ref={wrapperRef}>
        <div className={`floating-ball ${getStatusClass()}`}>
          {status === "recording" ? (
            <div className="recording-indicator"></div>
          ) : (
            <svg className="ball-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"></path>
              <path d="M19 10v2a7 7 0 0 1-14 0v-2"></path>
              <line x1="12" y1="19" x2="12" y2="23"></line>
              <line x1="8" y1="23" x2="16" y2="23"></line>
            </svg>
          )}
        </div>
        <div className="text-container">
          <span className={`status-label ${showStatusDots ? "is-waiting" : ""}`}>
            {getStatusText()}
            {showStatusDots ? (
              <span className="status-dots" aria-hidden="true">
                <span>.</span>
                <span>.</span>
                <span>.</span>
              </span>
            ) : null}
          </span>
          {shouldShowCompactRealtimeDots ? (
            <p className="recognized-text recognized-text-dots" aria-label="识别中">
              <span className="status-dots" aria-hidden="true">
                <span>.</span>
                <span>.</span>
                <span>.</span>
              </span>
            </p>
          ) : displayedRealtimeText ? (
            <p className={`recognized-text ${revisionParts.length > 0 ? "has-revisions" : ""} ${status === "recording" || status === "processing" || status === "finalizing" || status === "preview_ready" ? "is-typing" : ""}`}>
              {revisionParts.length > 0
                ? revisionParts.map(part => (
                  <span
                    key={part.key}
                    className={`revision-token revision-token-${part.type}`}
                  >
                    {part.displayText ?? part.text}
                  </span>
                ))
                : displayedRealtimeText}
            </p>
          ) : (
            <p className="placeholder-text">
              {status === "recording" ? "请说话..." : "按住 Caps Lock"}
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
