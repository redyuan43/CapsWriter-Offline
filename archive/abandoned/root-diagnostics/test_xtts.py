from TTS.api import TTS
import os
import soundfile as sf
import torch

# Init TTS
# This will download the model automatically if it doesn't exist in the default path
# We can also point it to a local path if downloaded manually, but the API handles the Hub download automatically.
tts = TTS("tts_models/multilingual/multi-dataset/xtts_v2").to("cuda" if torch.cuda.is_available() else "cpu")

# Set Chinese text and output path
text_cn = "你好，我是由 Coqui XTTS 模型合成的中文语音，很高兴认识你。"
output_path = "output_xtts.wav"

# XTTS requires a speaker reference audio to clone the voice.
# We will use the existing output audio from the previous step as a reference, or any other short wav file.
ref_audio_path = "models/output/test_input_001.wav"

if not os.path.exists(ref_audio_path):
    print(f"Error: Reference audio not found at {ref_audio_path}. Please provide a valid reference audio file.")
    exit(1)

print(f"Synthesizing XTTS audio using reference: {ref_audio_path}")

# Run XTTS inference
tts.tts_to_file(
    text=text_cn,
    speaker_wav=ref_audio_path,
    language="zh-cn",
    file_path=output_path
)

print("Audio saved successfully, playing back...")
os.system(f"ffplay -nodisp -autoexit {output_path}")
