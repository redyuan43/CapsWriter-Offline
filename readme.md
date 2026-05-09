## CapsWriter-Offline

![image-20240108115946521](assets/image-20240108115946521.png)  

这是 `CapsWriter-Offline` ，一个 PC 端的语音输入、字幕转录工具。

两个功能：

1. 按下键盘上的 `大写锁定键`，录音开始，当松开 `大写锁定键` 时，就会识别你的录音，并将识别结果立刻输入
2. 将音视频文件拖动到客户端打开，即可转录生成 srt 字幕

视频教程：[CapsWriter-Offline 电脑端离线语音输入工具](https://www.bilibili.com/video/BV1fo4y1T7KN/)  

## 特性

1. 完全离线、无限时长、低延迟、高准确率、中英混输、自动阿拉伯数字、自动调整中英间隔
2. 热词功能：可以在 `hot-en.txt hot-zh.txt hot-rule.txt` 中添加三种热词，客户端动态载入
3. 日记功能：默认每次录音识别后，识别结果记录在 `年份/月份/日期.md` ，录音文件保存在 `年份/月份/assets` 
4. 关键词日记：识别结果若以关键词开头，会被记录在 `年份/月份/关键词-日期.md`，关键词在 `keywords.txt` 中定义
5. 转录功能：将音视频文件拖动到客户端打开，即可转录生成 srt 字幕
6. 服务端、客户端分离，可以服务多台客户端
7. 编辑 `config.py` ，可以配置服务端地址、快捷键、录音开关……

## 懒人包

对 Windows 端：

1. 服务端载入模型所用的 onnxruntime 只能在 Windows 10 及以上版本的系统使用
2. 服务端载入模型需要系统内存 4G，只能在 64 位系统上使用
3. 额外打包了 32 位系统可用的客户端，在 Windows 7 及以上版本的系统可用
4. 模型文件较大，单独打包，解压模型后请放入软件目录的 `models` 文件夹中

其它系统：

1. 其它系统，可以下载模型、安装依赖后从 Python 源码运行。
2. 由于我没有 Mac 电脑，无法打包 Mac 版本，只能从源码运行，可能会有诸多问题要解决。（由于系统限制，客户端需要 sudo 启动，且默认快捷键为 `right shift`）

模型说明：

1. 由于模型文件太大，为了方便更新，单独打包
2. 解压模型后请放入软件目录的 `models` 文件夹中

下载地址：

- 百度盘: https://pan.baidu.com/s/1zNHstoWZDJVynCBz2yS9vg 提取码: eu4c 
- GitHub Release: [Releases · HaujetZhao/CapsWriter-Offline](https://github.com/HaujetZhao/CapsWriter-Offline/releases) 

（百度网盘容易掉链接，补链接太麻烦了，我不一定会补链接。GitHub Releases 界面下载是最可靠的。）

![image-20240108114351535](assets/image-20240108114351535.png) 



## 功能：热词

如果你有专用名词需要替换，可以加入热词文件。规则文件中以 `#` 开头的行以及空行会被忽略，可以用作注释。

- 中文热词请写到 `hot-zh.txt` 文件，每行一个，替换依据为拼音，实测每 1 万条热词约引入 3ms 延迟

- 英文热词请写到 `hot-en.txt` 文件，每行一个，替换依据为字母拼写

- 自定义规则热词请写到 `hot-rule.txt` 文件，每行一个，将搜索和替换词以等号隔开，如 `毫安时  =  mAh` 

你可以在 `core_client.py` 文件中配置是否匹配中文多音字，是否严格匹配拼音声调。

检测到修改后，客户端会动态载入热词，效果示例：

1. 例如 `hot-zh.txt` 有热词「我家鸽鸽」，则所有识别结果中的「我家哥哥」都会被替换成「我家鸽鸽」
2. 例如 `hot-en.txt` 有热词「ChatGPT」，则所有识别结果中的「chat gpt」都会被替换成「ChatGPT」
3. 例如 `hot-rule.txt` 有热词「毫安时 = mAh」，则所有识别结果中的「毫安时」都会被替换成「mAh」

![image-20230531221314983](assets/image-20230531221314983.png)



## 功能：日记、关键词

默认每次语音识别结束后，会以年、月为分类，保存录音文件和识别结果：

- 录音文件存放在「年/月/assets」文件夹下
- 识别结果存放在「年/月/日.md」Markdown 文件中

例如今天是2023年6月5号，示例：

1. 语音输入任一句话后，录音就会被保存到 `2023/06/assets` 路径下，以时间和识别结果命名，并将识别结果保存到 `2023/06/05.md` 文件中，方便我日后查阅
2. 例如我在 `keywords.txt` 中定义了关键词「健康」，用于随时记录自己的身体状况，吃完饭后我可以按住 `CapsLock` 说「健康今天中午吃了大米炒饭」，由于识别结果以「健康」关键词开头，这条识别记录就会被保存到 `2023/06/05-健康.md` 中
3. 例如我在 `keywords.txt` 中定义了关键词「重要」，用于随时记录突然的灵感，有想法时我就可以按住 `CapsLock` 说「重要，xx问题可以用xxxx方法解决」，由于识别结果以「重要」关键词开头，这条识别记录就会被保存到 `2023/06/05-重要.md` 中

![image-20230604144824341](assets/image-20230604144824341.png)  

## 功能：转录文件

在服务端运行后，将音视频文件拖动到客户端打开，即可转录生成四个同名文件：

- `json` 文件，包含了字级时间戳
- `txt` 文件，包含了分行结果
- `merge.txt` 文件，包含了带标点的整段结果
- `srt` 文件，字幕文件

如果生成的字幕有微小错误，可以在分行的 `txt` 文件中修改，然后将 `txt` 文件拖动到客户端打开，客户端检测到输入的是 `txt` 文件，就会查到同名的 `json`  文件，结合 `json` 文件中的字级时间戳和 `txt` 文件中修正结果，更新 `srt` 字幕文件。

## 注意事项

1. 当用户安装了 `FFmpeg` 时，会以 `mp3` 格式保存录音；当用户没有装 `FFmpeg` 时，会以 `wav` 格式保存录音
2. 音视频文件转录功能依赖于 `FFmpeg`，打包版本已内置 `FFmpeg` 
3. 默认的快捷键是 `caps lock`，你可以打开 `core_client.py` 进行修改
4. MacOS 无法监测到 `caps lock` 按键，可改为 `right shift` 按键

## 修改配置

你可以编辑 `config.py` ，在开头部分有注释，指导你修改服务端、客户端的：

- 连接的地址和端口，默认是 `127.0.0.1` 和 `6006` 
- 键盘快捷键
- 是否要保存录音文件
- 要移除识别结果末尾的哪些标点，（如果你想把句尾的问号也删除掉，可以在这边加上）

![image-20240108114558762](assets/image-20240108114558762.png)  




## 下载模型

服务端使用 `Qwen3-ASR-1.7B` 做离线识别，并且要求 CUDA GPU 推理。  
模型文件较大，请自行下载后放到：

```text
models/Qwen3-ASR-1.7B
```




## 源码安装依赖

### \[New\] Linux 端
```bash
# GPU 版 PyTorch（示例：CUDA 12.4）
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu124

# for http_api_server.py
pip install -r requirements-http.txt  -i https://mirror.sjtu.edu.cn/pypi/web/simple

# for core_client.py
pip install -r requirements-client.txt  -i https://mirror.sjtu.edu.cn/pypi/web/simple
sudo apt-get install xclip   # 让core_client.py正常运行
```
**运行方式**
`http_api_server.py`   # 无需以 root 权限运行
`core_client.py`   # 注意: 必须以 root 权限运行!!

### Windows 端

```powershell
pip install -r requirements-http.txt
pip install -r requirements-client.txt
```

有些依赖在 `Python 3.11` 还暂时不无法安装，建议使用 `Python 3.8 - Python3.10`  

### Mac 端

当前版本服务端要求 NVIDIA CUDA GPU 运行 Qwen3-ASR，因此 MacOS 暂不支持本地服务端推理。  
如需在 MacOS 客户端使用，请连接到 Linux/Windows GPU 服务端。

## 运行方法总览

本仓库当前推荐的运行方式是：

- `Qwen3-ASR HTTP API + Qwen3-TTS HTTP API + Electron GUI`
- `http_api_server.py + core_client.py`（命令行客户端同样走 HTTP 后端）

如果你只是想直接使用当前主流程，优先使用下面的 HTTP 栈。

### 1. 新开发栈：一键前台启动

这是当前最直接的开发运行方式：

```bash
./start_all.sh
```

它会依次启动：

- TTS HTTP API，默认端口 `8002`
- ASR HTTP API，默认端口 `8001`
- Electron GUI 开发环境，默认端口 `5175`

适合场景：

- 第一次排查启动问题
- 想直接看到前台日志
- 调试模型加载、端口、依赖问题

常用变体：

```bash
SKIP_TTS_CHECK=1 ./start_all.sh
TTS_DEVICE=cuda:0 ./start_all.sh
PREFERRED_TTS_PYTHON=python3.11 ./start_all.sh
TTS_LOAD_IN_4BIT=1 TTS_QUANT_BACKEND=bitsandbytes ./start_all.sh
```

### 2. 新开发栈：全局后台启动

如果你希望在任意目录启动，并且不占用 terminal，可使用全局命令。

先安装全局入口：

```bash
./ops/install/install_global_launcher.sh
```

安装后可以在任意目录运行：

```bash
caps start
caps status
caps logs
caps restart
caps stop
```

等价长命令：

```bash
capswriter-dev start
capswriter-dev status
capswriter-dev logs
capswriter-dev restart
capswriter-dev stop
```

说明：

- `caps` 是推荐的人类和 AI agent 共用入口
- `caps start` 会在后台启动 TTS、ASR 和 Electron GUI 开发栈
- 再次执行 `caps start` 时会自动重启现有实例
- 日志目录默认是 `~/.local/state/capswriter-dev/logs`

常用日志查看：

```bash
caps logs
tail -f ~/.local/state/capswriter-dev/logs/launcher.log
tail -f ~/.local/state/capswriter-dev/logs/asr.log
tail -f ~/.local/state/capswriter-dev/logs/tts.log
tail -f ~/.local/state/capswriter-dev/logs/gui.log
```

### 3. 只启动后端 HTTP API

如果你只想启动 ASR HTTP 服务，不启动 GUI：

```bash
python http_api_server.py
```

或者：

```bash
./start_http_api.sh
```

适合场景：

- 只调试后端接口
- 给其他客户端提供本地识别服务

### 4. 只启动 GUI

如果你只想启动 Electron GUI 开发环境：

```bash
./start_gui.sh
```

或者进入目录手动运行：

```bash
cd gui-client
npm run dev
```

仅启动 renderer：

```bash
cd gui-client
npm run dev:renderer
```

适合场景：

- 只调试前端界面
- 已经有独立后端在运行

### 5. 兼容 CLI / 后台脚本

仓库中仍保留命令行客户端和后台脚本：

```bash
./run_background.sh start
./run_background.sh status
./run_background.sh logs
./run_background.sh stop
```

说明：

- 当前脚本已切到 HTTP 后端：`http_api_server.py + core_client.py`
- 若只需要完整桌面主流程，仍优先使用 `start_all.sh` / `caps start`

### 6. Linux systemd / 自启动相关

如需处理旧版客户端在 Linux 下的 systemd 权限和音频会话问题，可使用：

```bash
sudo ./start_client_systemd.sh
./ops/install/setup_autostart.sh
sudo ./ops/tools/test_systemd_client.sh
```

适合场景：

- 旧版客户端开机自启
- 需要 `systemd-run` 方式运行旧版客户端

### 8. 迁移到新机器前的检查

如果你要把当前仓库整体迁移到另一台机器，建议按这个顺序：

先看迁移建议清单：

```bash
./ops/tools/generate_migration_manifest.sh
```

再检查运行条件是否齐全：

```bash
./ops/tools/check_migration_readiness.sh
```

然后安装全局入口：

```bash
./ops/install/install_global_launcher.sh
```

最后启动：

```bash
caps start
```

### 9. 打包迁移环境

仓库已有环境和模型打包脚本：

```bash
./ops/tools/package_env_models.sh
```

它适合打包已有 Python 环境和模型目录。

如果是当前新开发栈迁移，建议先用：

```bash
./ops/tools/generate_migration_manifest.sh
```

确认是否还需要把 `gui-client/node_modules` 一起带走。

### 10. 卸载全局命令和桌面启动项

如果不再需要 `caps` / `capswriter-dev`：

```bash
./ops/install/uninstall_global_launcher.sh
```

它会移除：

- `~/.local/bin/caps`
- `~/.local/bin/capswriter-dev`
- `~/.local/share/applications/capswriter-dev.desktop`

默认不会删除日志目录：

```bash
~/.local/state/capswriter-dev
```

### 多 GPU 选卡（`start_all.sh`）

如果你的机器有多张 GPU（例如 `RTX 4060 Ti + Tesla V100`），可以用以下任一方式启动：

1. 自动选卡（优先 Ampere 架构，推荐）：

```bash
./start_all.sh
```

说明：默认会检查并自动补齐播报模式（TTS）依赖，首次可能较慢。
`start_all.sh` / `capswriter_dev.sh` 会按 `runtime.env` 约定选择 ASR 与 TTS 的独立运行时，避免 `qwen-asr` 与 `qwen-tts` 的 `transformers` 版本冲突。当前这台机器的契约是 `amd_asr`（ASR）和 `venv-tts311`（TTS）。

#### 运行环境契约（`runtime.env`）

从现在开始，仓库根目录的 `runtime.env` 是启动脚本选择运行时环境的单一事实来源。

- `CONTRACT_ASR_ENV_DIR_NAME` / `CONTRACT_ASR_PYTHON`：固定 ASR 使用哪套虚拟环境
- `CONTRACT_ASR_DEVICE`：固定 ASR 默认设备，例如当前 AMD/ROCm 机器使用 `rocm`
- `CONTRACT_TTS_ENV_DIR_NAME` / `CONTRACT_TTS_PYTHON`：固定本地 TTS 使用哪套虚拟环境

默认情况下，`capswriter_dev.sh`、`start_all.sh`、`start_http_api.sh` 都会读取并校验这个文件。
如果解析出的环境与契约不一致，脚本会直接退出，而不是“猜一个看起来能跑的环境”。

只有在你明确需要绕过契约排障时，才临时加：

```bash
CAPS_SKIP_RUNTIME_CONTRACT=1 ./start_all.sh
```

2. 强制使用指定显卡（示例：使用 GPU 1，即 4060 Ti）：

```bash
QWEN_CUDA_DEVICE=1 ./start_all.sh
```

3. 已确认环境稳定时，跳过播报模式检查（加速启动）：

```bash
SKIP_TTS_CHECK=1 ./start_all.sh
```

仅在你确认 `qwen-tts/modelscope` 已正确安装且此前可正常播报时使用；否则可能启动后播报不可用。

4. 在配置文件固定显卡（示例：`config.py` 中设置 4060 Ti）：

```python
# config.py
qwen_device = 'cuda:1'
```

然后运行：

```bash
./start_all.sh
```

5. 指定 TTS 使用 4060（避免落到 V100，且可自动启用 flash-attn）：

```bash
TTS_DEVICE=cuda:0 ./start_all.sh
```

6. 指定 TTS 使用 Python 3.11 虚拟环境（推荐 flash-attn 路径）：

```bash
PREFERRED_TTS_PYTHON=python3.11 ./start_all.sh
```

说明：

- 若检测到 `python3.11`，脚本会优先使用 `venv-tts311` 运行 TTS。
- 当前仓库推荐直接遵循 `runtime.env` 的契约，不再在根目录保留旧的 `venv-tts`。

7. 指定 TTS CUDA 精度策略（用于排查速度/稳定性）：

```bash
TTS_CUDA_DTYPE=auto ./start_all.sh
```

可选值：`auto` / `bfloat16` / `float16` / `float32`。
在 RTX 40 系列上，`auto` 默认优先 `bfloat16`，能避免部分 `float16` 数值断言问题。

8. 启用 TTS 4bit 量化（bitsandbytes，降低显存占用）：

```bash
TTS_LOAD_IN_4BIT=1 TTS_QUANT_BACKEND=bitsandbytes ./start_all.sh
```

说明：

- 当前 4bit 模式仅支持 `bitsandbytes` 后端（CUDA 环境）。
- 4bit 启用后默认使用 `eager` 注意力实现，优先保证稳定性。
- 当设置 `TTS_LOAD_IN_4BIT=1` 时，启动阶段会执行 **4bit 必达校验**：若未进入 4bit（`tts_quant_mode != 4bit`），服务会失败退出，不再静默回退到非量化。
- 可通过 `curl -sS http://127.0.0.1:8002/api/health` 查看 `tts_quant_mode/tts_quant_backend/tts_quant_error` 字段确认量化状态。

4bit 单独测试（建议先跑）：

```bash
# 1) 仅启动 TTS 服务（示例使用 4060 的 cuda:0）
TTS_DEVICE=cuda:0 TTS_LOAD_IN_4BIT=1 TTS_QUANT_BACKEND=bitsandbytes \
  ./venv-tts311/bin/python tts_http_server.py

# 2) 检查量化状态（必须看到 tts_quant_mode=4bit）
curl -sS http://127.0.0.1:8002/api/health

# 3) 发起最小播报请求（应返回 audio/wav）
curl -sS -X POST http://127.0.0.1:8002/api/tts/speak \
  -H 'Content-Type: application/json' \
  -d '{"text":"你好"}' -o /tmp/tts-test.wav
file /tmp/tts-test.wav
```

低延迟调参（优先提速）：

```bash
TTS_GEN_DO_SAMPLE=0 \
TTS_GEN_MAX_NEW_TOKENS=512 \
TTS_GEN_TEMPERATURE=0.8 \
TTS_GEN_TOP_P=1.0 \
TTS_DEVICE=cuda:0 TTS_LOAD_IN_4BIT=1 TTS_QUANT_BACKEND=bitsandbytes ./start_all.sh
```

说明：`TTS_GEN_MAX_NEW_TOKENS` 越小通常越快（但过小会截断语音）。建议从 `512` 起测，再按效果调整到 `640/768`。

MacOS 端注意事项：

- MacOS 上监听 `CapsLock` 键可能会出错，需要快捷键修改为其他按键，如 `right shift` 

## 打包方法
Windows/MacOS/Linux均使用如下命令完成打包:
`pyinstaller build.spec`

## 运行方式
### Linux 
双击 `run.sh` 自动输入sudo密码且实现左右分屏展示
![](./assets/run-sh.png)

## Windows11 开机/登录自启（无需手动点击运行）

推荐使用「任务计划程序」来做自启（比启动文件夹更稳定，可设置最高权限、可延迟、可随时禁用）。

### 已配置的计划任务（本目录版本）

- `\CapsWriter-Offline\CapsWriter Server`：开机启动，运行 `start_server.exe`
- `\CapsWriter-Offline\CapsWriter Client`：登录启动，运行 `start_client.exe`

### 手动执行（立刻启动一次）

1. `Win + R` 输入 `taskschd.msc`
2. 左侧进入「任务计划程序库」→ `CapsWriter-Offline`
3. 右键任务 →「运行」

或用 PowerShell：

```powershell
Start-ScheduledTask -TaskPath "\CapsWriter-Offline\" -TaskName "CapsWriter Server"
Start-ScheduledTask -TaskPath "\CapsWriter-Offline\" -TaskName "CapsWriter Client"
```

### 禁用/启用（开机不再自动运行）

在任务计划程序里右键任务：

- 禁用：右键 →「禁用」
- 启用：右键 →「启用」

或用 PowerShell：

```powershell
Disable-ScheduledTask -TaskPath "\CapsWriter-Offline\" -TaskName "CapsWriter Server"
Disable-ScheduledTask -TaskPath "\CapsWriter-Offline\" -TaskName "CapsWriter Client"

Enable-ScheduledTask -TaskPath "\CapsWriter-Offline\" -TaskName "CapsWriter Server"
Enable-ScheduledTask -TaskPath "\CapsWriter-Offline\" -TaskName "CapsWriter Client"
```

### 删除（完全移除自启）

```powershell
Unregister-ScheduledTask -TaskPath "\CapsWriter-Offline\" -TaskName "CapsWriter Server" -Confirm:$false
Unregister-ScheduledTask -TaskPath "\CapsWriter-Offline\" -TaskName "CapsWriter Client" -Confirm:$false
```

## 打赏

如果你愿意，可以以打赏的方式支持我一下：

![sponsor](assets/sponsor.jpg)

## Qwen3 GGUF TTS CLI（实验版）

如果你在 `models/` 下放了类似 `Qwen3-1.7B-Multilingual-TTS.Q4_K_S.gguf` 的量化模型，可以先用独立命令行脚本跑通（不影响当前项目里 `qwen-tts` 的 HTTP TTS 链路）。

说明：

- 该脚本走 `llama.cpp` 完成器二进制（优先 `llama-completion`，回退 `llama-cli`）+ `neucodec` 路线
- 先生成 `<|s_xxx|>` 语音 token，再用 `neucodec` 解码成 24kHz WAV
- 适合先验证 GGUF 模型是否可用

### 前置条件

1. 已安装/编译 `llama.cpp`，并且 `llama-completion` 或 `llama-cli` 在 `PATH` 中（或使用 `--llama-cli` 指定路径）
2. 已安装 Python 依赖（建议在单独环境中）：

```bash
pip install --index-url https://download.pytorch.org/whl/cpu torch==2.5.1 torchaudio==2.5.1
pip install -r requirements-tts-gguf.txt
```

如果首次加载 `neucodec`/`w2v-bert` 时下载卡在 xet，可临时加：

```bash
HF_HUB_DISABLE_XET=1 python ops/tools/qwen3_tts_gguf_cli.py ...
```

3. `neucodec` 模型：

- 可联网时，脚本默认尝试从 Hugging Face 自动下载 `neuphonic/neucodec`
- 离线时，请使用 `--codec-path /你的/neucodec目录`

### 最小示例（生成 WAV）

```bash
python ops/tools/qwen3_tts_gguf_cli.py \
  --model models/Qwen3-1.7B-Multilingual-TTS.Q4_K_S.gguf \
  --text "你好，这是一个 Qwen3 GGUF TTS 测试。" \
  --out /tmp/qwen3-gguf-tts.wav
```

### 生成后直接播放（ffplay）

```bash
python ops/tools/qwen3_tts_gguf_cli.py \
  --model models/Qwen3-1.7B-Multilingual-TTS.Q4_K_S.gguf \
  --text "Hello, this is a multilingual TTS GGUF test." \
  --out /tmp/qwen3-gguf-tts.wav \
  --play
```

### 常见问题

- `llama-cli not found`
  - 请确认已安装 `llama.cpp` 并把 `llama-completion` 或 `llama-cli` 加入 `PATH`
- `No <|s_xxx|> audio tokens found`
  - 说明模型输出没有生成语音 token；可加 `--verbose`，脚本会在失败时保存 `.raw.txt` 便于排查
- `Failed to load neucodec`
  - 离线环境请使用 `--codec-path`
- AMD/ROCm 权限问题（如 `/dev/kfd`）
  - 这是系统/权限或运行环境问题，需在宿主机环境确认 ROCm 设备访问权限
