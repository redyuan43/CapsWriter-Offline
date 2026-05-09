# Abandoned Fragments Archive

This folder gathers code and artifacts that were left behind after the
main architecture moved to the current `backend/ + gui-client/ + ops/`
layout.

Nothing here is part of the active runtime path.

## Layout

- `embedded-client-copy/`
  - Unreferenced duplicate Python client bundle that used to live under
    `gui-client/CapsWriter-Offline-Windows-64bit/`.
  - Kept intact for archaeology instead of leaving a second client tree
    inside the active GUI source area.

- `root-diagnostics/`
  - One-off diagnostics, benchmarks, experimental model tests, and
    convenience launchers that were sitting at the repository root.
  - Moved here because they are not referenced by the current startup
    scripts, backend, GUI, or docs.

- `unsupported-installers/`
  - Historical environment bootstrap scripts for legacy `venv` /
    `venv-asr` layouts that are no longer part of the current
    `runtime.env` contract.
  - Archived so the repository root only reflects the supported runtime
    surface on this machine.

## Moved In This Cleanup Pass

- `gui-client/CapsWriter-Offline-Windows-64bit/`
- `benchmark_tts.py`
- `check_pipewire_devices.py`
- `debug_audio_search.py`
- `find_pipewire_device.py`
- `start_amd.sh`
- `test_client_imports.py`
- `test_config.py`
- `test_neutts.py`
- `test_stream_open.py`
- `test_xtts.py`
- `install_venv.sh`
- `install_jetson_asr_env.sh`

## Intent

Keep the active repository surface small and readable while preserving
old fragments in one predictable place for later review or deletion.
