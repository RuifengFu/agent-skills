#!/usr/bin/env python3
"""
解析 B 站字幕文件为纯文本
支持: .json3 (B站AI字幕), .srt, .vtt, .ass
用法: python parse_subtitle.py <字幕文件> [输出文件]
"""
import sys
import os
import re
import json

def parse_json3(path):
    """解析 B 站 JSON3 格式字幕"""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    lines = []
    for body in data.get("body", []):
        content = body.get("content", "").strip()
        if content:
            start = body.get("from", 0)
            end = body.get("to", 0)
            lines.append(f"[{format_time(start)} -> {format_time(end)}] {content}")
    return "\n".join(lines)

def parse_srt(path):
    """解析 SRT 字幕"""
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()
    
    lines = []
    blocks = re.split(r"\n\s*\n", content.strip())
    for block in blocks:
        parts = block.strip().split("\n")
        if len(parts) >= 3:
            time_line = parts[1]
            text = " ".join(parts[2:]).strip()
            if text and not text.startswith("注意") and len(text) > 1:
                lines.append(f"{time_line} {text}")
    return "\n".join(lines)

def parse_vtt(path):
    """解析 VTT 字幕"""
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()
    
    lines = []
    blocks = re.split(r"\n\s*\n", content.strip())
    for block in blocks:
        parts = block.strip().split("\n")
        for i, line in enumerate(parts):
            if "-->" in line and i + 1 < len(parts):
                time_line = line.strip()
                text = " ".join(parts[i+1:]).strip()
                # 去掉 VTT 的 <...> 标签
                text = re.sub(r"<[^>]+>", "", text).strip()
                if text and len(text) > 1:
                    lines.append(f"{time_line} {text}")
    return "\n".join(lines)

def format_time(seconds):
    m, s = divmod(int(float(seconds)), 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"

def parse_subtitle(path, output_path=None):
    ext = os.path.splitext(path)[1].lower()
    
    if ext == ".json3":
        text = parse_json3(path)
    elif ext == ".srt":
        text = parse_srt(path)
    elif ext == ".vtt":
        text = parse_vtt(path)
    else:
        print(f"不支持的格式: {ext}")
        sys.exit(1)
    
    if not text:
        print("字幕内容为空")
        sys.exit(1)
    
    # 同时生成纯文本版本（去掉时间戳）
    pure_text = re.sub(r"\[.*?\]\s*", "", text)
    pure_text = re.sub(r"\d{2}:\d{2}:\d{2}.*?-->.*?\d{2}:\d{2}:\d{2}.*?\s*", "", text)
    pure_text = "\n".join(line.strip() for line in pure_text.split("\n") if line.strip())
    
    if output_path:
        base = os.path.splitext(output_path)[0]
    else:
        base = os.path.splitext(path)[0]
    
    # 保存带时间戳版本
    with open(base + ".timestamped.txt", "w", encoding="utf-8") as f:
        f.write(text)
    print(f"带时间戳版本: {base}.timestamped.txt")
    
    # 保存纯文本版本
    with open(base + ".pure.txt", "w", encoding="utf-8") as f:
        f.write(pure_text)
    print(f"纯文本版本: {base}.pure.txt")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python parse_subtitle.py <字幕文件> [输出文件]")
        sys.exit(1)
    
    parse_subtitle(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
