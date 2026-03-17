#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
NotebookLM 客户端封装

封装 notebooklm-py 库的核心功能
增强版：支持认证自动刷新、RPC错误重试、断点续传
"""

import asyncio
import json
import logging
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple, Callable, Any
from contextlib import asynccontextmanager

from rich.console import Console
from rich.panel import Panel

console = Console()
logger = logging.getLogger(__name__)

# 导入认证管理器
from src.auth.auth_manager import create_auth_manager, AuthManager

# 认证过期检测模式
AUTH_EXPIRED_PATTERNS = [
    "accounts.google.com",
    "ServiceLogin",
    "InteractiveLogin",
    "authentication",
    "expired",
    "unauthorized",
    "re-authenticate",
    "401",
    "403",
    "permission denied",
]

# RPC 错误检测模式（增强版）
RPC_ERROR_PATTERNS = [
    "No result found for RPC ID",
    "rate limit",
    "RateLimitError",
    "timeout",
    "USER_DISPLAYABLE_ERROR",
    "GET_NOTEBOOK failed",
    "LIST_ARTIFACTS failed",
    "GENERATE_ARTIFACT failed",
    "HTTP 502",
    "HTTP 503",
    "HTTP 429",
    "Service Unavailable",
    "Bad Gateway",
    "temporarily unavailable",
    "quota",
    "capacity",
]

# 配额耗尽检测模式
QUOTA_EXHAUSTED_PATTERNS = [
    "quota",
    "capacity",
    "rate limit",
    "HTTP 429",
    "too many requests",
    "limit exceeded",
]


class QuotaManager:
    """API配额管理器

    用于跟踪和限制API调用频率，避免触发配额限制
    """

    def __init__(self, hourly_limit: int = 50, cooldown_minutes: int = 5):
        self.hourly_limit = hourly_limit
        self.cooldown_minutes = cooldown_minutes
        self.requests = []  # 存储请求时间戳
        self._last_cooldown = 0

    def record_request(self):
        """记录一次API请求"""
        self.requests.append(time.time())
        # 清理超过1小时的记录
        self._cleanup()

    def _cleanup(self):
        """清理过期记录"""
        cutoff = time.time() - 3600
        self.requests = [t for t in self.requests if t > cutoff]

    def get_current_count(self) -> int:
        """获取当前小时内的请求数"""
        self._cleanup()
        return len(self.requests)

    def is_approaching_limit(self) -> bool:
        """检查是否接近限制"""
        return self.get_current_count() >= self.hourly_limit * 0.8

    async def wait_if_needed(self):
        """如果需要，等待到下一小时"""
        if self.get_current_count() >= self.hourly_limit:
            # 计算到下一小时的等待时间
            now = time.time()
            oldest_request = min(self.requests) if self.requests else now
            wait_until = oldest_request + 3600
            wait_time = max(0, wait_until - now)

            if wait_time > 0:
                logger.warning(f"达到API配额限制，等待 {wait_time:.0f} 秒...")
                await asyncio.sleep(wait_time)

    def should_cooldown(self) -> bool:
        """检查是否需要冷却"""
        now = time.time()
        # 如果距离上次冷却超过冷却期，返回False（不需要冷却）
        return (now - self._last_cooldown) < (self.cooldown_minutes * 60)

    def mark_cooldown(self):
        """标记冷却开始"""
        self._last_cooldown = time.time()


class NotebookLMClient:
    """NotebookLM 客户端封装（增强版 v2.0）

    新增功能：
    - 认证自动刷新：检测认证过期并自动重新登录
    - RPC 错误重试：对临时性错误进行指数退避重试
    - 连接健康检查：定期检查连接状态
    - 配额保护：监控API调用频率，避免触发限制
    - 智能冷却：连续失败时自动延长等待时间
    """

    def __init__(self, auth_storage_path: Path, request_timeout: int = 120):
        self.auth_storage_path = auth_storage_path
        self.request_timeout = request_timeout
        self._client = None
        self._is_connected = False
        self._last_activity_time = 0
        self._auth_check_interval = 1800  # 30分钟检查一次认证状态
        self._consecutive_failures = 0
        self._max_consecutive_failures = 5  # 连续失败5次后重新认证
        self._quota_manager = QuotaManager(hourly_limit=50, cooldown_minutes=5)
        self._global_cooldown_until = 0  # 全局冷却结束时间
        self._auth_manager: Optional[AuthManager] = None  # 认证管理器（延迟初始化）

    async def _get_auth_manager(self) -> AuthManager:
        """获取或创建认证管理器"""
        if self._auth_manager is None:
            self._auth_manager = await create_auth_manager(
                primary_path=self.auth_storage_path,
                backup_paths=[
                    Path.home() / ".notebooklm" / "storage_state.json",
                    Path.home() / ".notebooklm" / "storage_state_backup.json",
                    Path(".auth/fallback_storage.json")
                ]
            )
        return self._auth_manager

    async def connect(self):
        """连接到 NotebookLM"""
        # 首先确保认证有效
        auth_manager = await self._get_auth_manager()
        is_authenticated = await auth_manager.ensure_authenticated()

        if not is_authenticated:
            raise Exception("认证验证失败，请运行 python quick_auth.py 进行认证")

        # 获取最佳可用认证路径
        best_auth_path = await auth_manager.get_valid_auth_path()
        if best_auth_path:
            logger.info(f"使用认证路径: {best_auth_path}")
            # 更新当前认证路径
            self.auth_storage_path = best_auth_path

        from notebooklm import NotebookLMClient as _NotebookLMClient

        self._client = await _NotebookLMClient.from_storage(
            path=str(self.auth_storage_path),
            timeout=self.request_timeout
        )
        await self._client.__aenter__()
        self._is_connected = True
        self._last_activity_time = time.time()
        self._consecutive_failures = 0
        return self

    async def disconnect(self):
        """断开连接"""
        if self._client and self._is_connected:
            try:
                await self._client.__aexit__(None, None, None)
            except Exception as e:
                logger.warning(f"断开连接时出错: {e}")
            finally:
                self._is_connected = False

    async def __aenter__(self):
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.disconnect()

    def _is_auth_expired_error(self, error: Exception) -> bool:
        """检查是否为认证过期错误"""
        error_str = str(error).lower()
        return any(pattern.lower() in error_str for pattern in AUTH_EXPIRED_PATTERNS)

    def _is_rpc_temporary_error(self, error: Exception) -> bool:
        """检查是否为临时性 RPC 错误（可重试）"""
        error_str = str(error)
        return any(pattern in error_str for pattern in RPC_ERROR_PATTERNS)

    async def _check_and_refresh_auth(self) -> bool:
        """检查认证状态并在需要时刷新（增强版 - 使用AuthManager）

        Returns:
            是否需要重试操作
        """
        current_time = time.time()

        # 检查全局冷却
        if current_time < self._global_cooldown_until:
            wait_time = self._global_cooldown_until - current_time
            logger.info(f"全局冷却中，等待 {wait_time:.0f} 秒...")
            await asyncio.sleep(wait_time)
            return True

        # 检查是否接近API配额限制
        if self._quota_manager.is_approaching_limit():
            logger.warning(f"接近API配额限制 ({self._quota_manager.get_current_count()}/{self._quota_manager.hourly_limit})")
            await self._quota_manager.wait_if_needed()

        # 使用AuthManager检查认证健康状态
        if current_time - self._last_activity_time > self._auth_check_interval:
            logger.info("检查认证状态...")
            try:
                auth_manager = await self._get_auth_manager()
                health_status = await auth_manager.get_health_status()

                # 根据健康状态决定是否需要刷新
                if not health_status.is_healthy:
                    logger.warning(f"认证不健康: {health_status.message}")
                    if health_status.score < 50:
                        # 健康评分低于50，需要立即刷新
                        return await self._refresh_auth()

                # 尝试一个简单的 API 调用来验证认证
                if self._client:
                    await self._client.notebooks.list()
                    self._last_activity_time = current_time
                    logger.debug("认证状态有效")
                    return False

            except Exception as e:
                if self._is_auth_expired_error(e):
                    logger.warning("检测到认证过期，尝试重新认证")
                    return await self._refresh_auth()
                elif self._is_rpc_temporary_error(e):
                    # RPC错误可能是配额问题，进入冷却
                    await self._enter_cooldown(reason="RPC错误", minutes=5)

        # 连续失败过多时也尝试重新认证
        if self._consecutive_failures >= self._max_consecutive_failures:
            logger.warning(f"连续失败 {self._consecutive_failures} 次，先进入冷却再尝试重新认证")
            await self._enter_cooldown(reason="连续失败", minutes=3)
            return await self._refresh_auth()

        return False

    async def _enter_cooldown(self, reason: str = "", minutes: int = 5):
        """进入冷却期

        Args:
            reason: 冷却原因
            minutes: 冷却时长（分钟）
        """
        cooldown_seconds = minutes * 60
        self._global_cooldown_until = time.time() + cooldown_seconds
        self._quota_manager.mark_cooldown()
        logger.warning(f"进入冷却期: {reason}，等待 {minutes} 分钟...")
        console.print(f"[yellow]冷却中: {reason}，等待 {minutes} 分钟...[/yellow]")
        await asyncio.sleep(cooldown_seconds)
        self._global_cooldown_until = 0

    async def _refresh_auth(self) -> bool:
        """刷新认证（增强版 - 使用AuthManager）

        Returns:
            是否刷新成功
        """
        try:
            # 断开现有连接
            await self.disconnect()

            console.print("[yellow]认证已过期或无效，正在重新认证...[/yellow]")

            # 使用AuthManager进行认证
            auth_manager = await self._get_auth_manager()

            # 尝试浏览器认证
            success = await self._login_with_browser()

            if success:
                # 备份认证到所有路径
                await auth_manager.backup_auth(self.auth_storage_path)

                # 重新连接
                await self.connect()
                self._consecutive_failures = 0
                self._global_cooldown_until = 0  # 清除冷却
                console.print("[green]重新认证成功！[/green]")
                return True
            else:
                console.print("[red]重新认证失败，请运行 python quick_auth.py 手动认证[/red]")
                return False

        except Exception as e:
            logger.error(f"刷新认证失败: {e}")
            console.print(f"[red]刷新认证失败: {e}[/red]")
            return False

    @asynccontextmanager
    async def _with_retry(self, operation_name: str = "operation", max_retries: int = 3):
        """带重试的上下文管理器

        Args:
            operation_name: 操作名称（用于日志）
            max_retries: 最大重试次数
        """
        last_error = None
        for attempt in range(max_retries):
            try:
                yield
                self._consecutive_failures = 0
                self._last_activity_time = time.time()
                return
            except Exception as e:
                last_error = e
                self._consecutive_failures += 1

                # 检查是否为认证错误
                if self._is_auth_expired_error(e):
                    logger.warning(f"{operation_name}: 认证错误")
                    if await self._refresh_auth():
                        continue  # 重新认证成功，重试
                    else:
                        raise  # 重新认证失败，抛出异常

                # 检查是否为可重试的临时错误
                if self._is_rpc_temporary_error(e) and attempt < max_retries - 1:
                    delay = min(60 * (2 ** attempt), 300)  # 指数退避，最大5分钟
                    logger.warning(f"{operation_name}: 临时错误，{delay}秒后重试 (尝试 {attempt + 1}/{max_retries})")
                    await asyncio.sleep(delay)
                    continue

                # 其他错误或达到最大重试次数
                raise

        # 如果所有重试都失败
        if last_error:
            raise last_error

    async def ensure_authenticated(self) -> bool:
        """确保已认证（增强版 - 使用AuthManager）

        Returns:
            是否认证成功
        """
        console.print(Panel("[bold blue]认证检查（增强版）[/bold blue]", expand=False))

        try:
            # 使用AuthManager检查认证状态
            auth_manager = await self._get_auth_manager()
            health_status = await auth_manager.get_health_status()

            if health_status.is_healthy:
                console.print(f"[green]认证有效！健康评分: {health_status.score}/100 ({health_status.status})[/green]")

                # 检查是否需要预防性刷新
                if health_status.status == "warning":
                    console.print(f"[yellow]提示: {health_status.message}[/yellow]")

                # 尝试连接验证
                await self.connect()
                notebooks = await self._client.notebooks.list()
                console.print(f"[green]连接成功！当前有 {len(notebooks)} 个笔记本[/green]")
                return True
            else:
                console.print(f"[yellow]认证无效或已过期: {health_status.message}[/yellow]")
                await self.disconnect()

        except Exception as e:
            console.print(f"[yellow]认证检查失败: {e}[/yellow]")
            await self.disconnect()

        # 需要重新登录
        console.print("[yellow]请运行 python quick_auth.py 进行认证[/yellow]")
        return False

    async def _login_with_browser(self) -> bool:
        """使用浏览器登录（增强版 - 自动备份到所有路径）

        Returns:
            是否登录成功
        """
        console.print("[cyan]正在打开浏览器进行 Google 账户认证...[/cyan]")
        console.print("[yellow]请在浏览器中完成 Google 登录[/yellow]")

        try:
            from playwright.async_api import async_playwright

            browser_data_dir = self.auth_storage_path.parent / "browser_data"
            browser_data_dir.mkdir(parents=True, exist_ok=True)

            async with async_playwright() as p:
                browser = await p.chromium.launch_persistent_context(
                    user_data_dir=str(browser_data_dir),
                    headless=False,
                    channel="chromium",
                    args=['--disable-blink-features=AutomationControlled']
                )

                page = await browser.new_page()
                await page.goto("https://notebooklm.google.com/", wait_until="networkidle")

                console.print("[yellow]等待登录完成...[/yellow]")

                # 等待登录成功 - 检查 URL 不再包含 accounts.google.com
                max_wait = 300  # 5分钟
                start_time = time.time()

                while time.time() - start_time < max_wait:
                    current_url = page.url
                    if "notebooklm.google.com" in current_url and "accounts.google.com" not in current_url:
                        console.print("[green]检测到登录成功！[/green]")

                        # 保存认证状态到主路径
                        self.auth_storage_path.parent.mkdir(parents=True, exist_ok=True)
                        await browser.storage_state(path=str(self.auth_storage_path))
                        console.print(f"[green]认证状态已保存到: {self.auth_storage_path}[/green]")

                        # 使用AuthManager备份到所有路径
                        auth_manager = await self._get_auth_manager()
                        await auth_manager.backup_auth(self.auth_storage_path)
                        console.print("[green]认证已备份到所有路径（4个路径冗余）[/green]")

                        await browser.close()
                        return True

                    await asyncio.sleep(2)

                console.print("[red]登录超时[/red]")
                await browser.close()
                return False

        except Exception as e:
            console.print(f"[red]登录过程出错: {e}[/red]")
            import traceback
            traceback.print_exc()
            return False

    async def list_notebooks(self) -> List:
        """列出所有笔记本"""
        return await self._client.notebooks.list()

    async def create_notebook(self, title: str) -> str:
        """创建笔记本

        Args:
            title: 笔记本标题

        Returns:
            笔记本 ID
        """
        notebook = await self._client.notebooks.create(title=title)
        return notebook.id

    async def get_or_create_notebook(self, title: str) -> Tuple[str, bool]:
        """获取或创建笔记本

        Args:
            title: 笔记本标题

        Returns:
            (笔记本ID, 是否新创建)
        """
        notebooks = await self.list_notebooks()

        for nb in notebooks:
            if nb.title == title:
                return nb.id, False

        notebook_id = await self.create_notebook(title)
        return notebook_id, True

    async def upload_file(self, notebook_id: str, file_path: Path, max_retries: int = 3) -> Optional[str]:
        """上传文件到笔记本（带重试机制）

        Args:
            notebook_id: 笔记本 ID
            file_path: 文件路径
            max_retries: 最大重试次数，默认3次

        Returns:
            源文件 ID
        """
        import asyncio

        for attempt in range(max_retries):
            try:
                # 使用正确的 API：file_path 参数直接传入路径
                result = await self._client.sources.add_file(
                    notebook_id=notebook_id,
                    file_path=str(file_path)
                )
                return result.id if hasattr(result, 'id') else None
            except Exception as e:
                error_msg = str(e)
                logger.error(f"上传文件失败 {file_path.name} (尝试 {attempt + 1}/{max_retries}): {e}")

                # 如果是网络错误或连接中断，进行重试
                if "disconnected" in error_msg.lower() or "connection" in error_msg.lower():
                    if attempt < max_retries - 1:
                        # 等待一段时间后重试
                        wait_time = (attempt + 1) * 5  # 递增等待时间：5秒、10秒、15秒
                        logger.info(f"等待 {wait_time} 秒后重试...")
                        await asyncio.sleep(wait_time)
                        continue

                # 最后一次尝试或非网络错误，直接返回失败
                return None

        return None

    async def list_sources(self, notebook_id: str) -> List:
        """列出笔记本中的所有源文件"""
        return await self._client.sources.list(notebook_id)

    async def check_sources_processed(self, notebook_id: str) -> Tuple[int, int]:
        """检查源文件处理状态

        Args:
            notebook_id: 笔记本 ID

        Returns:
            (已处理数量, 总数量)
        """
        sources = await self.list_sources(notebook_id)
        total = len(sources)
        processed = sum(1 for s in sources if getattr(s, 'processed', True))
        return processed, total

    async def configure_chat(
        self,
        notebook_id: str,
        role_prompt: str,
        response_length: str = "LONGER"
    ):
        """配置笔记本对话设置

        Args:
            notebook_id: 笔记本 ID
            role_prompt: 角色设定提示词
            response_length: 回答长度 (DEFAULT/LONGER/SHORTER)
        """
        from notebooklm.rpc import ChatGoal, ChatResponseLength

        length_map = {
            "DEFAULT": ChatResponseLength.DEFAULT,
            "LONGER": ChatResponseLength.LONGER,
            "SHORTER": ChatResponseLength.SHORTER,
        }

        await self._client.chat.configure(
            notebook_id=notebook_id,
            goal=ChatGoal.CUSTOM,
            custom_prompt=role_prompt,
            response_length=length_map.get(response_length, ChatResponseLength.LONGER)
        )

    async def ask(self, notebook_id: str, question: str) -> str:
        """向笔记本提问

        Args:
            notebook_id: 笔记本 ID
            question: 问题

        Returns:
            回答内容
        """
        result = await self._client.chat.ask(
            notebook_id=notebook_id,
            question=question
        )
        return result.answer

    async def generate_report(
        self,
        notebook_id: str,
        custom_prompt: str,
        source_ids: Optional[List[str]] = None,
        language: str = "zh",
        title: Optional[str] = None,
        max_retries: int = 5
    ) -> Tuple[str, str]:
        """生成自定义报告（带重试、认证刷新和配额保护）

        Args:
            notebook_id: 笔记本 ID
            custom_prompt: 自定义提示词
            source_ids: 源文件 ID 列表
            language: 语言代码 (默认中文)
            title: 成果文件标题 (如果不指定，将使用自定义提示词的前50字符)
            max_retries: 最大重试次数

        Returns:
            (任务 ID, 状态) - 状态为 "success" 或 "failed"
        """
        from notebooklm.rpc import ReportFormat

        # 在提示词开头明确指定成果文件标题
        if title:
            # 将标题信息嵌入提示词，确保 NotebookLM 使用正确的标题
            title_instruction = f"\n\n【重要】请将本成果文件标题设为：{title}\n"
            enhanced_prompt = custom_prompt + title_instruction
        else:
            enhanced_prompt = custom_prompt

        last_error = None
        for attempt in range(max_retries):
            try:
                # 检查配额限制
                await self._quota_manager.wait_if_needed()

                # 检查认证状态
                if await self._check_and_refresh_auth():
                    logger.info("认证已刷新，重试生成报告")

                # 记录API请求
                self._quota_manager.record_request()

                result = await self._client.artifacts.generate_report(
                    notebook_id=notebook_id,
                    report_format=ReportFormat.CUSTOM,
                    custom_prompt=enhanced_prompt,
                    source_ids=source_ids,
                    language=language
                )

                if result.status == "failed":
                    error_msg = result.error or "未知错误"
                    logger.error(f"报告生成失败: {error_msg}")
                    console.print(f"      [red]API返回失败: {error_msg[:100]}[/red]")
                    return result.task_id, "failed"

                if not result.task_id:
                    logger.error("报告生成返回空任务ID")
                    return "", "failed"

                # 成功，重置失败计数
                self._consecutive_failures = 0
                self._last_activity_time = time.time()
                return result.task_id, "success"

            except Exception as e:
                last_error = e
                error_str = str(e)
                self._consecutive_failures += 1

                # 提取更有用的错误信息并确定延迟策略
                if "RateLimitError" in error_str or "rate limit" in error_str.lower():
                    error_msg = "API速率限制"
                    delay = 180  # 速率限制等待3分钟
                    await self._enter_cooldown(reason=error_msg, minutes=3)
                elif "HTTP 429" in error_str or "too many requests" in error_str.lower():
                    error_msg = "请求过多"
                    delay = 300  # 429错误等待5分钟
                    await self._enter_cooldown(reason=error_msg, minutes=5)
                elif "No result found for RPC ID" in error_str or "GET_NOTEBOOK failed" in error_str or "LIST_ARTIFACTS failed" in error_str:
                    error_msg = "RPC响应异常"
                    delay = 120  # RPC错误等待2分钟
                    # 连续RPC错误可能需要冷却
                    if self._consecutive_failures >= 3:
                        await self._enter_cooldown(reason="连续RPC错误", minutes=5)
                elif "HTTP 502" in error_str or "HTTP 503" in error_str or "Bad Gateway" in error_str:
                    error_msg = "服务器临时错误"
                    delay = 60  # 服务器错误等待1分钟
                elif "USER_DISPLAYABLE_ERROR" in error_str:
                    error_msg = "API配额或限制错误"
                    delay = 300  # 配额错误等待5分钟
                    await self._enter_cooldown(reason=error_msg, minutes=5)
                elif "timeout" in error_str.lower():
                    error_msg = "请求超时"
                    delay = 90
                elif self._is_auth_expired_error(e):
                    error_msg = "认证过期"
                    if await self._refresh_auth():
                        continue  # 重新认证成功，重试
                    return "", "failed"
                else:
                    error_msg = error_str[:200]
                    delay = 60

                logger.error(f"生成报告异常 (尝试 {attempt + 1}/{max_retries}): {error_msg}")

                if attempt < max_retries - 1:
                    console.print(f"      [yellow]{error_msg}，{delay}秒后重试 ({attempt + 1}/{max_retries})[/yellow]")
                    await asyncio.sleep(delay)
                else:
                    console.print(f"      [red]最终失败: {error_msg[:100]}[/red]")
                    # 最终失败后进入长时间冷却
                    await self._enter_cooldown(reason="最终失败", minutes=10)

        return "", "failed"

    async def wait_for_artifact(
        self,
        notebook_id: str,
        task_id: str,
        timeout: float = 600.0
    ) -> Tuple[bool, str]:
        """等待 Artifact 生成完成

        Args:
            notebook_id: 笔记本 ID
            task_id: 任务 ID
            timeout: 超时时间（秒）

        Returns:
            (是否成功, 状态描述)
        """
        if not task_id:
            return False, "无任务ID"

        try:
            status = await self._client.artifacts.wait_for_completion(
                notebook_id=notebook_id,
                task_id=task_id,
                timeout=timeout,
                initial_interval=5.0,
                max_interval=30.0
            )

            if status.is_complete:
                return True, "完成"
            elif status.is_failed:
                return False, f"失败: {status.error or '未知错误'}"
            else:
                return False, f"未完成: {status.status}"

        except TimeoutError:
            return False, f"超时 ({timeout}秒)"
        except Exception as e:
            return False, f"异常: {e}"

    async def download_report(
        self,
        notebook_id: str,
        output_path: Path,
        artifact_id: Optional[str] = None
    ) -> Tuple[bool, str]:
        """下载报告内容

        Args:
            notebook_id: 笔记本 ID
            output_path: 输出文件路径
            artifact_id: 指定的 Artifact ID（可选）

        Returns:
            (是否成功, 文件路径或错误信息)
        """
        try:
            result = await self._client.artifacts.download_report(
                notebook_id=notebook_id,
                output_path=str(output_path),
                artifact_id=artifact_id
            )
            return True, result
        except Exception as e:
            logger.error(f"下载报告失败: {e}")
            return False, str(e)

    async def list_artifacts(self, notebook_id: str) -> List:
        """列出笔记本中的所有 Artifact"""
        return await self._client.artifacts.list(notebook_id)

    async def download_artifact(
        self,
        artifact,
        output_path: Path
    ) -> bool:
        """下载 Artifact

        Args:
            artifact: Artifact 对象
            output_path: 输出路径

        Returns:
            是否下载成功
        """
        try:
            content = await self._client.artifacts.download(
                artifact_id=artifact.id,
                notebook_id=artifact.notebook_id
            )

            with open(output_path, 'wb') as f:
                f.write(content)

            return True
        except Exception as e:
            logger.error(f"下载 Artifact 失败: {e}")
            return False

    async def create_note(
        self,
        notebook_id: str,
        title: str,
        content: str
    ) -> str:
        """创建笔记

        Args:
            notebook_id: 笔记本 ID
            title: 笔记标题
            content: 笔记内容

        Returns:
            笔记 ID
        """
        note = await self._client.notes.create(
            notebook_id=notebook_id,
            title=title,
            content=content
        )
        return note.id

    async def start_deep_research(
        self,
        notebook_id: str,
        query: str,
        mode: str = "deep"
    ) -> dict:
        """启动 Deep Research

        Args:
            notebook_id: 笔记本 ID
            query: 研究问题
            mode: 研究模式 ("fast" 或 "deep")

        Returns:
            包含 task_id, report_id 等信息的字典
        """
        result = await self._client.research.start(
            notebook_id=notebook_id,
            query=query,
            source="web",
            mode=mode
        )
        return result  # {"task_id": ..., "report_id": ..., "notebook_id": ...}

    async def poll_research(
        self,
        notebook_id: str,
        task_id: str = None,
        timeout: int = 600
    ) -> dict:
        """轮询研究状态

        Args:
            notebook_id: 笔记本 ID
            task_id: 任务 ID (可选，用于匹配特定任务)
            timeout: 超时时间（秒）

        Returns:
            包含 status, sources, summary 等信息的字典
        """
        start_time = time.time()

        while time.time() - start_time < timeout:
            result = await self._client.research.poll(
                notebook_id=notebook_id
            )

            # 返回结果格式: {"status": ..., "task_id": ..., "sources": [...], "summary": ...}
            if result.get("status") == "completed":
                return result
            elif result.get("status") == "no_research":
                # 研究尚未开始，继续等待
                pass

            await asyncio.sleep(10)

        return {"status": "timeout"}

    async def import_research_sources(
        self,
        notebook_id: str,
        task_id: str,
        sources: list,
        max_sources: int = 10
    ) -> list:
        """导入研究发现来源到笔记本

        Args:
            notebook_id: 笔记本 ID
            task_id: 研究任务 ID
            sources: 来源列表 (每个包含 url 和 title)
            max_sources: 最大导入数量

        Returns:
            已导入的来源列表
        """
        if not sources:
            return []

        # 限制导入数量
        sources_to_import = sources[:max_sources]

        imported = await self._client.research.import_sources(
            notebook_id=notebook_id,
            task_id=task_id,
            sources=sources_to_import
        )

        return imported

    async def sync_sources(
        self,
        notebook_id: str,
        local_files: List[Path],
        delete_orphaned: bool = True
    ) -> Tuple[int, int, int]:
        """同步本地文件与笔记本源文件

        Args:
            notebook_id: 笔记本 ID
            local_files: 本地文件列表
            delete_orphaned: 是否删除孤立文件（远程有但本地没有的）

        Returns:
            (新增数量, 删除数量, 跳过数量)
        """
        added = 0
        deleted = 0
        skipped = 0

        # 获取远程源文件列表
        remote_sources = await self.list_sources(notebook_id)
        remote_map = {s.title: s for s in remote_sources}

        # 本地文件名集合
        local_names = {f.name for f in local_files}

        # 上传本地有但远程没有的文件
        for file_path in local_files:
            if file_path.name not in remote_map:
                source_id = await self.upload_file(notebook_id, file_path)
                if source_id:
                    added += 1
                    console.print(f"    [green]↑ 上传: {file_path.name}[/green]")
                else:
                    console.print(f"    [red]X 上传失败: {file_path.name}[/red]")
            else:
                skipped += 1

        # 删除远程有但本地没有的文件
        if delete_orphaned:
            for source in remote_sources:
                if source.title not in local_names:
                    try:
                        await self.delete_source(notebook_id, source.id)
                        deleted += 1
                        console.print(f"    [yellow]↓ 删除: {source.title}[/yellow]")
                    except Exception as e:
                        logger.error(f"删除源文件失败 {source.title}: {e}")

        return added, deleted, skipped

    async def delete_source(self, notebook_id: str, source_id: str) -> bool:
        """删除源文件

        Args:
            notebook_id: 笔记本 ID
            source_id: 源文件 ID

        Returns:
            是否删除成功
        """
        try:
            await self._client.sources.delete(
                notebook_id=notebook_id,
                source_id=source_id
            )
            return True
        except Exception as e:
            logger.error(f"删除源文件失败: {e}")
            return False

    async def clear_studio(self, notebook_id: str, preserve_patterns: list = None, clear_notes: bool = True) -> int:
        """清空 Studio 中的所有成果文件和笔记

        Args:
            notebook_id: 笔记本 ID
            preserve_patterns: 保留的标题模式列表（如 ["目录框架", "Outline"]）
            clear_notes: 是否同时清除笔记（默认 True）

        Returns:
            删除的成果文件+笔记数量
        """
        deleted_count = 0
        preserved_count = 0
        preserve_patterns = preserve_patterns or []

        try:
            # 1. 清除 Artifacts（成果文件）
            artifacts = await self._client.artifacts.list(notebook_id)
            console.print(f"    [dim]Studio 中找到 {len(artifacts)} 个成果文件[/dim]")
            for artifact in artifacts:
                console.print(f"    [dim]  - {artifact.title}[/dim]")
                # 检查是否需要保留
                should_preserve = False
                for pattern in preserve_patterns:
                    if pattern in artifact.title:
                        should_preserve = True
                        preserved_count += 1
                        console.print(f"    [dim]保留成果: {artifact.title}[/dim]")
                        break

                if should_preserve:
                    continue

                try:
                    await self._client.artifacts.delete(
                        notebook_id=notebook_id,
                        artifact_id=artifact.id
                    )
                    deleted_count += 1
                    console.print(f"    [dim]删除成果: {artifact.title}[/dim]")
                except Exception as e:
                    logger.error(f"删除成果失败 {artifact.title}: {e}")

            # 2. 清除 Notes（笔记，包括目录框架）
            if clear_notes:
                notes = await self._client.notes.list(notebook_id)
                console.print(f"    [dim]Studio 中找到 {len(notes)} 个笔记[/dim]")
                for note in notes:
                    console.print(f"    [dim]  - {note.title}[/dim]")
                    # 检查是否需要保留
                    should_preserve = False
                    for pattern in preserve_patterns:
                        if pattern in note.title:
                            should_preserve = True
                            preserved_count += 1
                            console.print(f"    [dim]保留笔记: {note.title}[/dim]")
                            break

                    if should_preserve:
                        continue

                    try:
                        await self._client.notes.delete(
                            notebook_id=notebook_id,
                            note_id=note.id
                        )
                        deleted_count += 1
                        console.print(f"    [dim]删除笔记: {note.title}[/dim]")
                    except Exception as e:
                        logger.error(f"删除笔记失败 {note.title}: {e}")

            if preserved_count > 0:
                console.print(f"  [green]保留了 {preserved_count} 个文件[/green]")

            return deleted_count

        except Exception as e:
            logger.error(f"清空 Studio 失败: {e}")
            return deleted_count

    async def get_source_count(self, notebook_id: str) -> int:
        """获取笔记本中的源文件数量

        Args:
            notebook_id: 笔记本 ID

        Returns:
            源文件数量
        """
        sources = await self.list_sources(notebook_id)
        return len(sources)

    async def generate_book_title(self, notebook_id: str) -> str:
        """根据笔记本来源自动生成专著书名（自主选题模式）

        Args:
            notebook_id: 笔记本 ID

        Returns:
            生成的书名
        """
        prompt = """请根据笔记本中的所有来源资料，分析这些资料的核心主题、关键内容和研究方向，
然后为这些资料最合适的专著书名。

要求：
1. 书名应该简洁有力，能够准确概括资料的核心内容
2. 书名应该具有专业性和学术性
3. 书名不宜过长，建议在10-20个字之间

请直接输出书名，不要有其他内容。"""

        result = await self.ask(notebook_id, prompt)
        # 清理结果，移除可能的引号和空格
        title = result.strip().strip('"').strip('"').strip()
        return title

    async def generate_video(
        self,
        notebook_id: str,
        video_format: str = "EXPLAINER",
        video_style: str = "AUTO_SELECT",
        language: str = "zh",
        instructions: Optional[str] = None
    ) -> Tuple[str, str]:
        """生成短视频

        Args:
            notebook_id: 笔记本 ID
            video_format: 视频格式 (EXPLAINER/BRIEF)
            video_style: 视频风格 (AUTO_SELECT/CLASSIC/WHITEBOARD/ANIME/etc.)
            language: 语言代码 (默认 zh)
            instructions: 视频生成指令

        Returns:
            (任务 ID, 状态) - 状态为 "success" 或 "failed"
        """
        from notebooklm.rpc import VideoFormat, VideoStyle

        # 映射格式
        format_map = {
            "EXPLAINER": VideoFormat.EXPLAINER,
            "BRIEF": VideoFormat.BRIEF,
        }

        # 映射风格
        style_map = {
            "AUTO_SELECT": VideoStyle.AUTO_SELECT,
            "CLASSIC": VideoStyle.CLASSIC,
            "WHITEBOARD": VideoStyle.WHITEBOARD,
            "KAWAII": VideoStyle.KAWAII,
            "ANIME": VideoStyle.ANIME,
            "WATERCOLOR": VideoStyle.WATERCOLOR,
            "RETRO_PRINT": VideoStyle.RETRO_PRINT,
            "HERITAGE": VideoStyle.HERITAGE,
            "PAPER_CRAFT": VideoStyle.PAPER_CRAFT,
        }

        try:
            result = await self._client.artifacts.generate_video(
                notebook_id=notebook_id,
                video_format=format_map.get(video_format, VideoFormat.EXPLAINER),
                video_style=style_map.get(video_style, VideoStyle.AUTO_SELECT),
                language=language,
                instructions=instructions,
            )

            if result and hasattr(result, 'task_id') and result.task_id:
                return result.task_id, "success"
            else:
                return "", "failed"

        except Exception as e:
            logger.error(f"视频生成失败: {e}")
            return "", f"failed: {str(e)}"

    async def wait_for_video(
        self,
        notebook_id: str,
        task_id: str,
        timeout: float = 900.0,
        check_interval: float = 30.0
    ) -> Tuple[bool, str]:
        """等待视频生成完成

        Args:
            notebook_id: 笔记本 ID
            task_id: 任务 ID
            timeout: 超时时间（秒）
            check_interval: 检查间隔（秒）

        Returns:
            (是否成功, 状态描述)
        """
        if not task_id:
            return False, "无任务ID"

        try:
            status = await self._client.artifacts.wait_for_completion(
                notebook_id=notebook_id,
                task_id=task_id,
                timeout=timeout,
                initial_interval=check_interval,
                max_interval=60.0
            )

            if status.is_complete:
                return True, "完成"
            elif status.is_failed:
                return False, f"失败: {status.error or '未知错误'}"
            else:
                return False, f"未完成: {status.status}"

        except TimeoutError:
            return False, f"超时 ({timeout}秒)"
        except Exception as e:
            return False, f"异常: {e}"

    async def download_video(
        self,
        notebook_id: str,
        output_path: Path,
        artifact_id: str
    ) -> Tuple[bool, str]:
        """下载视频

        Args:
            notebook_id: 笔记本 ID
            output_path: 输出文件路径
            artifact_id: Artifact ID

        Returns:
            (是否成功, 文件路径或错误信息)
        """
        try:
            await self._client.artifacts.download_video(
                notebook_id=notebook_id,
                output_path=str(output_path),
                artifact_id=artifact_id,
            )
            return True, str(output_path)
        except Exception as e:
            logger.error(f"下载视频失败: {e}")
            return False, str(e)


def parse_outline(content: str, book_title: str) -> List[dict]:
    """解析目录框架内容

    Args:
        content: 目录框架原始内容
        book_title: 专著标题

    Returns:
        章节列表
    """
    chapters = []

    # 匹配一级目录：第X章 标题
    level1_pattern = r'第(\d+)章\s+(.+?)(?:\n|$)'
    # 匹配二级目录：X.X 标题 [目标字数: XXXX字]
    level2_pattern = r'(\d+)\.(\d+)\s+(.+?)(?:\s*\[目标字数:\s*(\d+)字\])?'

    level1_matches = list(re.finditer(level1_pattern, content))

    for i, match in enumerate(level1_matches):
        level1_num = int(match.group(1))
        level1_title = match.group(2).strip()

        # 查找该一级目录下的二级目录
        start = match.end()
        end = level1_matches[i + 1].start() if i + 1 < len(level1_matches) else len(content)
        section_text = content[start:end]

        for level2_match in re.finditer(level2_pattern, section_text):
            level2_num = int(level2_match.group(2))
            level2_title = level2_match.group(3).strip()
            target_words = int(level2_match.group(4)) if level2_match.group(4) else 3000

            chapters.append({
                'level1_index': level1_num,
                'level1_title': level1_title,
                'level2_index': level2_num,
                'level2_title': level2_title,
                'target_words': target_words,
            })

    return chapters
