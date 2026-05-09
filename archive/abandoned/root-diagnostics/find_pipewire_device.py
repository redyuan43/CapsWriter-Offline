#!/usr/bin/env python3
"""
自动查找 PipeWire 音频设备 ID
"""

import sounddevice as sd

def find_pipewire_device():
    """查找 pipewire 或 default 设备的 ID"""
    devices = sd.query_devices()
    
    # 优先查找 pipewire
    for i, device in enumerate(devices):
        if device['max_input_channels'] > 0:
            name_lower = device['name'].lower()
            if 'pipewire' in name_lower:
                return i, device['name']
    
    # 如果没找到 pipewire，查找 default
    for i, device in enumerate(devices):
        if device['max_input_channels'] > 0:
            name_lower = device['name'].lower()
            if 'default' in name_lower:
                return i, device['name']
    
    # 如果都没找到，返回系统默认
    try:
        default_id = sd.default.device[0]
        default_device = sd.query_devices(default_id)
        return default_id, default_device['name']
    except:
        return None, None

if __name__ == "__main__":
    device_id, device_name = find_pipewire_device()
    
    if device_id is not None:
        print(f"找到 PipeWire/默认设备：")
        print(f"  设备 ID: {device_id}")
        print(f"  设备名称: {device_name}")
        print()
        print(f"在 config.py 中设置：")
        print(f"  audio_device = {device_id}")
    else:
        print("未找到合适的音频设备")
