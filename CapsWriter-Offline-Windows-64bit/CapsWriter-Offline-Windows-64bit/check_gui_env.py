#!/usr/bin/env python3
# coding: utf-8

"""
CapsWriter-Offline GUI版本依赖检查和安装脚本
适用于Windows系统
"""

import sys
import subprocess
import importlib
import os

def check_python_version():
    """检查Python版本"""
    print("🔍 检查Python版本...")
    if sys.version_info < (3, 8):
        print(f"❌ Python版本过低: {sys.version}")
        print("需要Python 3.8或更高版本")
        print("请到 https://www.python.org/downloads/ 下载最新版本")
        return False
    print(f"✅ Python版本: {sys.version.split()[0]}")
    return True

def install_package(package):
    """安装Python包"""
    print(f"📦 安装 {package}...")
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", package])
        print(f"✅ {package} 安装成功")
        return True
    except subprocess.CalledProcessError:
        print(f"❌ {package} 安装失败")
        return False

def check_and_install_packages():
    """检查并安装必要的包"""
    required_packages = {
        'numpy': 'numpy',
        'PIL': 'Pillow', 
        'keyboard': 'keyboard',
        'websockets': 'websockets',
        'rich': 'rich',
        'watchdog': 'watchdog',
        'sounddevice': 'sounddevice',
        'pydub': 'pydub'
    }
    
    missing_packages = []
    
    print("🔍 检查依赖包...")
    for module_name, package_name in required_packages.items():
        try:
            importlib.import_module(module_name)
            print(f"✅ {module_name} 已安装")
        except ImportError:
            print(f"❌ {module_name} 未安装")
            missing_packages.append(package_name)
    
    if missing_packages:
        print(f"\n📦 需要安装 {len(missing_packages)} 个包...")
        for package in missing_packages:
            if not install_package(package):
                return False
    
    print("✅ 所有依赖包检查完成")
    return True

def check_tkinter():
    """检查tkinter是否可用"""
    print("🔍 检查GUI库...")
    try:
        import tkinter
        print("✅ tkinter 可用")
        return True
    except ImportError:
        print("❌ tkinter 不可用")
        print("tkinter是Python标准库的一部分，如果缺失请重新安装Python")
        return False

def check_audio_system():
    """检查音频系统"""
    print("🔍 检查音频系统...")
    try:
        import sounddevice as sd
        devices = sd.query_devices()
        input_devices = [d for d in devices if d['max_input_channels'] > 0]
        if input_devices:
            print(f"✅ 检测到 {len(input_devices)} 个音频输入设备")
            return True
        else:
            print("⚠️  未检测到音频输入设备")
            print("请检查麦克风是否正确连接")
            return False
    except Exception as e:
        print(f"❌ 音频系统检查失败: {e}")
        return False

def check_server_connection():
    """检查服务器连接"""
    print("🔍 检查服务器连接...")
    try:
        import socket
        s = socket.socket()
        s.settimeout(2)
        s.connect(('127.0.0.1', 6016))
        s.close()
        print("✅ 服务器连接正常")
        return True
    except Exception:
        print("⚠️  服务器未启动 (这是正常的，服务器需要单独启动)")
        return True  # 这不是错误

def main():
    """主函数"""
    print("=" * 50)
    print("    CapsWriter-Offline GUI 环境检查工具")
    print("=" * 50)
    print()
    
    success = True
    
    # 检查Python版本
    if not check_python_version():
        success = False
    print()
    
    # 检查tkinter
    if not check_tkinter():
        success = False
    print()
    
    # 检查并安装依赖包
    if not check_and_install_packages():
        success = False
    print()
    
    # 检查音频系统
    if not check_audio_system():
        success = False
    print()
    
    # 检查服务器连接
    check_server_connection()
    print()
    
    if success:
        print("🎉 环境检查完成，GUI可以正常运行！")
        print()
        print("💡 使用方法:")
        print("   1. 启动服务器: python core_server.py")
        print("   2. 启动GUI: python gui_client_windows.py")
        print("   或直接双击: start_gui.bat")
        print()
        
        # 询问是否立即启动GUI
        try:
            choice = input("是否现在启动GUI? (y/n): ").lower()
            if choice in ['y', 'yes', '是']:
                print("🚀 启动GUI...")
                os.system("python gui_client_windows.py")
        except KeyboardInterrupt:
            print("\n程序退出")
    else:
        print("❌ 环境检查失败，请解决上述问题后重试")
        print()
        print("常见解决方案:")
        print("• 升级Python到3.8+版本")
        print("• 运行: pip install --upgrade pip")
        print("• 检查网络连接后重新安装依赖包")
    
    input("\n按回车键退出...")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n程序被用户中断")
    except Exception as e:
        print(f"\n❌ 检查过程中出现错误: {e}")
        input("按回车键退出...")