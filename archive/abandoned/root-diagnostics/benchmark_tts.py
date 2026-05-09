# coding: utf-8
"""
Standalone TTS Benchmark Script
This script measures TTS performance metrics (Model Load, TTFBS, Synthesis Time, RTF)
by matching the internal logic of `tts_http_server.py`.
It also simulates a frontend by pushing synthesized audio chunks sequentially to ffplay.

Run with:
    venv-tts/bin/python benchmark_tts.py
"""

import os
import sys
import time
import queue
import wave
import threading
import subprocess
import argparse
import time
from typing import List, Tuple

# Parse --workers early to set env vars before importing config and tts_http_server
workers_val = "3"
if "--workers" in sys.argv:
    try:
        idx = sys.argv.index("--workers")
        workers_val = sys.argv[idx + 1]
    except (ValueError, IndexError):
        pass

# Set environment variables to simulate production settings if needed
if "TTS_PARALLEL_WORKERS" not in os.environ:
    os.environ["TTS_PARALLEL_WORKERS"] = workers_val
if "TTS_PARALLEL_MIN_WORKERS" not in os.environ:
    os.environ["TTS_PARALLEL_MIN_WORKERS"] = workers_val

# Import required tools from the application
try:
    from config import TTSConfig
    from tts_http_server import (
        init_tts_engine_sync,
        split_tts_text_into_chunks,
        synthesize_text_with_tts,
        tts_ready,
        tts_workers,
        tts_status
    )
except ImportError as e:
    print(f"Error importing required modules: {e}")
    print("Ensure you are running this from the project root using venv-tts.")
    sys.exit(1)


def playback_worker(audio_queue: queue.Queue):
    """
    Background worker simulating the frontend.
    Pulls WAV bytes from the queue and plays them sequentially using ffplay.
    """
    # Try finding ffplay bundled or in PATH
    ffplay_path = os.path.join(os.getcwd(), 'ffplay.exe')
    if not os.path.exists(ffplay_path):
        ffplay_path = 'ffplay'
        
    print(f"[Playback] Starting playback queue worker using: {ffplay_path}")

    # Keep playing incoming audio chunks
    while True:
        wav_bytes = audio_queue.get()
        if wav_bytes is None:
            # End of stream
            audio_queue.task_done()
            break
            
        try:
            # ffplay arguments for playing wav from stdin
            cmd = [
                ffplay_path,
                "-i", "pipe:0",
                "-f", "wav",
                "-nodisp",       # No display
                "-autoexit",     # Exit when done
                "-hide_banner",  # Less console clutter
                "-loglevel", "quiet" # Minimal output from player
            ]
            
            subprocess.run(
                cmd,
                input=wav_bytes,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False
            )
        except Exception as e:
             print(f"[Playback] Error running ffplay: {e}")
        finally:
             audio_queue.task_done()

    print("[Playback] Finished playback.")


def analyze_wav(wav_bytes: bytes) -> float:
    """Helper to calculate audio duration from WAV bytes using python's wave module"""
    import io
    try:
        with wave.open(io.BytesIO(wav_bytes), 'rb') as w:
            frames = w.getnframes()
            rate = w.getframerate()
            return frames / float(rate)
    except Exception:
        return 0.0


def benchmark_tts(text: str, speaker: str, speed: float):
    print("\n" + "="*50)
    print("TTS Benchmark Started")
    print("="*50)

    # 1. Model Loading
    print("[1] Loading TTS Model...")
    load_t0 = time.perf_counter()
    init_tts_engine_sync()
    load_t1 = time.perf_counter()
    
    from tts_http_server import tts_ready, tts_status
    if not tts_ready or tts_status != "healthy":
         print(f"Error: Failed to initialize TTS engine. Status: {tts_status}")
         return
         
    model_load_time = load_t1 - load_t0
    print(f"[1] Model Loading Complete in {model_load_time:.3f}s\n")

    # 2. Text Planning (splitting)
    print("[2] Planning / Splitting Text...")
    plan_t0 = time.perf_counter()
    
    max_chars = min(getattr(TTSConfig, "chunk_max_chars", 60), getattr(TTSConfig, "max_text_len", 300))
    min_chars = max(1, min(getattr(TTSConfig, "chunk_min_chars", 12), max_chars))
    max_segments = max(1, getattr(TTSConfig, "plan_max_segments", 120))
    
    chunks, truncated = split_tts_text_into_chunks(
        text=text,
        max_chars=max_chars,
        min_chars=min_chars,
        max_segments=max_segments
    )
    plan_t1 = time.perf_counter()
    plan_time = plan_t1 - plan_t0
    
    print(f"[2] Text divided into {len(chunks)} chunk(s) in {plan_time:.3f}s")
    for i, c in enumerate(chunks):
        print(f"    Chunk {i+1} ({len(c)} chars): {c[:40]}..." if len(c) > 40 else f"    Chunk {i+1} ({len(c)} chars): {c}")
    print()

    # 3. Setup Frontend Playback Queue
    print("[3] Starting Frontend Playback Simulator...")
    audio_queue = queue.Queue()
    player_thread = threading.Thread(target=playback_worker, args=(audio_queue,), daemon=True)
    player_thread.start()
    
    # 4. Synthesize & Stream
    print(f"\n[4] Commencing Synthesis (Total chunks: {len(chunks)})")
    import concurrent.futures

    synth_t0 = time.perf_counter()
    time_to_first_byte = None
    
    total_audio_duration = 0.0

    def synth_task(idx, text_chunk):
        t0 = time.perf_counter()
        wav, wid = synthesize_text_with_tts(text_chunk, speaker=speaker, speed=speed)
        t1 = time.perf_counter()
        return idx, wav, wid, t0, t1

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(chunks)) as executor:
        futures = [executor.submit(synth_task, i, chunk) for i, chunk in enumerate(chunks)]
        
        for i, future in enumerate(futures):
            try:
                idx, wav_bytes, worker_id, chunk_t0, chunk_t1 = future.result()
            except Exception as e:
                print(f"    [Error] Chunk {i+1} failed: {e}")
                continue
                
            chunk_time = chunk_t1 - chunk_t0
            duration = analyze_wav(wav_bytes)
            
            if i == 0:
                time_to_first_byte = chunk_t1 - synth_t0
                
            # Stream to frontend playback
            audio_queue.put(wav_bytes)
            total_audio_duration += duration
            
            print(f"    -> Chunk {i+1} synthesized & queued in {chunk_time:.3f}s (Worker {worker_id}, Audio Length: {duration:.2f}s) RTF: {(chunk_time / max(0.001, duration)):.3f}")

    total_synth_time = time.perf_counter() - synth_t0
    
    # 5. Wait for frontend playback to complete
    print("\n[5] Waiting for playback to finish...")
    audio_queue.put(None) # Signal EOF
    player_thread.join()

    # 6. Report Metrics
    rtf = total_synth_time / max(0.001, total_audio_duration)
    
    print("\n" + "="*50)
    print("TTS Benchmark Results")
    print("="*50)
    print(f"Total Characters   : {len(text)}")
    print(f"Model Load Time    : {model_load_time:.3f} s")
    print(f"Text Split Time    : {plan_time:.3f} s")
    if time_to_first_byte is not None:
         print(f"Time to 1st Chunk  : {time_to_first_byte:.3f} s  (Frontend latency)")
    print(f"Total Synth Time   : {total_synth_time:.3f} s")
    print(f"Total Audio Length : {total_audio_duration:.3f} s")
    print(f"Overall RTF        : {rtf:.3f}  (< 1.0 means faster than realtime)")
    print("="*50 + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Benchmark standalone TTS engine and playback")
    parser.add_argument("--text", type=str, default="你好！这是一个关于语音合成效率的测试脚本。为了测试真实场景下的性能，这里准备了一段比较长的测试文本。该脚本会将长文本切分成短句，然后逐句合成并放入播放队列去播放。我们要看看生成音频的速度和质量。希望通过这个测试，能帮你准确评估当前引擎的实时率以及前端的播放延迟。", help="Text to synthesize")
    parser.add_argument("--speaker", type=str, default=None, help="Speaker name (default uses app config)")
    parser.add_argument("--speed", type=float, default=1.0, help="Speech speed (default 1.0)")
    parser.add_argument("--workers", type=int, default=3, help="Number of concurrent TTS workers (default 3)")
    args = parser.parse_args()
    
    benchmark_tts(args.text, args.speaker, args.speed)
