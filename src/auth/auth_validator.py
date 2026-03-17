"""
认证验证器

验证认证有效性和预测过期时间
"""

from datetime import datetime, timedelta
from typing import Dict, Any, Optional
from dataclasses import dataclass


@dataclass
class AuthStatus:
    """认证状态数据类"""
    is_valid: bool
    is_expired: bool
    expiry_time: Optional[datetime]
    time_until_expiry: Optional[timedelta]
    error: Optional[str] = None

    def __str__(self) -> str:
        if not self.is_valid:
            return f"Invalid: {self.error}"
        if self.is_expired:
            return f"Expired since {self.time_until_expiry}"
        return f"Valid (expires in {self.time_until_expiry})"


@dataclass
class HealthStatus:
    """健康状态数据类"""
    is_healthy: bool
    score: int  # 0-100
    status: str  # "healthy", "warning", "critical"
    message: str
    expiry_time: Optional[datetime] = None


class AuthValidator:
    """认证验证器"""

    def __init__(self):
        """初始化验证器"""
        pass

    def validate_auth(self, cookies_data: Dict[str, Any]) -> AuthStatus:
        """
        验证认证数据的有效性

        Args:
            cookies_data: Cookie数据字典

        Returns:
            AuthStatus对象
        """
        # 检查必需字段
        if not cookies_data or "cookies" not in cookies_data:
            return AuthStatus(
                is_valid=False,
                is_expired=False,
                expiry_time=None,
                time_until_expiry=None,
                error="Invalid data format",
            )

        cookies = cookies_data.get("cookies", [])

        # 检查是否有cookies
        if not cookies or len(cookies) == 0:
            return AuthStatus(
                is_valid=False,
                is_expired=False,
                expiry_time=None,
                time_until_expiry=None,
                error="No cookies found"
            )

        # 检查是否有SID cookie
        sid_cookie = next(
            (
                c
                for c in cookies
                if c.get("name") == "SID"
                and ".google.com" in c.get("domain", "")
            ),
            None,
        )

        if not sid_cookie:
            return AuthStatus(
                is_valid=False,
                is_expired=False,
                expiry_time=None,
                time_until_expiry=None,
                error="SID cookie not found"
            )

        # 获取过期时间
        expiry_time = self._extract_expiry(sid_cookie)

        # 判断是否过期
        now = datetime.now()
        is_expired = expiry_time is not None and expiry_time < now

        # 计算剩余时间
        time_until = None
        if expiry_time:
            time_until = expiry_time - now

        return AuthStatus(
            is_valid=True,
            is_expired=is_expired,
            expiry_time=expiry_time,
            time_until_expiry=time_until
        )

    def check_expiry(self, cookies_data: Dict[str, Any]) -> Optional[datetime]:
        """
        检查认证过期时间

        Args:
            cookies_data: Cookie数据

        Returns:
            过期时间，如果无法确定则返回None
        """
        status = self.validate_auth(cookies_data)
        return status.expiry_time

    def predict_refresh_needed(self, cookies_data: Dict[str, Any], threshold_hours: int = 24) -> bool:
        """
        预测是否需要刷新认证

        Args:
            cookies_data: Cookie数据
            threshold_hours: 刷新阈值（小时）

        Returns:
            True如果需要刷新，False否则
        """
        expiry_time = self.check_expiry(cookies_data)

        if expiry_time is None:
            # 无法确定过期时间，建议刷新
            return True

        # 计算距离过期的时间
        now = datetime.now()
        time_until_expiry = expiry_time - now

        # 如果剩余时间小于阈值，需要刷新
        threshold = timedelta(hours=threshold_hours)
        return time_until_expiry < threshold

    def get_health_status(self, cookies_data: Dict[str, Any]) -> HealthStatus:
        """
        获取认证健康状态

        Args:
            cookies_data: Cookie数据

        Returns:
            HealthStatus对象
        """
        status = self.validate_auth(cookies_data)

        if not status.is_valid:
            return HealthStatus(
                is_healthy=False,
                score=0,
                status="critical",
                message=status.error or "Invalid authentication"
            )

        if status.is_expired:
            return HealthStatus(
                is_healthy=False,
                score=10,
                status="critical",
                message="Authentication expired",
                expiry_time=status.expiry_time
            )

        # 根据剩余时间计算健康分数
        if status.time_until_expiry:
            total_hours = status.time_until_expiry.total_seconds() / 3600

            if total_hours > 168:  # 超过7天
                # 超过7天 - 健康
                score = 100
                health_status = "healthy"
                message = f"Authentication healthy (expires in {total_hours/24:.1f} days)"
            elif total_hours > 24:  # 1-7天
                # 1-7天 - 警告，分数60-99
                score = int(60 + ((total_hours - 24) / 144) * 39)
                health_status = "warning"
                message = f"Authentication expiring soon (expires in {total_hours/24:.1f} days)"
            else:  # 少于1天
                # 少于1天 - 严重警告，分数20-79
                score = int(20 + (total_hours / 24) * 59)
                health_status = "warning"
                message = f"Authentication expiring very soon (expires in {total_hours:.1f} hours)"
        else:
            # 无法确定剩余时间
            score = 50
            health_status = "warning"
            message = "Authentication expiry time unknown"

        return HealthStatus(
            is_healthy=True,
            score=score,
            status=health_status,
            message=message,
            expiry_time=status.expiry_time
        )

    def get_auth_summary(self, cookies_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        获取认证摘要信息

        Args:
            cookies_data: Cookie数据

        Returns:
            摘要信息字典
        """
        status = self.validate_auth(cookies_data)
        health = self.get_health_status(cookies_data)

        summary = {
            "is_valid": status.is_valid,
            "is_expired": status.is_expired,
            "expiry_time": status.expiry_time.isoformat() if status.expiry_time else None,
            "time_until_expiry": str(status.time_until_expiry) if status.time_until_expiry else None,
            "cookie_count": len(cookies_data.get("cookies", [])),
            "health_score": health.score,
            "health_status": health.status,
            "health_message": health.message
        }

        if status.error:
            summary["error"] = status.error

        return summary

    def _extract_expiry(self, cookie: Dict[str, Any]) -> Optional[datetime]:
        """
        从cookie中提取过期时间

        Args:
            cookie: Cookie字典

        Returns:
            过期时间，如果无法确定则返回当前时间（视为需立即刷新）
        """
        # 尝试从expires字段获取
        if "expires" in cookie:
            expiry_value = cookie["expires"]

            # 如果是时间戳形式
            if isinstance(expiry_value, (int, float)):
                try:
                    return datetime.fromtimestamp(expiry_value)
                except (ValueError, OSError):
                    # 时间戳解析失败，继续尝试其他方法
                    pass

            # 如果是字符串形式
            if isinstance(expiry_value, str):
                try:
                    # 尝试ISO格式
                    return datetime.fromisoformat(expiry_value)
                except ValueError:
                    pass

        # 无法确定过期时间 - 返回过去的时间表示需要刷新
        return datetime.now() - timedelta(days=1)

    def quick_health_check(self, cookies_data: Dict[str, Any]) -> bool:
        """
        轻量级健康检查 - 只检查关键cookies是否存在

        这是一个快速的预检查，避免了完整的验证流程。
        如果返回True，表示cookies结构良好，可以尝试使用。
        如果返回False，表示cookies结构有问题，需要重新认证。

        Args:
            cookies_data: Cookie数据字典

        Returns:
            True如果关键cookies存在，False否则
        """
        # 快速检查必需字段
        if not cookies_data or "cookies" not in cookies_data:
            return False

        cookies = cookies_data.get("cookies", [])
        if not cookies or len(cookies) == 0:
            return False

        # 检查关键认证cookies
        critical_cookies = ["SID", "HSID", "SSID", "APISID", "SAPISID"]
        cookie_names = {c.get("name") for c in cookies}

        # 至少要有SID
        if "SID" not in cookie_names:
            return False

        # 检查SID cookie的domain
        sid_cookie = next(
            (c for c in cookies if c.get("name") == "SID"),
            None
        )
        if not sid_cookie or ".google.com" not in sid_cookie.get("domain", ""):
            return False

        # 如果有至少3个关键cookies，认为健康
        has_critical = sum(1 for name in critical_cookies if name in cookie_names)
        return has_critical >= 3
