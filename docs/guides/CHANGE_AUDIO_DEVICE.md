# 🎙️ 如何更改音频输入设备

## 步骤 1：查看所有可用的音频输入设备

运行以下命令：

```bash
cd /home/ivan/github/CapsWriter-Offline-Windows-64bit
python ops/tools/list_audio_devices.py
```

**示例输出：**
```
============================================================
可用的音频输入设备列表
============================================================

所有设备:
------------------------------------------------------------
设备 ID: 4
  名称: acp-pdm-mach: - (hw:2,0)
  输入声道数: 2
  默认采样率: 48000.0 Hz
  HostAPI: ALSA

设备 ID: 6
  名称: pipewire
  输入声道数: 64
  默认采样率: 44100.0 Hz
  HostAPI: ALSA

设备 ID: 7
  名称: default
  输入声道数: 64
  默认采样率: 44100.0 Hz
  HostAPI: ALSA
 ← 当前默认
============================================================
```

**记住你想使用的设备 ID！**

---

## 步骤 2：修改配置文件

编辑 `config.py` 文件：

```bash
nano config.py
# 或者
gedit config.py
# 或者
code config.py
```

**找到 `ClientConfig` 类中的这一行：**

```python
audio_device = None         # 音频输入设备 ID（None=使用系统默认，数字=指定设备）
```

**修改为你想要的设备 ID：**

```python
# 例如，使用设备 ID 6 (pipewire)
audio_device = 6

# 或者使用设备 ID 4
audio_device = 4

# 使用系统默认
audio_device = None
```

---

## 步骤 3：重启客户端

保存配置文件后，重启客户端：

```bash
# 如果客户端正在运行，按 Ctrl+C 停止
# 然后重新启动
sudo ./start_client.sh
```

---

## 🎯 针对你的情况

从你的截图看，你想使用 **"Handsfree - TWS"** 设备（可能是蓝牙耳机）。

### 检查设备是否可用

1. **在系统设置中确认设备已连接**（你的截图显示已连接）

2. **重新运行设备列表命令**，看看 TWS 设备的 ID：
   ```bash
   python ops/tools/list_audio_devices.py
   ```

3. **如果看到类似的设备**，记住它的 ID

4. **修改配置文件** `config.py`：
   ```python
   audio_device = <你的设备ID>
   ```

---

## 🔍 关于 PipeWire

你的系统使用 PipeWire 作为音频服务器。设备列表中：

- **设备 ID 6 (pipewire)** - PipeWire 虚拟设备，会使用系统当前选择的输入
- **设备 ID 7 (default)** - 系统默认设备

**推荐做法：**

1. **在系统设置中**选择你想要的输入设备（Handsfree - TWS）
2. **在 config.py 中**设置：
   ```python
   audio_device = 6  # 或 None，使用 PipeWire
   ```

这样 CapsWriter 会使用系统当前选择的设备。

---

## 💡 高级选项：使用 PulseAudio/PipeWire 设备名

如果你想直接指定设备名（而不是 ID），可以这样：

### 1. 列出 PulseAudio 设备

```bash
pactl list sources short
```

### 2. 查看设备详情

```bash
pactl list sources
```

### 3. 在代码中使用设备名

修改 `config.py`：
```python
# 使用设备名字符串
audio_device = "bluez_source.XX_XX_XX_XX_XX_XX.handsfree_head_unit"
```

但这需要修改代码来支持字符串设备名。

---

## 🎤 测试

修改配置后，重启客户端，你应该看到：

```
使用指定音频设备 (ID=6)：pipewire，声道数：2
```

或

```
使用系统默认音频设备：Handsfree - TWS，声道数：2
```

---

## ❓ 常见问题

### Q: 设备列表中没有看到我的蓝牙耳机

**A:** 可能原因：
1. 蓝牙未正确连接
2. 权限问题（需要 sudo）
3. PipeWire 层抽象了底层设备

**解决方法：**
- 使用 `audio_device = 6` (pipewire) 或 `audio_device = None` (default)
- 在系统设置中选择正确的输入设备
- CapsWriter 会自动使用系统选择的设备

### Q: 修改后还是用错误的设备

**A:** 
1. 确认已重启客户端
2. 检查配置文件是否正确保存
3. 在系统设置中确认输入设备
4. 查看客户端启动时的设备信息

---

## 📝 总结

**最简单的方法：**

1. 在系统设置中选择 "Handsfree - TWS" 作为输入设备
2. `config.py` 中保持 `audio_device = None`（或设为 `6`）
3. 重启客户端

这样 CapsWriter 就会使用你在系统中选择的设备了！
