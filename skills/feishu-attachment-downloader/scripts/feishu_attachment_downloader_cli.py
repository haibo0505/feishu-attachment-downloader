#!/usr/bin/env python3
"""Command-line wrapper for the bundled Feishu attachment downloader."""

from __future__ import annotations

import argparse
import importlib.util
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path


def load_core():
    core_path = Path(__file__).with_name("feishu_attachment_downloader.pyw")
    loader = SourceFileLoader("feishu_attachment_downloader_core", str(core_path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    if spec is None:
        raise RuntimeError("无法加载飞书附件下载器核心脚本。")
    module = importlib.util.module_from_spec(spec)
    sys.modules[loader.name] = module
    loader.exec_module(module)
    return module


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="下载有权访问的飞书 PDF、Excel、Word 和 PPT 附件。"
    )
    parser.add_argument("url", help="完整的 feishu.cn 链接")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path.home() / "Downloads",
        help="保存目录；默认是当前用户的 Downloads 文件夹",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_dir = args.output.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    core = load_core()

    def report(message: str, percent: int) -> None:
        print(f"[{percent:3d}%] {message}", flush=True)

    try:
        results = core.download_from_url(args.url, output_dir, report)
    except Exception as error:
        print(f"下载失败：{error}", file=sys.stderr)
        return 1

    print("下载完成：")
    for item in results:
        kind = "原文件" if item.is_original else "PDF 预览版"
        print(f"- {item.path}（{kind}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
