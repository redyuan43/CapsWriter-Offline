// src/services/backendAPI.js
/**
 * 语音转写后端API客户端
 * 封装与GPU加速后端的通信
 */

import axios from 'axios';
import backendConfig from '../config/backend.js';

const TTS_REQUEST_TIMEOUT_MS = Number(import.meta.env.VITE_TTS_REQUEST_TIMEOUT_MS || 120000);
const TRANSLATE_REQUEST_TIMEOUT_MS = Number(import.meta.env.VITE_TRANSLATE_REQUEST_TIMEOUT_MS || 20000);
const TTS_PLAN_REQUEST_TIMEOUT_MS = Number(import.meta.env.VITE_TTS_PLAN_REQUEST_TIMEOUT_MS || 2500);
const TTS_CONTROL_REQUEST_TIMEOUT_MS = Number(import.meta.env.VITE_TTS_CONTROL_REQUEST_TIMEOUT_MS || 10000);
const ASR_STREAM_CONNECT_TIMEOUT_MS = Number(import.meta.env.VITE_ASR_STREAM_CONNECT_TIMEOUT_MS || 15000);
const ASR_STREAM_IDLE_TIMEOUT_MS = Number(import.meta.env.VITE_ASR_STREAM_IDLE_TIMEOUT_MS || 20000);

const apiClient = axios.create({
  timeout: backendConfig.timeout,
  headers: {
    'Content-Type': 'application/json'
  }
});

async function getBaseURL() {
  try {
    if (typeof window !== 'undefined' && window.electronAPI && window.electronAPI.getSetting) {
      const url = await window.electronAPI.getSetting('backend_url', backendConfig.baseURL);
      if (url && typeof url === 'string' && url.trim()) return url.trim();
    }
  } catch {
    // Silently fallback
  }
  return backendConfig.baseURL;
}

apiClient.interceptors.request.use(
  config => {
    return config;
  },
  error => {
    return Promise.reject(error);
  }
);

apiClient.interceptors.response.use(
  response => {
    return response;
  },
  error => {
    console.error('[API] Error:', error.message);
    return Promise.reject(error);
  }
);

function inferAudioUploadFilename(audioBlob) {
  const mimeType = (audioBlob?.type || '').toLowerCase();
  if (mimeType.includes('webm')) return 'audio.webm';
  if (mimeType.includes('ogg')) return 'audio.ogg';
  if (mimeType.includes('wav')) return 'audio.wav';
  return 'audio.bin';
}

export async function transcribeAudio(audioBlob, options = {}) {
  const {
    useVad = true,
    usePunc = true,
    hotword = ''
  } = options;

  const formData = new FormData();
  formData.append('audio', audioBlob, inferAudioUploadFilename(audioBlob));
  formData.append('use_vad', useVad);
  formData.append('use_punc', usePunc);
  formData.append('hotword', hotword);

  try {
    const response = await apiClient.post(
      `${await getBaseURL()}${backendConfig.endpoints.transcribe}`,
      formData,
      {
        headers: {
          'Content-Type': 'multipart/form-data'
        }
      }
    );

    return response.data;
  } catch (error) {
    console.error('Transcription failed:', error);
    throw error;
  }
}

export async function transcribeAudioStream(audioBlob, options = {}) {
  const {
    useVad = true,
    usePunc = true,
    hotword = '',
    optimizeMode = 'none',
    translateTarget = 'zh',
    onEvent = null,
    signal: externalSignal = null,
  } = options;

  const formData = new FormData();
  formData.append('audio', audioBlob, inferAudioUploadFilename(audioBlob));
  formData.append('use_vad', useVad);
  formData.append('use_punc', usePunc);
  formData.append('hotword', hotword);
  formData.append('optimize_mode', optimizeMode);
  if ((optimizeMode || '').toLowerCase() === 'translate') {
    formData.append('translate_target', translateTarget || 'zh');
  }

  const controller = new AbortController();
  let connectTimedOut = false;
  let idleTimedOut = false;
  let idleTimerId = null;
  const abortFromExternal = () => controller.abort();
  if (externalSignal) {
    if (externalSignal.aborted) {
      controller.abort();
    } else {
      externalSignal.addEventListener('abort', abortFromExternal, { once: true });
    }
  }
  const resetIdleTimer = () => {
    if (idleTimerId !== null) {
      clearTimeout(idleTimerId);
    }
    idleTimerId = setTimeout(() => {
      idleTimedOut = true;
      controller.abort();
    }, ASR_STREAM_IDLE_TIMEOUT_MS);
  };

  const connectTimerId = setTimeout(() => {
    connectTimedOut = true;
    controller.abort();
  }, ASR_STREAM_CONNECT_TIMEOUT_MS);

  let response;
  try {
    response = await fetch(
      `${await getBaseURL()}${backendConfig.endpoints.transcribeAndOptimizeStream}`,
      {
        method: 'POST',
        body: formData,
        headers: {
          Accept: 'text/event-stream'
        },
        signal: controller.signal
      }
    );
  } catch (error) {
    if (error?.name === 'AbortError') {
      if (connectTimedOut) {
        throw new Error(`ASR stream connect timeout (${ASR_STREAM_CONNECT_TIMEOUT_MS}ms)`);
      }
      if (idleTimedOut) {
        throw new Error(`ASR stream idle timeout (${ASR_STREAM_IDLE_TIMEOUT_MS}ms)`);
      }
      throw new Error('ASR stream aborted');
    }
    throw error;
  } finally {
    clearTimeout(connectTimerId);
    if (externalSignal) {
      externalSignal.removeEventListener('abort', abortFromExternal);
    }
  }

  if (!response.ok) {
    const detail = await response.text();
    throw new Error(`Stream request failed (${response.status}): ${detail || response.statusText}`);
  }
  if (!response.body) {
    throw new Error('Stream response body is empty');
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';
  let finalPayload = null;

  const handlePayload = (payload) => {
    if (typeof onEvent === 'function') {
      onEvent(payload);
    }
    if ((payload?.stage || '').toLowerCase() === 'done') {
      finalPayload = payload;
    }
    if ((payload?.stage || '').toLowerCase() === 'error') {
      throw new Error(payload?.error || payload?.message || 'Stream returned an error event');
    }
  };

  while (true) {
    resetIdleTimer();
    let chunk;
    try {
      chunk = await reader.read();
    } catch (error) {
      if (error?.name === 'AbortError') {
        if (idleTimedOut) {
          throw new Error(`ASR stream idle timeout (${ASR_STREAM_IDLE_TIMEOUT_MS}ms)`);
        }
        throw new Error('ASR stream read aborted');
      }
      throw error;
    }
    const { value, done } = chunk;
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split('\n');
    buffer = lines.pop() || '';

    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed || !trimmed.startsWith('data:')) continue;
      const dataStr = trimmed.slice(5).trim();
      if (!dataStr) continue;
      try {
        const payload = JSON.parse(dataStr);
        handlePayload(payload);
      } catch (e) {
        console.warn('[API] Ignore malformed SSE payload:', e);
      }
    }
  }

  const rest = buffer.trim();
  if (rest.startsWith('data:')) {
    const dataStr = rest.slice(5).trim();
    if (dataStr) {
      const payload = JSON.parse(dataStr);
      handlePayload(payload);
    }
  }

  if (!finalPayload) {
    throw new Error('Stream finished without done event');
  }
  if (idleTimerId !== null) {
    clearTimeout(idleTimerId);
  }
  return finalPayload;
}

export async function optimizeText(text, mode = 'optimize', customPrompt = null) {
  try {
    const response = await apiClient.post(
      `${await getBaseURL()}${backendConfig.endpoints.optimize}`,
      {
        text,
        mode,
        custom_prompt: customPrompt
      }
    );

    return response.data;
  } catch (error) {
    console.error('Text optimization failed:', error);
    throw error;
  }
}

export async function transcribeAndOptimize(audioBlob, options = {}) {
  const {
    useVad = true,
    usePunc = true,
    hotword = '',
    optimizeMode = 'optimize'
  } = options;

  const formData = new FormData();
  formData.append('audio', audioBlob, inferAudioUploadFilename(audioBlob));
  formData.append('use_vad', useVad);
  formData.append('use_punc', usePunc);
  formData.append('hotword', hotword);
  formData.append('optimize_mode', optimizeMode);

  try {
    const response = await apiClient.post(
      `${await getBaseURL()}${backendConfig.endpoints.transcribeAndOptimize}`,
      formData,
      {
        headers: {
          'Content-Type': 'multipart/form-data'
        }
      }
    );

    return response.data;
  } catch (error) {
    console.error('Transcribe and optimize failed:', error);
    throw error;
  }
}

export async function getBackendStatus() {
  try {
    const response = await apiClient.get(`${await getBaseURL()}${backendConfig.endpoints.status}`);
    return response.data;
  } catch (error) {
    console.error('Failed to get backend status:', error);
    throw error;
  }
}

export async function getServiceStatus() {
  try {
    const response = await apiClient.get(`${await getBaseURL()}${backendConfig.endpoints.servicesStatus}`);
    return response.data;
  } catch (error) {
    console.error('Failed to get service status:', error);
    throw error;
  }
}

export async function healthCheck() {
  try {
    const response = await apiClient.get(`${await getBaseURL()}${backendConfig.endpoints.health}`);
    return response.status === 200;
  } catch {
    return false;
  }
}

export async function speakText(text, options = {}) {
  const {
    speaker,
    instruction,
    speed = 1.0,
    traceId,
    signal: externalSignal
  } = options;

  const payload = {
    text,
    speed
  };
  if (speaker && String(speaker).trim()) {
    payload.speaker = String(speaker).trim();
  }
  if (instruction && String(instruction).trim()) {
    payload.instruction = String(instruction).trim();
  }
  if (traceId && String(traceId).trim()) {
    payload.trace_id = String(traceId).trim();
  }

  const controller = new AbortController();
  let timedOut = false;
  const abortFromExternal = () => controller.abort();
  if (externalSignal) {
    if (externalSignal.aborted) {
      controller.abort();
    } else {
      externalSignal.addEventListener('abort', abortFromExternal, { once: true });
    }
  }
  const timeoutId = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, TTS_REQUEST_TIMEOUT_MS);
  let response;
  try {
    response = await fetch(`${await getBaseURL()}${backendConfig.endpoints.ttsSpeak}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify(payload),
      signal: controller.signal
    });
  } catch (error) {
    if (error?.name === 'AbortError') {
      if (timedOut) {
        throw new Error(`TTS request timeout (${TTS_REQUEST_TIMEOUT_MS}ms)`);
      }
      throw new Error('TTS request aborted');
    }
    throw error;
  } finally {
    clearTimeout(timeoutId);
    if (externalSignal) {
      externalSignal.removeEventListener('abort', abortFromExternal);
    }
  }

  if (!response.ok) {
    let detail = '';
    try {
      const payload = await response.json();
      detail = payload?.error || '';
    } catch (_) {
      detail = await response.text();
    }
    throw new Error(detail || `TTS request failed (${response.status})`);
  }

  return await response.blob();
}

export async function translateText(text, target = 'zh', options = {}) {
  const { traceId, signal: externalSignal } = options;
  const requestPayload = {
    text,
    target
  };
  if (traceId && String(traceId).trim()) {
    requestPayload.trace_id = String(traceId).trim();
  }

  const controller = new AbortController();
  let timedOut = false;
  const abortFromExternal = () => controller.abort();
  if (externalSignal) {
    if (externalSignal.aborted) {
      controller.abort();
    } else {
      externalSignal.addEventListener('abort', abortFromExternal, { once: true });
    }
  }
  const timeoutId = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, TRANSLATE_REQUEST_TIMEOUT_MS);
  let response;
  try {
    response = await fetch(`${await getBaseURL()}${backendConfig.endpoints.textTranslate}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify(requestPayload),
      signal: controller.signal
    });
  } catch (error) {
    if (error?.name === 'AbortError') {
      if (timedOut) {
        throw new Error(`Translate request timeout (${TRANSLATE_REQUEST_TIMEOUT_MS}ms)`);
      }
      throw new Error('Translate request aborted');
    }
    throw error;
  } finally {
    clearTimeout(timeoutId);
    if (externalSignal) {
      externalSignal.removeEventListener('abort', abortFromExternal);
    }
  }

  let responsePayload = null;
  try {
    responsePayload = await response.json();
  } catch (_) {
    responsePayload = null;
  }

  if (!response.ok) {
    throw new Error(responsePayload?.error || `Translate request failed (${response.status})`);
  }

  if (!responsePayload?.success) {
    throw new Error(responsePayload?.error || 'Translate failed');
  }

  return responsePayload;
}

export async function planTtsChunks(text, options = {}) {
  const {
    traceId,
    maxCharsPerChunk,
    langHint,
    signal: externalSignal
  } = options;

  const payload = { text };
  if (traceId && String(traceId).trim()) {
    payload.trace_id = String(traceId).trim();
  }
  if (Number.isFinite(maxCharsPerChunk)) {
    payload.max_chars_per_chunk = Number(maxCharsPerChunk);
  }
  if (langHint && String(langHint).trim()) {
    payload.lang_hint = String(langHint).trim();
  }

  const controller = new AbortController();
  let timedOut = false;
  const abortFromExternal = () => controller.abort();
  if (externalSignal) {
    if (externalSignal.aborted) {
      controller.abort();
    } else {
      externalSignal.addEventListener('abort', abortFromExternal, { once: true });
    }
  }
  const timeoutId = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, TTS_PLAN_REQUEST_TIMEOUT_MS);

  let response;
  try {
    response = await fetch(`${await getBaseURL()}${backendConfig.endpoints.ttsPlan}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify(payload),
      signal: controller.signal
    });
  } catch (error) {
    if (error?.name === 'AbortError') {
      if (timedOut) {
        throw new Error(`TTS plan request timeout (${TTS_PLAN_REQUEST_TIMEOUT_MS}ms)`);
      }
      throw new Error('TTS plan request aborted');
    }
    throw error;
  } finally {
    clearTimeout(timeoutId);
    if (externalSignal) {
      externalSignal.removeEventListener('abort', abortFromExternal);
    }
  }

  let responsePayload = null;
  try {
    responsePayload = await response.json();
  } catch (_) {
    responsePayload = null;
  }

  if (!response.ok) {
    throw new Error(responsePayload?.error || `TTS plan request failed (${response.status})`);
  }
  if (!responsePayload?.success) {
    throw new Error(responsePayload?.error || 'TTS plan failed');
  }
  return responsePayload;
}

async function callTtsControl(endpointPath, options = {}) {
  const { signal: externalSignal } = options;
  const controller = new AbortController();
  let timedOut = false;
  const abortFromExternal = () => controller.abort();
  if (externalSignal) {
    if (externalSignal.aborted) {
      controller.abort();
    } else {
      externalSignal.addEventListener('abort', abortFromExternal, { once: true });
    }
  }

  const timeoutId = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, TTS_CONTROL_REQUEST_TIMEOUT_MS);

  let response;
  try {
    response = await fetch(`${await getBaseURL()}${endpointPath}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: '{}',
      signal: controller.signal
    });
  } catch (error) {
    if (error?.name === 'AbortError') {
      if (timedOut) {
        throw new Error(`TTS control request timeout (${TTS_CONTROL_REQUEST_TIMEOUT_MS}ms)`);
      }
      throw new Error('TTS control request aborted');
    }
    throw error;
  } finally {
    clearTimeout(timeoutId);
    if (externalSignal) {
      externalSignal.removeEventListener('abort', abortFromExternal);
    }
  }

  let payload = null;
  try {
    payload = await response.json();
  } catch (_) {
    payload = null;
  }

  if (!response.ok) {
    throw new Error(payload?.error || `TTS control request failed (${response.status})`);
  }
  if (!payload?.success) {
    throw new Error(payload?.error || 'TTS control failed');
  }
  return payload;
}

async function callServiceControl(endpointPath, options = {}) {
  const { signal: externalSignal } = options;
  const controller = new AbortController();
  let timedOut = false;
  const abortFromExternal = () => controller.abort();
  if (externalSignal) {
    if (externalSignal.aborted) {
      controller.abort();
    } else {
      externalSignal.addEventListener('abort', abortFromExternal, { once: true });
    }
  }

  const timeoutId = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, TTS_CONTROL_REQUEST_TIMEOUT_MS);

  let response;
  try {
    response = await fetch(`${await getBaseURL()}${endpointPath}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: '{}',
      signal: controller.signal
    });
  } catch (error) {
    if (error?.name === 'AbortError') {
      if (timedOut) {
        throw new Error(`Service control request timeout (${TTS_CONTROL_REQUEST_TIMEOUT_MS}ms)`);
      }
      throw new Error('Service control request aborted');
    }
    throw error;
  } finally {
    clearTimeout(timeoutId);
    if (externalSignal) {
      externalSignal.removeEventListener('abort', abortFromExternal);
    }
  }

  let payload = null;
  try {
    payload = await response.json();
  } catch (_) {
    payload = null;
  }

  if (!response.ok) {
    throw new Error(payload?.error || `Service control request failed (${response.status})`);
  }
  if (!payload?.success) {
    throw new Error(payload?.error || 'Service control failed');
  }
  return payload;
}

export async function loadTtsModel(options = {}) {
  return callTtsControl(backendConfig.endpoints.ttsLoad, options);
}

export async function unloadTtsModel(options = {}) {
  return callTtsControl(backendConfig.endpoints.ttsUnload, options);
}

export async function loadService(serviceName, options = {}) {
  return callServiceControl(backendConfig.endpoints.serviceLoad(serviceName), options);
}

export async function unloadService(serviceName, options = {}) {
  return callServiceControl(backendConfig.endpoints.serviceUnload(serviceName), options);
}

export default {
  transcribeAudio,
  transcribeAudioStream,
  optimizeText,
  transcribeAndOptimize,
  getBackendStatus,
  getServiceStatus,
  healthCheck,
  speakText,
  translateText,
  planTtsChunks,
  loadTtsModel,
  unloadTtsModel,
  loadService,
  unloadService
};
