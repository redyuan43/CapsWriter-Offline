
from util.client_cosmic import console, Cosmic
import numpy as np 
import sounddevice as sd
import asyncio
import sys
import time
from rich import inspect
import threading


def record_callback(indata: np.ndarray, 
                    frames: int,
                    time_info,
                    status: sd.CallbackFlags) -> None:
    if not Cosmic.on:
        return
    asyncio.run_coroutine_threadsafe(
        Cosmic.queue_in.put(
            {'type': 'data',
             'time': time.time(),
             'data': indata.copy(),
             },
        ),
        Cosmic.loop
    )


def find_pipewire_device():
    """自动查找 pipewire 或 default 设备的 ID"""
    try:
        devices = sd.query_devices()
        
        # 优先查找 pipewire
        for i, device in enumerate(devices):
            if device['max_input_channels'] > 0:
                name_lower = device['name'].lower()
                if 'pipewire' in name_lower:
                    return i
        
        # 如果没找到 pipewire，查找 default
        for i, device in enumerate(devices):
            if device['max_input_channels'] > 0:
                name_lower = device['name'].lower()
                if 'default' in name_lower:
                    return i
        
        # 都没找到，返回 None（使用系统默认）
        return None
    except Exception:
        return None


def resolve_audio_device(device_id):
    """Normalize device selection and avoid devices without input channels."""
    # If configured as 'pipewire', try to discover it dynamically
    if isinstance(device_id, str) and device_id.lower() == 'pipewire':
        device_id = find_pipewire_device()
        if device_id is None:
            console.print("[yellow]未找到 pipewire 设备，使用系统默认", end='\n\n')

    # If a numeric device was provided, ensure it has input channels
    if device_id is not None:
        try:
            device = sd.query_devices(device_id)
            if device.get('max_input_channels', 0) < 1:
                console.print(
                    f"[yellow]设备 {device_id} 没有输入声道，改用 pipewire/default",
                    end='\n\n'
                )
                device_id = find_pipewire_device()
        except Exception:
            device_id = None

    return device_id


def stream_close(signum, frame):
    Cosmic.stream.close()

def stream_reopen():
    if not threading.main_thread().is_alive():
        return
    print('重启音频流')

    # 关闭旧流
    Cosmic.stream.close()

    # 重载 PortAudio，更新设备列表
    sd._terminate()
    sd._ffi.dlclose(sd._lib)
    sd._lib = sd._ffi.dlopen(sd._libname)
    sd._initialize()

    # 打开新流
    time.sleep(0.1)
    Cosmic.stream = stream_open()


def stream_open():
    from config import ClientConfig as Config
    
    # 显示录音所用的音频设备
    channels = 1
    device_id = resolve_audio_device(getattr(Config, 'audio_device', None))
    
    try:
        if device_id is None:
            device = sd.query_devices(kind='input')
            console.print(
                f'使用 ALSA 默认音频设备：[italic]{device["name"]}',
                end='\n'
            )
        else:
            device = sd.query_devices(device_id)
            console.print(
                f'使用指定音频设备 (ID={device_id})：[italic]{device["name"]}',
                end='\n'
            )

        channels = min(2, device['max_input_channels'])
        if channels < 1:
            raise sd.PortAudioError("Invalid number of channels")
        console.print(f'声道数：{channels}', end='\n\n')
    except UnicodeDecodeError:
        console.print("由于编码问题，暂时无法获得麦克风设备名字", end='\n\n', style='bright_red')
    except sd.PortAudioError as e:
        console.print(f"音频设备错误: {e}", end='\n\n', style='bright_red')
        console.print("运行 'python ops/tools/list_audio_devices.py' 查看可用设备", end='\n\n')
        input('按回车键退出'); sys.exit()

    stream = sd.InputStream(
        samplerate=48000,
        blocksize=int(0.05 * 48000),  # 0.05 seconds
        device=device_id,
        dtype="float32",
        channels=channels,
        callback=record_callback,
        finished_callback=stream_reopen,
    ); stream.start()

    return stream
