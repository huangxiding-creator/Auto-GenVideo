#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Auto-GenVideo - 短视频自动生成工具

基于 Google NotebookLM 的来源资料一键批量生成短视频并下载
"""

import asyncio
import json
import logging
import os
import re
import sys
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from rich.console import Console
from rich.panel import Panel
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
from rich.table import Table

# NotebookLM video API imports
from notebooklm.rpc import VideoFormat, VideoStyle

from .config import Config
from .notebook_client import NotebookLMClient
from .notify import NotificationManager
from .utils import perform_startup_network_check
from .quota_manager import VideoQuotaManager
from .topic_selector import TopicSelector
from .knowledge_extractor import KnowledgeExtractor
from .video_style_manager import VideoStyleManager
from .topic_tracker import TopicTracker, TopicStatus

console = Console()
logger = logging.getLogger(__name__)


class VideoStatus(Enum):
    """视频处理状态"""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class VideoTopic:
    """视频主题数据类"""
    title: str
    notebook_id: str
    notebook_name: str
    source_count: int = 0
    sources_processed: bool = False
    chat_configured: bool = False
    video_topics_generated: List[str] = field(default_factory=list)
    videos_generated: List[Dict[str, Any]] = field(default_factory=list)
    videos_downloaded: List[Dict[str, Any]] = field(default_factory=list)
    status: VideoStatus = VideoStatus.PENDING
    error_message: Optional[str] = None
    _files: List[Path] = field(default_factory=list, repr=False)
    _path: Optional[Path] = field(default=None, repr=False)


class VideoProgressDisplay:
    """视频生成进度显示管理器"""

    def __init__(self):
        self.topics: Dict[str, VideoTopic] = {}
        self.start_time = time.time()

    def add_topic(self, topic: VideoTopic):
        """添加主题"""
        self.topics[topic.notebook_id] = topic

    def get_summary_table(self) -> Table:
        """获取进度摘要表格"""
        table = Table(title="视频生成进度概览")
        table.add_column("笔记本名称", style="cyan")
        table.add_column("来源数", justify="right")
        table.add_column("来源处理", justify="center")
        table.add_column("对话配置", justify="center")
        table.add_column("主题生成", justify="right")
        table.add_column("视频生成", justify="right")
        table.add_column("视频下载", justify="right")
        table.add_column("状态", style="bold")

        for topic in self.topics.values():
            status_style = {
                VideoStatus.PENDING: "yellow",
                VideoStatus.PROCESSING: "blue",
                VideoStatus.COMPLETED: "green",
                VideoStatus.FAILED: "red",
            }.get(topic.status, "white")

            table.add_row(
                topic.notebook_name[:30],
                str(topic.source_count),
                "[OK]" if topic.sources_processed else "[...]",
                "[OK]" if topic.chat_configured else "[...]",
                str(len(topic.video_topics_generated)),
                str(len(topic.videos_generated)),
                str(len(topic.videos_downloaded)),
                f"[{status_style}]{topic.status.value}[/{status_style}]",
            )

        return table

    def get_elapsed_time(self) -> str:
        """获取已用时间"""
        elapsed = time.time() - self.start_time
        hours, remainder = divmod(int(elapsed), 3600)
        minutes, seconds = divmod(remainder, 60)
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


class AutoGenVideo:
    """短视频自动生成主程序"""

    # 笔记本来源数量上限（预留空间给知识提炼成果）
    MAX_SOURCES_PER_NOTEBOOK = 290

    # 视频主题生成提示词（增强版）
    VIDEO_TOPIC_PROMPT = """请基于来源中所有资料和所有笔记文件，深入分析并列出：

1. **逐文件知识点提炼**（根基知识文档除外）：
   请对每一份来源文件逐一分析，提取该文件中所有有价值的知识点、观点、案例和经验教训。
   格式：
   【文件：XXX】
   - 知识点1：...
   - 知识点2：...
   - 核心观点：...
   - 典型案例：...
   - 实战经验：...

   每份文件要尽可能多地提炼知识点，不要遗漏任何有价值的内容。

2. **专家核心观点汇总**：
   - 所有专家共享的5个核心思维模型是什么？
   - 专家们在哪10个地方存在根本性分歧？各方最强的论据是什么？
   - 有哪些颠覆性的新颖观点？

3. **10W+爆款短视频主题**：基于上述知识提炼，请以列表方式列出有10W+爆款潜力的短视频主题，越多越好，最多100个

**主题设计原则**：
- 标题要引发强烈好奇心（使用疑问句、悬念、反常识）
- 包含具体数字（如"3大误区"、"5个方法"、"30%增长"）
- 提及痛点问题（如"亏损"、"陷阱"、"误区"、"风险"）
- 承诺具体价值（如"教你"、"破解"、"避坑"）
- 针对目标受众（业主、总包、分包、律师等）

请按以下格式输出视频主题：
【视频主题1】主题名称 - 简要说明针对的痛点和价值
【视频主题2】主题名称 - 简要说明针对的痛点和价值
..."""

    def __init__(self, config_path: Optional[str] = None, skip_network_check: bool = False):
        """初始化

        Args:
            config_path: 配置文件路径
            skip_network_check: 是否跳过网络检测
        """
        self.config = Config(config_path)
        self._skip_network_check = skip_network_check
        self.client = NotebookLMClient(
            auth_storage_path=self.config.notebooklm.auth_storage_path,
            request_timeout=self.config.notebooklm.request_timeout
        )
        self.notification = NotificationManager(self.config.notification)
        self.logger = logger

        # 视频主题列表
        self.video_topics: Dict[str, VideoTopic] = {}

        # 进度显示
        self.progress_display = VideoProgressDisplay()

        # 状态文件
        self._state_file = self.config.project_dir / ".video_state.json"

        # 配额管理器
        self.quota_manager = VideoQuotaManager(
            project_dir=self.config.project_dir,
            max_daily=self.config.video_generation.max_videos_per_notebook
        )

        # 主题选择器
        self.topic_selector = TopicSelector(
            max_topics=self.config.video_generation.max_videos_per_notebook
        )

        # 知识提炼器
        self.knowledge_extractor = KnowledgeExtractor(
            project_dir=self.config.project_dir
        )

        # 视频风格管理器
        self.video_style_manager = VideoStyleManager()

        # 主题追踪器
        self.topic_tracker = TopicTracker(
            project_dir=self.config.project_dir
        )

        logger.info(f"AutoGenVideo initialized with quota: {self.quota_manager.max_daily} videos/day")

    def _get_video_topic_dir(self) -> Path:
        """获取视频主题目录"""
        return self.config.project_dir / "VideoTopic"

    def _get_download_dir(self) -> Path:
        """获取下载目录"""
        download_dir = self.config.project_dir / "Downloads"
        download_dir.mkdir(parents=True, exist_ok=True)
        return download_dir

    def _scan_video_topics(self) -> List[Dict[str, Any]]:
        """扫描 VideoTopic 目录中的子文件夹

        Returns:
            包含 name 和 path 的字典列表
        """
        video_topic_dir = self._get_video_topic_dir()

        if not video_topic_dir.exists():
            console.print(f"[red]VideoTopic 目录不存在: {video_topic_dir}[/red]")
            return []

        topics = []
        for subfolder in video_topic_dir.iterdir():
            if subfolder.is_dir() and not subfolder.name.startswith("."):
                # 获取文件夹中的所有文件
                files = []
                for ext in self.config.file.supported_extensions:
                    files.extend(subfolder.glob(f"*{ext}"))
                    files.extend(subfolder.glob(f"*{ext.upper()}"))

                if files:
                    topics.append({
                        "name": subfolder.name,
                        "path": subfolder,
                        "files": list(set(files))  # 去重
                    })

        return topics

    def _load_state(self) -> Dict[str, Any]:
        """加载保存的状态"""
        if self._state_file.exists():
            try:
                with open(self._state_file, encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                self.logger.error(f"加载状态失败: {e}")
        return {}

    def _save_state(self):
        """保存当前状态"""
        try:
            state = {
                "timestamp": datetime.now().isoformat(),
                "topics": {
                    nb_id: {
                        "notebook_name": topic.notebook_name,
                        "source_count": topic.source_count,
                        "sources_processed": topic.sources_processed,
                        "chat_configured": topic.chat_configured,
                        "video_topics_generated": topic.video_topics_generated,
                        "videos_generated": len(topic.videos_generated),
                        "videos_downloaded": len(topic.videos_downloaded),
                        "status": topic.status.value,
                    }
                    for nb_id, topic in self.video_topics.items()
                }
            }
            with open(self._state_file, "w", encoding='utf-8') as f:
                json.dump(state, f, indent=2, ensure_ascii=False)
        except Exception as e:
            self.logger.error(f"保存状态失败: {e}")

    def _send_progress_notification(self, step: str, message: str, detail: str = ""):
        """发送进度通知"""
        content = f"**步骤**: {step}\n\n**状态**: {message}"
        if detail:
            content += f"\n\n**详情**: {detail}"
        content += f"\n\n**耗时**: {self.progress_display.get_elapsed_time()}"

        self.notification.send_wechat(f"Auto-GenVideo 进度更新", content)

    async def run(self, resume: bool = True, download_only: bool = False) -> bool:
        """运行完整的视频生成流程

        Args:
            resume: 是否从断点恢复
            download_only: 仅下载已生成的视频

        Returns:
            是否成功完成
        """
        console.print(Panel(
            "[bold green]Auto-GenVideo 短视频自动生成工具[/bold green]\n"
            "基于 NotebookLM 的来源资料一键批量生成短视频",
            expand=False
        ))

        # Step 0: 网络连接检测
        console.print("\n[bold cyan]Step 0: 网络连接检测[/bold cyan]")
        if self._skip_network_check:
            console.print("[yellow][SKIP] 网络检测已跳过 (使用代理模式)[/yellow]")
        else:
            network_ok, network_msg = await perform_startup_network_check()
            if not network_ok:
                console.print(f"[bold red][X] 网络检测失败[/bold red]")
                console.print(f"[red]{network_msg}[/red]")
                return False
            console.print(f"[bold green][OK] {network_msg}[/bold green]")

        try:
            if download_only:
                # 仅下载模式：跳到登录和下载步骤
                console.print("[bold yellow]仅下载模式：跳过生成步骤，直接下载已完成的视频[/bold yellow]")
                await self._step1_login()
                await self._step2_create_notebooks()
                # 从已有笔记本中收集视频信息
                await self._collect_existing_videos()
                await self._step8_download_videos()
                self._show_final_summary()
                console.print("\n[bold green]视频下载流程完成！[/bold green]")
                return True

            # 发送开始通知
            self.notification.send_wechat(
                "Auto-GenVideo: 任务开始",
                f"短视频批量生成任务已启动\n\n时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
            )

            # Step 1: 登录认证
            await self._step1_login()
            self._save_state()

            # Step 2: 创建笔记本
            await self._step2_create_notebooks()
            self._save_state()

            # Step 3: 上传原始资料
            await self._step3_upload_sources()
            self._save_state()

            # Step 4: 监控文件处理进度
            await self._step4_monitor_processing()
            self._save_state()

            # Step 5: 配置笔记本
            await self._step5_configure_chat()
            self._save_state()

            # Step 6: 生成视频主题
            await self._step6_generate_video_topics()
            self._save_state()

            # Step 7: 生成短视频
            await self._step7_generate_videos()
            self._save_state()

            # Step 8: 下载短视频
            await self._step8_download_videos()
            self._save_state()

            # Step 9: 生成知识提炼报告
            await self._step9_generate_knowledge_report()

            # Step 10: 更新主题追踪笔记
            await self._step10_update_topic_tracker_note()

            # Step 11: 清理来源文件（根据条件）
            await self._step11_cleanup_sources()

            # 显示最终统计
            self._show_final_summary()

            console.print("\n[bold green]短视频生成流程完成！[/bold green]")

            # 发送完成通知
            total_videos = sum(len(t.videos_downloaded) for t in self.video_topics.values())
            self.notification.send_wechat(
                "Auto-GenVideo: 任务完成",
                f"短视频批量生成任务已完成！\n\n"
                f"处理笔记本数: {len(self.video_topics)}\n"
                f"生成视频数: {total_videos}\n"
                f"耗时: {self.progress_display.get_elapsed_time()}"
            )

            return True

        except Exception as e:
            self.logger.error(f"工作流失败: {e}")
            console.print(f"\n[bold red]错误: {e}[/bold red]")
            self.notification.notify_error(str(e))
            return False

        finally:
            await self.client.disconnect()

    async def _step1_login(self):
        """Step 1: 登录认证"""
        console.print(Panel("[bold blue]Step 1: 登录认证[/bold blue]", expand=False))

        async with self.client:
            success = await self.client.ensure_authenticated()
            if not success:
                console.print("[red]认证失败，请运行 python quick_auth.py 进行认证[/red]")
                raise Exception("登录认证失败")
            console.print("[green]认证成功[/green]")

        self._send_progress_notification("Step 1", "认证成功", "已登录 NotebookLM")

    async def _step2_create_notebooks(self):
        """Step 2: 创建笔记本"""
        console.print(Panel("[bold blue]Step 2: 创建笔记本[/bold blue]", expand=False))

        # 扫描 VideoTopic 目录
        topics = self._scan_video_topics()

        if not topics:
            console.print("[yellow]未发现视频主题项目，请确保 VideoTopic 目录下有子文件夹且包含资料文件[/yellow]")
            return

        console.print(f"[cyan]发现 {len(topics)} 个视频主题项目[/cyan]")

        async with self.client:
            # 获取现有笔记本列表
            existing_notebooks = await self.client.list_notebooks()
            existing_names = {nb.title for nb in existing_notebooks}
            existing_id_map = {nb.title: nb.id for nb in existing_notebooks}

            for topic_info in topics:
                topic_name = topic_info["name"]

                # 检查是否已存在
                if topic_name in existing_names:
                    notebook_id = existing_id_map[topic_name]
                    console.print(f"  [yellow]跳过已存在: {topic_name}[/yellow]")
                else:
                    # 创建新笔记本
                    notebook_id = await self.client.create_notebook(topic_name)
                    console.print(f"  [green]已创建: {topic_name}[/green]")

                # 创建主题对象
                video_topic = VideoTopic(
                    title=topic_name,
                    notebook_id=notebook_id,
                    notebook_name=topic_name,
                    source_count=len(topic_info["files"]),
                )

                # 保存文件列表供后续上传使用
                video_topic._files = topic_info["files"]
                video_topic._path = topic_info["path"]

                self.video_topics[notebook_id] = video_topic
                self.progress_display.add_topic(video_topic)

        self._send_progress_notification(
            "Step 2",
            "笔记本创建完成",
            f"共 {len(self.video_topics)} 个项目"
        )

    async def _cleanup_oldest_sources(self, notebook_id: str, notebook_name: str, count: int) -> int:
        """移除最早的 N 个来源文件，保留包含'根基知识'的文件

        Args:
            notebook_id: 笔记本 ID
            notebook_name: 笔记本名称（用于日志）
            count: 需要移除的数量

        Returns:
            实际移除的数量
        """
        if count <= 0:
            return 0

        sources = await self.client._client.sources.list(notebook_id)
        sources_sorted = sorted(sources, key=lambda s: s.created_at or datetime.min)

        deleted = 0
        for source in sources_sorted:
            if deleted >= count:
                break
            source_name = source.title or ""
            if self.knowledge_extractor.should_exclude_from_cleanup(source_name):
                continue
            try:
                await self.client._client.sources.delete(
                    notebook_id=notebook_id,
                    source_id=source.id
                )
                deleted += 1
                console.print(f"    [dim]移除旧来源: {source_name[:50]}...[/dim]")
            except Exception as e:
                console.print(f"    [red]移除失败: {source_name[:30]}... - {e}[/red]")

        console.print(f"  [yellow]已清理 {deleted}/{count} 个旧来源（为新增文件腾出空间）[/yellow]")
        return deleted

    async def _step3_upload_sources(self):
        """Step 3: 上传原始资料"""
        console.print(Panel("[bold blue]Step 3: 上传原始资料[/bold blue]", expand=False))

        # 连续上传失败次数达到此阈值时，视为达到上限
        CONSECUTIVE_FAIL_LIMIT = 3

        async with self.client:
            for notebook_id, topic in self.video_topics.items():
                files = getattr(topic, '_files', [])

                if not files:
                    console.print(f"  [yellow]{topic.notebook_name}: 无文件需要上传[/yellow]")
                    continue

                # 获取已上传的文件列表
                existing_sources = await self.client.list_sources(notebook_id)
                existing_names = {s.title for s in existing_sources}
                current_source_count = len(existing_sources)

                # 计算实际需要上传的新文件数（排除已存在的）
                new_files_to_upload = [
                    f for f in files if f.name not in existing_names
                ]
                new_count = len(new_files_to_upload)

                console.print(
                    f"\n[cyan]上传 {topic.notebook_name} 的资料 "
                    f"(总计 {len(files)}，新增 {new_count}，已有 {current_source_count}/{self.MAX_SOURCES_PER_NOTEBOOK})...[/cyan]"
                )

                # 如果新增文件会超出上限，先清理旧来源
                if current_source_count + new_count > self.MAX_SOURCES_PER_NOTEBOOK:
                    excess = current_source_count + new_count - self.MAX_SOURCES_PER_NOTEBOOK
                    console.print(
                        f"  [yellow]新增 {new_count} 个文件将超出上限 "
                        f"({current_source_count}+{new_count}>{self.MAX_SOURCES_PER_NOTEBOOK})，"
                        f"需清理 {excess} 个旧来源[/yellow]"
                    )
                    await self._cleanup_oldest_sources(notebook_id, topic.notebook_name, excess)

                uploaded = 0
                skipped = 0
                failed = 0
                consecutive_fails = 0
                reached_limit = False

                for file_path in files:
                    file_name = file_path.name

                    # 检查是否已存在
                    if file_name in existing_names:
                        console.print(f"  [dim]跳过已存在: {file_name}[/dim]")
                        skipped += 1
                        continue

                    # 上传文件
                    source_id = await self.client.upload_file(
                        notebook_id=notebook_id,
                        file_path=file_path
                    )

                    if source_id:
                        console.print(f"  [green]已上传: {file_name}[/green]")
                        uploaded += 1
                        consecutive_fails = 0
                    else:
                        failed += 1
                        consecutive_fails += 1
                        console.print(f"  [red]上传失败: {file_name}[/red]")

                        # 连续失败达到阈值，视为来源上限
                        if consecutive_fails >= CONSECUTIVE_FAIL_LIMIT:
                            console.print(
                                f"  [yellow]连续 {CONSECUTIVE_FAIL_LIMIT} 次上传失败，"
                                f"可能已达来源数量上限，停止上传，进入下一步[/yellow]"
                            )
                            reached_limit = True
                            break

                console.print(
                    f"  [dim]上传: {uploaded}, 跳过: {skipped}, 失败: {failed}[/dim]"
                )
                if reached_limit:
                    console.print(
                        f"  [bold yellow]「{topic.notebook_name}」来源已达上限，"
                        f"自动进入下一步[/bold yellow]"
                    )

        self._send_progress_notification(
            "Step 3",
            "资料上传完成",
            "所有文件已上传"
        )

    async def _step4_monitor_processing(self):
        """Step 4: 监控文件处理进度"""
        console.print(Panel("[bold blue]Step 4: 监控文件处理进度[/bold blue]", expand=False))

        monitor_interval = self.config.file.monitor_interval_minutes * 60  # 转换为秒

        async with self.client:
            all_processed = False
            check_count = 0

            while not all_processed:
                check_count += 1
                all_processed = True
                status_table = Table()
                status_table.add_column("笔记本", style="cyan")
                status_table.add_column("已处理", justify="right")
                status_table.add_column("总数", justify="right")
                status_table.add_column("状态", justify="center")

                for notebook_id, topic in self.video_topics.items():
                    processed, total = await self.client.check_sources_processed(notebook_id)

                    topic.source_count = total

                    if processed >= total and total > 0:
                        topic.sources_processed = True
                        status = "[green][OK] 完成[/green]"
                    else:
                        all_processed = False
                        topic.sources_processed = False
                        status = "[yellow][...] 处理中[/yellow]"

                    status_table.add_row(
                        topic.notebook_name[:25],
                        str(processed),
                        str(total),
                        status
                    )

                console.print(f"\n[cyan]第 {check_count} 次检查:[/cyan]")
                console.print(status_table)

                if not all_processed:
                    console.print(f"\n[yellow]等待 {monitor_interval // 60} 分钟后继续监控...[/yellow]")
                    await asyncio.sleep(monitor_interval)
                else:
                    console.print("\n[green]所有笔记本的文件处理完成！[/green]")

        # 发送企业微信通知
        self.notification.send_wechat(
            "Auto-GenVideo: 文件处理完成",
            f"所有笔记本的来源文件已处理完成\n\n"
            f"笔记本数: {len(self.video_topics)}\n"
            f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        )

        self._send_progress_notification(
            "Step 4",
            "文件处理完成",
            "所有来源文件已处理"
        )

    async def _step5_configure_chat(self):
        """Step 5: 配置笔记本对话设置"""
        console.print(Panel("[bold blue]Step 5: 配置对话[/bold blue]", expand=False))

        role_prompt = "顶级的知识管理专家"
        response_length = "LONGER"

        console.print(f"  角色设定: {role_prompt}")
        console.print(f"  回答长度: 较长")

        async with self.client:
            for notebook_id, topic in self.video_topics.items():
                try:
                    await self.client.configure_chat(
                        notebook_id=notebook_id,
                        role_prompt=role_prompt,
                        response_length=response_length
                    )
                    topic.chat_configured = True
                    console.print(f"  [green]已配置: {topic.notebook_name}[/green]")
                except Exception as e:
                    console.print(f"  [red]配置失败 {topic.notebook_name}: {e}[/red]")
                    self.logger.error(f"配置对话失败 {topic.notebook_name}: {e}")

        self._send_progress_notification(
            "Step 5",
            "对话配置完成",
            "已设置顶级知识管理专家角色"
        )

    async def _step6_generate_video_topics(self):
        """Step 6: 生成视频主题"""
        console.print(Panel("[bold blue]Step 6: 生成视频主题[/bold blue]", expand=False))

        async with self.client:
            for notebook_id, topic in self.video_topics.items():
                if not topic.sources_processed:
                    console.print(f"  [yellow]跳过 {topic.notebook_name}: 来源未处理完成[/yellow]")
                    continue

                console.print(f"\n[cyan]为 {topic.notebook_name} 生成视频主题...[/cyan]")

                try:
                    # 提问获取视频主题
                    response = await self.client.ask(
                        notebook_id=notebook_id,
                        question=self.VIDEO_TOPIC_PROMPT
                    )

                    # 解析视频主题列表
                    topics = self._parse_video_topics(response)
                    topic.video_topics_generated = topics

                    console.print(f"  [green]生成了 {len(topics)} 个视频主题[/green]")

                    # 限制视频数量（每个笔记本最多生成10个视频）
                    topic.video_topics_generated = topics[:10]

                    # 显示前5个主题
                    for i, t in enumerate(topic.video_topics_generated[:5]):
                        console.print(f"    [dim]{i+1}. {t[:50]}...[/dim]")
                    if len(topic.video_topics_generated) > 5:
                        console.print(f"    [dim]... 共 {len(topic.video_topics_generated)} 个主题[/dim]")

                except Exception as e:
                    console.print(f"  [red]生成失败: {e}[/red]")
                    self.logger.error(f"生成视频主题失败 {topic.notebook_name}: {e}")
                    topic.status = VideoStatus.FAILED
                    topic.error_message = str(e)

        total_topics = sum(len(t.video_topics_generated) for t in self.video_topics.values())
        self._send_progress_notification(
            "Step 6",
            "视频主题生成完成",
            f"共 {total_topics} 个主题"
        )

    def _parse_video_topics(self, response: str) -> List[str]:
        """解析视频主题列表

        Args:
            response: AI 回复内容

        Returns:
            视频主题列表
        """
        topics = []

        # 尝试匹配【视频主题N】格式
        pattern = r'【视频主题\d+】(.+?)(?=\n|【|$)'
        matches = re.findall(pattern, response, re.DOTALL)

        if matches:
            topics = [m.strip() for m in matches if m.strip()]
        else:
            # 尝试其他格式：数字编号列表
            pattern = r'\d+[\.、]\s*(.+?)(?=\n\d+|\n\n|$)'
            matches = re.findall(pattern, response, re.DOTALL)
            topics = [m.strip() for m in matches if m.strip()]

        # 如果还是没有，尝试按行分割
        if not topics:
            lines = response.strip().split('\n')
            for line in lines:
                line = line.strip()
                # 移除常见的列表前缀
                line = re.sub(r'^[\d]+[\.\、]\s*', '', line)
                line = re.sub(r'^[-•*]\s*', '', line)
                if line and len(line) > 5:  # 过滤太短的行
                    topics.append(line)

        # 去重并限制数量
        unique_topics = []
        seen = set()
        for t in topics:
            if t not in seen:
                seen.add(t)
                unique_topics.append(t)

        return unique_topics[:100]  # 最多100个主题

    async def _step7_generate_videos(self):
        """Step 7: 生成短视频

        壑含配额检查和主题选择优化
        """
        console.print(Panel("[bold blue]Step 7: 生成短视频[/bold blue]", expand=False))

        # 检查配额状态
        quota_stats = self.quota_manager.get_generation_stats()
        remaining_quota = quota_stats['remaining']

        console.print(f"\n[cyan]今日配额状态:[/cyan]")
        console.print(f"  已生成: {quota_stats['total_generated']}/{quota_stats['limit']} 个视频")
        console.print(f"  剩余配额: {remaining_quota} 个视频")

        if remaining_quota <= 0:
            console.print("[red]今日视频配额已用完，跳过视频生成[/red]")
            self._send_progress_notification(
                "Step 7",
                "配额已用完",
                f"今日已生成 {quota_stats['total_generated']} 个视频，达到每日上限"
            )
            return

        # 收集所有笔记本的视频主题
        all_topics_by_notebook = {}
        for notebook_id, topic in self.video_topics.items():
            if topic.video_topics_generated:
                all_topics_by_notebook[notebook_id] = topic.video_topics_generated

        # 使用主题选择器选择最有吸引力的主题
        total_topics = sum(len(t) for t in all_topics_by_notebook.values())
        console.print(f"\n[cyan]从 {total_topics} 个主题中选择最有吸引力的 {min(remaining_quota, total_topics)} 个...[/cyan]")
        selected_by_notebook, actual_total = self.topic_selector.select_topics_for_notebooks(
            all_topics_by_notebook,
            max_total=remaining_quota
        )
        console.print(f"[green]已选择 {actual_total} 个视频主题进行生成[/green]")
        # 显示选中的主题评分
        self.topic_selector._display_scoring_table(
            [self.topic_selector.score_topic(t) for topics in selected_by_notebook.values() for t in topics][:20]
        )
        # 更新 video_topics 只保留选中的主题
        for notebook_id, topic in self.video_topics.items():
            if notebook_id in selected_by_notebook:
                topic.video_topics_generated = selected_by_notebook[notebook_id]
            else:
                topic.video_topics_generated = []
                console.print(f"  [yellow]{topic.notebook_name}: 无选中主题[/yellow]")
        async with self.client:
            for notebook_id, topic in self.video_topics.items():
                if not topic.video_topics_generated:
                    continue
                console.print(f"\n[cyan]为 {topic.notebook_name} 生成 {len(topic.video_topics_generated)} 个短视频...[/cyan]")
                for i, video_title in enumerate(topic.video_topics_generated):
                    # 检查配额
                    if not self.quota_manager.can_generate_video(video_title, topic.notebook_name):
                        self.quota_manager.record_skip(video_title, topic.notebook_name, "配额已用完")
                        console.print(f"  [yellow][SKIP] 配额已用完: {video_title[:40]}...[/yellow]")
                        continue
                    console.print(f"  [{i+1}/{len(topic.video_topics_generated)}] 生成: {video_title[:40]}...")
                    # 带重试机制（指数退避）
                    max_retries = 3
                    retry_delays = [5, 30, 120]  # 指数退避: 5秒 -> 30秒 -> 120秒
                    for attempt in range(max_retries):
                        try:
                            # 根据视频主题选择合适的视觉风格
                            video_style = self._select_video_style(video_title)
                            # 构建视频生成指令（包含自定义视觉样式）
                            instructions = self._build_video_instructions(video_title, topic.notebook_name)
                            # 调用底层客户端生成视频
                            generation = await self.client._client.artifacts.generate_video(
                                notebook_id,
                                video_format=VideoFormat.EXPLAINER,
                                video_style=video_style,
                                language="zh",
                                instructions=instructions,
                            )
                            if generation and hasattr(generation, 'task_id') and generation.task_id:
                                # 记录成功
                                self.quota_manager.record_generation(
                                    video_title, topic.notebook_name, generation.task_id
                                )
                                # 更新主题追踪器状态
                                self.topic_tracker.update_status(
                                    video_title,
                                    TopicStatus.IN_PROGRESS,
                                    video_id=generation.task_id
                                )
                                video_info = {
                                    "video_id": generation.task_id,
                                    "title": video_title,
                                    "status": "processing",
                                }
                                topic.videos_generated.append(video_info)
                                console.print(f"    [green][OK] 生成任务已启动 (ID: {generation.task_id[:8]}...)[/green]")
                                # 成功则跳出重试循环
                                break
                            elif generation and hasattr(generation, 'status') and generation.status == 'failed':
                                # 服务端明确返回失败
                                error_detail = getattr(generation, 'error', '未知错误')
                                console.print(f"    [red][FAIL] 服务端拒绝: {error_detail}[/red]")
                                if attempt < max_retries - 1:
                                    wait_time = retry_delays[attempt]
                                    console.print(f"    [yellow]等待 {wait_time}秒 后重试... ({attempt + 1}/{max_retries})[/yellow]")
                                    await asyncio.sleep(wait_time)
                                    continue
                                else:
                                    self.quota_manager.record_skip(video_title, topic.notebook_name, f"服务端失败: {error_detail}")
                            else:
                                # 无task_id，可能是速率限制
                                if attempt < max_retries - 1:
                                    wait_time = retry_delays[attempt]
                                    console.print(f"    [yellow][RATE?] 无task_id，等待 {wait_time}秒... ({attempt + 1}/{max_retries})[/yellow]")
                                    await asyncio.sleep(wait_time)
                                    continue
                                else:
                                    console.print(f"    [red][X] 生成失败: 无任务ID（可能触及速率限制）[/red]")
                                    self.quota_manager.record_skip(video_title, topic.notebook_name, "无task_id/速率限制")
                        except Exception as e:
                            error_msg = str(e)[:100]
                            # 检查是否为配额/速率错误
                            is_rate_error = any(kw in error_msg.lower() for kw in ['quota', 'limit', 'rate', '429', 'too many'])
                            if is_rate_error:
                                wait_time = retry_delays[min(attempt, len(retry_delays)-1)]
                                console.print(f"    [yellow][RATE] 速率限制，等待 {wait_time}秒...[/yellow]")
                                await asyncio.sleep(wait_time)
                                continue
                            # 其他错误
                            if attempt < max_retries - 1:
                                wait_time = retry_delays[attempt]
                                console.print(f"    [yellow]生成异常: {error_msg}，等待 {wait_time}秒 ({attempt + 1}/{max_retries})[/yellow]")
                                await asyncio.sleep(wait_time)
                                continue
                            else:
                                console.print(f"    [red][X] 最终失败: {error_msg}[/red]")
                                self.logger.error(f"视频生成失败 {video_title}: {e}")
                    # 成功后等待，避免请求过快
                    wait_interval = self.config.video_generation.wait_between_generations
                    await asyncio.sleep(wait_interval)
                topic.status = VideoStatus.PROCESSING
        # 最终统计
        final_stats = self.quota_manager.get_generation_stats()
        total_videos = sum(len(t.videos_generated) for t in self.video_topics.values())
        console.print(f"\n[green]视频生成完成:[/green]")
        console.print(f"  成功: {final_stats['total_generated']}, 失败: {final_stats['total_failed']}, 跳过: {final_stats['total_skipped']}")
        self._send_progress_notification(
            "Step 7",
            "视频生成任务已启动",
            f"共 {total_videos} 个视频 (成功: {final_stats['total_generated']})"
        )

    def _select_video_style(self, video_title: str) -> VideoStyle:
        """根据视频主题选择视觉风格

        使用 VideoStyleManager 智能匹配电影IP框架

        Args:
            video_title: 视频标题

        Returns:
            VideoStyle 枚举值 (始终返回 CUSTOM 以使用自定义样式)
        """
        # 使用自定义样式，在 _build_video_instructions 中提供详细描述
        return VideoStyle.CUSTOM

    def _build_video_instructions(self, video_title: str, notebook_name: str = "") -> str:
        """构建视频生成指令

        使用 VideoStyleManager 生成基于电影IP的自定义视觉样式

        Args:
            video_title: 视频标题
            notebook_name: 笔记本名称

        Returns:
            视频生成指令（包含自定义视觉样式）
        """
        # 获取自定义视觉样式描述
        style_config = self.video_style_manager.generate_style_config(video_title)

        # 记录视觉风格到主题追踪器
        self.topic_tracker.add_topic(
            title=video_title,
            notebook_name=notebook_name,
            score=self.topic_selector.score_topic(video_title).score,
            visual_style=style_config.visual_style_name
        )

        instructions = f"""请为"{video_title}"这个主题创建一个引人入胜的说明视频。

## 视觉风格要求
{style_config.custom_style_description}

## 微信视频号封面设计要求（极其重要）
1. 视频开场前3秒必须是视觉冲击力极强的画面，适合用作短视频封面/缩略图
2. 开场画面必须包含与主题高度相关的大号中文标题文字，文字清晰可读、排版专业
3. 标题文字设计要求：
   - 使用加粗大号字体，占据画面中心或上方1/3区域
   - 配色与背景形成高对比度（如深色背景+亮色文字，或渐变背景+白色文字）
   - 可使用文字阴影或光晕效果增强可读性
4. 开场画面背景要求：
   - 使用与主题匹配的专业级视觉元素（数据图表、工程场景、法律文书等）
   - 颜色饱和度高，视觉层次丰富
   - 避免纯色背景，使用渐变或叠加效果
5. 开场画面中AI主持人的姿态：
   - 面向镜头，表情自信专业
   - 手势指向标题文字或关键视觉元素
   - 穿着正式职业装束
6. 整体风格参考财经类/法律类短视频封面：专业、高端、信息密度高

## 内容要求
1. 内容专业且有深度，展示核心概念和关键信息
2. 语言简洁有力，适合短视频形式
3. 用故事化的方式呈现，让观众更容易理解和记忆
4. 使用中文 narration
5. AI主持人应侧重于：清晰解释{video_title}的核心概念、关键争议点和专家观点

## 故事框架
- IP框架：{style_config.ip_framework.value}
- 角色映射：{style_config.character_mapping}
- 叙事模式：{style_config.story_framework}
"""
        return instructions

    async def _collect_existing_videos(self):
        """从 NotebookLM 笔记本中收集已完成的视频 artifacts"""
        console.print(Panel("[bold blue]收集已完成的视频[/bold blue]", expand=False))

        async with self.client:
            for notebook_id, topic in self.video_topics.items():
                try:
                    artifacts_data = await self.client._client.artifacts._list_raw(notebook_id)

                    from notebooklm._artifacts import ArtifactTypeCode, ArtifactStatus

                    video_artifacts = [
                        a for a in artifacts_data
                        if isinstance(a, list)
                        and len(a) > 4
                        and a[2] == ArtifactTypeCode.VIDEO
                    ]

                    console.print(f"  {topic.notebook_name}: 发现 {len(video_artifacts)} 个视频 artifact")

                    for art in video_artifacts:
                        artifact_id = art[0]
                        status_code = art[4] if len(art) > 4 else 0

                        # 尝试从 artifact 数据中提取标题
                        title = ""
                        if len(art) > 3 and isinstance(art[3], str):
                            title = art[3]
                        elif len(art) > 1 and isinstance(art[1], str):
                            title = art[1]
                        if not title:
                            title = f"video_{artifact_id[:8]}"

                        video_info = {
                            "video_id": artifact_id,
                            "title": title,
                            "status": "completed" if status_code == ArtifactStatus.COMPLETED else "processing",
                        }
                        topic.videos_generated.append(video_info)

                    console.print(
                        f"  [green]已收集 {len(topic.videos_generated)} 个视频 "
                        f"(完成: {sum(1 for v in topic.videos_generated if v['status'] == 'completed')})[/green]"
                    )

                except Exception as e:
                    console.print(f"  [red]收集视频失败 {topic.notebook_name}: {e}[/red]")
                    self.logger.error(f"收集视频失败 {topic.notebook_name}: {e}")

    def _extract_cover_image(self, video_path: Path, output_path: Path) -> bool:
        """从视频首帧提取封面图（微信视频号 9:16 比例）

        Args:
            video_path: 视频文件路径
            output_path: 封面图输出路径

        Returns:
            是否成功提取
        """
        try:
            import subprocess
            # 使用 ffmpeg 提取首帧，裁剪为 9:16 (1080x1920)
            cmd = [
                "ffmpeg", "-y",
                "-i", str(video_path),
                "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
                "-frames:v", "1",
                "-q:v", "2",
                str(output_path),
            ]
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30,
            )
            if result.returncode == 0 and output_path.exists() and output_path.stat().st_size > 0:
                return True
            return False
        except FileNotFoundError:
            # ffmpeg 未安装，跳过封面提取
            return False
        except Exception:
            return False

    async def _step8_download_videos(self):
        """Step 8: 下载短视频"""
        console.print(Panel("[bold blue]Step 8: 下载短视频[/bold blue]", expand=False))

        download_dir = self._get_download_dir()

        async with self.client:
            for notebook_id, topic in self.video_topics.items():
                if not topic.videos_generated:
                    console.print(f"  [yellow]跳过 {topic.notebook_name}: 无生成的视频[/yellow]")
                    continue

                # 为每个笔记本创建子目录
                notebook_download_dir = download_dir / topic.notebook_name
                notebook_download_dir.mkdir(parents=True, exist_ok=True)

                console.print(f"\n[cyan]下载 {topic.notebook_name} 的视频 ({len(topic.videos_generated)} 个)...[/cyan]")

                # 策略1: 直接列出已完成视频，逐个下载（不依赖轮询）
                for i, video_info in enumerate(topic.videos_generated):
                    video_id = video_info["video_id"]
                    video_title = video_info["title"]

                    console.print(f"  [{i+1}/{len(topic.videos_generated)}] 下载: {video_title[:50]}...")

                    try:
                        # 构建安全的文件名
                        safe_title = self._sanitize_filename(video_title)
                        output_path = notebook_download_dir / f"{safe_title}.mp4"

                        # 跳过已下载的文件
                        if output_path.exists() and output_path.stat().st_size > 0:
                            console.print(f"    [dim]跳过已存在: {output_path.name}[/dim]")
                            video_info["status"] = "completed"
                            video_info["download_path"] = str(output_path)
                            topic.videos_downloaded.append(video_info)
                            # 补提取封面（如果尚未生成）
                            cover_path = output_path.with_suffix(".jpg")
                            if not cover_path.exists():
                                if self._extract_cover_image(output_path, cover_path):
                                    console.print(f"    [green][封面] 已提取: {cover_path.name}[/green]")
                            continue

                        # 直接尝试下载（视频可能已经生成完成）
                        downloaded = False

                        # 尝试1: 直接用 artifact_id 下载
                        try:
                            await self.client._client.artifacts.download_video(
                                notebook_id=notebook_id,
                                output_path=str(output_path),
                                artifact_id=video_id,
                            )
                            if output_path.exists() and output_path.stat().st_size > 0:
                                downloaded = True
                                console.print(f"    [green][OK] 已下载: {output_path.name}[/green]")
                        except Exception as direct_err:
                            console.print(f"    [dim]直接下载未成功: {str(direct_err)[:60]}[/dim]")

                        # 尝试2: 如果直接下载失败，用短轮询等待后重试
                        if not downloaded:
                            try:
                                status = await self.client._client.artifacts.wait_for_completion(
                                    notebook_id=notebook_id,
                                    task_id=video_id,
                                    initial_interval=10.0,
                                    max_interval=30.0,
                                    timeout=120.0,
                                )

                                if status.is_complete:
                                    await self.client._client.artifacts.download_video(
                                        notebook_id=notebook_id,
                                        output_path=str(output_path),
                                        artifact_id=video_id,
                                    )
                                    if output_path.exists() and output_path.stat().st_size > 0:
                                        downloaded = True
                                        console.print(f"    [green][OK] 已下载: {output_path.name}[/green]")
                                elif status.is_failed:
                                    video_info["status"] = "failed"
                                    video_info["error"] = status.error or "生成失败"
                                    console.print(f"    [red][X] 生成失败: {status.error}[/red]")
                            except (TimeoutError, Exception) as wait_err:
                                console.print(f"    [yellow]等待超时: {str(wait_err)[:60]}[/yellow]")

                        if downloaded:
                            video_info["status"] = "completed"
                            video_info["download_path"] = str(output_path)
                            topic.videos_downloaded.append(video_info)
                            # 提取封面图（微信视频号 9:16 比例）
                            cover_path = output_path.with_suffix(".jpg")
                            if self._extract_cover_image(output_path, cover_path):
                                console.print(f"    [green][封面] 已提取: {cover_path.name}[/green]")
                            else:
                                console.print(f"    [dim]封面提取跳过（需安装 ffmpeg）[/dim]")
                        elif video_info.get("status") != "failed":
                            video_info["status"] = "failed"
                            video_info["error"] = "下载失败"
                            console.print(f"    [red][X] 下载失败: {video_title[:40]}[/red]")

                    except Exception as e:
                        video_info["status"] = "failed"
                        video_info["error"] = str(e)
                        error_msg = str(e)[:80]
                        console.print(f"    [red][X] 异常: {error_msg}[/red]")
                        self.logger.error(f"视频下载失败 {video_title}: {e}")

                # 更新主题状态
                if len(topic.videos_downloaded) == len(topic.videos_generated):
                    topic.status = VideoStatus.COMPLETED
                elif topic.videos_downloaded:
                    topic.status = VideoStatus.PROCESSING
                else:
                    topic.status = VideoStatus.FAILED

        total_downloaded = sum(len(t.videos_downloaded) for t in self.video_topics.values())
        self._send_progress_notification(
            "Step 8",
            "视频下载完成",
            f"共下载 {total_downloaded} 个视频"
        )

    async def _step9_generate_knowledge_report(self):
        """Step 9: 生成知识提炼报告并将其转存为笔记本来源

        使用 NotebookLM Studio 的"报告"功能生成知识提炼成果报告，
        然后将报告内容添加回笔记本作为来源，实现知识再利用。
        """
        console.print(Panel("[bold blue]Step 9: 生成知识提炼报告[/bold blue]", expand=False))

        # 加载最新的知识提炼提示词
        base_prompt = self.knowledge_extractor.load_prompt()

        async with self.client:
            for notebook_id, topic in self.video_topics.items():
                if not topic.sources_processed:
                    console.print(f"  [yellow]跳过 {topic.notebook_name}: 来源未处理完成[/yellow]")
                    continue

                console.print(f"\n[cyan]为 {topic.notebook_name} 生成知识提炼报告...[/cyan]")

                try:
                    # 获取报告标题和提示词
                    report_title = self.knowledge_extractor.get_report_title(topic.notebook_name)
                    report_prompt = self.knowledge_extractor.get_report_prompt(topic.notebook_name)

                    # 使用 Studio 报告功能生成报告（使用自定义格式）
                    from notebooklm.rpc import ReportFormat

                    generation = await self.client._client.artifacts.generate_report(
                        notebook_id=notebook_id,
                        report_format=ReportFormat.CUSTOM,
                        custom_prompt=report_prompt,
                        language="zh",
                    )

                    if generation and hasattr(generation, 'task_id') and generation.task_id:
                        console.print(f"  [green]知识报告生成已启动 (ID: {generation.task_id[:8]}...)[/green]")

                        # 等待报告生成完成
                        status = await self.client._client.artifacts.wait_for_completion(
                            notebook_id=notebook_id,
                            task_id=generation.task_id,
                            initial_interval=10.0,
                            max_interval=30.0,
                            timeout=300.0,
                        )

                        if status.is_complete:
                            console.print(f"  [green][OK] 知识报告《{report_title}》已生成[/green]")

                            # 将报告内容转存为笔记本来源
                            try:
                                # 从 artifact 原始数据中提取报告 markdown 内容
                                artifacts_data = await self.client._client.artifacts._list_raw(notebook_id)
                                report_content = None
                                for art in artifacts_data:
                                    if (isinstance(art, list) and len(art) > 7
                                            and art[0] == generation.task_id):
                                        content_wrapper = art[7]
                                        if isinstance(content_wrapper, list) and len(content_wrapper) > 0:
                                            report_content = content_wrapper[0]
                                        elif isinstance(content_wrapper, str):
                                            report_content = content_wrapper
                                        break

                                if report_content and isinstance(report_content, str) and len(report_content) > 10:
                                    # 检查来源数量，超限则先清理
                                    current_sources = await self.client._client.sources.list(notebook_id)
                                    current_count = len(current_sources)
                                    if current_count >= self.MAX_SOURCES_PER_NOTEBOOK:
                                        excess = current_count - self.MAX_SOURCES_PER_NOTEBOOK + 1
                                        console.print(
                                            f"  [yellow]来源已满 ({current_count}/{self.MAX_SOURCES_PER_NOTEBOOK})，"
                                            f"清理 {excess} 个旧来源为知识报告腾出空间[/yellow]"
                                        )
                                        await self._cleanup_oldest_sources(
                                            notebook_id, topic.notebook_name, excess
                                        )

                                    # 将报告内容添加为文本来源
                                    source_title = f"{report_title}-知识提炼"
                                    await self.client._client.sources.add_text(
                                        notebook_id=notebook_id,
                                        title=source_title,
                                        content=report_content,
                                        wait=False,
                                    )
                                    console.print(
                                        f"  [green][OK] 知识报告已转存为来源: {source_title}[/green]"
                                    )
                                else:
                                    console.print(f"  [yellow]报告内容为空或过短，跳过转存[/yellow]")

                            except Exception as save_err:
                                console.print(f"  [red]转存知识报告为来源失败: {save_err}[/red]")
                                self.logger.error(f"转存知识报告失败 {topic.notebook_name}: {save_err}")

                        else:
                            console.print(f"  [yellow]报告生成中，状态: {status.status}[/yellow]")
                    else:
                        console.print(f"  [yellow]报告生成任务启动失败[/yellow]")

                except Exception as e:
                    console.print(f"  [red]生成知识报告失败: {e}[/red]")
                    self.logger.error(f"生成知识报告失败 {topic.notebook_name}: {e}")

        self._send_progress_notification(
            "Step 9",
            "知识报告生成完成",
            "已生成知识提炼成果报告"
        )

    async def _step10_update_topic_tracker_note(self):
        """Step 10: 更新短视频主题追踪笔记

        将所有视频主题及制作情况保存到 NotebookLM 笔记中
        """
        console.print(Panel("[bold blue]Step 10: 更新主题追踪笔记[/bold blue]", expand=False))

        # 更新主题追踪器中的所有主题状态
        for notebook_id, topic in self.video_topics.items():
            for video_title in topic.video_topics_generated:
                # 检查是否已生成
                generated = any(
                    v.get("title") == video_title
                    for v in topic.videos_generated
                )
                downloaded = any(
                    v.get("title") == video_title
                    for v in topic.videos_downloaded
                )

                if downloaded:
                    status = TopicStatus.COMPLETED
                elif generated:
                    status = TopicStatus.IN_PROGRESS
                else:
                    status = TopicStatus.PENDING

                self.topic_tracker.update_status(video_title, status)

        # 生成笔记内容
        note_content = self.topic_tracker.generate_note_content()

        # 显示统计
        self.topic_tracker.display_stats()

        # 保存到 NotebookLM
        async with self.client:
            for notebook_id, topic in self.video_topics.items():
                try:
                    # 检查是否已存在该笔记
                    existing_notes = await self.client._client.notes.list(notebook_id)

                    note_id = None
                    for note in existing_notes:
                        if hasattr(note, 'title') and TopicTracker.NOTE_NAME in note.title:
                            note_id = note.id
                            break

                    if note_id:
                        # 更新现有笔记
                        await self.client._client.notes.update(
                            notebook_id=notebook_id,
                            note_id=note_id,
                            content=note_content,
                            title=TopicTracker.NOTE_NAME
                        )
                        console.print(f"  [green]已更新笔记: {TopicTracker.NOTE_NAME}[/green]")
                    else:
                        # 创建新笔记
                        await self.client._client.notes.create(
                            notebook_id=notebook_id,
                            title=TopicTracker.NOTE_NAME,
                            content=note_content
                        )
                        console.print(f"  [green]已创建笔记: {TopicTracker.NOTE_NAME}[/green]")

                except Exception as e:
                    console.print(f"  [red]保存主题追踪笔记失败: {e}[/red]")
                    self.logger.error(f"保存主题追踪笔记失败 {topic.notebook_name}: {e}")

        self._send_progress_notification(
            "Step 10",
            "主题追踪笔记已更新",
            f"待制作: {self.topic_tracker.get_pending_count()} 个"
        )

    async def _step11_cleanup_sources(self):
        """Step 11: 清理来源文件

        检查是否还有待制作的视频主题，决定是否清理来源文件
        """
        console.print(Panel("[bold blue]Step 11: 清理来源文件[/bold blue]", expand=False))

        # 检查是否有待制作的视频主题
        if self.topic_tracker.has_pending_topics():
            pending_count = self.topic_tracker.get_pending_count()
            console.print(f"[yellow]还有 {pending_count} 个待制作的视频主题，跳过来源文件清理[/yellow]")
            self._send_progress_notification(
                "Step 11",
                "跳过清理",
                f"还有 {pending_count} 个待制作视频"
            )
            return

        console.print("[cyan]所有视频已完成，开始清理来源文件...[/cyan]")

        async with self.client:
            for notebook_id, topic in self.video_topics.items():
                try:
                    # 获取所有来源文件
                    sources = await self.client._client.sources.list(notebook_id)

                    deleted_count = 0
                    kept_count = 0

                    for source in sources:
                        source_name = getattr(source, 'title', '') or getattr(source, 'name', '')

                        # 检查是否应该保留
                        if self.knowledge_extractor.should_exclude_from_cleanup(source_name):
                            console.print(f"  [green]保留: {source_name[:40]}...[/green]")
                            kept_count += 1
                            continue

                        # 删除来源文件
                        try:
                            await self.client._client.sources.delete(
                                notebook_id=notebook_id,
                                source_id=source.id
                            )
                            deleted_count += 1
                            console.print(f"  [dim]已删除: {source_name[:40]}...[/dim]")
                        except Exception as e:
                            console.print(f"  [red]删除失败: {source_name[:40]}... - {e}[/red]")

                    console.print(f"[green]{topic.notebook_name}: 删除 {deleted_count} 个，保留 {kept_count} 个[/green]")

                except Exception as e:
                    console.print(f"  [red]清理失败 {topic.notebook_name}: {e}[/red]")
                    self.logger.error(f"清理来源文件失败 {topic.notebook_name}: {e}")

        self._send_progress_notification(
            "Step 11",
            "来源文件清理完成",
            "已清理非根基知识文件"
        )

    def _sanitize_filename(self, title: str) -> str:
        """清理文件名，移除不安全字符

        Args:
            title: 原始标题

        Returns:
            安全的文件名
        """
        # 移除不安全字符
        safe = re.sub(r'[<>:"/\\|?*]', '', title)
        # 限制长度
        safe = safe[:100]
        # 移除首尾空格
        safe = safe.strip()
        # 如果为空，使用时间戳
        if not safe:
            safe = f"video_{int(time.time())}"
        return safe

    def _show_final_summary(self):
        """显示最终统计"""
        console.print("\n")

        summary_table = Table(title="最终统计")
        summary_table.add_column("项目", style="cyan")
        summary_table.add_column("数值", justify="right")

        total_topics = len(self.video_topics)
        total_sources = sum(t.source_count for t in self.video_topics.values())
        total_video_topics = sum(len(t.video_topics_generated) for t in self.video_topics.values())
        total_generated = sum(len(t.videos_generated) for t in self.video_topics.values())
        total_downloaded = sum(len(t.videos_downloaded) for t in self.video_topics.values())

        summary_table.add_row("处理笔记本数", str(total_topics))
        summary_table.add_row("来源文件总数", str(total_sources))
        summary_table.add_row("视频主题数", str(total_video_topics))
        summary_table.add_row("视频生成数", str(total_generated))
        summary_table.add_row("视频下载数", str(total_downloaded))
        summary_table.add_row("总耗时", self.progress_display.get_elapsed_time())

        console.print(summary_table)

        # 显示进度表
        console.print("\n")
        console.print(self.progress_display.get_summary_table())
