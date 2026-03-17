"""
NoteBookLM Video Factory - Utility Functions

This module provides common utility functions used throughout the application.
"""

import re
import socket
import logging
import asyncio
import aiohttp
from pathlib import Path
from typing import Optional, Tuple

# Constants (moved from constants.py)
MAX_FILENAME_LENGTH = 200
SAFE_FILENAME_PATTERN = r'[<>:"/\\|?*\x00-\x1f]'
NOTEBOOKLM_BASE_URL = "https://notebooklm.google.com/"
NETWORK_CHECK_TIMEOUT_SECONDS = 10
NETWORK_CHECK_RETRIES = 3
NETWORK_CHECK_RETRY_DELAY_SECONDS = 2

logger = logging.getLogger(__name__)


def sanitize_filename(filename: str, max_length: int = MAX_FILENAME_LENGTH) -> str:
    """
    Sanitize a filename by removing potentially dangerous characters.

    Removes characters that are invalid on Windows, macOS, or Linux filesystems,
    and truncates to a maximum length.

    Args:
        filename: The original filename to sanitize
        max_length: Maximum allowed filename length

    Returns:
        A safe filename string

    Examples:
        >>> sanitize_filename("Chapter 1: Introduction")
        'Chapter 1_ Introduction'
        >>> sanitize_filename("../../../etc/passwd")
        'etc_passwd'
    """
    if not filename:
        return "unnamed"

    # Remove or replace dangerous characters
    safe_name = re.sub(SAFE_FILENAME_PATTERN, '_', filename)

    # Remove path traversal patterns
    safe_name = safe_name.replace('..', '_')

    # Remove leading/trailing spaces and dots
    safe_name = safe_name.strip(' .')

    # Remove consecutive underscores
    safe_name = re.sub(r'_+', '_', safe_name)

    # Remove leading underscores
    safe_name = safe_name.lstrip('_')

    # Truncate if too long
    if len(safe_name) > max_length:
        # Try to preserve extension if present
        name_part, ext = safe_name.rsplit('.', 1) if '.' in safe_name else (safe_name, '')
        if ext and len(ext) < 10:  # Reasonable extension length
            max_name_length = max_length - len(ext) - 1
            safe_name = f"{name_part[:max_name_length]}.{ext}"
        else:
            safe_name = safe_name[:max_length]

    # Ensure non-empty result
    return safe_name or "unnamed"


def validate_path(path: Path, base_dir: Path) -> Optional[Path]:
    """
    Validate that a path is within the allowed base directory.

    This prevents path traversal attacks by ensuring the resolved path
    does not escape the base directory.

    Args:
        path: The path to validate (can be relative or absolute)
        base_dir: The base directory that paths must be within

    Returns:
        The resolved absolute path if valid, None otherwise

    Examples:
        >>> validate_path(Path("output/file.txt"), Path("/app"))
        PosixPath('/app/output/file.txt')
        >>> validate_path(Path("../etc/passwd"), Path("/app"))
        None
    """
    try:
        # Resolve both paths to absolute form
        resolved_base = base_dir.resolve()
        resolved_path = (base_dir / path).resolve()

        # Check if resolved path is within base directory
        if str(resolved_path).startswith(str(resolved_base)):
            return resolved_path
        return None
    except (OSError, ValueError):
        return None


def format_size(size_bytes: int) -> str:
    """
    Format a file size in bytes to a human-readable string.

    Args:
        size_bytes: Size in bytes

    Returns:
        Human-readable size string (e.g., "1.5 MB")

    Examples:
        >>> format_size(1024)
        '1.0 KB'
        >>> format_size(1536000)
        '1.5 MB'
    """
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} PB"


def truncate_text(text: str, max_length: int = 100, suffix: str = "...") -> str:
    """
    Truncate text to a maximum length with an optional suffix.

    Args:
        text: The text to truncate
        max_length: Maximum length of the result
        suffix: Suffix to append when truncated

    Returns:
        Truncated text with suffix if needed

    Examples:
        >>> truncate_text("Hello World", 5)
        'He...'
        >>> truncate_text("Hi", 10)
        'Hi'
    """
    if len(text) <= max_length:
        return text
    return text[:max_length - len(suffix)] + suffix


def estimate_reading_time(text: str, words_per_minute: int = 200) -> int:
    """
    Estimate reading time in minutes for a given text.

    Args:
        text: The text to estimate
        words_per_minute: Average reading speed (default 200 WPM)

    Returns:
        Estimated reading time in minutes

    Examples:
        >>> estimate_reading_time("word " * 400)  # 400 words
        2
    """
    word_count = len(text.split())
    return max(1, word_count // words_per_minute)


def count_chinese_chars(text: str) -> int:
    """
    Count Chinese characters in a text string.

    Args:
        text: The text to analyze

    Returns:
        Number of Chinese characters

    Examples:
        >>> count_chinese_chars("Hello 你好")
        2
    """
    chinese_pattern = re.compile(r'[\u4e00-\u9fff]')
    return len(chinese_pattern.findall(text))


def is_valid_chapter_content(content: str, min_chars: int = 500) -> bool:
    """
    Check if content is valid chapter material.

    Args:
        content: The content to validate
        min_chars: Minimum required characters

    Returns:
        True if content appears to be valid chapter content

    Examples:
        >>> is_valid_chapter_content("This is valid content" * 50)
        True
        >>> is_valid_chapter_content("Too short")
        False
    """
    if not content or not content.strip():
        return False

    # Check minimum length
    if len(content.strip()) < min_chars:
        return False

    # Check for error indicators
    error_patterns = [
        r'^(error|错误|失败|exception)',
        r'无法生成',
        r'generation failed',
    ]

    for pattern in error_patterns:
        if re.search(pattern, content, re.IGNORECASE):
            return False

    return True


async def check_network_connectivity(
    url: str = NOTEBOOKLM_BASE_URL,
    timeout: float = NETWORK_CHECK_TIMEOUT_SECONDS,
    retries: int = NETWORK_CHECK_RETRIES,
    retry_delay: float = NETWORK_CHECK_RETRY_DELAY_SECONDS,
) -> Tuple[bool, str]:
    """
    Check if the network can reach NotebookLM.

    Args:
        url: The URL to check connectivity
        timeout: Request timeout in seconds
        retries: Number of retry attempts
        retry_delay: Delay between retries in seconds

    Returns:
        Tuple of (success: bool, message: str)

    Examples:
        >>> success, msg = await check_network_connectivity()
        >>> if not success:
        ...     print(f"Network error: {msg}")
    """
    last_error = None

    for attempt in range(retries):
        try:
            async with aiohttp.ClientSession() as session:
                async with session.head(
                    url,
                    timeout=aiohttp.ClientTimeout(total=timeout),
                    allow_redirects=True
                ) as response:
                    if response.status < 500:
                        logger.info(f"Network connectivity check passed: {url}")
                        return True, f"Successfully connected to {url}"
                    else:
                        last_error = f"Server returned status {response.status}"

        except asyncio.TimeoutError:
            last_error = f"Connection timeout after {timeout}s"
            logger.warning(f"Network check timeout (attempt {attempt + 1}/{retries})")

        except aiohttp.ClientError as e:
            last_error = f"Connection error: {str(e)}"
            logger.warning(f"Network check failed (attempt {attempt + 1}/{retries}): {e}")

        except Exception as e:
            last_error = f"Unexpected error: {str(e)}"
            logger.error(f"Network check error (attempt {attempt + 1}/{retries}): {e}")

        if attempt < retries - 1:
            await asyncio.sleep(retry_delay)

    error_msg = f"Cannot reach {url}: {last_error}"
    logger.error(error_msg)
    return False, error_msg


def check_dns_resolution(hostname: str = "notebooklm.google.com") -> Tuple[bool, str]:
    """
    Check if DNS resolution works for the given hostname.

    Args:
        hostname: The hostname to resolve

    Returns:
        Tuple of (success: bool, message: str)
    """
    try:
        ip = socket.gethostbyname(hostname)
        logger.info(f"DNS resolution successful: {hostname} -> {ip}")
        return True, f"Resolved {hostname} to {ip}"
    except socket.gaierror as e:
        error_msg = f"DNS resolution failed for {hostname}: {e}"
        logger.error(error_msg)
        return False, error_msg
    except Exception as e:
        error_msg = f"DNS check error: {e}"
        logger.error(error_msg)
        return False, error_msg


async def perform_startup_network_check() -> Tuple[bool, str]:
    """
    Perform comprehensive network check at startup.

    Checks both DNS resolution, HTTP connectivity, and US network access.

    Returns:
        Tuple of (success: bool, message: str)
    """
    logger.info("Performing startup network check...")

    # Step 1: DNS resolution check
    dns_ok, dns_msg = check_dns_resolution()
    if not dns_ok:
        return False, f"DNS check failed: {dns_msg}\nPlease check your network connection and DNS settings."

    # Step 2: US Network check (check google.com access)
    us_ok, us_msg = await check_us_network()
    if not us_ok:
        return False, f"US Network check failed: {us_msg}\n\nNoteBookLM Video Factory requires US network access for optimal performance.\nPlease ensure you are connected to a US network or VPN."

    # Step 3: HTTP connectivity check to NotebookLM
    http_ok, http_msg = await check_network_connectivity()
    if not http_ok:
        return False, f"HTTP check failed: {http_msg}\nPlease check if you can access notebooklm.google.com in your browser."

    return True, "Network connectivity verified successfully (US Network detected)"


async def check_us_network(timeout: float = 10.0) -> Tuple[bool, str]:
    """
    Check if the user can access NotebookLM (which requires US network).

    This is required for NoteBookLM Video Factory to work.
    We check access to notebooklm.google.com which is the actual service we need.

    Args:
        timeout: Request timeout in seconds

    Returns:
        Tuple of (success: bool, message: str)
    """
    import ssl

    # Check notebooklm.google.com (the actual service we need)
    check_url = NOTEBOOKLM_BASE_URL.rstrip('/')

    # Create SSL context that doesn't verify certificates (for proxy/VPN compatibility)
    ssl_context = ssl.create_default_context()
    ssl_context.check_hostname = False
    ssl_context.verify_mode = ssl.CERT_NONE

    connector = aiohttp.TCPConnector(ssl=ssl_context)

    try:
        async with aiohttp.ClientSession(connector=connector) as session:
            async with session.head(
                check_url,
                timeout=aiohttp.ClientTimeout(total=timeout),
                allow_redirects=True
            ) as response:
                if response.status < 500:
                    logger.info(f"US Network check passed: {check_url}")
                    return True, "US Network detected (NotebookLM accessible)"
                else:
                    return False, f"US Network check returned status {response.status}"

    except asyncio.TimeoutError:
        error_msg = f"US Network check timeout after {timeout}s - cannot reach notebooklm.google.com"
        logger.warning(error_msg)
        return False, error_msg

    except aiohttp.ClientError as e:
        error_msg = f"US Network connection error: {str(e)}"
        logger.warning(error_msg)
        return False, error_msg

    except Exception as e:
        error_msg = f"US Network check error: {str(e)}"
        logger.error(error_msg)
        return False, error_msg
