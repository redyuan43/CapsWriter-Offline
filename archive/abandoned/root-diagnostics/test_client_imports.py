#!/usr/bin/env python3
"""
测试客户端所有导入是否正常
"""

import sys

print("测试客户端导入...")
print("-" * 50)

modules_to_test = [
    ("websockets", "WebSocket 通信"),
    ("typer", "命令行工具"),
    ("colorama", "终端颜色"),
    ("keyboard", "键盘监听"),
    ("sounddevice", "音频录制"),
    ("numpy", "数值计算"),
    ("rich", "终端美化"),
    ("pyclip", "剪贴板"),
    ("watchdog", "文件监控"),
    ("pynput", "输入控制"),
    ("pypinyin", "拼音转换"),
    ("ffmpeg", "FFmpeg 工具"),
    ("srt", "字幕处理"),
    ("markdown_it", "Markdown 解析"),
]

failed = []
for module_name, description in modules_to_test:
    try:
        __import__(module_name)
        print(f"✓ {module_name:20s} - {description}")
    except ImportError as e:
        print(f"✗ {module_name:20s} - {description} - 缺失!")
        failed.append((module_name, str(e)))

print("-" * 50)

if failed:
    print(f"\n❌ 有 {len(failed)} 个模块缺失:")
    for module, error in failed:
        print(f"  - {module}: {error}")
    sys.exit(1)
else:
    print("\n✓ 所有客户端依赖已安装！")
    sys.exit(0)
