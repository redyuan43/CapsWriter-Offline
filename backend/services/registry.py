import threading
import time
from typing import Callable, Dict, Optional


Callback = Callable[[], Optional[dict]]
EnabledGetter = Callable[[], bool]


class ManagedService:
    def __init__(
        self,
        name: str,
        enabled_getter: EnabledGetter,
        load_fn: Callback,
        unload_fn: Callback,
        idle_timeout_sec: int = 0,
        supports_explicit_unload: bool = True,
        managed: bool = True,
    ) -> None:
        self.name = name
        self._enabled_getter = enabled_getter
        self._load_fn = load_fn
        self._unload_fn = unload_fn
        self._idle_timeout_sec = max(0, int(idle_timeout_sec or 0))
        self._supports_explicit_unload = bool(supports_explicit_unload)
        self._managed = bool(managed)

        self._lock = threading.RLock()
        self._timer: Optional[threading.Timer] = None
        self._status = 'idle'
        self._loaded = False
        self._last_error: Optional[str] = None
        self._last_used_at: Optional[float] = None

    def snapshot(self) -> Dict[str, object]:
        with self._lock:
            enabled = self._enabled_getter()
            status = 'disabled' if not enabled else self._status
            loaded = bool(enabled and self._loaded)
            return {
                'name': self.name,
                'enabled': enabled,
                'managed': self._managed,
                'status': status,
                'loaded': loaded,
                'last_used_at': self._last_used_at,
                'idle_timeout_sec': self._idle_timeout_sec,
                'error': None if not enabled else self._last_error,
                'capabilities': {
                    'supports_explicit_unload': self._supports_explicit_unload,
                },
            }

    def set_observed_loaded(self, loaded: bool, status: Optional[str] = None, error: Optional[str] = None) -> None:
        with self._lock:
            self._loaded = bool(loaded)
            self._status = status or ('ready' if loaded else 'idle')
            self._last_error = error
            if self._loaded:
                self._last_used_at = time.time()
                self._schedule_idle_timer_locked()
            else:
                self._cancel_timer_locked()

    def touch(self) -> None:
        with self._lock:
            if not self._enabled_getter():
                self._status = 'disabled'
                self._loaded = False
                self._last_error = None
                self._cancel_timer_locked()
                return
            self._last_used_at = time.time()
            if self._loaded:
                self._status = 'ready'
                self._schedule_idle_timer_locked()

    def ensure_loaded(self) -> Dict[str, object]:
        with self._lock:
            enabled = self._enabled_getter()
            if not enabled:
                self._status = 'disabled'
                self._loaded = False
                self._last_error = None
                self._cancel_timer_locked()
                return {'success': False, 'status': 'disabled', 'error': f'{self.name} is disabled'}
            if self._loaded and self._status == 'ready':
                self._last_used_at = time.time()
                self._schedule_idle_timer_locked()
                return {'success': True, 'status': 'ready', 'already_loaded': True}
            self._status = 'loading'
            self._last_error = None
            self._cancel_timer_locked()

        try:
            payload = self._load_fn() or {}
        except Exception as exc:
            with self._lock:
                self._status = 'error'
                self._loaded = False
                self._last_error = str(exc)
            raise

        with self._lock:
            self._loaded = True
            self._status = 'ready'
            self._last_error = None
            self._last_used_at = time.time()
            self._schedule_idle_timer_locked()
        return {'success': True, 'status': 'ready', **payload}

    def unload(self, reason: str = 'manual', force: bool = False) -> Dict[str, object]:
        with self._lock:
            enabled = self._enabled_getter()
            if not enabled and not force:
                self._status = 'disabled'
                self._loaded = False
                self._last_error = None
                self._cancel_timer_locked()
                return {'success': False, 'status': 'disabled', 'error': f'{self.name} is disabled'}
            if not self._loaded and self._status in ('idle', 'disabled'):
                return {'success': True, 'status': self._status, 'already_unloaded': True}
            if reason == 'manual' and not self._supports_explicit_unload and not force:
                return {'success': False, 'status': self._status, 'error': f'{self.name} does not support explicit unload'}
            self._status = 'unloading'
            self._cancel_timer_locked()

        try:
            payload = self._unload_fn() or {}
        except Exception as exc:
            with self._lock:
                self._status = 'error'
                self._loaded = False
                self._last_error = str(exc)
            raise

        with self._lock:
            self._loaded = False
            self._status = 'idle' if enabled else 'disabled'
            self._last_error = None
        return {'success': True, 'status': self._status, 'reason': reason, **payload}

    def _schedule_idle_timer_locked(self) -> None:
        self._cancel_timer_locked()
        if self._idle_timeout_sec <= 0 or not self._managed or not self._loaded:
            return
        self._timer = threading.Timer(self._idle_timeout_sec, self._idle_unload)
        self._timer.daemon = True
        self._timer.start()

    def _cancel_timer_locked(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _idle_unload(self) -> None:
        try:
            self.unload(reason='idle', force=True)
        except Exception:
            return


class ServiceRegistry:
    def __init__(self, services: Dict[str, ManagedService]) -> None:
        self._services = services

    def names(self):
        return tuple(self._services.keys())

    def get(self, name: str) -> ManagedService:
        try:
            return self._services[name]
        except KeyError as exc:
            raise KeyError(f'Unknown service: {name}') from exc

    def snapshot(self) -> Dict[str, Dict[str, object]]:
        return {name: service.snapshot() for name, service in self._services.items()}
