# ✅ WebSocket 子协议错误已修复

## 🐛 问题描述

**错误信息：**
```
websockets.exceptions.NegotiationError: missing subprotocol
opening handshake failed
```

**原因：**
- 服务端要求使用 `subprotocols=["binary"]`
- 客户端连接时没有指定子协议
- websockets 16.0 版本严格检查子协议匹配

## ✅ 解决方案

**已修复文件：**
`util/client_check_websocket.py`

**修改内容：**
```python
# 修改前
Cosmic.websocket = await websockets.connect(
    f"ws://{Config.addr}:{Config.port}", 
    max_size=None
)

# 修改后
Cosmic.websocket = await websockets.connect(
    f"ws://{Config.addr}:{Config.port}", 
    subprotocols=["binary"],  # ← 添加此行
    max_size=None
)
```

## 🚀 现在可以正常使用了

重新启动服务端和客户端，错误应该消失了。

### 启动步骤

**终端 1 - 服务端：**
```bash
cd /home/ivan/github/CapsWriter-Offline-Windows-64bit
./start_server.sh
```

**终端 2 - 客户端：**
```bash
cd /home/ivan/github/CapsWriter-Offline-Windows-64bit
sudo ./start_client.sh
```

## 📝 技术细节

**WebSocket 子协议：**
- WebSocket 支持自定义子协议（subprotocol）
- 服务端和客户端必须协商一致
- 用于标识应用层协议类型

**CapsWriter 使用：**
- 使用 `binary` 子协议标识二进制数据传输
- 适用于音频流传输

## ✅ 验证修复

启动后应该看到：

**服务端正常输出：**
```
────────────────────────── CapsWriter Offline Server ───────────────────────────
项目地址：https://github.com/HaujetZhao/CapsWriter-Offline
绑定的服务地址：0.0.0.0:8011
模块加载完成
语音模型载入完成
─────────────────────────────────── 开始服务 ───────────────────────────────────
```

**客户端正常输出：**
```
正在启动 CapsWriter-Offline 客户端...
[连接成功，等待输入...]
```

**不再出现：**
- ❌ `NegotiationError: missing subprotocol`
- ❌ `opening handshake failed`

## 🎉 完成！

现在可以正常使用语音输入功能了！
