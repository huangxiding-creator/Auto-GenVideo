#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
通知管理模块

实现企业微信和邮件通知功能
"""

import logging
import os
import smtplib
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from typing import List, Optional

import requests

from .config import NotificationConfig


class NotificationManager:
    """通知管理器"""

    def __init__(self, config: NotificationConfig):
        self.config = config
        self.logger = logging.getLogger(__name__)

    def send_wechat(self, title: str, content: str) -> bool:
        """发送企业微信消息

        Args:
            title: 消息标题
            content: 消息内容（支持 Markdown）

        Returns:
            是否发送成功
        """
        if not self.config.wechat_webhook:
            self.logger.info("WeChat webhook not configured")
            return False

        try:
            timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            markdown_content = f"## {title}\n\n{content}\n\n> 时间: {timestamp}"

            data = {
                "msgtype": "markdown",
                "markdown": {
                    "content": markdown_content
                }
            }

            response = requests.post(
                self.config.wechat_webhook,
                json=data,
                timeout=30
            )
            result = response.json()

            if result.get('errcode') == 0:
                self.logger.info(f"WeChat message sent successfully: {title}")
                return True
            else:
                self.logger.warning(f"WeChat message failed: {result}")
                return False

        except Exception as e:
            self.logger.error(f"WeChat message exception: {e}")
            return False

    def send_email(
        self,
        subject: str,
        body: str,
        attachments: Optional[List[str]] = None
    ) -> bool:
        """发送邮件（带附件）

        Args:
            subject: 邮件主题
            body: 邮件正文
            attachments: 附件文件路径列表

        Returns:
            是否发送成功
        """
        if not self.config.sender_email or not self.config.email_password:
            self.logger.info("Email not configured")
            return False

        try:
            # 创建邮件
            msg = MIMEMultipart()
            msg['From'] = self.config.sender_email
            msg['To'] = self.config.recipient_email
            msg['Subject'] = subject

            # 添加正文
            msg.attach(MIMEText(body, 'plain', 'utf-8'))

            # 添加附件
            if attachments:
                for file_path in attachments:
                    if os.path.exists(file_path):
                        with open(file_path, 'rb') as f:
                            part = MIMEBase('application', 'octet-stream')
                            part.set_payload(f.read())
                            encoders.encode_base64(part)
                            filename = os.path.basename(file_path)
                            # 处理中文文件名
                            filename_encoded = f'=?utf-8?b?{filename.encode("utf-8").hex()}?='
                            part.add_header(
                                'Content-Disposition',
                                f'attachment; filename="{filename}"'
                            )
                            msg.attach(part)

            # 发送邮件 - 使用安全的 SSL 设置
            import ssl
            import os
            context = ssl.create_default_context()
            # 仅在明确配置时禁用 SSL 验证（不推荐用于生产环境）
            if os.environ.get('DISABLE_SSL_VERIFY', '').lower() != 'true':
                context.check_hostname = True
                context.verify_mode = ssl.CERT_REQUIRED
            else:
                self.logger.warning("SSL certificate verification disabled - not recommended for production")
                context.check_hostname = False
                context.verify_mode = ssl.CERT_NONE

            with smtplib.SMTP_SSL(
                self.config.smtp_server,
                self.config.smtp_port,
                context=context
            ) as server:
                server.login(self.config.sender_email, self.config.email_password)
                server.sendmail(
                    self.config.sender_email,
                    [self.config.recipient_email],
                    msg.as_string()
                )

            self.logger.info(f"Email sent successfully: {subject}")
            return True

        except Exception as e:
            self.logger.error(f"Email send exception: {e}")
            return False

    def notify_progress(self, step: str, message: str, detail: str = ""):
        """发送进度通知

        Args:
            step: 当前步骤
            message: 主要信息
            detail: 详细信息
        """
        content = f"**步骤**: {step}\n\n**状态**: {message}"
        if detail:
            content += f"\n\n**详情**: {detail}"

        self.send_wechat(f"Auto-GenVideo 进度更新", content)

    def notify_completion(
        self,
        project_names: List[str],
        output_dir: str,
        final_files: Optional[List[str]] = None
    ):
        """发送完成通知

        Args:
            project_names: 完成的项目名称列表
            output_dir: 输出目录
            final_files: 最终文件路径列表
        """
        # 企业微信通知
        names_str = "\n".join([f"- {name}" for name in project_names])
        content = f"短视频批量生成任务已完成！\n\n**已完成项目**:\n{names_str}\n\n**输出目录**: {output_dir}"
        self.send_wechat("Auto-GenVideo: 任务完成", content)

        # 邮件通知（带附件）
        if final_files:
            for file_path in final_files:
                filename = os.path.basename(file_path)
                self.send_email(
                    subject=f"Auto-GenVideo: {filename}",
                    body=f"短视频已自动生成完成，请查收附件。\n\n生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
                    attachments=[file_path]
                )

    def notify_error(self, error_message: str, traceback_str: str = ""):
        """发送错误通知

        Args:
            error_message: 错误信息
            traceback_str: 错误堆栈
        """
        content = f"**错误信息**: {error_message}"
        if traceback_str:
            content += f"\n\n**详情**:\n```\n{traceback_str[:1000]}\n```"

        self.send_wechat("Auto-GenVideo: 执行出错", content)
