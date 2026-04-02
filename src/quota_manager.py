#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Video Quota Management System

This module manages NotebookLM video generation quotas:
- Tracks daily video generation count
- Prevents exceeding Google's limits
- Persists quota state across restarts
"""

import json
import logging
from datetime import date
from pathlib import Path
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field
from rich.console import Console

console = Console()
logger = logging.getLogger(__name__)


@dataclass
class QuotaState:
    """Quota state data class"""
    date: str  # ISO date (YYYY-MM-DD)
    total_generated: int = 0
    total_failed: int = 0
    total_skipped: int = 0
    videos_generated: List[Dict[str, Any]] = field(default_factory=list)
    failures: List[Dict[str, Any]] = field(default_factory=list)


class VideoQuotaManager:
    """Manages video generation quotas

    NotebookLM Pro has a daily limit of approximately 20 video overviews per day.
    This manager:
    - Tracks daily generation count
    - Persists state to disk
    - Prevents exceeding quotas
    """

    # NotebookLM Pro daily limit
    DAILY_LIMIT = 20
    # Default limit for safety margin
    DEFAULT_MAX_VIDEOS = 15
    # Quota state file path
    QUOTA_STATE_FILE = ".video_quota.json"

    def __init__(self, project_dir: Path, max_daily: int = DEFAULT_MAX_VIDEOS):
        """Initialize quota manager.

        Args:
            project_dir: Project root directory
            max_daily: Maximum videos per day (default: 15)
        """
        self.project_dir = project_dir
        self.max_daily = max_daily
        self.state_file = project_dir / self.QUOTA_STATE_FILE
        self._state: Optional[QuotaState] = None
        self._load_state()

    def _load_state(self):
        """Load quota state from disk"""
        if self.state_file.exists():
            try:
                with open(self.state_file, encoding='utf-8') as f:
                    data = json.load(f)
                self._state = QuotaState(**data)
                # Check if date matches today
                today = date.today().isoformat()
                if self._state.date != today:
                    # Reset for new day
                    self._state = QuotaState(
                        date=today,
                        total_generated=0,
                        total_failed=0,
                        total_skipped=0,
                        videos_generated=[],
                        failures=[],
                    )
                    logger.info(f"Loaded quota state for {today}: {self._state.total_generated} videos generated")
            except Exception as e:
                logger.warning(f"Failed to load quota state: {e}")
                self._state = QuotaState(date=date.today().isoformat())
        else:
            logger.info("No previous quota state found, starting fresh")
            self._state = QuotaState(date=date.today().isoformat())

    def save_state(self):
        """Save quota state to disk"""
        if self._state:
            try:
                with open(self.state_file, 'w', encoding='utf-8') as f:
                    json.dump({
                        'date': self._state.date,
                        'total_generated': self._state.total_generated,
                        'total_failed': self._state.total_failed,
                        'total_skipped': self._state.total_skipped,
                        'videos_generated': self._state.videos_generated,
                        'failures': self._state.failures,
                    }, f, indent=2, ensure_ascii=False)
                logger.debug(f"Saved quota state: {self._state.total_generated} videos")
            except Exception as e:
                logger.error(f"Failed to save quota state: {e}")

    def get_remaining_quota(self) -> int:
        """Get remaining video generation quota for today.

        Returns:
            Number of videos that can still be generated
        """
        if self._state is None:
            self._load_state()
        return self.max_daily - self._state.total_generated

    def can_generate_video(self, video_title: str, notebook_name: str) -> bool:
        """Check if a video can be generated.

        Args:
            video_title: Title of the video
            notebook_name: Name of the notebook

        Returns:
            True if video can be generated, False otherwise
        """
        if self._state is None:
            self._load_state()
        # Check daily quota
        if self._state.total_generated >= self.max_daily:
            console.print(f"[yellow]Daily quota reached ({self._state.total_generated}/{self.max_daily})[/yellow]")
            return False
        # Check if already generated this video
        for video in self._state.videos_generated:
            if video.get('title') == video_title and video.get('notebook') == notebook_name:
                logger.info(f"Video already generated: {video_title}")
                return False
        return True

    def record_generation(self, video_title: str, notebook_name: str, task_id: str, success: bool = True):
        """Record a video generation.

        Args:
            video_title: Title of the video
            notebook_name: Name of the notebook
            task_id: Task ID
            success: Whether generation was successful
        """
        if self._state is None:
            self._load_state()
        if success:
            self._state.total_generated += 1
            self._state.videos_generated.append({
                'title': video_title,
                'notebook': notebook_name,
                'task_id': task_id,
                'timestamp': date.today().isoformat(),
            })
        else:
            self._state.total_failed += 1
            self._state.failures.append({
                'title': video_title,
                'notebook': notebook_name,
                'error': 'Generation failed',
                'timestamp': date.today().isoformat(),
            })
        self.save_state()
        console.print(f"[green]Video generation recorded: {video_title} ({self._state.total_generated}/{self.max_daily})[/green]")

    def record_skip(self, video_title: str, notebook_name: str, reason: str):
        """Record a skipped video.

        Args:
            video_title: Title of the video
            notebook_name: Name of the notebook
            reason: Reason for skipping
        """
        if self._state is None:
            self._load_state()
        self._state.total_skipped += 1
        logger.info(f"Skipped video: {video_title} - {reason}")

    def get_generation_stats(self) -> Dict[str, Any]:
        """Get generation statistics for today.

        Returns:
            Dict containing:
            - total_generated: Number of videos generated
            - total_failed: Number of failed generations
            - total_skipped: Number of skipped videos
            - remaining: Remaining quota
            - limit: Daily limit
        """
        if self._state is None:
            self._load_state()
        return {
            'total_generated': self._state.total_generated,
            'total_failed': self._state.total_failed,
            'total_skipped': self._state.total_skipped,
            'remaining': self.get_remaining_quota(),
            'limit': self.max_daily,
            'videos_generated': len(self._state.videos_generated),
            'failures': len(self._state.failures),
        }
