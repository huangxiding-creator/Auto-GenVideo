#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
NoteBookLM Video Factory - NoteBookLM 短视频工厂

One-Click Batch Short Video Generation Powered by Google NotebookLM AI
基于 Google NotebookLM AI 的一键批量短视频生成工具

使用方式:
1. 脚本模式（默认）: python main.py
2. 脚本模式（从头开始）: python main.py --no-resume
3. 查看帮助: python main.py --help
"""

import argparse
import asyncio
import sys
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))


def run_script_mode(resume: bool = True):
    """脚本模式运行

    Args:
        resume: 是否从断点恢复
    """
    print("=" * 60)
    print("NoteBookLM Video Factory / NoteBookLM 短视频工厂")
    print("版本: v3.0.0 - AI-Powered Batch Video Generation")
    print("模式: 脚本模式")
    if resume:
        print("断点续传: 启用 (使用 --no-resume 从头开始)")
    else:
        print("断点续传: 禁用")
    print("=" * 60)
    print()

    from src.video_orchestrator import AutoGenVideo

    orchestrator = AutoGenVideo()

    # 创建事件循环并运行
    loop = asyncio.get_event_loop()
    try:
        success = loop.run_until_complete(orchestrator.run(resume=resume))
        if success:
            print("\n[OK] 视频生成流程完成！ / Video generation completed!")
        else:
            print("\n[ERROR] 视频生成流程失败 / Video generation failed")
    except KeyboardInterrupt:
        print("\n[WARN] 用户中断执行 / User interrupted")
    except Exception as e:
        print(f"\n[ERROR] 执行出错 / Execution error: {e}")
        raise


def main():
    """主入口"""
    parser = argparse.ArgumentParser(
        description="NoteBookLM Video Factory - NoteBookLM 短视频工厂",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例 / Examples:
  python main.py              # 以脚本模式运行（自动从断点恢复）
  python main.py --no-resume  # 以脚本模式运行（从头开始）
  python main.py --version    # 显示版本信息

For more information: https://github.com/your-username/notebooklm-video-factory
        """
    )

    parser.add_argument(
        '--no-resume',
        action='store_true',
        help='不从断点恢复，从头开始运行 / Start fresh without resume'
    )

    parser.add_argument(
        '--version', '-v',
        action='version',
        version='NoteBookLM Video Factory v3.0.0'
    )

    args = parser.parse_args()

    run_script_mode(resume=not args.no_resume)


if __name__ == "__main__":
    main()
