#!/usr/bin/env python3
"""
检查当前 PipeWire 音频设备状态
"""

import subprocess
import json

print("=" * 70)
print("🎙️  PipeWire 音频输入设备检查")
print("=" * 70)
print()

# 获取所有 PipeWire 设备
try:
    result = subprocess.run(
        ['pw-cli', 'list-objects', 'Node'],
        capture_output=True,
        text=True
    )
    
    output = result.stdout
    
    # 查找音频源设备
    print("📋 可用的音频输入设备 (Audio/Source):")
    print("-" * 70)
    
    lines = output.split('\n')
    current_node = {}
    in_audio_source = False
    
    for line in lines:
        if 'id' in line and 'type PipeWire:Interface:Node' in line:
            # 新节点开始
            if current_node.get('media.class') == 'Audio/Source':
                name = current_node.get('node.name', 'Unknown')
                desc = current_node.get('node.description', 'Unknown')
                print(f"  ✓ {desc}")
                print(f"    节点名: {name}")
                if 'bluez' in name.lower() or 'tws' in desc.lower():
                    print(f"    ⭐ 这是你的蓝牙设备！")
                print()
            current_node = {}
            
        elif 'node.name' in line:
            current_node['node.name'] = line.split('=')[1].strip().strip('"')
        elif 'node.description' in line:
            current_node['node.description'] = line.split('=')[1].strip().strip('"')
        elif 'media.class' in line:
            current_node['media.class'] = line.split('=')[1].strip().strip('"')
    
    # 检查最后一个节点
    if current_node.get('media.class') == 'Audio/Source':
        name = current_node.get('node.name', 'Unknown')
        desc = current_node.get('node.description', 'Unknown')
        print(f"  ✓ {desc}")
        print(f"    节点名: {name}")
        if 'bluez' in name.lower() or 'tws' in desc.lower():
            print(f"    ⭐ 这是你的蓝牙设备！")
        print()
    
except FileNotFoundError:
    print("❌ 未找到 pw-cli 命令")
    print("   PipeWire 可能未安装或未在 PATH 中")
    
except Exception as e:
    print(f"❌ 错误: {e}")

print("=" * 70)
print()
print("💡 重要说明：")
print()
print("sounddevice (Python 库) 使用的是 ALSA 层，它看到的是：")
print("  • 设备 6 (pipewire) - PipeWire 虚拟设备")
print("  • 设备 7 (default) - 系统默认设备")
print()
print("你的蓝牙 TWS 设备在 PipeWire 层管理，不会直接显示在 ALSA 列表中。")
print()
print("✅ 解决方案：")
print("  1. 在系统设置中选择 'Handsfree - TWS' 作为输入设备")
print("  2. 在 config.py 中设置：audio_device = 6  (或 None)")
print("  3. PipeWire 会自动路由音频到你选择的 TWS 设备")
print()
print("=" * 70)
