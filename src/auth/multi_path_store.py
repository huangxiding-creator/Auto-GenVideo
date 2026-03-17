"""
多路径认证存储管理

实现多个认证文件的冗余存储和智能选择
支持文件损坏自动恢复和错误重试机制
"""

import json
import asyncio
import shutil
import logging
from pathlib import Path
from typing import List, Optional, Dict, Any
from datetime import datetime
from collections import Counter
import aiofiles

from .utils import async_retry_with_backoff, format_timedelta

logger = logging.getLogger(__name__)


class MultiPathAuthStore:
    """多路径认证存储管理器"""

    def __init__(self, primary_path: Path, backup_paths: List[Path]):
        """
        初始化多路径存储

        Args:
            primary_path: 主认证文件路径
            backup_paths: 备用认证文件路径列表
        """
        self.primary_path = primary_path
        self.backup_paths = backup_paths
        self.all_paths = [primary_path] + backup_paths

    async def get_best_available_path(self) -> Optional[Path]:
        """
        获取最佳可用路径

        按优先级顺序检查所有路径，返回第一个有效的路径

        Returns:
            有效路径对象，如果所有路径都无效则返回None
        """
        # 按优先级检查所有路径
        for path in self.all_paths:
            if await self.validate_path(path):
                return path
        return None

    async def validate_path(self, path: Path, attempt_repair: bool = True) -> bool:
        """
        验证指定路径的认证文件是否有效

        Args:
            path: 认证文件路径
            attempt_repair: 是否尝试修复损坏的文件

        Returns:
            True如果有效，False否则
        """
        try:
            # 检查文件是否存在
            if not path.exists():
                logger.debug(f"文件不存在: {path}")
                return False

            # 检查文件是否可读
            if not path.is_file():
                logger.debug(f"不是文件: {path}")
                return False

            # 读取并验证JSON格式
            try:
                async with aiofiles.open(path, 'r', encoding='utf-8') as f:
                    content = await f.read()
                    data = json.loads(content)
            except json.JSONDecodeError as e:
                logger.warning(f"JSON格式错误 {path}: {e}")
                if attempt_repair:
                    return await self._attempt_repair_from_backup(path)
                return False

            except (IOError, OSError) as e:
                logger.warning(f"文件读取错误 {path}: {e}")
                if attempt_repair:
                    return await self._attempt_repair_from_backup(path)
                return False

            # 验证必需的字段
            if "cookies" not in data:
                logger.debug(f"缺少cookies字段: {path}")
                if attempt_repair:
                    return await self._attempt_repair_from_backup(path)
                return False

            # 验证至少有一个cookie
            cookies = data.get("cookies", [])
            if not cookies or len(cookies) == 0:
                logger.debug(f"无cookies数据: {path}")
                if attempt_repair:
                    return await self._attempt_repair_from_backup(path)
                return False

            # 验证是否包含关键cookie（SID）
            has_sid = any(
                cookie.get("name") == "SID" and ".google.com" in cookie.get("domain", "")
                for cookie in cookies
            )

            if not has_sid:
                logger.debug(f"缺少SID cookie: {path}")
                if attempt_repair:
                    return await self._attempt_repair_from_backup(path)
                return False

            return True

        except Exception as e:
            logger.error(f"验证失败 {path}: {e}")
            return False

    async def replicate_to_all_paths(self, source: Path) -> None:
        """
        将源认证文件复制到所有目标路径

        Args:
            source: 源认证文件路径
        """
        # 读取源文件内容
        async with aiofiles.open(source, 'rb') as f:
            content = await f.read()

        # 并行写入所有目标路径
        tasks = []
        for target in self.all_paths:
            tasks.append(self.atomic_write_bytes(target, content))

        await asyncio.gather(*tasks)

    async def atomic_write(self, target: Path, data: dict) -> None:
        """
        原子性写入数据到目标文件

        Args:
            target: 目标文件路径
            data: 要写入的数据（字典）
        """
        # 转换为JSON字符串
        json_str = json.dumps(data, ensure_ascii=False, indent=2)

        # 写入临时文件
        temp_path = target.with_suffix('.tmp')
        async with aiofiles.open(temp_path, 'w', encoding='utf-8') as f:
            await f.write(json_str)

        # 原子性重命名
        temp_path.replace(target)

    async def atomic_write_bytes(self, target: Path, content: bytes) -> None:
        """
        原子性写入字节数据到目标文件

        Args:
            target: 目标文件路径
            content: 要写入的字节数据
        """
        # 确保目标目录存在
        target.parent.mkdir(parents=True, exist_ok=True)

        # 写入临时文件
        temp_path = target.with_suffix('.tmp')
        async with aiofiles.open(temp_path, 'wb') as f:
            await f.write(content)

        # 原子性重命名
        temp_path.replace(target)

    async def get_priority(self, path: Path) -> int:
        """
        获取路径的优先级（数字越小优先级越高）

        Args:
            path: 认证文件路径

        Returns:
            优先级数字（0表示最高优先级）
        """
        try:
            return self.all_paths.index(path)
        except ValueError:
            # 如果路径不在列表中，返回最低优先级
            return len(self.all_paths)

    def get_all_paths(self) -> List[Path]:
        """
        获取所有路径（按优先级排序）

        Returns:
            所有路径的列表
        """
        return self.all_paths.copy()

    async def sync_paths(self, source: Path) -> dict:
        """
        同步所有路径到源文件内容

        Args:
            source: 源文件路径

        Returns:
            同步结果统计
        """
        results = {
            "success": [],
            "failed": []
        }

        for target in self.all_paths:
            try:
                await self.replicate_to_all_paths(source)
                results["success"].append(str(target))
            except Exception as e:
                results["failed"].append({
                    "path": str(target),
                    "error": str(e)
                })

        return results

    async def cleanup_temp_files(self) -> None:
        """清理所有临时文件（.tmp后缀）"""
        for path in self.all_paths:
            temp_path = path.with_suffix('.tmp')
            if temp_path.exists():
                try:
                    temp_path.unlink()
                except Exception:
                    pass  # 忽略清理失败

    async def get_total_size(self) -> int:
        """
        获取所有认证文件的总大小（字节）

        Returns:
            总大小
        """
        total = 0
        for path in self.all_paths:
            if path.exists():
                total += path.stat().st_size
        return total

    async def get_latest_modification_time(self) -> Optional[datetime]:
        """
        获取最新修改的文件的时间

        Returns:
            最新修改时间，如果所有文件都不存在则返回None
        """
        latest = None
        for path in self.all_paths:
            if path.exists():
                mtime = datetime.fromtimestamp(path.stat().st_mtime)
                if latest is None or mtime > latest:
                    latest = mtime
        return latest

    async def _attempt_repair_from_backup(self, corrupted_path: Path) -> bool:
        """
        尝试从备份文件修复损坏的认证文件

        Args:
            corrupted_path: 损坏的文件路径

        Returns:
            修复成功返回True，否则返回False
        """
        logger.info(f"尝试修复损坏文件: {corrupted_path}")

        # 1. 尝试从其他路径复制有效文件
        for backup_path in self.all_paths:
            if backup_path == corrupted_path:
                continue

            if await self._is_valid_backup(backup_path):
                try:
                    logger.info(f"从有效备份恢复: {backup_path} -> {corrupted_path}")
                    await self._safe_copy(backup_path, corrupted_path)
                    logger.info(f"[OK] 文件修复成功: {corrupted_path}")
                    return True
                except Exception as e:
                    logger.warning(f"从备份修复失败: {e}")
                    continue

        # 2. 尝试从临时文件恢复
        temp_path = corrupted_path.with_suffix('.tmp')
        if temp_path.exists():
            try:
                logger.info(f"尝试从临时文件恢复: {temp_path}")
                if await self.validate_path(temp_path, attempt_repair=False):
                    await self._safe_copy(temp_path, corrupted_path)
                    logger.info(f"[OK] 从临时文件恢复成功: {corrupted_path}")
                    return True
            except Exception as e:
                logger.warning(f"从临时文件恢复失败: {e}")

        # 3. 尝试从损坏文件中提取部分有效数据
        try:
            logger.info(f"尝试数据恢复: {corrupted_path}")
            recovered = await self._attempt_data_recovery(corrupted_path)
            if recovered:
                logger.info(f"[OK] 数据恢复成功: {corrupted_path}")
                return True
        except Exception as e:
            logger.warning(f"数据恢复失败: {e}")

        logger.error(f"[FAILED] 无法修复文件: {corrupted_path}")
        return False

    async def _is_valid_backup(self, path: Path) -> bool:
        """
        验证路径是否是有效的备份文件

        Args:
            path: 备份文件路径

        Returns:
            有效返回True
        """
        if not path.exists() or not path.is_file():
            return False

        try:
            async with aiofiles.open(path, 'r', encoding='utf-8') as f:
                content = await f.read()
                data = json.loads(content)

            if "cookies" not in data:
                return False

            cookies = data.get("cookies", [])
            if not cookies or len(cookies) == 0:
                return False

            has_sid = any(
                cookie.get("name") == "SID" and ".google.com" in cookie.get("domain", "")
                for cookie in cookies
            )

            return has_sid

        except Exception:
            return False

    async def _safe_copy(self, src: Path, dst: Path) -> None:
        """
        安全地复制文件（使用临时文件）

        Args:
            src: 源文件
            dst: 目标文件
        """
        # 先复制到临时文件
        temp_dst = dst.with_suffix('.copying')

        # 读取源文件
        async with aiofiles.open(src, 'rb') as f:
            content = await f.read()

        # 写入临时文件
        async with aiofiles.open(temp_dst, 'wb') as f:
            await f.write(content)

        # 原子性重命名
        temp_dst.replace(dst)

    async def _attempt_data_recovery(self, corrupted_path: Path) -> bool:
        """
        尝试从损坏文件中恢复数据

        Args:
            corrupted_path: 损坏的文件路径

        Returns:
            恢复成功返回True
        """
        try:
            # 读取文件内容
            async with aiofiles.open(corrupted_path, 'r', encoding='utf-8', errors='ignore') as f:
                content = await f.read()

            # 尝试清理和修复JSON
            # 移除BOM和不可见字符
            content = content.strip('\ufeff').strip()

            # 尝试解析
            try:
                data = json.loads(content)
            except json.JSONDecodeError:
                # 尝试找到JSON对象的开始和结束
                start = content.find('{')
                end = content.rfind('}')

                if start >= 0 and end > start:
                    content = content[start:end+1]
                    data = json.loads(content)
                else:
                    return False

            # 验证数据
            if "cookies" not in data:
                return False

            cookies = data.get("cookies", [])
            if not cookies or len(cookies) == 0:
                return False

            # 检查关键cookies
            has_sid = any(
                cookie.get("name") == "SID" and ".google.com" in cookie.get("domain", "")
                for cookie in cookies
            )

            if not has_sid:
                return False

            # 写入修复后的数据
            await self.atomic_write(corrupted_path, data)
            return True

        except Exception as e:
            logger.debug(f"数据恢复失败: {e}")
            return False

    async def diagnose_health(self) -> Dict[str, Any]:
        """
        诊断所有认证文件的健康状态

        Returns:
            诊断报告
        """
        report = {
            "total_paths": len(self.all_paths),
            "valid_paths": 0,
            "invalid_paths": 0,
            "missing_paths": 0,
            "corrupted_paths": 0,
            "paths_detail": [],
            "recommendation": ""
        }

        valid_paths = []

        for i, path in enumerate(self.all_paths):
            detail = {
                "index": i,
                "path": str(path),
                "exists": path.exists(),
                "valid": False,
                "size": 0,
                "mtime": None,
                "error": None
            }

            if path.exists():
                detail["size"] = path.stat().st_size
                detail["mtime"] = datetime.fromtimestamp(path.stat().st_mtime).isoformat()

                is_valid = await self.validate_path(path, attempt_repair=False)
                detail["valid"] = is_valid

                if is_valid:
                    report["valid_paths"] += 1
                    valid_paths.append(path)
                else:
                    # 判断是损坏还是缺少
                    try:
                        async with aiofiles.open(path, 'r') as f:
                            await f.read()
                        report["invalid_paths"] += 1
                        detail["error"] = "Invalid format or missing critical data"
                    except (OSError, IOError, PermissionError) as e:
                        report["corrupted_paths"] += 1
                        detail["error"] = f"File corrupted (cannot read): {e}"
            else:
                report["missing_paths"] += 1
                detail["error"] = "File not found"

            report["paths_detail"].append(detail)

        # 生成建议
        if report["valid_paths"] == 0:
            report["recommendation"] = "CRITICAL: No valid authentication files found. Re-authentication required."
        elif report["valid_paths"] < len(self.all_paths) // 2:
            report["recommendation"] = "WARNING: Less than half of authentication files are valid. Consider re-authentication."
        elif report["valid_paths"] < len(self.all_paths):
            report["recommendation"] = "INFO: Some authentication files are invalid. System will attempt auto-repair."
        else:
            report["recommendation"] = "OK: All authentication files are valid."

        return report

    async def repair_all_paths(self) -> Dict[str, Any]:
        """
        尝试修复所有损坏的认证文件

        Returns:
            修复结果
        """
        diagnosis = await self.diagnose_health()

        repair_results = {
            "repaired": [],
            "failed": [],
            "skipped": []
        }

        # 找到最佳的可用路径
        best_path = await self.get_best_available_path()

        if not best_path:
            repair_results["failed"].append({
                "reason": "No valid authentication file found for repair",
                "recommendation": "Re-authentication required"
            })
            return repair_results

        # 尝试修复所有无效路径
        for detail in diagnosis["paths_detail"]:
            path = Path(detail["path"])

            if detail["valid"]:
                repair_results["skipped"].append(str(path))
            elif path.exists():
                try:
                    await self._safe_copy(best_path, path)
                    repair_results["repaired"].append(str(path))
                    logger.info(f"已修复: {path}")
                except Exception as e:
                    repair_results["failed"].append({
                        "path": str(path),
                        "error": str(e)
                    })
                    logger.error(f"修复失败 {path}: {e}")

        return repair_results

    def __repr__(self) -> str:
        """字符串表示"""
        return f"MultiPathAuthStore(primary={self.primary_path}, backups={len(self.backup_paths)})"
