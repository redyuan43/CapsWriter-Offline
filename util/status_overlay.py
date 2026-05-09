import math
import threading
import time
from platform import system
from queue import Empty, Queue
from typing import Any, Optional

try:
    import tkinter as tk
except Exception:
    tk = None


IS_WINDOWS = system().lower().startswith("win")


class _ConsoleOverlay:
    def start(self) -> None:
        return

    def show_status(self, message: str, *, animate: bool = True, color: str = "#22c55e", style: Optional[str] = None) -> None:
        print(f"[overlay] status={message!r} animate={animate} color={color} style={style}")

    def flash_message(
        self,
        message: str,
        *,
        duration_ms: int = 1800,
        animate: bool = False,
        color: Optional[str] = None,
        style: Optional[str] = None,
    ) -> None:
        print(f"[overlay] flash={message!r} animate={animate} color={color} style={style} duration={duration_ms}")

    def update_transcript(self, text: str) -> None:
        if text:
            print(f"[overlay] transcript={text!r}")

    def append_message(self, message: str) -> None:
        if message:
            print(f"[overlay] message={message!r}")

    def hide(self, *, delay_ms: int = 0) -> None:
        return


class StatusOverlay:
    _UI_SCALE = 0.5
    _ALPHA = 0.7
    _WINDOW_WIDTH = int(320 * _UI_SCALE)
    _WINDOW_HEIGHT = int(176 * _UI_SCALE)
    _BACKGROUND = "#0f0f10" if IS_WINDOWS else "#0f172a"
    _STATUS_COLOR = "#ffffff"
    _SECONDARY_COLOR = "#d4d4d8"
    _BAR_COLOR = "#1e293b"
    _ACCENT_DEFAULT = "#22c55e"

    def __init__(self) -> None:
        self._thread: Optional[threading.Thread] = None
        self._queue: "Queue[tuple[Any, ...]]" = Queue()
        self._running = threading.Event()
        self._status_text = "CapsWriter"
        self._status_animate = False
        self._accent_color = self._ACCENT_DEFAULT
        self._animation_style = "bars"
        self._message_lines: list[str] = []
        self._root: Optional[tk.Tk] = None
        self._canvas: Optional[tk.Canvas] = None
        self._panel_canvas: Optional[tk.Canvas] = None
        self._panel_id: Optional[int] = None
        self._status_label: Optional[tk.Label] = None
        self._bar_ids: list[int] = []
        self._bar_centers: list[float] = []
        self._dot_ids: list[int] = []
        self._dot_centers: list[float] = []
        self._bar_bottom_y: int = 0
        self._bar_half_w: int = 0
        self._dot_center_y: int = 0
        self._flash_after: Optional[str] = None
        self._hide_after: Optional[str] = None
        self._queue_after: Optional[str] = None
        self._animation_after: Optional[str] = None
        self._visible = False
        self._drag_start: Optional[tuple[int, int, int, int]] = None

    def start(self) -> None:
        if tk is None:
            return
        if self._thread and self._thread.is_alive():
            return
        self._running.set()
        self._thread = threading.Thread(target=self._run, name="CapsWriterOverlay", daemon=True)
        self._thread.start()

    def show_status(self, message: str, *, animate: bool = True, color: str = _ACCENT_DEFAULT, style: Optional[str] = None) -> None:
        self._enqueue(("status", message, animate, color, style))

    def flash_message(
        self,
        message: str,
        *,
        duration_ms: int = 1800,
        animate: bool = False,
        color: Optional[str] = None,
        style: Optional[str] = None,
    ) -> None:
        self._enqueue(("flash", message, animate, duration_ms, color or self._accent_color, style))

    def update_transcript(self, text: str) -> None:
        self._enqueue(("transcript", text))

    def append_message(self, message: str) -> None:
        self._enqueue(("append", message))

    def hide(self, *, delay_ms: int = 0) -> None:
        self._enqueue(("hide", delay_ms))

    def _enqueue(self, event: tuple[Any, ...]) -> None:
        self.start()
        self._queue.put(event)

    def _run(self) -> None:
        assert tk is not None
        self._root = tk.Tk()
        self._root.title("CapsWriter Overlay")
        self._root.overrideredirect(True)
        self._root.configure(bg=self._BACKGROUND)
        self._root.wm_attributes("-topmost", True)
        try:
            self._root.wm_attributes("-toolwindow", True)
            self._root.wm_attributes("-alpha", self._ALPHA)
        except Exception:
            pass
        if IS_WINDOWS:
            try:
                self._root.wm_attributes("-transparentcolor", self._BACKGROUND)
            except Exception:
                pass

        screen_w = self._root.winfo_screenwidth()
        screen_h = self._root.winfo_screenheight()
        x = max(8, screen_w // 2 - self._WINDOW_WIDTH // 2)
        y = max(32, screen_h - self._WINDOW_HEIGHT - 120)
        self._root.geometry(f"{self._WINDOW_WIDTH}x{self._WINDOW_HEIGHT}+{x}+{y}")
        self._root.bind("<ButtonPress-1>", self._start_drag)
        self._root.bind("<B1-Motion>", self._perform_drag)

        self._build_ui()
        self._set_visibility(False)
        self._schedule_queue_pump()
        self._schedule_animation()

        try:
            self._root.mainloop()
        finally:
            self._running.clear()
            self._root = None

    def _build_ui(self) -> None:
        assert self._root is not None
        panel_pad = self._s(8)
        self._panel_canvas = tk.Canvas(self._root, bg=self._BACKGROUND, highlightthickness=0, bd=0, width=self._WINDOW_WIDTH, height=self._WINDOW_HEIGHT)
        self._panel_canvas.pack(fill="both", expand=True)
        panel_bg = "#0b1220"
        panel_border = "#334155"
        self._panel_id = self._round_rect(
            self._panel_canvas,
            panel_pad,
            panel_pad,
            self._WINDOW_WIDTH - panel_pad,
            self._WINDOW_HEIGHT - panel_pad,
            r=14,
            fill=panel_bg,
            outline=panel_border,
            width=1.2,
        )

        canvas_size = self._s(84)
        self._canvas = tk.Canvas(self._root, width=canvas_size, height=canvas_size, bg=panel_bg, highlightthickness=0, bd=0)
        self._panel_canvas.create_window(self._WINDOW_WIDTH // 2, panel_pad + self._s(22), window=self._canvas, anchor="n")

        start_x = self._s(30)
        spacing = self._s(12)
        self._bar_half_w = self._s(3)
        self._bar_bottom_y = self._s(60)
        for idx in range(3):
            cx = start_x + idx * spacing
            bar = self._canvas.create_rectangle(
                cx - self._bar_half_w,
                self._bar_bottom_y - self._s(12),
                cx + self._bar_half_w,
                self._bar_bottom_y,
                fill=self._BAR_COLOR,
                outline="",
            )
            self._bar_ids.append(bar)
            self._bar_centers.append(cx)

        self._dot_radius = self._s(5)
        dot_start = self._s(30)
        dot_spacing = self._s(12)
        self._dot_center_y = self._s(63)
        for idx in range(3):
            cx = dot_start + idx * dot_spacing
            dot = self._canvas.create_oval(
                cx - self._dot_radius,
                self._dot_center_y - self._dot_radius,
                cx + self._dot_radius,
                self._dot_center_y + self._dot_radius,
                fill=self._BAR_COLOR,
                outline="",
            )
            self._dot_ids.append(dot)
            self._dot_centers.append(cx)

        self._status_label = tk.Label(
            self._root,
            text=self._status_text,
            fg=self._STATUS_COLOR,
            bg=panel_bg,
            font=("Segoe UI", self._s(11), "bold"),
            justify="center",
        )
        self._panel_canvas.create_window(self._WINDOW_WIDTH // 2, panel_pad + self._s(108), window=self._status_label, anchor="n")

    def _schedule_queue_pump(self) -> None:
        if self._root is None:
            return
        self._queue_after = self._root.after(80, self._drain_queue)

    def _schedule_animation(self) -> None:
        if self._root is None:
            return
        self._animation_after = self._root.after(90, self._animate)

    def _drain_queue(self) -> None:
        while True:
            try:
                event = self._queue.get_nowait()
            except Empty:
                break
            self._handle_event(event)
        self._schedule_queue_pump()

    def _handle_event(self, event: tuple[Any, ...]) -> None:
        kind = event[0]
        if kind == "status":
            _, message, animate, color, style = event
            self._status_text = message
            self._status_animate = animate
            self._accent_color = color
            if style:
                self._animation_style = style
            self._set_status_text(message)
            self._set_visibility(True)
        elif kind == "flash":
            _, message, animate, duration_ms, color, style = event
            self._status_text = message
            self._status_animate = animate
            self._accent_color = color
            if style:
                self._animation_style = style
            self._set_status_text(message)
            self._set_visibility(True)
            self.hide(delay_ms=duration_ms)
        elif kind == "transcript":
            _, text = event
            self._set_status_text(text or self._status_text)
        elif kind == "append":
            _, message = event
            if message:
                self._message_lines.append(message)
                self._set_status_text(self._message_lines[-1])
        elif kind == "hide":
            _, delay_ms = event
            if self._root is None:
                return
            if self._hide_after is not None:
                self._root.after_cancel(self._hide_after)
                self._hide_after = None
            if delay_ms > 0:
                self._hide_after = self._root.after(delay_ms, lambda: self._set_visibility(False))
            else:
                self._set_visibility(False)

    def _animate(self) -> None:
        if self._canvas is not None:
            now = time.time()
            if self._animation_style == "dots":
                for idx, dot_id in enumerate(self._dot_ids):
                    phase = now * 6 + idx * 0.6
                    radius = self._dot_radius + self._s(2) * (0.5 + 0.5 * math.sin(phase))
                    cx = self._dot_centers[idx]
                    self._canvas.coords(
                        dot_id,
                        cx - radius,
                        self._dot_center_y - radius,
                        cx + radius,
                        self._dot_center_y + radius,
                    )
                    self._canvas.itemconfig(dot_id, fill=self._accent_color if self._status_animate else self._BAR_COLOR)
            else:
                for idx, bar_id in enumerate(self._bar_ids):
                    phase = now * 6 + idx * 0.7
                    height = self._s(10) + self._s(18) * (0.5 + 0.5 * math.sin(phase))
                    cx = self._bar_centers[idx]
                    self._canvas.coords(
                        bar_id,
                        cx - self._bar_half_w,
                        self._bar_bottom_y - height,
                        cx + self._bar_half_w,
                        self._bar_bottom_y,
                    )
                    self._canvas.itemconfig(bar_id, fill=self._accent_color if self._status_animate else self._BAR_COLOR)
        self._schedule_animation()

    def _set_visibility(self, visible: bool) -> None:
        if self._root is None:
            return
        self._visible = visible
        if visible:
            self._root.deiconify()
        else:
            self._root.withdraw()

    def _set_status_text(self, message: str) -> None:
        if self._status_label is not None:
            self._status_label.configure(text=message)

    def _start_drag(self, event) -> None:
        if self._root is None:
            return
        self._drag_start = (event.x_root, event.y_root, self._root.winfo_x(), self._root.winfo_y())

    def _perform_drag(self, event) -> None:
        if self._root is None or self._drag_start is None:
            return
        start_x, start_y, win_x, win_y = self._drag_start
        dx = event.x_root - start_x
        dy = event.y_root - start_y
        self._root.geometry(f"+{win_x + dx}+{win_y + dy}")

    def _round_rect(self, canvas, x1, y1, x2, y2, r=25, **kwargs):
        points = [
            x1 + r, y1,
            x2 - r, y1,
            x2, y1,
            x2, y1 + r,
            x2, y2 - r,
            x2, y2,
            x2 - r, y2,
            x1 + r, y2,
            x1, y2,
            x1, y2 - r,
            x1, y1 + r,
            x1, y1,
        ]
        return canvas.create_polygon(points, smooth=True, splinesteps=36, **kwargs)

    def _s(self, value: int) -> int:
        return max(1, int(value * self._UI_SCALE))


overlay = StatusOverlay() if tk is not None else _ConsoleOverlay()
