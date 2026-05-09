#!/usr/bin/env python3
"""
测试 stream_open 逻辑
"""

import sounddevice as sd
from config import ClientConfig as Config

def find_pipewire_device():
    """自动查找 pipewire 或 default 设备的 ID"""
    try:
        devices = sd.query_devices()
        
        # 优先查找 pipewire
        for i, device in enumerate(devices):
            if device['max_input_channels'] > 0:
                name_lower = device['name'].lower()
                if 'pipewire' in name_lower:
                    print(f"✓ 找到 pipewire: 设备 {i} - {device['name']}")
                    return i
        
        # 如果没找到 pipewire，查找 default
        for i, device in enumerate(devices):
            if device['max_input_channels'] > 0:
                name_lower = device['name'].lower()
                if 'default' in name_lower:
                    print(f"✓ 找到 default: 设备 {i} - {device['name']}")
                    return i
        
        # 都没找到，返回 None（使用系统默认）
        print("✗ 未找到匹配设备")
        return None
    except Exception as e:
        print(f"✗ 异常: {e}")
        return None

print("=" * 60)
print("测试 stream_open 逻辑")
print("=" * 60)

print(f"\n1. 读取配置:")
print(f"   Config.audio_device = {repr(Config.audio_device)}")

device_id = Config.audio_device

print(f"\n2. 检查类型:")
print(f"   isinstance(device_id, str) = {isinstance(device_id, str)}")
if isinstance(device_id, str):
    print(f"   device_id.lower() = {device_id.lower()}")
    print(f"   device_id.lower() == 'pipewire' = {device_id.lower() == 'pipewire'}")

print(f"\n3. 执行查找:")
if isinstance(device_id, str) and device_id.lower() == 'pipewire':
    device_id = find_pipewire_device()
    if device_id is None:
        print("   [警告] 未找到 pipewire 设备，使用系统默认")

print(f"\n4. 最终 device_id = {device_id}")

if device_id is not None:
    device = sd.query_devices(device_id)
    print(f"   设备名称: {device['name']}")
    print(f"   输入声道: {device['max_input_channels']}")
else:
    device = sd.query_devices(kind='input')
    print(f"   使用 ALSA 默认设备: {device['name']}")

print("=" * 60)
