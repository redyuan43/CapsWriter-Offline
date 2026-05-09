const fs = require('fs');
const path = require('path');

const EV_KEY = 0x01;
const KEY_ESC = 1;
const KEY_ENTER = 28;
const KEY_CAPSLOCK = 58;
const INPUT_EVENT_SIZE = process.arch === 'x64' || process.arch === 'arm64' ? 24 : 16;

class CapsLockListener {
  constructor(logger = null) {
    this.logger = logger;
    this.isCapsLockPressed = false;
    this.onCapsLockDown = null;
    this.onCapsLockUp = null;
    this.onConfirmKey = null;
    this.onCancelKey = null;
    this.isListening = false;
    this.minHoldMs = 300; // 短按阈值，小于此时间不触发录音
    this._holdTimer = null;
    this._recordingTriggered = false; // 是否已触发录音
    this._backend = null;
    this._uiohook = null;
    this._uiohookKey = null;
    this._inputStreams = [];
    this._inputBuffers = new Map();
  }

  start() {
    if (this.isListening) {
      this._logInfo('Caps Lock 监听器已经在运行');
      return true;
    }

    const platform = process.platform;
    const sessionType = String(process.env.XDG_SESSION_TYPE || '').toLowerCase();
    const requestedBackend = String(process.env.CAPS_LISTENER_BACKEND || 'auto').toLowerCase();

    try {
      if (platform === 'linux') {
        const shouldUseEvdev =
          requestedBackend === 'wayland-input' ||
          requestedBackend === 'evdev' ||
          (requestedBackend === 'auto' && sessionType === 'wayland');

        if (shouldUseEvdev) {
          const started = this._startLinuxEvdevBackend();
          if (started) {
            this._backend = 'wayland-input';
            this.isListening = true;
            this._logInfo(
              `Caps Lock 监听器已启动 (backend=${this._backend}, session=${sessionType || 'unknown'})`
            );
            return true;
          }

          if (requestedBackend === 'wayland-input' || requestedBackend === 'evdev') {
            this._logError('Caps Lock 监听器启动失败: 指定 backend=wayland-input 但初始化失败');
            return false;
          }

          this._logWarn('Wayland input listener 初始化失败，回退到 uiohook（可能不稳定）');
        }
      }

      this._startUiohookBackend();
      this._backend = 'uiohook';
      this.isListening = true;
      this._logInfo(
        `Caps Lock 监听器已启动 (backend=${this._backend}, session=${sessionType || 'unknown'})`
      );
      return true;
    } catch (error) {
      this._logError('Caps Lock 监听器启动失败:', error);
      return false;
    }
  }

  stop() {
    if (this._holdTimer) {
      clearTimeout(this._holdTimer);
      this._holdTimer = null;
    }
    this._recordingTriggered = false;
    this.isCapsLockPressed = false;

    if (!this.isListening) {
      return;
    }

    try {
      if (this._backend === 'uiohook' && this._uiohook) {
        this._uiohook.stop();
      } else if (this._backend === 'wayland-input') {
        for (const stream of this._inputStreams) {
          try {
            stream.destroy();
          } catch (_) {
            // ignore
          }
        }
        this._inputStreams = [];
        this._inputBuffers.clear();
      }

      this.isListening = false;
      this._backend = null;
      this._logInfo('Caps Lock 监听器已停止');
    } catch (error) {
      this._logError('Caps Lock 监听器停止失败:', error);
    }
  }

  setOnCapsLockDown(callback) {
    this.onCapsLockDown = callback;
  }

  setOnCapsLockUp(callback) {
    this.onCapsLockUp = callback;
  }

  setOnConfirmKey(callback) {
    this.onConfirmKey = callback;
  }

  setOnCancelKey(callback) {
    this.onCancelKey = callback;
  }

  getIsCapsLockPressed() {
    return this.isCapsLockPressed;
  }

  restoreCapsLockState() {
    if (this._backend !== 'uiohook' || !this._uiohook || !this._uiohookKey) {
      return false;
    }

    this._uiohook.keyTap(this._uiohookKey.CapsLock);
    return true;
  }

  _startUiohookBackend() {
    const { uIOhook, UiohookKey } = require('uiohook-napi');
    this._uiohook = uIOhook;
    this._uiohookKey = UiohookKey;

    uIOhook.on('keydown', (e) => {
      if (e.keycode === UiohookKey.CapsLock) {
        this._handleCapsKeyDown(e.keycode);
      } else if (e.keycode === UiohookKey.Enter || e.keycode === UiohookKey.NumpadEnter) {
        this._handleConfirmKey(e.keycode);
      } else if (e.keycode === UiohookKey.Escape) {
        this._handleCancelKey(e.keycode);
      }
    });

    uIOhook.on('keyup', (e) => {
      if (e.keycode === UiohookKey.CapsLock) {
        this._handleCapsKeyUp(e.keycode);
      }
    });

    uIOhook.start();
  }

  _startLinuxEvdevBackend() {
    const devicePaths = this._discoverLinuxKeyboardDevicePaths();
    if (!devicePaths.length) {
      this._logWarn('Wayland input listener 未找到可用键盘设备 (/dev/input/*-event-kbd)');
      return false;
    }

    let openedCount = 0;
    let sawPermissionError = false;

    for (const devicePath of devicePaths) {
      try {
        const fd = fs.openSync(devicePath, 'r');
        const stream = fs.createReadStream(devicePath, {
          fd,
          autoClose: true,
          flags: 'r',
          highWaterMark: INPUT_EVENT_SIZE * 32
        });

        this._inputBuffers.set(devicePath, Buffer.alloc(0));

        stream.on('data', (chunk) => {
          this._onInputEventData(devicePath, chunk);
        });

        stream.on('error', (error) => {
          if (error && (error.code === 'EACCES' || error.code === 'EPERM')) {
            sawPermissionError = true;
            this._logWarn(
              `Wayland input listener 无法读取 ${devicePath} (${error.code})，请将用户加入 input 组或配置 udev 规则`
            );
          } else {
            this._logWarn(`Wayland input listener 设备读取失败 ${devicePath}:`, error?.message || error);
          }
        });

        stream.on('close', () => {
          this._inputBuffers.delete(devicePath);
        });

        this._inputStreams.push(stream);
        openedCount += 1;
      } catch (error) {
        if (error && (error.code === 'EACCES' || error.code === 'EPERM')) {
          sawPermissionError = true;
          this._logWarn(
            `Wayland input listener 无法打开 ${devicePath} (${error.code})，请将用户加入 input 组或配置 udev 规则`
          );
        } else {
          this._logWarn(`Wayland input listener 无法打开 ${devicePath}:`, error?.message || error);
        }
      }
    }

    if (!openedCount) {
      if (sawPermissionError) {
        this._logWarn('Wayland input listener 初始化失败：缺少 /dev/input 读取权限');
      }
      return false;
    }

    this._logInfo(`Wayland input listener 已连接 ${openedCount} 个键盘设备`, devicePaths);
    return true;
  }

  _discoverLinuxKeyboardDevicePaths() {
    const explicit = process.env.CAPS_INPUT_DEVICE;
    if (explicit) {
      return [path.resolve(explicit)];
    }

    const candidates = new Set();

    for (const dir of ['/dev/input/by-path', '/dev/input/by-id']) {
      try {
        if (!fs.existsSync(dir)) continue;
        for (const name of fs.readdirSync(dir)) {
          if (!name.endsWith('-event-kbd')) continue;
          const fullPath = path.join(dir, name);
          try {
            const resolved = fs.realpathSync(fullPath);
            if (resolved.startsWith('/dev/input/event')) {
              candidates.add(resolved);
            }
          } catch (_) {
            // Ignore broken symlink / permission issue here; open() path later will report.
          }
        }
      } catch (_) {
        // Ignore and try next strategy.
      }
    }

    // Fallback: if by-path/by-id are unavailable, allow manual wildcard-like scan.
    if (!candidates.size) {
      try {
        for (const name of fs.readdirSync('/dev/input')) {
          if (name.startsWith('event')) {
            candidates.add(path.join('/dev/input', name));
          }
        }
      } catch (_) {
        // ignore
      }
    }

    return Array.from(candidates).sort();
  }

  _onInputEventData(devicePath, chunk) {
    const prev = this._inputBuffers.get(devicePath) || Buffer.alloc(0);
    let data = prev.length ? Buffer.concat([prev, chunk]) : chunk;
    const eventSize = INPUT_EVENT_SIZE;

    while (data.length >= eventSize) {
      const evt = data.subarray(0, eventSize);
      data = data.subarray(eventSize);

      const typeOffset = eventSize - 8;
      const codeOffset = eventSize - 6;
      const valueOffset = eventSize - 4;

      const type = evt.readUInt16LE(typeOffset);
      const code = evt.readUInt16LE(codeOffset);
      const value = evt.readInt32LE(valueOffset);

      if (type !== EV_KEY) {
        continue;
      }

      if (code === KEY_CAPSLOCK) {
        if (value === 1) {
          this._handleCapsKeyDown(KEY_CAPSLOCK);
        } else if (value === 0) {
          this._handleCapsKeyUp(KEY_CAPSLOCK);
        }
        continue;
      }

      if (value !== 1) {
        continue;
      }

      if (code === KEY_ENTER) {
        this._handleConfirmKey(KEY_ENTER);
      } else if (code === KEY_ESC) {
        this._handleCancelKey(KEY_ESC);
      }
    }

    this._inputBuffers.set(devicePath, data);
  }

  _handleCapsKeyDown(keycode) {
    if (this.isCapsLockPressed) return;

    this.isCapsLockPressed = true;
    this._recordingTriggered = false;
    this._logInfo('Caps Lock 按下, keycode:', keycode);

    if (this.minHoldMs > 0) {
      // 短按过滤：等待阈值后再触发录音
      this._holdTimer = setTimeout(() => {
        this._holdTimer = null;
        if (this.isCapsLockPressed) {
          this._recordingTriggered = true;
          if (this.onCapsLockDown) {
            this.onCapsLockDown();
          }
        }
      }, this.minHoldMs);
      return;
    }

    this._recordingTriggered = true;
    if (this.onCapsLockDown) {
      this.onCapsLockDown();
    }
  }

  _handleCapsKeyUp(keycode) {
    if (!this.isCapsLockPressed) return;

    this.isCapsLockPressed = false;

    if (this._holdTimer) {
      // 短按：定时器还没触发就松开了，取消，不录音
      clearTimeout(this._holdTimer);
      this._holdTimer = null;
      this._logInfo('Caps Lock 短按忽略 (< ' + this.minHoldMs + 'ms)');
      return;
    }

    this._logInfo('Caps Lock 松开, keycode:', keycode);

    if (this._recordingTriggered && this.onCapsLockUp) {
      this._recordingTriggered = false;
      this.onCapsLockUp();
    }
  }

  _handleConfirmKey(keycode) {
    this._logInfo('Confirm key pressed, keycode:', keycode);
    if (this.onConfirmKey) {
      this.onConfirmKey();
    }
  }

  _handleCancelKey(keycode) {
    this._logInfo('Cancel key pressed, keycode:', keycode);
    if (this.onCancelKey) {
      this.onCancelKey();
    }
  }

  _logInfo(...args) {
    if (this.logger && this.logger.info) {
      this.logger.info(...args);
    }
  }

  _logWarn(...args) {
    if (this.logger && this.logger.warn) {
      this.logger.warn(...args);
    } else if (this.logger && this.logger.info) {
      this.logger.info(...args);
    }
  }

  _logError(...args) {
    if (this.logger && this.logger.error) {
      this.logger.error(...args);
    } else if (this.logger && this.logger.warn) {
      this.logger.warn(...args);
    }
  }
}

module.exports = CapsLockListener;
