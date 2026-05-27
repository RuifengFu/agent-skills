#!/usr/bin/env python3
"""
B站音频转文本 - 使用 faster-whisper
用法: python transcribe.py <音频文件> [输出文件]
"""
import sys
import os
import json

def transcribe(audio_path, output_path=None):
    from faster_whisper import WhisperModel
    
    # M4 Mac: 用 CPU + int8，速度快且省内存
    # medium 模型约 1.5GB，large-v3 约 3GB，medium 对中英文效果已经很好
    model_size = os.environ.get("WHISPER_MODEL", "medium")
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    
    segments, info = model.transcribe(
        audio_path,
        language=None,  # 自动检测，B站中英混杂多
        vad_filter=True,  # 过滤静音段
        vad_parameters=dict(min_silence_duration_ms=500),
    )
    
    print(f"检测到语言: {info.language} (概率: {info.language_probability:.2f})")
    
    # 流式写入：每处理一个 segment 立即写磁盘，避免长时间看不到输出
    if output_path:
        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        out_file = output_path
    else:
        base = os.path.splitext(audio_path)[0]
        out_file = base + ".txt"
    
    with open(out_file, "w", encoding="utf-8") as f:
        for segment in segments:
            timestamp = f"[{format_time(segment.start)} -> {format_time(segment.end)}]"
            line = f"{timestamp} {segment.text.strip()}"
            f.write(line + "\n")
            f.flush()
            print(line)
    
    print(f"\n已保存到: {out_file}")

def format_time(seconds):
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python transcribe.py <音频文件> [输出文件]")
        sys.exit(1)
    
    audio = sys.argv[1]
    output = sys.argv[2] if len(sys.argv) > 2 else None
    transcribe(audio, output)
