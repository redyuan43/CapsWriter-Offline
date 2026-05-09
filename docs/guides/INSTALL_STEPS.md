# CapsWriter-Offline 安装步骤（Linux）

## 第一步：安装系统依赖

**复制并运行以下命令**（会要求输入密码）：

```bash
sudo apt-get update
sudo apt-get install -y python3.12-venv python3-dev xclip ffmpeg portaudio19-dev build-essential cmake
```

**说明：**
- `python3.12-venv` - Python 虚拟环境支持
- `python3-dev` - Python 开发头文件
- `xclip` - 剪贴板工具（客户端需要）
- `ffmpeg` - 音视频处理（转录功能需要）
- `portaudio19-dev` - 音频录制支持
- `build-essential` - 编译工具（某些 Python 包需要）
- `cmake` - 构建工具（kaldi-native-fbank 需要）

---

## 第二步：准备当前运行时

```bash
cd /home/ivan/github/CapsWriter-Offline-Windows-64bit
./ops/tools/check_migration_readiness.sh
```

---

## 第三步：确认运行时已就绪

当前仓库默认按 `runtime.env` 约定运行：

- ASR: `amd_asr`
- TTS: `venv-tts311`

如果检查脚本报缺失，再按你的机器环境补齐对应运行时。

---

## 第四步：安装 Python 依赖

### 安装服务端依赖：

```bash
pip install -r requirements-http.txt -i https://mirror.sjtu.edu.cn/pypi/web/simple
```

### 安装客户端依赖：

```bash
pip install -r requirements-client.txt -i https://mirror.sjtu.edu.cn/pypi/web/simple
```

---

## 第五步：验证安装

```bash
python ops/tools/check_installation.py
```

---

## 运行程序

### 方法一：手动启动（推荐用于调试）

**启动服务端**（新终端窗口 1）：
```bash
cd /home/ivan/github/CapsWriter-Offline-Windows-64bit
./start_server.sh
```

**启动客户端**（新终端窗口 2）：
```bash
cd /home/ivan/github/CapsWriter-Offline-Windows-64bit
sudo ./start_client.sh
```

**注意：** 客户端需要 `sudo`，但不再要求你手工指定旧的 `venv/bin/python`。

### 方法二：使用启动脚本

```bash
./start.sh
```

---

## 常见问题

### 1. 当前运行时不完整

**症状：** 提示找不到模块，或检查脚本报告缺少 `amd_asr` / `venv-tts311`

**解决：**
```bash
./ops/tools/check_migration_readiness.sh
```

### 2. 客户端权限错误

**症状：** `You must be root to use this library on linux`

**解决：** 使用当前入口脚本：

```bash
sudo ./start_client.sh
```

### 3. kaldi-native-fbank 版本错误

**症状：** `undefined symbol` 错误

**解决：**
```bash
pip uninstall kaldi-native-fbank
pip install kaldi-native-fbank==1.17 -i https://mirror.sjtu.edu.cn/pypi/web/simple
```

### 4. 音频设备错误

**症状：** `No audio device found`

**解决：**
```bash
sudo apt-get install portaudio19-dev
```

然后重新安装 sounddevice：
```bash
pip uninstall sounddevice
pip install sounddevice
```

---

## 使用说明

1. **语音输入**：按住 `CapsLock` 键说话，松开后自动识别并输入
2. **音视频转录**：将音视频文件拖到客户端窗口
3. **热词管理**：编辑 `hot-zh.txt`、`hot-en.txt`、`hot-rule.txt`
4. **配置修改**：编辑 `config.py`

---

## 快速命令总结

```bash
# 一键安装系统依赖
sudo apt-get update && sudo apt-get install -y python3.12-venv python3-dev xclip ffmpeg portaudio19-dev build-essential cmake

# 验证当前运行时契约
cd /home/ivan/github/CapsWriter-Offline-Windows-64bit
./ops/tools/check_migration_readiness.sh

# 运行（两个终端窗口）
# 窗口1: ./start_server.sh
# 窗口2: sudo ./start_client.sh
```
