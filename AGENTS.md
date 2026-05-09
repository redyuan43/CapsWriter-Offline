# Repository Guidelines

## Project Structure & Module Organization
- Root Python backend and legacy client:
  - `http_api_server.py` (HTTP ASR API, default port `8001`)
  - `core_server.py`, `core_client.py`, `util/` (legacy/offline pipeline)
  - `config.py`, `models/`, `assets/`, startup scripts (`start_all.sh`, `start_http_api.sh`)
- Electron GUI app lives in `gui-client/`:
  - `main.js`, `preload.js` (Electron main/preload)
  - `src/` (React renderer, hooks, components, helpers)
  - `src/config/backend.js` (backend URL and endpoints)
  - `scripts/` (CLI and packaging helpers)

## Build, Test, and Development Commands
- Full stack dev (recommended): `./start_all.sh`
  - Starts backend + GUI; uses `HTTP_API_PORT` and `VITE_DEV_PORT`.
- Background dev stack shortcut: `caps start`
  - Global command installed by `./ops/install/install_global_launcher.sh`.
  - Equivalent controls: `caps status`, `caps logs`, `caps stop`, `caps restart`.
  - Preferred for agents when they need to start or inspect the local CapsWriter dev stack from any directory.
  - Before moving this repo to another machine, run `./ops/tools/check_migration_readiness.sh` to verify the required runtimes, models, and `gui-client/node_modules` are present.
  - Use `./ops/tools/generate_migration_manifest.sh` when you need a concise packing checklist for migration.
  - Remove the global shortcuts with `./ops/install/uninstall_global_launcher.sh` when cleanup is needed.
- Backend only: `python http_api_server.py`
- Realtime ASR backend on port `8003`:
  - Start with `cd "/home/dgx/github/CapsWriter-Offline-Windows-64bit-main" && ./start_realtime_asr_spark.sh start`.
  - Treat this script command as the canonical service entrypoint for `8003`.
  - The script may internally create a transient `capswriter-realtime-asr` user systemd unit that runs `start_realtime_asr_spark.sh foreground`; do not treat `foreground` or `realtime_asr_server.py` as the user-facing startup command.
  - For reboot/autostart decisions, prefer `8003` and do not reintroduce the legacy `8001` path unless explicitly requested.
- GUI dev:
  - `cd gui-client && npm run dev`
  - Renderer only: `cd gui-client && npm run dev:renderer`
- Build renderer: `cd gui-client && npm run build:renderer`
- Package desktop app: `cd gui-client && npm run build` (or `build:linux|build:mac|build:win`)

## Coding Style & Naming Conventions
- Python: 4-space indentation, snake_case for functions/modules, PascalCase for classes.
- JS/React: 2-space indentation, camelCase for variables/functions, PascalCase for components, hooks named `useXxx`.
- Keep files focused; place Electron integrations in `gui-client/src/helpers/`.
- Run lint before PR: `cd gui-client && npm run lint`.

## Testing Guidelines
- No single unified test runner is enforced; use smoke checks:
  - `cd gui-client && npm run build:renderer`
  - `cd gui-client && node --check main.js && node --check preload.js`
  - `python -m py_compile http_api_server.py`
- Existing utility tests/scripts (`test_*.py`, `gui-client/test-*.js`) should be updated when behavior changes.

## Commit & Pull Request Guidelines
- Prefer Conventional Commits seen in history: `feat: ...`, `fix: ...`, `chore: ...`.
- Keep commits scoped (backend vs GUI vs scripts).
- PRs should include:
  - What changed and why
  - Repro/verification commands run
  - Screenshots or short terminal logs for UI/startup changes
  - Linked issue (if applicable)

## Security & Configuration Tips
- Do not commit secrets/API keys.
- Use env vars for ports and endpoints (`HTTP_API_PORT`, `VITE_DEV_PORT`, `VITE_BACKEND_URL`).
- Development on Linux may require Electron no-sandbox flags (already wired in current dev scripts).
