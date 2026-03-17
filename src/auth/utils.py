#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
认证工具模块 - 重试机制和装饰器
"""

import asyncio
import functools
import logging
from typing import Callable, TypeVar, ParamSpec, Any
from datetime import datetime

logger = logging.getLogger(__name__)

T = TypeVar('T')
P = ParamSpec('P')


def async_retry_with_backoff(
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    exponential_base: float = 2.0,
    jitter: bool = True,
    retry_on: tuple = (Exception,),
):
    """
    异步函数重试装饰器 - 指数退避策略

    Args:
        max_retries: 最大重试次数（默认3次）
        base_delay: 初始延迟秒数（默认1秒）
        max_delay: 最大延迟秒数（默认60秒）
        exponential_base: 指数退避基数（默认2）
        jitter: 是否添加随机抖动（默认True）
        retry_on: 需要重试的异常类型元组

    退避策略:
        第1次失败: 等待 base_delay 秒
        第2次失败: 等待 base_delay * exponential_base 秒
        第3次失败: 等待 base_delay * exponential_base^2 秒
        ...

    Example:
        @async_retry_with_backoff(max_retries=3, base_delay=1.0)
        async def fetch_data():
            # 可能失败的操作
            pass
    """
    def decorator(func: Callable[P, Any]) -> Callable[P, Any]:
        @functools.wraps(func)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> Any:
            last_exception = None

            for attempt in range(max_retries + 1):
                try:
                    if attempt > 0:
                        logger.info(f"重试 {func.__name__} (第 {attempt}/{max_retries} 次)")

                    result = await func(*args, **kwargs)

                    if attempt > 0:
                        logger.info(f"[OK] {func.__name__} 在第 {attempt + 1} 次尝试成功")

                    return result

                except retry_on as e:
                    last_exception = e

                    if attempt == max_retries:
                        # 最后一次尝试失败，不再重试
                        logger.error(
                            f"[FAILED] {func.__name__} 在 {max_retries + 1} 次尝试后仍然失败: {e}"
                        )
                        raise

                    # 计算延迟时间
                    delay = min(
                        base_delay * (exponential_base ** attempt),
                        max_delay
                    )

                    # 添加随机抖动（±20%）
                    if jitter:
                        import random
                        delay = delay * (0.8 + 0.4 * random.random())

                    logger.warning(
                        f"[RETRY] {func.__name__} 失败 (尝试 {attempt + 1}/{max_retries + 1}): {e}\n"
                        f"        {delay:.1f} 秒后重试..."
                    )

                    await asyncio.sleep(delay)

            # 理论上不会到达这里
            raise last_exception

        return wrapper
    return decorator


def retry_with_backoff(
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    exponential_base: float = 2.0,
    jitter: bool = True,
    retry_on: tuple = (Exception,),
):
    """
    同步函数重试装饰器 - 指数退避策略

    Args:
        max_retries: 最大重试次数（默认3次）
        base_delay: 初始延迟秒数（默认1秒）
        max_delay: 最大延迟秒数（默认60秒）
        exponential_base: 指数退避基数（默认2）
        jitter: 是否添加随机抖动（默认True）
        retry_on: 需要重试的异常类型元组

    Example:
        @retry_with_backoff(max_retries=3, base_delay=1.0)
        def fetch_data():
            # 可能失败的操作
            pass
    """
    def decorator(func: Callable[P, Any]) -> Callable[P, Any]:
        @functools.wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> Any:
            import time
            import random

            last_exception = None

            for attempt in range(max_retries + 1):
                try:
                    if attempt > 0:
                        logger.info(f"重试 {func.__name__} (第 {attempt}/{max_retries} 次)")

                    result = func(*args, **kwargs)

                    if attempt > 0:
                        logger.info(f"[OK] {func.__name__} 在第 {attempt + 1} 次尝试成功")

                    return result

                except retry_on as e:
                    last_exception = e

                    if attempt == max_retries:
                        # 最后一次尝试失败，不再重试
                        logger.error(
                            f"[FAILED] {func.__name__} 在 {max_retries + 1} 次尝试后仍然失败: {e}"
                        )
                        raise

                    # 计算延迟时间
                    delay = min(
                        base_delay * (exponential_base ** attempt),
                        max_delay
                    )

                    # 添加随机抖动（±20%）
                    if jitter:
                        delay = delay * (0.8 + 0.4 * random.random())

                    logger.warning(
                        f"[RETRY] {func.__name__} 失败 (尝试 {attempt + 1}/{max_retries + 1}): {e}\n"
                        f"        {delay:.1f} 秒后重试..."
                    )

                    time.sleep(delay)

            # 理论上不会到达这里
            raise last_exception

        return wrapper
    return decorator


class AsyncRetryContext:
    """
    异步重试上下文管理器

    提供更灵活的重试控制，可以在运行时决定是否重试

    Example:
        async with AsyncRetryContext(max_retries=3) as retry:
            while retry.should_retry():
                try:
                    result = await some_operation()
                    retry.success()
                    break
                except Exception as e:
                    retry.record_failure(e)
    """

    def __init__(
        self,
        max_retries: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 60.0,
        exponential_base: float = 2.0,
        on_retry: Callable[[int, Exception], Any] | None = None
    ):
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.exponential_base = exponential_base
        self.on_retry = on_retry

        self.attempt_count = 0
        self.last_exception: Exception | None = None
        self.succeeded = False

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        return False

    def should_retry(self) -> bool:
        """是否应该继续重试"""
        return self.attempt_count <= self.max_retries and not self.succeeded

    def success(self):
        """标记操作成功"""
        self.succeeded = True

    async def record_failure(self, exception: Exception):
        """记录失败并等待"""
        self.last_exception = exception
        self.attempt_count += 1

        if self.attempt_count > self.max_retries:
            logger.error(f"重试 {self.max_retries} 次后仍然失败")
            raise exception

        # 计算延迟
        delay = min(
            self.base_delay * (self.exponential_base ** (self.attempt_count - 1)),
            self.max_delay
        )

        logger.warning(
            f"操作失败 (第 {self.attempt_count}/{self.max_retries + 1} 次尝试): {exception}\n"
            f"        {delay:.1f} 秒后重试..."
        )

        # 调用回调
        if self.on_retry:
            await self.on_retry(self.attempt_count, exception)

        await asyncio.sleep(delay)


def format_timedelta(seconds: float) -> str:
    """格式化时间间隔为人类可读格式"""
    if seconds < 1:
        return f"{seconds * 1000:.0f}ms"
    elif seconds < 60:
        return f"{seconds:.1f}秒"
    elif seconds < 3600:
        minutes = seconds / 60
        return f"{minutes:.1f}分钟"
    else:
        hours = seconds / 3600
        return f"{hours:.1f}小时"
