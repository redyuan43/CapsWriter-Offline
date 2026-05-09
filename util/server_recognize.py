import re
import time

import numpy as np 

from util.server_cosmic import console
from config import ServerConfig as Config
from util.server_classes import Task, Result
from util.text_normalizer import cleanup_asr_token_text, merge_asr_tokens, normalize_asr_text
from rich import inspect


results = {}


PUNC_ANY = '，。！？；,.!?;:：'
PUNC_END = '。！？.!?'


def _has_cjk(text: str) -> bool:
    return bool(re.search(r'[\u4e00-\u9fff]', text))


def _punctuate_by_pause(text: str, tokens: list, timestamps: list) -> str:
    """当没有外部标点模型时，按停顿时长补全基础标点。"""
    if not text or not tokens or not timestamps:
        return text
    if len(tokens) != len(timestamps):
        return text
    if not _has_cjk(text):
        return text

    comma_pause = float(getattr(Config, 'punc_pause_comma', 0.45))
    period_pause = float(getattr(Config, 'punc_pause_period', 0.90))

    out = []
    for i, token in enumerate(tokens):
        out.append(token)
        if i >= len(tokens) - 1:
            continue
        gap = timestamps[i + 1] - timestamps[i]
        if gap >= period_pause:
            if token and token[-1] not in PUNC_ANY:
                out.append('。')
        elif gap >= comma_pause:
            if token and token[-1] not in PUNC_ANY:
                out.append('，')

    merged = ''.join(out)
    if merged and merged[-1] not in PUNC_END:
        merged += '。'
    return merged


def format_text(text, punc_model, tokens=None, timestamps=None):
    text = cleanup_asr_token_text(text)
    if Config.format_punc and text:
        if punc_model:
            text = punc_model(text)[0]  # 加标点（外部模型）
        else:
            text = _punctuate_by_pause(text, tokens or [], timestamps or [])  # 回退方案
    return normalize_asr_text(text)


def recognize(recognizer, punc_model, task: Task):

    # inspect({key:value for key, value in task.__dict__.items() if not key.startswith('_') and key != 'data'})
    # todo 清空遗存的任务结果

    # 确保结果容器存在
    if task.task_id not in results:
        results[task.task_id] = Result(task.task_id, task.socket_id, task.source)

    # 取出结果容器
    result = results[task.task_id]

    # 片段预处理
    samples = np.frombuffer(task.data, dtype=np.float32)
    duration = len(samples) / task.samplerate
    result.duration += duration - task.overlap
    if task.is_final:
        result.duration += task.overlap

    # 识别片段
    stream = recognizer.create_stream()
    stream.accept_waveform(task.samplerate, samples)
    try:
        recognizer.decode_stream(stream)
    except Exception as e:
        # 空片段或模型临时异常时，不要中断后续识别任务
        console.print(f'[yellow]识别跳过: {type(e).__name__}: {e}')
        result.time_start = task.time_start
        result.time_submit = task.time_submit
        result.time_complete = time.time()
        result.text = ''
        if task.is_final:
            result = results.pop(task.task_id, result)
            result.is_final = True
        return result

    # 记录识别时间
    result.time_start = task.time_start
    result.time_submit = task.time_submit
    result.time_complete = time.time()

    # 先粗去重，依据：字级时间戳
    m = n = len(stream.result.timestamps)
    for i, timestamp in enumerate(stream.result.timestamps, start=0):
        if timestamp > task.overlap / 2: 
            m = i
            break
    for i, timestamp in enumerate(stream.result.timestamps, start=1):
        n = i
        if timestamp > duration - task.overlap / 2:
            break
    if not result.timestamps:
        m = 0
    if task.is_final:
        n = len(stream.result.timestamps)

    # 再细去重，依据：在端点是否有重复的字
    if result.tokens and result.tokens[-2:] == stream.result.tokens[m:n][:2]:
        m += 2
    elif result.tokens and result.tokens[-1:] == stream.result.tokens[m:n][:1]:
        m += 1

    # 最后与先前的结果合并
    result.timestamps += [t + task.offset for t in stream.result.timestamps[m:n]]
    result.tokens += [token for token in stream.result.tokens[m:n]]

    # token 合并为文本
    text = merge_asr_tokens(result.tokens)

    result.text = text

    if not task.is_final:
        return result

    # 调整文本格式
    result.text = format_text(text, punc_model, result.tokens, result.timestamps)

    # 若最后一个片段完成识别，从字典摘取任务
    result = results.pop(task.task_id)
    result.is_final = True

    return result
