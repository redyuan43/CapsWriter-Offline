# ✅ CapsWriter-Offline 安装完成！可以使用了！

## 🎉 所有依赖已安装

- ✅ 服务端依赖（sherpa-onnx, kaldi-native-fbank 等）
- ✅ 客户端依赖（pyclip, srt, markdown-it-py 等）
- ✅ 语音识别模型（Paraformer）
- ✅ 所有语法警告已修复
- ✅ 启动脚本已创建

---

## 🚀 立即开始

### 打开两个终端窗口

#### 终端 1：启动服务端

```bash
cd /home/ivan/github/CapsWriter-Offline-Windows-64bit
./start_server.sh
```

**看到以下内容表示成功：**
```
────────────────────────── CapsWriter Offline Server ───────────────────────────
项目地址：https://github.com/HaujetZhao/CapsWriter-Offline
HTTP API Server starting on http://0.0.0.0:8001
模块加载完成
语音模型载入完成
─────────────────────────────────── 开始服务 ───────────────────────────────────
```

**保持此终端运行！**

---

#### 终端 2：启动客户端（需要 sudo）

```bash
cd /home/ivan/github/CapsWriter-Offline-Windows-64bit
sudo ./start_client.sh
```

**会要求输入密码，这是正常的！**

**看到以下内容表示成功：**
```
正在启动 CapsWriter-Offline 客户端...
[客户端启动信息...]
```

---

## 🎤 使用方法

### 基础使用

1. **打开任意文本编辑器**（gedit, VS Code, 终端等）
2. **光标放在要输入的位置**
3. **按住 CapsLock 键**
4. **说话**（中文/英文）
5. **松开 CapsLock 键**
6. **等待 1-2 秒，识别结果自动输入**

### 示例

**中文示例：**
- 按住 CapsLock → 说"今天天气真好" → 松开
- 结果：`今天天气真好`

**英文示例：**
- 按住 CapsLock → 说"hello world" → 松开  
- 结果：`hello world`

**中英混合：**
- 按住 CapsLock → 说"打开 Visual Studio Code" → 松开
- 结果：`打开 Visual Studio Code`

### 注意事项

- ⏱️ 录音时长需要 > 0.3 秒
- 🎙️ 确保麦克风工作正常
- 🔇 环境尽量安静
- 📍 距离麦克风 15-30cm
- 🗣️ 说话清晰，语速适中

---

## 📹 音视频转录

### 使用方法

1. 确保服务端和客户端都在运行
2. **将音视频文件拖入客户端终端窗口**
3. 等待转录完成

### 生成文件

自动生成 4 个文件：
- `文件名.json` - 字级时间戳（用于后期调整）
- `文件名.txt` - 分行文本
- `文件名.merge.txt` - 完整文本
- `文件名.srt` - 字幕文件

---

## ⚙️ 配置和自定义

### 修改服务端地址/端口

编辑 `config.py`：

```python
class ServerConfig:
    addr = '0.0.0.0'      # 服务端监听地址
    port = '8011'          # 旧版兼容端口配置

class ClientConfig:
    backend_url = 'http://127.0.0.1:8001'  # HTTP 后端地址
```

### 添加热词

热词会在识别后自动替换，修改后自动重新加载。

**中文热词** (`hot-zh.txt`)：
```
张三丰
李四
王五
我家鸽鸽
```

**英文热词** (`hot-en.txt`)：
```
GitHub
ChatGPT
CapsWriter
Visual Studio Code
```

**自定义规则** (`hot-rule.txt`)：
```
毫安时 = mAh
摄氏度 = ℃
千瓦时 = kWh
```

### 关键词日记

编辑 `keywords.txt`：
```
健康
工作
学习
灵感
```

说"健康今天跑步5公里"，会自动保存到 `日期-健康.md`

---

## 🐛 常见问题

### Q1: 客户端提示"权限不足"

**A:** 必须使用 sudo 运行客户端：
```bash
sudo ./start_client.sh
```

这是 Linux 系统要求，监听全局键盘需要 root 权限。

### Q2: 无法识别语音

**A:** 检查步骤：
1. 确认服务端正在运行
2. 检查麦克风：`arecord -l`
3. 测试录音：`arecord -d 3 test.wav && aplay test.wav`
4. 查看客户端日志输出

### Q3: 识别结果不准确

**A:** 优化建议：
- 环境安静
- 距离麦克风 15-30cm
- 说话清晰，语速适中
- 添加专业术语到热词文件

### Q4: 连接不上服务端

**A:** 检查：
```bash
# 测试服务端是否可访问
curl http://127.0.0.1:8001/api/health

# 检查配置文件中的地址和端口
cat config.py | grep -A 2 "class ServerConfig"
```

---

## 📚 功能说明

### 已启用功能

✅ **语音识别**
- 使用 Qwen3-ASR HTTP API
- 支持中文、英文、中英混合
- 离线识别，无需联网

✅ **热词替换**
- 中文热词（基于拼音）
- 英文热词（基于拼写）
- 自定义规则（正则表达式）

✅ **智能格式化**
- 中文数字 → 阿拉伯数字
- 中英之间自动加空格
- 可移除末尾标点

✅ **日记功能**
- 自动保存录音和识别结果
- 按日期分类：`年份/月份/日期.md`
- 关键词日记：`年份/月份/日期-关键词.md`

✅ **音视频转录**
- 支持多种格式（mp3, mp4, wav 等）
- 生成字幕文件（srt）
- 字级时间戳（可后期调整）

### 未启用功能

⚪ **标点符号自动添加**（可选）
- 需要安装 PyTorch（1.7GB）
- 查看 `START_HERE.md` 了解如何启用

---

## 💡 使用技巧

### 技巧 1：快速输入专业术语

在热词文件中添加常用术语：
```
# hot-zh.txt
图灵完备
深度学习
卷积神经网络

# hot-en.txt
TensorFlow
PyTorch
Kubernetes
```

### 技巧 2：批量转录

可以一次性拖入多个音视频文件进行批量转录。

### 技巧 3：字幕微调

如果生成的字幕有小错误：
1. 修改 `.txt` 文件
2. 将修改后的 `.txt` 拖入客户端
3. 基于原始 `.json` 时间戳重新生成 `.srt`

---

## 🔄 停止程序

**停止服务端/客户端：**
- 在相应终端按 `Ctrl+C`

**查看进程：**
```bash
ps aux | grep core_
```

**强制结束：**
```bash
killall -9 python
```

---

## 📖 更多文档

- `QUICK_START.md` - 快速入门指南
- `START_HERE.md` - 详细功能说明
- `INSTALL_STEPS.md` - 安装步骤记录
- `readme.md` - 项目完整说明

---

## 🎊 开始享受语音输入吧！

一切就绪，现在：

1. **打开两个终端**
2. **运行启动脚本**
3. **按住 CapsLock 说话**
4. **享受语音输入的便利！**

有问题查看文档或访问：
https://github.com/HaujetZhao/CapsWriter-Offline

祝你使用愉快！🎤✨
