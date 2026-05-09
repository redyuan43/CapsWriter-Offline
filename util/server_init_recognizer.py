import time
from multiprocessing import Queue
import signal
from platform import system
from config import ASRConfig
from util.server_cosmic import console
from util.server_recognize import recognize
from util.empty_working_set import empty_current_working_set



def disable_jieba_debug():
    import jieba
    import logging
    jieba.setLogLevel(logging.INFO)


def _notify_init(queue_out: Queue, ok: bool, error: str = "", gpu_name: str = ""):
    queue_out.put({
        "type": "init",
        "ok": ok,
        "error": error,
        "gpu_name": gpu_name,
    })


def init_recognizer(queue_in: Queue, queue_out: Queue, sockets_id):

    signal.signal(signal.SIGINT, lambda signum, frame: exit())

    # 导入模块
    try:
        with console.status("载入模块中…", spinner="bouncingBall", spinner_style="yellow"):
            disable_jieba_debug()
    except Exception as e:
        error = f'{type(e).__name__}: {e}'
        console.print(f'[red]模块加载失败: {error}', end='\n\n')
        _notify_init(queue_out, ok=False, error=error)
        return
    console.print('[green4]模块加载完成', end='\n\n')

    # 载入语音模型
    console.print('[yellow]语音模型载入中', end='\r'); t1 = time.time()
    try:
        from util.qwen_asr_adapter import create_qwen3_recognizer
        recognizer = create_qwen3_recognizer(
            model_name=ASRConfig.qwen_model,
            device=ASRConfig.qwen_device,
            language=ASRConfig.qwen_language,
        )
    except Exception as e:
        error = f'{type(e).__name__}: {e}'
        console.print(f'[red]Qwen3-ASR 模型加载失败: {error}', end='\n\n')
        _notify_init(queue_out, ok=False, error=error)
        return

    gpu_name = getattr(recognizer, "gpu_name", "")
    attn_impl = getattr(recognizer, "attn_impl", "default")
    actual_device = getattr(recognizer, "actual_device", "unknown")
    cuda_fallback = bool(getattr(recognizer, "cuda_fallback", False))
    console.print(f'[green4]Qwen3-ASR 模型载入完成 ({ASRConfig.qwen_model})', end='\n')
    if str(actual_device).startswith('cuda'):
        device_label = f'CUDA ({gpu_name or actual_device})'
    else:
        suffix = '（CUDA 请求已回退）' if cuda_fallback else ''
        device_label = f'{actual_device}{suffix}'
    console.print(f'[green4]推理设备：{device_label}', end='\n\n')
    console.print(f'[green4]注意力实现：{attn_impl}', end='\n\n')

    # 标点模型（暂不支持，Qwen ASR 自带标点）
    punc_model = None

    console.print(f'模型加载耗时 {time.time() - t1 :.2f}s', end='\n\n')

    # 清空物理内存工作集
    if system() == 'Windows':
        empty_current_working_set()

    _notify_init(queue_out, ok=True, gpu_name=gpu_name or actual_device)  # 通知主进程加载完了

    while True:
        # 从队列中获取任务消息
        # 阻塞最多1秒，便于中断退出
        try:
            task = queue_in.get(timeout=1)       
        except:
            continue

        if task.socket_id not in sockets_id:    # 检查任务所属的连接是否存活
            continue

        try:
            result = recognize(recognizer, punc_model, task)   # 执行识别
            queue_out.put(result)      # 返回结果
        except Exception as e:
            console.print(f'[red]识别任务失败: {type(e).__name__}: {e}')
