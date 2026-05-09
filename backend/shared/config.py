import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]


# 服务端配置
class ServerConfig:
    addr = '127.0.0.1'
    port = '8011'  # 旧版兼容端口配置；当前主后端使用 HTTP_API_PORT，默认 8001

    format_num = True  # 输出时是否将中文数字转为阿拉伯数字
    format_punc = True  # 输出时是否启用标点符号引擎
    format_spell = True  # 输出时是否调整中英之间的空格
    cjk_latin_spacing = os.getenv('ASR_CJK_LATIN_SPACING', 'compact').strip().lower()  # compact | spaced
    output_chinese_script = os.getenv('ASR_OUTPUT_CHINESE_SCRIPT', 'simplified').strip().lower()  # simplified | traditional | preserve


# ASR 引擎配置
class ASRConfig:
    enabled = os.getenv('ASR_ENABLED', '1').strip().lower() not in ('0', 'false', 'no', 'off')
    engine = 'qwen3'  # 'paraformer' 或 'qwen3'
    remote_enabled = os.getenv('ASR_REMOTE_ENABLED', '0').strip().lower() in ('1', 'true', 'yes', 'on')
    remote_fallback_to_local = os.getenv('ASR_REMOTE_FALLBACK_TO_LOCAL', '1').strip().lower() in ('1', 'true', 'yes', 'on')
    remote_base_url = os.getenv(
        'ASR_REMOTE_BASE_URL',
        f"http://127.0.0.1:{os.getenv('ASR_REMOTE_TUNNEL_PORT', '18001')}",
    ).strip().rstrip('/')
    remote_timeout_sec = float(os.getenv('ASR_REMOTE_TIMEOUT_SEC', '120'))

    # Qwen3-ASR 配置
    qwen_model = os.getenv('QWEN_ASR_MODEL', str(BASE_DIR / 'models' / 'Qwen3-ASR-1.7B'))  # 本地模型路径
    qwen_device = os.getenv('ASR_DEVICE', os.getenv('QWEN_ASR_DEVICE', 'cuda'))  # 'cuda'、'cuda:1'、'rocm'、'rocm:0' 或 'cpu'
    require_accel = os.getenv('ASR_REQUIRE_ACCEL', '0').strip().lower() in ('1', 'true', 'yes', 'on')
    qwen_language = None                  # 语言：Chinese, English, Cantonese 等，None 表示自动检测
    idle_timeout_sec = int(os.getenv('ASR_IDLE_TIMEOUT_SEC', '900'))


class TranslateConfig:
    enabled = os.getenv('TRANSLATE_ENABLED', '1').strip().lower() not in ('0', 'false', 'no', 'off')
    ollama_base_url = os.getenv('OLLAMA_BASE_URL', 'http://127.0.0.1:11434')
    ollama_model = os.getenv('OLLAMA_TRANSLATE_MODEL', 'qwen2.5:0.5b')
    ollama_timeout = float(os.getenv('OLLAMA_TIMEOUT', '30'))
    default_target = os.getenv('TRANSLATE_DEFAULT_TARGET', 'zh')
    idle_timeout_sec = int(os.getenv('TRANSLATE_IDLE_TIMEOUT_SEC', '900'))
    ollama_keep_alive = os.getenv('OLLAMA_KEEP_ALIVE', f'{idle_timeout_sec}s')
    warm_on_load = os.getenv('TRANSLATE_WARM_ON_LOAD', '0').strip().lower() in ('1', 'true', 'yes', 'on')


class TrainingDataConfig:
    enabled = os.getenv('CAPS_TRAINING_DATA_ENABLED', '1').strip().lower() not in ('0', 'false', 'no', 'off')
    output_dir = Path(os.getenv('CAPS_TRAINING_DATA_DIR', str(BASE_DIR / 'training_data'))).expanduser()
    audio_name_len = int(os.getenv('CAPS_TRAINING_AUDIO_NAME_LEN', '20'))


class HotwordConfig:
    context_enabled = os.getenv('CAPS_HOTWORD_CONTEXT_ENABLED', '1').strip().lower() not in ('0', 'false', 'no', 'off')
    postprocess_enabled = os.getenv('CAPS_HOTWORD_POSTPROCESS_ENABLED', '1').strip().lower() not in ('0', 'false', 'no', 'off')
    context_max_chars = int(os.getenv('CAPS_HOTWORD_CONTEXT_MAX_CHARS', '600'))
    hotword_file_zh = Path(os.getenv('CAPS_HOTWORD_FILE_ZH', str(BASE_DIR / 'hot-zh.txt'))).expanduser()
    hotword_file_en = Path(os.getenv('CAPS_HOTWORD_FILE_EN', str(BASE_DIR / 'hot-en.txt'))).expanduser()
    hotword_file_rule = Path(os.getenv('CAPS_HOTWORD_FILE_RULE', str(BASE_DIR / 'hot-rule.txt'))).expanduser()


class TTSConfig:
    enabled = os.getenv('TTS_ENABLED', os.getenv('ENABLE_TTS', '1')).strip().lower() not in ('0', 'false', 'no', 'off')
    provider = os.getenv('TTS_PROVIDER', 'qwen_tts').strip().lower()
    # 用户要求的 modelscope 安装目标（无后缀），默认会优先尝试该 ID。
    modelscope_id = os.getenv('TTS_MODELSCOPE_ID', 'Qwen/Qwen3-TTS-12Hz-0.6B')
    # 推理使用的模型目录固定在根目录 models 下
    local_model_dir = str(BASE_DIR / 'models' / 'Qwen3-TTS-12Hz-0.6B')
    device = os.getenv('TTS_DEVICE', 'cuda')
    cuda_dtype = os.getenv('TTS_CUDA_DTYPE', 'auto')
    load_in_4bit = os.getenv('TTS_LOAD_IN_4BIT', '0').strip() in ('1', 'true', 'True', 'yes', 'on')
    quant_backend = os.getenv('TTS_QUANT_BACKEND', 'bitsandbytes')
    default_speaker = os.getenv('TTS_DEFAULT_SPEAKER', 'Vivian')
    default_instruction = os.getenv('TTS_DEFAULT_INSTRUCTION', '')
    sample_rate = int(os.getenv('TTS_SAMPLE_RATE', '24000'))
    max_text_len = int(os.getenv('TTS_MAX_TEXT_LEN', '300'))
    # 低延迟推理参数（可按需调优）
    gen_do_sample = os.getenv('TTS_GEN_DO_SAMPLE', '0').strip() in ('1', 'true', 'True', 'yes', 'on')
    gen_max_new_tokens = int(os.getenv('TTS_GEN_MAX_NEW_TOKENS', '768'))
    gen_temperature = float(os.getenv('TTS_GEN_TEMPERATURE', '0.8'))
    gen_top_p = float(os.getenv('TTS_GEN_TOP_P', '1.0'))
    api_host = os.getenv('TTS_API_HOST', '127.0.0.1')
    # 长文本分句播报参数
    chunk_max_chars = int(os.getenv('TTS_CHUNK_MAX_CHARS', '120'))
    chunk_min_chars = int(os.getenv('TTS_CHUNK_MIN_CHARS', '30'))
    plan_max_text_len = int(os.getenv('TTS_PLAN_MAX_TEXT_LEN', '4000'))
    plan_max_segments = int(os.getenv('TTS_PLAN_MAX_SEGMENTS', '120'))
    idle_timeout_sec = int(os.getenv('TTS_IDLE_TIMEOUT_SEC', '900'))
    warmup_text = os.getenv('TTS_WARMUP_TEXT', '你好，欢迎使用 CapsWriter。').strip()
    remote_activate_url = os.getenv('TTS_REMOTE_ACTIVATE_URL', '').strip()
    remote_activate_timeout_sec = float(os.getenv('TTS_REMOTE_ACTIVATE_TIMEOUT_SEC', '10'))
    remote_ready_timeout_sec = float(os.getenv('TTS_REMOTE_READY_TIMEOUT_SEC', '45'))
    remote_activate_token = os.getenv('TTS_REMOTE_ACTIVATE_TOKEN', '').strip()
    remote_activate_cooldown_sec = float(os.getenv('TTS_REMOTE_ACTIVATE_COOLDOWN_SEC', '5'))


# 客户端配置
class ClientConfig:
    backend_url = os.getenv('CAPS_HTTP_BACKEND_URL', os.getenv('BACKEND_URL', 'http://127.0.0.1:8001'))
    http_timeout = float(os.getenv('CAPS_HTTP_TIMEOUT_SEC', '60'))
    api_mode = os.getenv('CAPS_API_MODE', 'optimize').strip().lower()
    api_mode_cycle = [item.strip().lower() for item in os.getenv('CAPS_API_MODE_CYCLE', 'optimize,transcribe,translate').split(',') if item.strip()]
    mode_hotkey = os.getenv('CAPS_MODE_HOTKEY', 'alt+windows')
    use_stream_api = os.getenv('CAPS_USE_STREAM_API', '1').strip().lower() in ('1', 'true', 'yes', 'on')
    translate_target_default = os.getenv('CAPS_TRANSLATE_TARGET_DEFAULT', 'zh')
    auto_optimize_mode = os.getenv('CAPS_AUTO_OPTIMIZE_MODE', 'optimize')
    voice_cmd_translate_zh = ['翻译中文', '翻譯成中文']
    voice_cmd_translate_en = ['翻译英文', '翻譯成英文']
    voice_cmd_translate_off = ['關閉翻譯', '取消翻译', '退出翻譯', '停止翻译']

    addr = '127.0.0.1'          # 旧版兼容地址，当前命令行客户端优先使用 backend_url
    port = '8011'               # 旧版兼容端口，当前命令行客户端优先使用 backend_url

    shortcut     = 'caps lock'  # 控制录音的快捷键，默认是 CapsLock
    hold_mode    = True         # 长按模式，按下录音，松开停止，像对讲机一样用。
                                # 改为 False，则关闭长按模式，也就是单击模式
                                #       即：单击录音，再次单击停止
                                #       且：长按会执行原本的单击功能
    suppress     = False        # 是否阻塞按键事件（让其它程序收不到这个按键消息）
    restore_key  = True         # 录音完成，松开按键后，是否自动再按一遍，以恢复 CapsLock 或 Shift 等按键之前的状态
    threshold    = 0.3          # 按下快捷键后，触发语音识别的时间阈值
    hold_delay   = 1            # 松开按键后，延迟停止录音的时间（秒），解决释放太快导致录音不完整的问题
    paste        = True         # 是否以写入剪切板然后模拟 Ctrl-V 粘贴的方式输出结果
    restore_clip = True         # 模拟粘贴后是否恢复剪贴板

    save_audio = True           # 是否保存录音文件
    audio_name_len = 20         # 将录音识别结果的前多少个字存储到录音文件名中，建议不要超过200

    trash_punc = '，。,.？！?! \n\r\t' # 识别结果要消除的末尾标点

    hot_zh = True               # 是否启用中文热词替换，中文热词存储在 hot_zh.txt 文件里
    多音字 = True                  # True 表示多音字匹配
    声调  = False                 # False 表示忽略声调区别，这样「黄章」就能匹配「慌张」

    hot_en   = True             # 是否启用英文热词替换，英文热词存储在 hot_en.txt 文件里
    hot_rule = True             # 是否启用自定义规则替换，自定义规则存储在 hot_rule.txt 文件里
    hot_kwd  = True             # 是否启用关键词日记功能，自定义关键词存储在 keyword.txt 文件里

    mic_seg_duration = 15           # 麦克风听写时分段长度：15秒
    mic_seg_overlap = 2             # 麦克风听写时分段重叠：2秒

    file_seg_duration = 25           # 转录文件时分段长度
    file_seg_overlap = 2             # 转录文件时分段重叠


class ModelPaths:
    model_dir = BASE_DIR / 'models'
    qwen_model_dir = BASE_DIR / 'models' / 'Qwen3-ASR-1.7B'
    qwen_tts_model_dir = BASE_DIR / 'models' / 'Qwen3-TTS-12Hz-0.6B'
    ollama_model_dir = BASE_DIR / 'models' / 'ollama'  # Ollama 模型存储路径
