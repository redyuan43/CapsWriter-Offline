# 🚀 CapsWriter-Offline 快速启动指南

## ✅ 问题已全部修复

1. ✅ 安装了 `pyclip` 依赖
2. ✅ 修复了所有语法警告（Python 3.12 兼容）
3. ✅ 服务端测试通过
4. ✅ 创建了启动脚本

---

## 🎯 立即开始使用

### 第一步：启动服务端

**打开终端 1，运行：**

```bash
cd /home/ivan/github/CapsWriter-Offline-Windows-64bit
./start_server.sh
```

你会看到：
```
────────────────────────── CapsWriter Offline Server ───────────────────────────

项目地址：https://github.com/HaujetZhao/CapsWriter-Offline

当前基文件夹：/home/ivan/github/CapsWriter-Offline-Windows-64bit

HTTP API Server starting on http://0.0.0.0:8001

模块加载完成

语音模型载入完成

模型加载耗时 0.61s

─────────────────────────────────── 开始服务 ───────────────────────────────────
```

**保持这个终端运行！**

### 第二步：启动客户端

**打开终端 2，运行：**

```bash
cd /home/ivan/github/CapsWriter-Offline-Windows-64bit
sudo ./start_client.sh
```

**为什么需要 sudo？**
- Linux 系统要求：监听全局键盘事件（如 CapsLock）需要 root 权限
- 这是安全机制，防止恶意程序偷听键盘
- 只有客户端需要 sudo，服务端不需要

### 第三步：开始使用

1. **打开任意文本编辑器**（如 gedit、VS Code 等）
2. **按住 CapsLock 键**
3. **说话**（中文或英文）
4. **松开 CapsLock 键**
5. **识别结果自动输入**！✨

**注意事项：**
- 录音时长需要 > 0.3 秒才会识别
- 首次使用可能需要授予麦克风权限
- 确保麦克风工作正常

---

## 🎬 使用示例

### 语音输入示例

**中文输入：**
- 按住 CapsLock → 说"你好世界" → 松开
- 结果：`你好世界`

**英文输入：**
- 按住 CapsLock → 说"hello world" → 松开
- 结果：`hello world`

**中英混合：**
- 按住 CapsLock → 说"这是一个test" → 松开
- 结果：`这是一个 test`

### 音视频转录

1. 启动服务端和客户端
2. 将音视频文件（mp3, mp4, wav 等）**拖入客户端窗口**
3. 等待转录完成
4. 生成 4 个文件：
   - `文件名.json` - 字级时间戳
   - `文件名.txt` - 分行文本
   - `文件名.merge.txt` - 完整文本
   - `文件名.srt` - 字幕文件

---

## ⚙️ 配置选项

### 修改服务端地址/端口

编辑 `config.py`：

```python
class ServerConfig:
    addr = '0.0.0.0'      # 改为 '127.0.0.1' 只允许本机访问
    port = '8011'          # 旧版兼容端口配置

class ClientConfig:
    backend_url = 'http://127.0.0.1:8001'  # HTTP 后端地址
```

### 修改快捷键

目前快捷键硬编码在 `core_client.py` 中，默认是 `caps lock`。

如果需要修改（如 MacOS 上改为 `right shift`），需要编辑代码。

### 添加热词

**中文热词**（`hot-zh.txt`）：
```
我家鸽鸽
张三丰
李四
```

**英文热词**（`hot-en.txt`）：
```
ChatGPT
GitHub
CapsWriter
```

**自定义规则**（`hot-rule.txt`）：
```
毫安时 = mAh
摄氏度 = ℃
千瓦时 = kWh
艾特(\w+)点(\w+) = @$1.$2
```

修改后会**自动重新加载**，无需重启！

---

## 🔧 故障排除

### 问题 1：客户端提示 "权限不足"

**错误信息：**
```
You must be root to use this library on linux
```

**解决方法：**
必须使用 `sudo` 运行客户端：
```bash
sudo ./start_client.sh
```

### 问题 2：无法连接到服务端

**检查步骤：**
1. 确认服务端已启动
2. 检查配置文件中的地址和端口
3. 检查防火墙设置

**测试连接：**
```bash
# 测试服务端是否可访问
curl http://127.0.0.1:8001/api/health
```

### 问题 3：无法识别语音

**检查步骤：**
1. 确认麦克风工作正常：
   ```bash
   arecord -l  # 列出录音设备
   ```

2. 测试录音：
   ```bash
   arecord -d 3 test.wav  # 录音 3 秒
   aplay test.wav         # 播放测试
   ```

3. 检查客户端日志输出

### 问题 4：识别结果不准确

**优化建议：**
1. 确保环境安静
2. 距离麦克风 15-30cm
3. 说话清晰，语速适中
4. 添加专业术语到热词文件

---

## 📊 当前配置状态

✅ **已启用功能：**
- 语音识别（Qwen3-ASR HTTP API）
- 中文数字转换
- 中英空格调整
- 热词替换
- 音视频转录

⚪ **已禁用功能：**
- 标点符号自动添加（可选，需要 PyTorch 1.7GB）

---

## 🎨 启用标点符号功能（可选）

如果你想要自动添加标点符号：

### 1. 安装 PyTorch

```bash
cd /home/ivan/github/CapsWriter-Offline-Windows-64bit
pip install torch -i https://mirror.sjtu.edu.cn/pypi/web/simple
```

**注意**：需要下载约 1.7GB

### 2. 修改配置

编辑 `config.py`，修改这一行：
```python
format_punc = True  # 改为 True
```

### 3. 重启服务端

```bash
# Ctrl+C 停止服务端
./start_server.sh  # 重新启动
```

---

## 💡 使用技巧

### 技巧 1：日记功能

识别结果会自动保存到 `年份/月份/日期.md`：
- 录音文件保存在 `年份/月份/assets/`
- 可以随时查看历史录音和文本

### 技巧 2：关键词日记

在 `keywords.txt` 中定义关键词：
```
健康
工作
灵感
```

说 "健康今天跑步5公里"，会保存到 `日期-健康.md`

### 技巧 3：批量转录

可以一次性拖入多个音视频文件到客户端窗口进行批量转录。

---

## 📚 相关文档

- `START_HERE.md` - 详细使用指南
- `INSTALL_STEPS.md` - 安装步骤
- `readme.md` - 项目说明
- `config.py` - 配置文件

---

## 🎉 享受使用！

有问题随时查看文档或在 GitHub 提 issue：
https://github.com/HaujetZhao/CapsWriter-Offline

祝你语音输入愉快！🎤
