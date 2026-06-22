"""命令行联调脚本（无需 GUI）。

对一个文件夹里的视频跑「抽帧 → 识别 → 命名」全流程，但**只打印不改名**，
方便快速验证 ffmpeg / Ollama / 命名逻辑是否打通，以及检查命名质量。

用法：
    python -m scripts.smoke_test "D:\\素材\\待处理"
    python -m scripts.smoke_test "D:\\素材\\待处理" --rename   # 真正执行重命名
"""
from __future__ import annotations

import argparse
import os
import sys

# 允许直接 python scripts/smoke_test.py 运行
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core import frames as frames_mod
from app.core import metadata as metadata_mod
from app.core import naming as naming_mod
from app.core.scanner import scan_videos
from app.engines import registry


def main() -> int:
    parser = argparse.ArgumentParser(description="视频重命名联调（默认只预览不改名）")
    parser.add_argument("folder", help="待处理文件夹")
    parser.add_argument("--rename", action="store_true", help="真正执行重命名")
    parser.add_argument("--recursive", action="store_true", help="递归子文件夹")
    parser.add_argument("--engine", default=None, help="引擎 key，如 gemini/openai/qwen/zhipu/moonshot")
    parser.add_argument("--model", default=None, help="覆盖模型名，如 gemma3:12b / gpt-4o-mini")
    parser.add_argument("--key", default=None, help="云端引擎 API Key")
    parser.add_argument("--base-url", dest="base_url", default=None, help="自定义接口地址")
    args = parser.parse_args()

    paths = scan_videos(args.folder, recursive=args.recursive)
    if not paths:
        print(f"[!] 文件夹里没有视频：{args.folder}")
        return 1
    print(f"找到 {len(paths)} 个视频。\n")

    engine = registry.get_engine(
        args.engine, model=args.model, api_key=args.key, base_url=args.base_url,
    )
    print(f"引擎：{engine.display_name}（模型 {engine.model}），加载模型…")
    engine.warmup()
    print("模型已加载。\n")

    try:
        for i, path in enumerate(paths, 1):
            name = os.path.basename(path)
            print(f"[{i}/{len(paths)}] {name}")
            dt = metadata_mod.get_capture_time(path)
            ts = metadata_mod.format_timestamp(dt)
            frame_bytes = frames_mod.extract_frames(path)
            print(f"    抽到 {len(frame_bytes)} 帧，拍摄时间 {ts}")
            tags = engine.describe(frame_bytes)
            print(f"    主体动作：{tags.subject_action}")
            print(f"    场景环境：{tags.scene_env}")
            print(f"    氛围调性：{tags.mood}")
            stem = naming_mod.build_stem(ts, tags)
            ext = os.path.splitext(path)[1]
            print(f"    => {stem}{ext}")
            if args.rename:
                from app.core import renamer as renamer_mod
                new_path, new_name = renamer_mod.rename_file(path, stem)
                print(f"    已重命名为：{new_name}")
            print()
    finally:
        engine.release()
        print("模型已释放显存。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
