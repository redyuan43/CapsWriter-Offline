#!/usr/bin/env python3
"""
调试音频设备查找
"""

import sounddevice as sd

def find_pipewire_device():
    """自动查找 pipewire 或 default 设备的 ID"""
    try:
        devices = sd.query_devices()
        
        print("=" * 60)
        print("调试：扫描所有输入设备")
        print("=" * 60)
        
        # 优先查找 pipewire
        for i, device in enumerate(devices):
            if device['max_input_channels'] > 0:
                name_lower = device['name'].lower()
                print(f"设备 {i}: '{device['name']}'")
                print(f"  小写: '{name_lower}'")
                print(f"  包含 'pipewire': {'pipewire' in name_lower}")
                print()
                
                if 'pipewire' in name_lower:
                    print(f"✓ 找到 pipewire 设备: ID={i}")
                    return i
        
        print("-" * 60)
        print("未找到 'pipewire'，查找 'default'")
        print("-" * 60)
        
        # 如果没找到 pipewire，查找 default
        for i, device in enumerate(devices):
            if device['max_input_channels'] > 0:
                name_lower = device['name'].lower()
                if 'default' in name_lower:
                    print(f"✓ 找到 default 设备: ID={i}")
                    return i
        
        # 都没找到，返回 None（使用系统默认）
        print("✗ 未找到任何匹配设备")
        return None
    except Exception as e:
        print(f"✗ 错误: {e}")
        return None


if __name__ == "__main__":
    result = find_pipewire_device()
    print()
    print("=" * 60)
    if result is not None:
        print(f"最终结果: 使用设备 ID {result}")
        device_info = sd.query_devices(result)
        print(f"设备名称: {device_info['name']}")
    else:
        print("最终结果: 使用系统默认 (None)")
    print("=" * 60)
