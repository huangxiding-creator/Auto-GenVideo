#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
视频主题追踪模块

负责:
1. 记录所有生成的视频主题
2. 追踪视频制作状态
3. 保存到 NotebookLM 笔记中
"""

import json
import logging
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional, Any

from rich.console import Console
from rich.table import Table

console = Console()
logger = logging.getLogger(__name__)


class TopicStatus(Enum):
    """主题状态"""
    PENDING = "待制作"
    IN_PROGRESS = "制作中"
    COMPLETED = "已完成"
    FAILED = "失败"
    SKIPPED = "跳过"


@dataclass
class VideoTopicEntry:
    """视频主题条目"""
    title: str  # 主题标题
    notebook_name: str  # 所属笔记本
    score: float = 0.0  # 吸引力评分
    status: TopicStatus = TopicStatus.PENDING  # 状态
    video_id: Optional[str] = None  # 视频ID（生成后）
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    error_message: Optional[str] = None  # 错误信息
    visual_style: Optional[str] = None  # 视觉风格


class TopicTracker:
    """视频主题追踪器

    追踪所有视频主题及其制作状态，支持持久化存储
    """

    NOTE_NAME = "短视频主题及制作情况"

    def __init__(self, project_dir: Path):
        """初始化主题追踪器

        Args:
            project_dir: 项目根目录
        """
        self.project_dir = project_dir
        self.tracker_file = project_dir / ".video_topic_tracker.json"
        self.topics: Dict[str, VideoTopicEntry] = {}  # key: title
        self._load_tracker()

    def _load_tracker(self):
        """从文件加载追踪数据"""
        if self.tracker_file.exists():
            try:
                with open(self.tracker_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for title, entry_data in data.get("topics", {}).items():
                        entry_data["status"] = TopicStatus(entry_data.get("status", "待制作"))
                        self.topics[title] = VideoTopicEntry(**entry_data)
                console.print(f"[dim]已加载 {len(self.topics)} 个主题追踪记录[/dim]")
            except Exception as e:
                logger.error(f"加载主题追踪数据失败: {e}")

    def _save_tracker(self):
        """保存追踪数据到文件"""
        try:
            data = {
                "updated_at": datetime.now().isoformat(),
                "topics": {}
            }
            for title, entry in self.topics.items():
                entry_dict = asdict(entry)
                entry_dict["status"] = entry.status.value
                data["topics"][title] = entry_dict

            with open(self.tracker_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.error(f"保存主题追踪数据失败: {e}")

    def add_topic(self, title: str, notebook_name: str, score: float = 0.0,
                  visual_style: Optional[str] = None) -> VideoTopicEntry:
        """添加新主题

        Args:
            title: 主题标题
            notebook_name: 所属笔记本
            score: 吸引力评分
            visual_style: 视觉风格

        Returns:
            创建的主题条目
        """
        if title in self.topics:
            # 已存在，更新信息
            entry = self.topics[title]
            entry.score = score
            entry.visual_style = visual_style
            entry.updated_at = datetime.now().isoformat()
        else:
            # 新建
            entry = VideoTopicEntry(
                title=title,
                notebook_name=notebook_name,
                score=score,
                visual_style=visual_style
            )
            self.topics[title] = entry

        self._save_tracker()
        return entry

    def update_status(self, title: str, status: TopicStatus,
                      video_id: Optional[str] = None,
                      error_message: Optional[str] = None):
        """更新主题状态

        Args:
            title: 主题标题
            status: 新状态
            video_id: 视频ID（可选）
            error_message: 错误信息（可选）
        """
        if title in self.topics:
            entry = self.topics[title]
            entry.status = status
            entry.updated_at = datetime.now().isoformat()
            if video_id:
                entry.video_id = video_id
            if error_message:
                entry.error_message = error_message
            self._save_tracker()

    def get_pending_topics(self, limit: int = 15) -> List[VideoTopicEntry]:
        """获取待制作的主题

        Args:
            limit: 最大返回数量

        Returns:
            待制作主题列表（按评分排序）
        """
        pending = [t for t in self.topics.values()
                   if t.status == TopicStatus.PENDING]
        # 按评分降序排序
        pending.sort(key=lambda x: x.score, reverse=True)
        return pending[:limit]

    def get_pending_count(self) -> int:
        """获取待制作主题数量"""
        return sum(1 for t in self.topics.values()
                   if t.status == TopicStatus.PENDING)

    def has_pending_topics(self) -> bool:
        """是否有待制作的主题"""
        return self.get_pending_count() > 0

    def get_stats(self) -> Dict[str, int]:
        """获取统计数据

        Returns:
            统计字典
        """
        stats = {
            "total": len(self.topics),
            TopicStatus.PENDING.value: 0,
            TopicStatus.IN_PROGRESS.value: 0,
            TopicStatus.COMPLETED.value: 0,
            TopicStatus.FAILED.value: 0,
            TopicStatus.SKIPPED.value: 0,
        }
        for entry in self.topics.values():
            stats[entry.status.value] += 1
        return stats

    def generate_note_content(self) -> str:
        """生成笔记内容

        Returns:
            Markdown格式的笔记内容
        """
        stats = self.get_stats()

        content = f"""# 短视频主题及制作情况

> 更新时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

## 📊 制作进度统计

| 状态 | 数量 |
|------|------|
| 总计 | {stats['total']} |
| ✅ 已完成 | {stats['已完成']} |
| 🔄 制作中 | {stats['制作中']} |
| ⏳ 待制作 | {stats['待制作']} |
| ❌ 失败 | {stats['失败']} |
| ⏭️ 跳过 | {stats['跳过']} |

---

## 📋 主题清单

### ✅ 已完成

"""
        # 已完成
        completed = [t for t in self.topics.values()
                     if t.status == TopicStatus.COMPLETED]
        for entry in completed:
            content += f"- **{entry.title}**\n"
            content += f"  - 笔记本：{entry.notebook_name}\n"
            content += f"  - 视频ID：{entry.video_id}\n"
            content += f"  - 视觉风格：{entry.visual_style or '未指定'}\n"
            content += f"  - 完成时间：{entry.updated_at}\n\n"

        content += "\n### 🔄 制作中\n\n"
        # 制作中
        in_progress = [t for t in self.topics.values()
                       if t.status == TopicStatus.IN_PROGRESS]
        for entry in in_progress:
            content += f"- **{entry.title}**\n"
            content += f"  - 笔记本：{entry.notebook_name}\n"
            content += f"  - 视频ID：{entry.video_id}\n\n"

        content += "\n### ⏳ 待制作\n\n"
        # 待制作（按评分排序）
        pending = sorted(
            [t for t in self.topics.values() if t.status == TopicStatus.PENDING],
            key=lambda x: x.score,
            reverse=True
        )
        for i, entry in enumerate(pending, 1):
            content += f"{i}. **{entry.title}** (评分: {entry.score:.1f})\n"
            content += f"   - 笔记本：{entry.notebook_name}\n"
            content += f"   - 计划风格：{entry.visual_style or '待定'}\n\n"

        content += "\n### ❌ 失败\n\n"
        # 失败
        failed = [t for t in self.topics.values()
                  if t.status == TopicStatus.FAILED]
        for entry in failed:
            content += f"- **{entry.title}**\n"
            content += f"  - 错误：{entry.error_message}\n\n"

        content += "\n### ⏭️ 跳过\n\n"
        # 跳过
        skipped = [t for t in self.topics.values()
                   if t.status == TopicStatus.SKIPPED]
        for entry in skipped:
            content += f"- **{entry.title}**\n"
            content += f"  - 原因：{entry.error_message}\n\n"

        return content

    def display_stats(self):
        """显示统计信息"""
        stats = self.get_stats()

        table = Table(title="视频主题制作进度")
        table.add_column("状态", style="cyan")
        table.add_column("数量", justify="right")

        for status, count in stats.items():
            if status != "total":
                style = "green" if status == "已完成" else "yellow" if status == "待制作" else None
                table.add_row(status, str(count), style=style)

        console.print(table)
