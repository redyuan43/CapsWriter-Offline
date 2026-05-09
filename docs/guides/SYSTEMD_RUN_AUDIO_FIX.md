# 使用 systemd-run 解决非 GUI 环境下的音频问题

## 问题

在没有 GUI 显示的终端（如 SSH 会话、后台终端）中使用 `sudo ./start_client.sh` 运行客户端时，会出现音频设备访问失败，导致 ONNX 识别错误：

```
Invalid input shape: {0}
```

**原因：** 使用 `sudo` 后，进程失去了原始用户的音频会话访问权限，无法连接 PipeWire/PulseAudio。

## 解决方案：使用 systemd-run

新的 `start_client_systemd.sh` 脚本使用 `systemd-run` 在用户会话上下文中运行客户端，同时保持键盘监听所需的 root 权限。

### 使用方法

**替换原来的启动命令：**

```bash
# 旧方式（会出现音频问题）
sudo ./start_client.sh

# 新方式（使用 systemd-run）
sudo ./start_client_systemd.sh
```

### 工作原理

`systemd-run` 会：
- 在用户的会话上下文中运行程序
- 自动设置正确的环境变量（XDG_RUNTIME_DIR、DBUS_SESSION_BUS_ADDRESS 等）
- 保持必要的权限用于键盘监听
- 正确访问 PipeWire/PulseAudio 音频设备

### 要求

- 系统使用 systemd（大多数现代 Linux 发行版都满足）
- systemd 版本 >= 232（支持 `--uid` 和 `--gid` 选项）

### 验证

运行后应该能看到：

```bash
正在启动 CapsWriter-Offline 客户端 (systemd-run 模式)...
用户: your_username (UID: 1000)

使用 ALSA 默认音频设备：pipewire
声道数：1
```

如果正常运行，不应再出现 ONNX Conv 错误。

### 回退方案

如果 `systemd-run` 不可用，可以：

1. **使用改进的 start_client.sh**（已包含增强的环境变量设置）
2. **切换键盘后端到 pynput**（不需要 root 权限）：
   ```python
   # 编辑 config.py
   keyboard_backend = 'pynput'
   ```
   然后直接运行 `./start_client.sh`（不需要 sudo）

### 诊断工具

如果仍有问题，运行诊断脚本：

```bash
sudo python ops/tools/diagnose_audio_no_gui.py
```

这将显示环境变量、音频服务状态和可用设备，帮助定位问题。
