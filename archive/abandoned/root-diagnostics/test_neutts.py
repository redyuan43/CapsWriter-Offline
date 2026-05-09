from neutts import NeuTTS
import soundfile as sf
import os

tts = NeuTTS(
    backbone_repo="./models/neuphonic/neutts-air-q4-gguf/neutts-air-Q4_0.gguf",  # 本地下载的 GGUF 文件路径
    backbone_device="cuda",  # 使用 GPU
    codec_repo="neuphonic/neucodec", # 会自动从 HuggingFace 下载
    codec_device="cuda",
    language="en-us" # 使用英文
)

# 使用默认方式合成 (不需要参考音频)
input_text = "Hello, this is a default voice test for NeuTTS Air."

# 由于模型 API 强制要求 `ref_codes` 和 `ref_text`，我们传一段很短的静音/空白作为 reference
import torch

# 16kHz的静音，长度为 0.5 秒 (16000 * 0.5 = 8000 个采样点)
dummy_wav = torch.zeros((1, 1, 8000), dtype=torch.float32)

with torch.no_grad():
    ref_codes = tts.codec.encode_code(audio_or_path=dummy_wav).squeeze(0).squeeze(0)

wav = tts.infer(text=input_text, ref_codes=ref_codes, ref_text=" ")  # 合成音频
sf.write("output.wav", wav, 24000)  # 保存为 24kHz WAV
print("Audio saved successfully, playing back...")

os.system("ffplay -nodisp -autoexit output.wav")
