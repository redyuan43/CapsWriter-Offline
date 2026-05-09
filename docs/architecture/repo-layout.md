# 仓库布局（第一阶段）

当前仓库已经按职责建立骨架：

- `backend/`：新主链路后端入口
- `legacy/`：旧 CLI / WebSocket 栈兼容实现
- `ops/start/`：主启动脚本真实实现
- `ops/install/`：安装、桌面集成、自启动配置脚本
- `ops/system/`：systemd / desktop / Windows 包装等系统集成资产
- `docs/`：后续文档统一入口
- `runtime/`：后续运行时产物归档目录
- `archive/abandoned/`：已确认脱离当前运行链路的遗留碎片归档区
  - `archive/abandoned/unsupported-installers/`：旧 `venv` / `venv-asr` 环境安装器归档

兼容约束：

- 根目录 `http_api_server.py`、`tts_http_server.py`、`core_client.py`、`core_server.py` 继续可用
- 根目录 `start_*.sh` 继续可用
- 第一阶段不改外部命令、不改 HTTP API 行为
