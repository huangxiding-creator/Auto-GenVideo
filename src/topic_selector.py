#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Topic Selection and Prioritization Module

This module selects the most attractive video topics for generation
based on engagement potential, relevance scores, and user preferences.
"""

import re
import logging
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, field

from rich.console import Console
from rich.table import Table
from rich.panel import Panel

console = Console()
logger = logging.getLogger(__name__)


@dataclass
class TopicScore:
    """Score for a video topic"""
    topic: str
    score: float = 0.0
    reasons: List[str] = field(default_factory=list)


class TopicSelector:
    """Selects the most attractive video topics

    Selection criteria:
    1. Keyword relevance (EPC, 总承包, 工程, etc.)
    2. Emotional engagement (争议, 分歧, 专家观点)
    3. Viral potential (10W+, 爆款潜力)
    4. Educational value (实用价值)
    """

    # Primary keywords that indicate high-value topics (EPC/总承包 context)
    PRIMARY_KEYWORDS = [
        # EPC核心概念
        "epc", "总承包", "工程", "合同", "管理",
        "设计", "采购", "施工", "验收", "风险",
        # 争议焦点
        "索赔", "变更", "纠纷", "仲裁", "fidic",
        # 专家观点
        "专家", "律师", "法务", "税务", "审计",
        # 趋势动态
        "趋势", "发展", "动态", "前沿", "创新",
        # 高价值主题
        "策略", "方法", "技巧", "实战", "案例",
        # 热门议题
        "热点", "痛点", "难点", "关键", "核心",
    ]

    # Emotional engagement keywords
    EMOTIONAL_KEYWORDS = [
        "争议", "分歧", "矛盾", "冲突", "纠纷",
        "惊人", "震惊", "意外", "罕见", "典型",
        "必看", "必知", "必学", "避坑", "警惕",
        "秘密", "内幕", "真相", "骗局", "陷阱",
        "失败", "教训", "经验", "总结", "反思",
    ]

    # Viral potential keywords
    VIRAL_KEYWORDS = [
        "10万+", "爆款", "热门", "流行", "刷屏",
        "转发", "收藏", "点赞", "评论", "分享",
        "涨粉", "引流", "变现", "推广", "营销",
    ]

    # Negative keywords (reduce score)
    NEGATIVE_KEYWORDS = [
        "无关", "无聊", "琐碎", "过时", "陈旧",
        "基础", "简单", "普通", "一般", "常规",
    ]

    def __init__(self, max_topics: int = 15):
        """Initialize topic selector.

        Args:
            max_topics: Maximum number of topics to select (default: 15)
        """
        self.max_topics = max_topics

    def score_topic(self, topic: str) -> TopicScore:
        """Score a video topic based on attractiveness criteria.

        Args:
            topic: Video topic title

        Returns:
            TopicScore object with score and reasons
        """
        score = 0.0
        reasons = []
        topic_lower = topic.lower()

        # 1. Primary keyword relevance (+1.0 per match)
        primary_matches = sum(1 for kw in self.PRIMARY_KEYWORDS if kw in topic_lower)
        if primary_matches > 0:
            score += primary_matches * 0.5
            reasons.append(f"Primary keywords: {primary_matches}")
        # 2. Emotional engagement (+2.8 per match)
        emotional_matches = sum(1 for kw in self.EMOTIONAL_KEYWORDS if kw in topic_lower)
        if emotional_matches > 0:
            score += emotional_matches * 0.8
            reasons.append(f"Emotional engagement: {emotional_matches}")
        # 3. Viral potential (+0.6 per match)
        viral_matches = sum(1 for kw in self.VIRAL_KEYWORDS if kw in topic_lower)
        if viral_matches > 0:
            score += viral_matches * 0.6
            reasons.append(f"Viral potential: {viral_matches}")
        # 4. Negative keywords (- penalize)
        negative_matches = sum(1 for kw in self.NEGATIVE_KEYWORDS if kw in topic_lower)
        if negative_matches > 0:
            score -= negative_matches * 0.3
            reasons.append(f"Negative keywords: -{negative_matches}")
        # 5. Length bonus (medium length is better)
        length = len(topic)
        if 10 <= length <= 30:
            score += 0.5
            reasons.append(f"Good length: {length} chars")
        elif length > 50:
            score -= 0.2   # Too long might lose attention
            reasons.append(f"Too long: {length} chars")
        # 6. Number bonus (topics with numbers get slight bonus)
        if re.search(r'\d+', topic):
            score += 0.1
            reasons.append("Contains numbers (listicles, etc.)")
        # 7. Question mark bonus (questions are engaging)
        if '?' in topic or '？' in topic:
            score += 0.2
            reasons.append("Contains question (engaging)")
        # Ensure minimum score
        score = max(0.0, score)
        return TopicScore(
            topic=topic,
            score=round(score, 2),
            reasons=reasons,
        )

    def select_topics(self, all_topics: List[str]) -> List[str]:
        """Select the most attractive topics.

        Args:
            all_topics: List of all video topics

        Returns:
            List of selected topic titles (up to max_topics)
        """
        if not all_topics:
            return []
        # Score all topics
        scored_topics = [self.score_topic(topic) for topic in all_topics]
        # Sort by score (descending)
        scored_topics.sort(key=lambda t: t.score, reverse=True)
        # Display scoring table
        self._display_scoring_table(scored_topics[:20])
        # Select top N topics
        selected = [t.topic for t in scored_topics[:self.max_topics]]
        logger.info(f"Selected {len(selected)} topics out of {len(all_topics)} total")
        return selected

    def _display_scoring_table(self, scored_topics: List[TopicScore]):
        """Display scoring table for debugging"""
        table = Table(title="Topic Scoring Results", show_header=False)
        table.add_column("Topic", style="cyan", width=40)
        table.add_column("Score", justify="right", style="yellow")
        table.add_column("Reasons", style="dim", width=50)
        for topic_score in scored_topics:
            topic_display = topic_score.topic[:40] + "..." if len(topic_score.topic) > 40 else topic_score.topic
            reasons_display = ", ".join(topic_score.reasons[:3])
            table.add_row(
                topic_display,
                f"{topic_score.score:.1f}",
                reasons_display,
            )
        console.print(table)

    def select_topics_for_notebooks(
        self,
        video_topics_by_notebook: Dict[str, List[str]],
        max_total: int = 15,
    ) -> Tuple[Dict[str, List[str]], int]:
        """Select topics distributed across notebooks.

        Ensures quota is distributed optimally across notebooks while selecting best topics.

        Args:
            video_topics_by_notebook: Dict of notebook_id -> list of video topics
            max_total: Maximum total topics to select (default: 15)

        Returns:
            Tuple of:
            - Dict of notebook_id -> list of selected topics
            - int: Total topics selected
        """
        if not video_topics_by_notebook:
            return {}, 0
        # Flatten all topics with notebook info
        all_scored = []
        for notebook_id, topics in video_topics_by_notebook.items():
            for topic in topics:
                scored = self.score_topic(topic)
                all_scored.append((notebook_id, scored))
        # Sort by score
        all_scored.sort(key=lambda x: x[1].score, reverse=True)
        # Select up to max_total
        result = {}
        selected_count = 0
        for notebook_id, scored in all_scored:
            if selected_count >= max_total:
                break
            if notebook_id not in result:
                result[notebook_id] = []
            result[notebook_id].append(scored.topic)
            selected_count += 1
        logger.info(f"Distributed {selected_count} topics across {len(result)} notebooks")
        return result, selected_count
