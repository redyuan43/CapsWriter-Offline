# 下载翻译模型说明

由于系统权限限制，需要您手动运行以下命令来下载翻译模型：

## 步骤 1: 设置 Ollama 权限
```bash
sudo chmod 755 /usr/local/bin/ollama
```

## 步骤 2: 启动 Ollama 服务
```bash
sudo /usr/local/bin/ollama serve &
```

## 步骤 3: 等待服务启动
```bash
sleep 5
```

## 步骤 4: 设置模型存储路径
```bash
export OLLAMA_MODELS="/home/ivan/github/CapsWriter-Offline-Windows-64bit/models/ollama"
```

## 步骤 5: 下载翻译模型
```bash
ollama pull huihui_ai/hy-mt1.5-abliterated:1.8b
```

执行完这些命令后，翻译模型就会被下载到项目目录下的 `models/ollama` 文件夹中。

注意：第一次运行 `ollama serve &` 命令后，服务将在后台运行，您可以关闭终端或执行其他操作。