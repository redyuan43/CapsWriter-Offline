#!/usr/bin/env python3
"""
测试配置读取
"""

from config import ClientConfig as Config

print(f"audio_device 的值: {repr(Config.audio_device)}")
print(f"类型: {type(Config.audio_device)}")
print(f"是否为字符串: {isinstance(Config.audio_device, str)}")
if isinstance(Config.audio_device, str):
    print(f"小写后: {Config.audio_device.lower()}")
    print(f"等于 'pipewire': {Config.audio_device.lower() == 'pipewire'}")
