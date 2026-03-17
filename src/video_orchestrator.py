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

    # 视频主题生成提示词
    VIDEO_TOPIC_PROMPT = """请基于来源中所有资料，分析并列出：

1. **专家共享的核心思维模型**：所有专家共享的5个核心思维模型是什么？

2. **专家分歧点**：专家们在哪10个地方存在根本性分歧？各方最强的论据是什么？

3. **核心概念和争议焦点**：这些资料中有哪些核心概念和争议焦点？

4. **认知地图**：请为我整理这个领域知识的整体认知地图。

5. **视频主题**：请基于上述分析，以列表方式列出基于来源资料非常适合制作的有10W+爆款潜力的短视频的视频主题，越多越好，最多不超过100个。

请按以下格式输出视频主题：
【视频主题1】主题名称
【视频主题2】主题名称
..."""

    def __init__(self, config_path: Optional[str] = None):
        """初始化

        Args:
            config_path: 配置文件路径
        """
        self.config = Config(config_path)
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

        logger.info(f"AutoGenVideo initialized")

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

    async def run(self, resume: bool = True) -> bool:
        """运行完整的视频生成流程

        Args:
            resume: 是否从断点恢复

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
        network_ok, network_msg = await perform_startup_network_check()
        if not network_ok:
            console.print(f"[bold red][X] 网络检测失败[/bold red]")
            console.print(f"[red]{network_msg}[/red]")
            return False
        console.print(f"[bold green][OK] {network_msg}[/bold green]")

        try:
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

    async def _step3_upload_sources(self):
        """Step 3: 上传原始资料"""
        console.print(Panel("[bold blue]Step 3: 上传原始资料[/bold blue]", expand=False))

        async with self.client:
            for notebook_id, topic in self.video_topics.items():
                files = getattr(topic, '_files', [])

                if not files:
                    console.print(f"  [yellow]{topic.notebook_name}: 无文件需要上传[/yellow]")
                    continue

                console.print(f"\n[cyan]上传 {topic.notebook_name} 的资料 ({len(files)} 个文件)...[/cyan]")

                # 获取已上传的文件列表
                existing_sources = await self.client.list_sources(notebook_id)
                existing_names = {s.title for s in existing_sources}

                uploaded = 0
                skipped = 0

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
                    else:
                        console.print(f"  [red]上传失败: {file_name}[/red]")

                console.print(f"  [dim]上传: {uploaded}, 跳过: {skipped}[/dim]")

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
        """Step 7: 生成短视频"""
        console.print(Panel("[bold blue]Step 7: 生成短视频[/bold blue]", expand=False))

        async with self.client:
            for notebook_id, topic in self.video_topics.items():
                if not topic.video_topics_generated:
                    console.print(f"  [yellow]跳过 {topic.notebook_name}: 无视频主题[/yellow]")
                    continue

                console.print(f"\n[cyan]为 {topic.notebook_name} 生成 {len(topic.video_topics_generated)} 个短视频...[/cyan]")

                for i, video_title in enumerate(topic.video_topics_generated):
                    console.print(f"  [{i+1}/{len(topic.video_topics_generated)}] 生成: {video_title[:40]}...")

                    try:
                        # 根据视频主题选择合适的视觉风格
                        video_style = self._select_video_style(video_title)

                        # 构建视频生成指令
                        instructions = self._build_video_instructions(video_title)

                        # 调用底层客户端生成视频
                        generation = await self.client._client.artifacts.generate_video(
                            notebook_id,
                            video_format=VideoFormat.EXPLAINER,  # 说明视频
                            video_style=video_style,
                            language="zh",  # 中文（简体）
                            instructions=instructions,
                        )

                        if generation and hasattr(generation, 'task_id') and generation.task_id:
                            video_info = {
                                "video_id": generation.task_id,
                                "title": video_title,
                                "status": "processing",
                            }
                            topic.videos_generated.append(video_info)
                            console.print(f"    [green][OK] 生成任务已启动 (ID: {generation.task_id[:8]}...)[/green]")

                            # 等待视频生成完成（避免请求过快）
                            wait_interval = self.config.video_generation.wait_between_generations
                            await asyncio.sleep(wait_interval)
                        else:
                            console.print(f"    [red][X] 生成失败: 无任务ID[/red]")

                    except Exception as e:
                        error_msg = str(e)[:100]
                        console.print(f"    [red][X] 生成失败: {error_msg}[/red]")
                        self.logger.error(f"视频生成失败 {video_title}: {e}")

                topic.status = VideoStatus.PROCESSING

        total_videos = sum(len(t.videos_generated) for t in self.video_topics.values())
        self._send_progress_notification(
            "Step 7",
            "视频生成任务已启动",
            f"共 {total_videos} 个视频"
        )

    def _select_video_style(self, video_title: str) -> VideoStyle:
        """根据视频主题选择视觉风格

        Args:
            video_title: 视频标题

        Returns:
            VideoStyle 枚举值
        """
        # 根据关键词选择风格
        title_lower = video_title.lower()

        if any(kw in title_lower for kw in ['企业', '公司', '管理', '商业', '商务']):
            return VideoStyle.CLASSIC
        elif any(kw in title_lower for kw in ['教学', '教程', '学习', '课程']):
            return VideoStyle.WHITEBOARD
        elif any(kw in title_lower for kw in ['创意', '设计', '艺术', '创新']):
            return VideoStyle.ANIME
        elif any(kw in title_lower for kw in ['动态', '趋势', '变化', '发展']):
            return VideoStyle.WATERCOLOR
        else:
            return VideoStyle.AUTO_SELECT

    def _build_video_instructions(self, video_title: str) -> str:
        """构建视频生成指令

        Args:
            video_title: 视频标题

        Returns:
            视频生成指令
        """
        return f"""请为"{video_title}"这个主题创建一个引人入胜的说明视频。

要求：
1. 内容专业且有深度，展示核心概念和关键信息
2. 语言简洁有力，适合短视频形式
3. 包含适当的视觉元素来增强理解
4. 使用中文 narration

AI主持人应侧重于：清晰解释{video_title}的核心概念、关键争议点和专家观点。"""

    async def _step8_download_videos(self):
        """Step 8: 下载短视频"""
        console.print(Panel("[bold blue]Step 8: 下载短视频[/bold blue]", expand=False))

        download_dir = self._get_download_dir()
        video_timeout = self.config.video_generation.video_generation_timeout
        check_interval = self.config.video_generation.video_check_interval

        async with self.client:
            for notebook_id, topic in self.video_topics.items():
                if not topic.videos_generated:
                    console.print(f"  [yellow]跳过 {topic.notebook_name}: 无生成的视频[/yellow]")
                    continue

                # 为每个笔记本创建子目录
                notebook_download_dir = download_dir / topic.notebook_name
                notebook_download_dir.mkdir(parents=True, exist_ok=True)

                console.print(f"\n[cyan]下载 {topic.notebook_name} 的视频 ({len(topic.videos_generated)} 个)...[/cyan]")

                for i, video_info in enumerate(topic.videos_generated):
                    video_id = video_info["video_id"]
                    video_title = video_info["title"]

                    console.print(f"  [{i+1}/{len(topic.videos_generated)}] 检查: {video_title[:40]}...")

                    try:
                        # 等待视频生成完成
                        status = await self.client._client.artifacts.wait_for_completion(
                            notebook_id=notebook_id,
                            task_id=video_id,
                            initial_interval=float(check_interval),
                            max_interval=60.0,
                            timeout=float(video_timeout),
                        )

                        if status.is_complete:
                            # 构建安全的文件名
                            safe_title = self._sanitize_filename(video_title)
                            output_path = notebook_download_dir / f"{safe_title}.mp4"

                            # 下载视频
                            await self.client._client.artifacts.download_video(
                                notebook_id=notebook_id,
                                output_path=str(output_path),
                                artifact_id=video_id,
                            )

                            video_info["status"] = "completed"
                            video_info["download_path"] = str(output_path)
                            topic.videos_downloaded.append(video_info)

                            console.print(f"    [green][OK] 已下载: {output_path.name}[/green]")

                        elif status.is_failed:
                            video_info["status"] = "failed"
                            video_info["error"] = status.error or "未知错误"
                            console.print(f"    [red][X] 生成失败: {status.error}[/red]")

                        else:
                            console.print(f"    [yellow][...] 仍在处理中: {status.status}[/yellow]")

                    except Exception as e:
                        video_info["status"] = "failed"
                        video_info["error"] = str(e)
                        error_msg = str(e)[:80]
                        console.print(f"    [red][X] 下载失败: {error_msg}[/red]")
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
