# -*- coding: utf-8 -*-
import asyncio
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import keyboard

from config import ClientConfig as Config
from util.client_cosmic import Cosmic, console
from util.client_send_audio import send_audio
from util.status_overlay import overlay
from util.my_status import Status

task = asyncio.Future()
status = Status("开始录音", spinner="point")
pool = ThreadPoolExecutor()
pressed = False
released = True
event = Event()
caps_state_before_hold = None

MODES = [m.lower() for m in getattr(Config, "api_mode_cycle", ["optimize", "transcribe", "translate"])]
if not MODES:
    MODES = ["optimize", "transcribe", "translate"]


def cycle_api_mode():
    current = getattr(Cosmic, "api_mode", MODES[0] if MODES else "optimize").lower()
    try:
        idx = MODES.index(current)
    except ValueError:
        idx = 0
    new_mode = MODES[(idx + 1) % len(MODES)] if MODES else "optimize"
    Cosmic.api_mode = new_mode
    label_map = {
        "transcribe": "仅语音识别",
        "optimize": "语音识别 + 文本优化",
        "translate": "语音识别 + 翻译",
    }
    overlay.update_transcript("")
    overlay.flash_message(label_map.get(new_mode, new_mode), duration_ms=2000, animate=False)
    console.print(f"[cyan]接口模式已切换为：{label_map.get(new_mode, new_mode)}[/]")


def shortcut_correct(e: keyboard.KeyboardEvent) -> bool:
    expected = keyboard.normalize_name(Config.shortcut).replace("left ", "")
    actual = (e.name or "").replace("left ", "")
    return expected == actual


def restore_caps_state(target_state):
    if target_state is None:
        return
    for _ in range(2):
        try:
            current = keyboard.is_toggled("caps lock")
        except Exception:
            return
        if current == target_state:
            return
        keyboard.send("caps lock")
        time.sleep(0.02)


def launch_task():
    global task
    start_time = time.time()
    asyncio.run_coroutine_threadsafe(
        Cosmic.queue_in.put({"type": "begin", "time": start_time, "data": None}),
        Cosmic.loop,
    )
    Cosmic.on = start_time
    status.start()
    overlay.show_status("正在录音...", animate=True, color="#22c55e", style="dots")
    overlay.update_transcript("")
    task = asyncio.run_coroutine_threadsafe(send_audio(), Cosmic.loop)


def cancel_task():
    Cosmic.on = False
    status.stop()
    overlay.show_status("录音已取消", animate=False, color="#f97316")
    overlay.update_transcript("")
    overlay.hide(delay_ms=600)
    if not task.done():
        task.cancel()


def finish_task():
    Cosmic.on = False
    status.stop()
    overlay.show_status("处理中...", animate=True, color="#22c55e", style="bars")
    asyncio.run_coroutine_threadsafe(
        Cosmic.queue_in.put({"type": "finish", "time": time.time(), "data": None}),
        Cosmic.loop,
    )


def count_down(flag: Event):
    time.sleep(Config.threshold)
    flag.set()


def manage_task(flag: Event):
    already_running = bool(Cosmic.on)
    if not already_running:
        launch_task()

    if flag.wait(timeout=Config.threshold * 0.8):
        if Cosmic.on and already_running:
            finish_task()
    else:
        if not already_running:
            cancel_task()
        keyboard.send(Config.shortcut)


def click_mode(e: keyboard.KeyboardEvent):
    global pressed, released, event

    if e.event_type == "down" and released:
        pressed, released = True, False
        event = Event()
        pool.submit(count_down, event)
        pool.submit(manage_task, event)
    elif e.event_type == "up" and pressed:
        pressed, released = False, True
        event.set()


def hold_mode(e: keyboard.KeyboardEvent):
    global caps_state_before_hold

    if e.event_type == "down" and not Cosmic.on:
        if keyboard.normalize_name(Config.shortcut) == "caps lock":
            try:
                current = keyboard.is_toggled("caps lock")
                caps_state_before_hold = not current
            except Exception:
                caps_state_before_hold = False
        launch_task()
    elif e.event_type == "up":
        duration = time.time() - (Cosmic.on or time.time())
        if duration < Config.threshold:
            cancel_task()
        else:
            finish_task()
            if Config.restore_key:
                time.sleep(0.01)
                if keyboard.normalize_name(Config.shortcut) == "caps lock":
                    restore_caps_state(caps_state_before_hold)
                else:
                    keyboard.send(Config.shortcut)
            caps_state_before_hold = None


def hold_handler(e: keyboard.KeyboardEvent):
    if shortcut_correct(e):
        hold_mode(e)


def click_handler(e: keyboard.KeyboardEvent):
    if shortcut_correct(e):
        click_mode(e)


def bond_shortcut():
    if Config.hold_mode:
        keyboard.hook_key(Config.shortcut, hold_handler, suppress=Config.suppress)
    else:
        keyboard.hook_key(Config.shortcut, click_handler, suppress=True)

    mode_hotkey = getattr(Config, "mode_hotkey", None)
    if mode_hotkey:
        if not _register_mode_hotkey(mode_hotkey):
            console.print("[yellow]Windows 键组合可能无法通过 keyboard 库直接注册，已启用兼容捕获模式（Alt+Win）[/]")
            _fallback_hook_for_alt_win()


def _register_mode_hotkey(hotkey: str) -> bool:
    candidates = []
    base = (hotkey or "").strip().lower().replace("win+", "windows+").replace("+win", "+windows")
    if base:
        candidates.append(base)
    if "+" in base:
        parts = [p.strip() for p in base.split("+") if p.strip()]
        rev = "+".join(reversed(parts))
        if rev not in candidates:
            candidates.append(rev)
    for side in ("left windows", "right windows"):
        cand = base.replace("windows", side)
        if cand not in candidates:
            candidates.append(cand)
        if "+" in cand:
            parts = [p.strip() for p in cand.split("+") if p.strip()]
            rev = "+".join(reversed(parts))
            if rev not in candidates:
                candidates.append(rev)

    for candidate in candidates:
        try:
            keyboard.add_hotkey(candidate, cycle_api_mode, suppress=False)
            console.print(f"[green]模式切换热键已注册：{candidate}[/]")
            return True
        except Exception:
            continue
    return False


def _fallback_hook_for_alt_win() -> None:
    state = {"alt": False, "win": False, "last": 0.0}
    alts = {"alt", "left alt", "right alt", "alt gr"}
    wins = {"windows", "win", "left windows", "right windows"}

    def handler(e: keyboard.KeyboardEvent):
        name = (e.name or "").lower()
        current_time = time.time()
        if name in alts:
            state["alt"] = e.event_type == "down"
        elif name in wins:
            state["win"] = e.event_type == "down"

        if state["alt"] and state["win"] and current_time - state["last"] > 0.6:
            state["last"] = current_time
            try:
                cycle_api_mode()
            except Exception:
                pass

    keyboard.hook(handler)
