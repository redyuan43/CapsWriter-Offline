# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

CapsWriter-Offline is an offline speech-to-text tool for Windows with real-time voice input and subtitle transcription capabilities. It uses Paraformer ASR models and WebSocket communication between server and client.

## Architecture

### Core Components
- `core_server.py`: WebSocket server that handles speech recognition using Paraformer models
- `core_client.py`: Client that captures audio input and displays results  
- `config.py`: Configuration for server/client settings, model paths, and recognition parameters
- `util/`: Utility modules handling specific functionality (WebSocket communication, audio processing, hot word replacement, etc.)

### Client-Server Communication
- Uses WebSocket protocol for real-time communication
- Default server address: `127.0.0.1:6016` (configurable in `config.py`)
- Audio data is sent from client to server for processing
- Results are sent back to client for display/input

### Models
- Primary ASR model: Paraformer (Alibaba's open-source model) in ONNX format (~230MB)
- Punctuation model: CT-Transformer for Chinese-English punctuation (~1GB)
- Models stored in `models/` directory with separate download required

## Key Features

### Hot Word System
- Chinese hot words: `hot-zh.txt` - pinyin-based replacement
- English hot words: `hot-en.txt` - spelling-based replacement  
- Custom rules: `hot-rule.txt` - manual search/replace rules (format: `search = replace`)
- Keywords for journaling: `keywords.txt` - triggers special file naming

### Audio Processing
- Supports microphone input via CapsLock key (configurable)
- File transcription by drag-and-drop
- Outputs: JSON (with timestamps), TXT (line-by-line), SRT (subtitles), merge.txt (full text)

## Common Commands

### Running the Application
```bash
# Start server (loads models, requires ~2GB RAM, ~50s load time)
python core_server.py

# Start client (requires sudo on macOS)
python core_client.py

# Linux: Use provided script for split-screen display
./run.sh
```

### Building Executables
```bash
# Build for Windows/macOS/Linux
pyinstaller build.spec
```

### Installing Dependencies
```bash
# Server dependencies
pip install -r requirements-server.txt

# Client dependencies  
pip install -r requirements-client.txt

# Linux additional requirement
sudo apt-get install xclip
```

## Configuration

### Server Configuration (`config.py`)
- `ServerConfig.addr/port`: Server binding address and port
- `ServerConfig.format_*`: Enable/disable number conversion, punctuation, spell checking

### Client Configuration (`config.py`)
- `ClientConfig.addr/port`: Server connection details
- `ClientConfig.shortcut`: Recording hotkey (default: 'caps lock')
- `ClientConfig.hold_mode`: Press-and-hold vs toggle recording mode
- `ClientConfig.paste`: Output via clipboard paste vs direct typing
- `ClientConfig.save_audio`: Whether to save recording files
- `ClientConfig.hot_*`: Enable/disable various hot word features

### Model Paths (`config.py`)
- `ModelPaths.paraformer_path`: Main ASR model location
- `ModelPaths.tokens_path`: Model vocabulary file
- `ModelPaths.punc_model_dir`: Punctuation model directory

## File Structure

### Core Files
- Audio recordings: `YYYY/MM/assets/` with timestamp and text snippet naming
- Daily logs: `YYYY/MM/DD.md` for general recordings
- Keyword logs: `YYYY/MM/DD-KEYWORD.md` for recordings starting with keywords

### Utility Modules
- `client_*`: Client-side functionality (audio capture, result display, hot word processing)
- `server_*`: Server-side functionality (model loading, recognition, WebSocket handling)
- `*_cosmic.py`: Shared state management between modules

## Development Notes

### Platform Considerations
- Windows: Main target platform, full feature support
- macOS: Requires sudo for client, use 'right shift' instead of CapsLock
- Linux: Requires sudo for client, additional xclip dependency

### Memory Usage
- Server process requires ~2GB RAM when models are loaded
- Use `empty_working_set.py` to optimize memory usage on Windows

### Dependencies
- Core: `sherpa_onnx`, `funasr_onnx`, `websockets`, `typer`, `rich`
- Audio: `sounddevice`, `pydub` 
- UI: `keyboard` for hotkey detection
- Platform-specific: `pywin32` (Windows), `xclip` (Linux)

### Hot Word Processing
- Chinese matching supports pinyin with optional tone and polyphone matching
- Dynamic reloading when hot word files are modified
- Processing order: Chinese → English → Custom rules
