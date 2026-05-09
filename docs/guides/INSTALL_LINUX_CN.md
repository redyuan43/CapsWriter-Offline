# CapsWriter-Offline Linux 安装指南

## 系统要求

- Linux 系统（已在 Ubuntu/Debian 上测试）
- Python 3.8 - 3.10（Python 3.11 部分依赖不兼容）
- 系统内存至少 4GB（服务端载入模型需要约 2GB 内存）
- 64 位系统

## 快速安装

### 方法一：使用安装脚本（推荐）

```bash
cd /home/ivan/github/CapsWriter-Offline-Windows-64bit
./ops/install/install_linux.sh
```

安装脚本会自动完成以下操作：
1. 检查 Python 版本
2. 安装系统依赖（xclip, ffmpeg, portaudio19-dev）
3. 安装服务端 Python 依赖
4. 安装客户端 Python 依赖
5. 检查模型文件是否存在

### 方法二：手动安装

#### 1. 安装系统依赖

```bash
sudo apt-get update
sudo apt-get install -y xclip xdotool ffmpeg portaudio19-dev
```

**依赖说明：**
- `xclip`: 客户端需要，用于剪贴板操作
- `xdotool`: 客户端需要，用于窗口检测和终端粘贴（Shift+Insert）
- `ffmpeg`: 音视频转录功能需要
- `portaudio19-dev`: sounddevice 库需要，用于录音

### 非 GUI / SSH 环境下的特别说明

如果在没有 GUI 显示的终端（如 SSH 会话、后台运行）中使用 `sudo` 运行客户端，可能会遇到音频设备无法访问的问题（报错：`Invalid input shape: {0}`）。

**解决方法：** 使用 `start_client_systemd.sh` 脚本启动。它利用 `systemd-run` 在用户音频会话中运行，同时保持 root 权限用于键盘监控。

```bash
sudo ./start_client_systemd.sh
```

#### 2. 安装 Python 依赖

**安装服务端依赖：**

```bash
# 先安装 GPU 版 PyTorch（示例：CUDA 12.4）
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu124

# 再安装服务端依赖
pip install -r requirements-http.txt -i https://mirror.sjtu.edu.cn/pypi/web/simple
```

**安装客户端依赖：**

```bash
pip install -r requirements-client.txt -i https://mirror.sjtu.edu.cn/pypi/web/simple
```

#### 3. 下载模型文件

模型文件较大（约 3GB+），需要单独下载。请下载 `Qwen3-ASR-1.7B` 并放到 `models/` 目录。

**模型目录结构：**

```text
models/
└── Qwen3-ASR-1.7B/
    ├── config.json
    ├── tokenizer.json
    ├── *.safetensors
    └── ...
```

## 运行

### 启动服务端

服务端**无需** root 权限：

```bash
python3 http_api_server.py
```

服务端会：
- 载入 Qwen3-ASR 模型（GPU 推理，首次加载较慢）
- 在 `127.0.0.1:8001` 上启动 HTTP API 服务

### 启动客户端

客户端**必须使用** root 权限（用于监听全局按键）：

```bash
sudo python3 core_client.py
```

客户端会：
- 连接到服务端
- 打开系统默认麦克风
- 开始监听按键（默认为 `CapsLock` 键）

### 使用 run.sh 脚本

如果项目包含 `run.sh` 脚本，可以使用它自动启动并分屏显示：

```bash
./run.sh
```

![run.sh 效果](./assets/run-sh.png)

## 使用方法

### 语音输入

1. 按住 `CapsLock` 键，开始录音
2. 松开 `CapsLock` 键，录音结束
3. 识别结果会自动输入到当前光标位置

**注意：** 录音时长短于 0.3 秒的不会被处理。

### 音视频转录

1. 启动服务端和客户端
2. 将音视频文件拖动到客户端窗口
3. 自动生成四个文件：
   - `.json`: 包含字级时间戳
   - `.txt`: 分行结果
   - `.merge.txt`: 带标点的整段结果
   - `.srt`: 字幕文件

## 配置

编辑 `config.py` 可以修改：

- HTTP 后端地址（默认 `http://127.0.0.1:8001`）
- 快捷键设置（默认 `caps lock`）
- 是否保存录音文件
- 识别结果末尾要移除的标点

![配置示例](./assets/image-20240108114558762.png)

## 热词功能

在以下文件中添加热词，客户端会动态载入：

- `hot-zh.txt`: 中文热词，基于拼音替换
- `hot-en.txt`: 英文热词，基于字母拼写替换
- `hot-rule.txt`: 自定义规则，格式为 `搜索词 = 替换词`

**示例：**

```
# hot-zh.txt
我家鸽鸽

# hot-en.txt
ChatGPT
GitHub

# hot-rule.txt
毫安时 = mAh
摄氏度 = ℃
```

以 `#` 开头的行和空行会被忽略。

## 常见问题

### 1. CUDA / GPU 不可用

**错误信息：**
```
CUDA is not available. Qwen3-ASR GPU mode cannot start.
```

**解决方法：**
```bash
# 检查驱动
nvidia-smi

# 安装 GPU 版 PyTorch（示例：CUDA 12.4）
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu124
```

### 2. 客户端权限不足

**错误信息：**
```
You must be root to use this library on linux
```

**解决方法：**
使用 sudo 运行客户端：
```bash
sudo python3 core_client.py
```

### 3. 找不到音频设备

**错误信息：**
```
sounddevice: No audio device found
```

**解决方法：**
安装 portaudio19-dev：
```bash
sudo apt-get install portaudio19-dev
```

### 4. 模型文件缺失

**错误信息：**
```
Model file not found
```

**解决方法：**
确保模型文件已下载并放置在 `models/` 目录中。

## 项目结构

```
CapsWriter-Offline/
├── http_api_server.py      # HTTP 服务端主程序
├── core_client.py          # 客户端主程序
├── config.py               # 配置文件
├── requirements-http.txt   # HTTP 服务端依赖
├── requirements-client.txt # 客户端依赖
├── hot-zh.txt              # 中文热词
├── hot-en.txt              # 英文热词
├── hot-rule.txt            # 规则热词
├── keywords.txt            # 关键词日记
├── models/                 # 模型文件夹
│   └── Qwen3-ASR-1.7B/
└── util/                   # 工具模块
```

## 技术架构

- **语音识别**: qwen-asr + Qwen3-ASR-1.7B（CUDA GPU）
- **通信协议**: WebSocket
- **录音**: sounddevice
- **按键监听**: keyboard / pynput
- **热词替换**: pypinyin + 自定义规则

## 参考链接

- 项目地址: https://github.com/HaujetZhao/CapsWriter-Offline
- 视频教程: https://www.bilibili.com/video/BV1fo4y1T7KN/
- Qwen3-ASR: https://www.modelscope.cn/search?search=Qwen3-ASR
