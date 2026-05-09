# 🎉 CapsWriter-Offline 安装成功！

## ✅ 已完成

- ✅ Python 虚拟环境创建
- ✅ 所有必需依赖已安装
- ✅ 语音识别模型（Paraformer）已就绪
- ✅ 服务端测试通过
- ⚠️ 标点符号功能已禁用（不需要 1.7GB 的 PyTorch）

---

## 🚀 快速开始

### 方法一：使用启动脚本（推荐）

**启动服务端**（终端 1）：
```bash
cd /home/ivan/github/CapsWriter-Offline-Windows-64bit
./start_server.sh
```

**启动客户端**（终端 2）：
```bash
cd /home/ivan/github/CapsWriter-Offline-Windows-64bit
sudo ./start_client.sh
```

### 方法二：手动启动

**启动服务端**：
```bash
cd /home/ivan/github/CapsWriter-Offline-Windows-64bit
./start_server.sh
```

**启动客户端**：
```bash
cd /home/ivan/github/CapsWriter-Offline-Windows-64bit
sudo ./start_client.sh
```

---

## 📖 使用说明

### 语音输入
1. 确保服务端和客户端都在运行
2. 按住 **CapsLock** 键
3. 说话（中文或英文）
4. 松开 **CapsLock**
5. 识别结果会自动输入到当前光标位置

**注意**：录音时长需要 > 0.3 秒

### 音视频转录
1. 将音视频文件拖动到客户端窗口
2. 自动生成 4 个文件：
   - `.json` - 字级时间戳
   - `.txt` - 分行文本
   - `.merge.txt` - 整段文本
   - `.srt` - 字幕文件

---

## ⚙️ 配置

### 修改配置

编辑 `config.py` 文件：

```python
class ServerConfig:
    addr = '0.0.0.0'      # 服务端地址
    port = '8001'          # HTTP 服务端端口
    
    format_num = True     # 将中文数字转为阿拉伯数字
    format_punc = False   # 启用标点符号（需要安装 PyTorch）
    format_spell = True   # 调整中英空格

class ClientConfig:
    backend_url = 'http://127.0.0.1:8001'  # HTTP 后端地址
```

### 修改快捷键

默认是 `CapsLock`，可在 `core_client.py` 中修改。

### 热词管理

编辑以下文件添加热词：
- `hot-zh.txt` - 中文热词（基于拼音）
- `hot-en.txt` - 英文热词
- `hot-rule.txt` - 自定义替换规则（格式：`原文 = 替换`）

修改后会自动重新加载，无需重启。

---

## 🎯 启用标点符号功能（可选）

如果你需要标点符号功能：

### 1. 安装 PyTorch

```bash
pip install torch -i https://mirror.sjtu.edu.cn/pypi/web/simple
```

**注意**：会下载约 1.7GB 数据

### 2. 修改配置

编辑 `config.py`：
```python
format_punc = True  # 改为 True
```

### 3. 重启服务端

---

## 📝 文件说明

- `start_server.sh` - 服务端启动脚本
- `start_client.sh` - 客户端启动脚本
- `ops/tools/check_installation.py` - 安装检查脚本
- `INSTALL_STEPS.md` - 详细安装文档
- `config.py` - 配置文件

---

## 🐛 故障排除

### 服务端无法启动

```bash
python ops/tools/check_installation.py
```

### 客户端权限错误

确保使用 `sudo`：
```bash
sudo ./start_client.sh
```

### 无法识别语音

1. 检查麦克风是否正常
2. 检查服务端是否运行
3. 检查客户端和服务端地址/端口配置

---

## 📚 更多信息

- 项目地址: https://github.com/HaujetZhao/CapsWriter-Offline
- 视频教程: https://www.bilibili.com/video/BV1fo4y1T7KN/
- 详细文档: `readme.md`

---

## 🎊 享受使用吧！

有任何问题欢迎反馈！
