# Realtime ASR on local P40

This service is the local migration target for Spark's port 8003 realtime ASR.

## Entry point

Use the project script as the canonical entry point:

```bash
"/home/ai/CapsWriter-Offline-Windows-64bit-main/start_realtime_asr_spark.sh" start
"/home/ai/CapsWriter-Offline-Windows-64bit-main/start_realtime_asr_spark.sh" status
"/home/ai/CapsWriter-Offline-Windows-64bit-main/start_realtime_asr_spark.sh" logs
```

The script starts a transient user systemd unit named `capswriter-realtime-asr`.
The WebSocket endpoint is:

```text
ws://127.0.0.1:8003/api/asr/realtime
```

## Local P40 runtime

The service currently defaults to a Spark-compatible `transformers` runtime with
rolling partial recognition. This keeps final ASR quality on the known-good
Qwen3-ASR path while emitting `partial` events during audio upload.

The vLLM Pascal runtime remains the optimization path for lower-latency native
streaming:

- Python: `/home/ai/vllm-p40-nightly-test/bin/python`
- vLLM source overlay: `/home/ai/src/vllm-pascal-uaysk`
- model: `models/Qwen3-ASR-1.7B`
- default GPU: `CUDA_VISIBLE_DEVICES=2`
- default transformers architecture override: `Qwen3ASRForConditionalGeneration`
- vLLM realtime experiments may use `Qwen3ASRRealtimeGeneration`
- default max model length: `4096`
- default GPU memory utilization: `0.45`

The source overlay currently carries small compatibility fixes for:

- `vllm-pascal` distribution name detection
- `torch.accelerator.empty_cache()` fallback on torch 2.7
- Qwen3-ASR tokenizer loading

## Verification

Basic service check:

```bash
systemctl --user is-active capswriter-realtime-asr
ss -ltnp | rg ':8003'
tail -n 80 /tmp/capswriter-realtime-asr.log
```

A successful cold model load should show:

```text
Qwen3-ASR transformers 模型载入完成
Realtime ASR 模型已准备就绪
```

Expected Spark-compatible WebSocket flow:

```text
ready -> partial ... -> final -> closed
```

By default the service does not send `final` on silence; it waits for the
client's `{"type":"finish"}` control frame, matching Spark's observed behavior.

## Known caveats

- Do not install upstream vLLM for this machine path; P40 needs the Pascal fork stack.
- Avoid rebuilding CUDA extensions unless necessary. The current working path reuses the Pascal wheel binaries and overlays Python source.
- The service is lazy-loaded: port 8003 can be listening before the model is loaded.
- `ASR_REALTIME_SEND_LOADING=0` by default to keep the wire protocol close to Spark; set it to `1` only when debugging cold starts.
- `ASR_REALTIME_AUTO_FINAL_ON_SILENCE=0` by default. Keep it disabled when third-party Spark clients require wire-compatible behavior.
- Empty hotword requests should not inject the full default hotword context into the streaming prompt; only explicit hotword payloads should add context.
- Current smoke tests should prove service startup, model load, and WebSocket `ready -> partial/final/closed` flow. ASR quality should be rechecked with a clean, known transcript sample before relying on this as the final production recognizer.
