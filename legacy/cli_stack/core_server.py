import os
import sys
import asyncio
from multiprocessing import Process, Manager
from pathlib import Path
from platform import system
from queue import Empty

import websockets
from config import ServerConfig as Config
from legacy.runtime.server_runtime import Cosmic, console, init_recognizer, ws_recv, ws_send
from legacy.runtime.system import check_model, empty_current_working_set

BASE_DIR = str(Path(__file__).resolve().parents[2]); os.chdir(BASE_DIR)    # 确保 os.getcwd() 位置正确，用相对路径加载模型
INIT_TIMEOUT_SECONDS = 120

async def main():

    # 检查模型文件
    check_model()

    console.line(2)
    console.rule('[bold #d55252]CapsWriter Offline Server'); console.line()
    console.print(f'项目地址：[cyan underline]https://github.com/HaujetZhao/CapsWriter-Offline', end='\n\n')
    console.print(f'当前基文件夹：[cyan underline]{BASE_DIR}', end='\n\n')
    console.print(f'绑定的服务地址：[cyan underline]{Config.addr}:{Config.port}', end='\n\n')

    # 跨进程列表，用于保存 socket 的 id，用于让识别进程查看连接是否中断
    Cosmic.sockets_id = Manager().list()

    # 负责识别的子进程
    recognize_process = Process(target=init_recognizer,
                                args=(Cosmic.queue_in,
                                      Cosmic.queue_out,
                                      Cosmic.sockets_id),
                                daemon=True)
    recognize_process.start()
    try:
        init_message = Cosmic.queue_out.get(timeout=INIT_TIMEOUT_SECONDS)
    except Empty:
        if recognize_process.is_alive():
            recognize_process.terminate()
            raise RuntimeError(f'识别进程初始化超时（>{INIT_TIMEOUT_SECONDS}s）')
        raise RuntimeError('识别进程在初始化期间异常退出')

    if init_message is True:
        init_ok = True
        init_error = ''
        gpu_name = ''
    elif isinstance(init_message, dict) and init_message.get('type') == 'init':
        init_ok = bool(init_message.get('ok'))
        init_error = str(init_message.get('error', ''))
        gpu_name = str(init_message.get('gpu_name', ''))
    else:
        if recognize_process.is_alive():
            recognize_process.terminate()
        raise RuntimeError(f'识别进程返回了未知初始化消息: {init_message!r}')

    if not init_ok:
        if recognize_process.is_alive():
            recognize_process.terminate()
        raise RuntimeError(f'识别进程初始化失败: {init_error}')

    if gpu_name:
        console.print(f'识别 GPU：[cyan underline]{gpu_name}', end='\n\n')
    console.rule('[green3]开始服务')
    console.line()

    # 清空物理内存工作集
    if system() == 'Windows':
        empty_current_working_set()

    # 负责接收客户端数据的 coroutine
    recv = websockets.serve(ws_recv,
                            Config.addr,
                            Config.port,
                            subprotocols=["binary"],
                            max_size=None)

    # 负责发送结果的 coroutine
    send = ws_send()
    await asyncio.gather(recv, send)


def init():
    try:
        asyncio.run(main())
    except KeyboardInterrupt:           # Ctrl-C 停止
        console.print('\n再见！')
    except OSError as e:                # 端口占用
        console.print(f'出错了：{e}', style='bright_red'); console.input('...')
    except Exception as e:
        print(e)
    finally:
        Cosmic.queue_out.put(None)
        sys.exit(0)
        # os._exit(0)
     
        
if __name__ == "__main__":
    init()
