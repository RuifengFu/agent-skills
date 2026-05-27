"""Notification utilities for stock alerts (Email / DingTalk).

Environment variables:
- EMAIL_SMTP_SERVER: SMTP server (default: smtp.gmail.com)
- EMAIL_SMTP_PORT: SMTP port (default: 587)
- EMAIL_USER: Email username
- EMAIL_PASSWORD: Email password
- EMAIL_TO: Comma-separated recipient list
- DINGTALK_WEBHOOK: DingTalk webhook URL
- DINGTALK_SECRET: DingTalk webhook secret (optional)
"""

from __future__ import annotations

import json
import os
import smtplib
import time
import hmac
import hashlib
import base64
import urllib.parse
from dataclasses import dataclass
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Optional

import requests


@dataclass
class NotificationResult:
    """Result of a notification attempt."""

    success: bool
    channel: str
    message: str
    error: Optional[str] = None


class EmailNotifier:
    """Email notification sender."""

    def __init__(
        self,
        smtp_server: Optional[str] = None,
        smtp_port: Optional[int] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> None:
        self.smtp_server = smtp_server or os.getenv("EMAIL_SMTP_SERVER", "smtp.gmail.com")
        self.smtp_port = smtp_port or int(os.getenv("EMAIL_SMTP_PORT", "587"))
        self.username = username or os.getenv("EMAIL_USER", "")
        self.password = password or os.getenv("EMAIL_PASSWORD", "")
        self.enabled = bool(self.username and self.password)

    def send(
        self,
        subject: str,
        body: str,
        to_addresses: Optional[list[str]] = None,
        html: bool = True,
    ) -> NotificationResult:
        """Send an email notification."""
        if not self.enabled:
            return NotificationResult(
                success=False,
                channel="email",
                message="",
                error="Email not configured (EMAIL_USER and EMAIL_PASSWORD required)",
            )

        recipients = to_addresses or os.getenv("EMAIL_TO", self.username).split(",")
        recipients = [r.strip() for r in recipients if r.strip()]

        if not recipients:
            return NotificationResult(
                success=False,
                channel="email",
                message="",
                error="No recipients specified",
            )

        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = self.username
            msg["To"] = ", ".join(recipients)

            content_type = "html" if html else "plain"
            msg.attach(MIMEText(body, content_type, "utf-8"))

            with smtplib.SMTP(self.smtp_server, self.smtp_port) as server:
                server.starttls()
                server.login(self.username, self.password)
                server.sendmail(self.username, recipients, msg.as_string())

            return NotificationResult(
                success=True,
                channel="email",
                message=f"Email sent to {len(recipients)} recipient(s)",
            )
        except Exception as exc:
            return NotificationResult(
                success=False,
                channel="email",
                message="",
                error=f"Failed to send email: {exc}",
            )


class DingTalkNotifier:
    """DingTalk webhook notification sender."""

    def __init__(
        self,
        webhook_url: Optional[str] = None,
        secret: Optional[str] = None,
    ) -> None:
        self.webhook_url = webhook_url or os.getenv("DINGTALK_WEBHOOK", "")
        self.secret = secret or os.getenv("DINGTALK_SECRET", "")
        self.enabled = bool(self.webhook_url)

    def _generate_sign(self, timestamp: str) -> str:
        """Generate signature for DingTalk webhook."""
        if not self.secret:
            return ""
        string_to_sign = f"{timestamp}\n{self.secret}"
        hmac_code = hmac.new(
            self.secret.encode("utf-8"),
            string_to_sign.encode("utf-8"),
            digestmod=hashlib.sha256,
        ).digest()
        sign = urllib.parse.quote_plus(base64.b64encode(hmac_code))
        return sign

    def send(
        self,
        title: str,
        content: str,
        at_all: bool = False,
    ) -> NotificationResult:
        """Send a DingTalk notification via webhook."""
        if not self.enabled:
            return NotificationResult(
                success=False,
                channel="dingtalk",
                message="",
                error="DingTalk not configured (DINGTALK_WEBHOOK required)",
            )

        try:
            timestamp = str(round(time.time() * 1000))
            sign = self._generate_sign(timestamp)

            url = self.webhook_url
            if self.secret:
                url = f"{self.webhook_url}&timestamp={timestamp}&sign={sign}"

            # Build markdown message
            payload: dict[str, Any] = {
                "msgtype": "markdown",
                "markdown": {
                    "title": title,
                    "text": f"## {title}\n\n{content}",
                },
                "at": {
                    "isAtAll": at_all,
                },
            }

            headers = {"Content-Type": "application/json"}
            response = requests.post(
                url,
                data=json.dumps(payload),
                headers=headers,
                timeout=30,
            )
            response.raise_for_status()
            result = response.json()

            if result.get("errcode") == 0:
                return NotificationResult(
                    success=True,
                    channel="dingtalk",
                    message="DingTalk notification sent",
                )
            else:
                return NotificationResult(
                    success=False,
                    channel="dingtalk",
                    message="",
                    error=f"DingTalk API error: {result.get('errmsg')}",
                )
        except Exception as exc:
            return NotificationResult(
                success=False,
                channel="dingtalk",
                message="",
                error=f"Failed to send DingTalk notification: {exc}",
            )


class NotificationManager:
    """Manage multiple notification channels."""

    def __init__(self) -> None:
        self.email = EmailNotifier()
        self.dingtalk = DingTalkNotifier()

    def send_alert(
        self,
        title: str,
        content: str,
        html_content: Optional[str] = None,
        channels: Optional[list[str]] = None,
    ) -> list[NotificationResult]:
        """Send alert through specified channels.
        
        Args:
            title: Alert title
            content: Plain text content
            html_content: HTML content (for email)
            channels: List of channels to use ('email', 'dingtalk'), default all enabled
        """
        results: list[NotificationResult] = []
        target_channels = channels or ["email", "dingtalk"]

        if "email" in target_channels:
            email_body = html_content or f"<pre>{content}</pre>"
            result = self.email.send(title, email_body, html=True)
            results.append(result)

        if "dingtalk" in target_channels:
            result = self.dingtalk.send(title, content)
            results.append(result)

        return results

    def send_stock_alert(
        self,
        stocks: list[dict],
        alert_type: str = "oversold",
        market_summary: Optional[str] = None,
    ) -> list[NotificationResult]:
        """Send formatted stock alert notification.
        
        Args:
            stocks: List of matched stock data
            alert_type: Type of alert (oversold, overbought, golden_cross, etc.)
            market_summary: Optional market summary text
        """
        alert_titles = {
            "oversold": "📉 超卖股票预警",
            "overbought": "📈 超买股票预警",
            "golden_cross": "✨ 金叉信号预警",
            "death_cross": "⚠️ 死叉信号预警",
            "breakout": "🚀 突破预警",
            "breakdown": "🔻 跌破预警",
        }
        
        title = alert_titles.get(alert_type, f"📊 股票筛选预警: {alert_type}")
        
        # Build notification content
        lines = [
            f"**发现 {len(stocks)} 只匹配股票**",
            "",
            "| 代码 | 名称 | 推荐 | 评分 | 信号 |",
            "|------|------|------|------|------|",
        ]
        
        for item in stocks[:20]:  # Limit to 20 stocks
            stock = item.get("stock", {})
            analysis = item.get("analysis", {})
            signals = analysis.get("signals", [])
            signal_text = "; ".join([s.get("description", "")[:30] for s in signals[:2]])
            
            lines.append(
                f"| {stock.get('code', 'N/A')} | "
                f"{stock.get('name', 'N/A')} | "
                f"{analysis.get('recommendation', 'N/A')} | "
                f"{analysis.get('score', 0)} | "
                f"{signal_text} |"
            )
        
        if len(stocks) > 20:
            lines.append(f"\n*还有 {len(stocks) - 20} 只股票未显示...*")
        
        if market_summary:
            lines.extend(["", f"**市场概况**: {market_summary}"])
        
        content = "\n".join(lines)
        
        # Build HTML content for email
        html_lines = [
            f"<h2>{title}</h2>",
            f"<p><strong>发现 {len(stocks)} 只匹配股票</strong></p>",
            "<table border='1' cellpadding='8' style='border-collapse: collapse;'>",
            "<tr style='background-color: #f0f0f0;'>"
            "<th>代码</th><th>名称</th><th>推荐</th><th>评分</th><th>信号</th>"
            "</tr>",
        ]
        
        for item in stocks[:20]:
            stock = item.get("stock", {})
            analysis = item.get("analysis", {})
            signals = analysis.get("signals", [])
            signal_text = "; ".join([s.get("description", "")[:30] for s in signals[:2]])
            
            rec = analysis.get("recommendation", "N/A")
            color = "#28a745" if "buy" in rec.lower() else "#dc3545" if "sell" in rec.lower() else "#6c757d"
            
            html_lines.append(
                f"<tr>"
                f"<td>{stock.get('code', 'N/A')}</td>"
                f"<td>{stock.get('name', 'N/A')}</td>"
                f"<td style='color: {color};'>{rec}</td>"
                f"<td>{analysis.get('score', 0)}</td>"
                f"<td>{signal_text}</td>"
                f"</tr>"
            )
        
        html_lines.append("</table>")
        
        if len(stocks) > 20:
            html_lines.append(f"<p><em>还有 {len(stocks) - 20} 只股票未显示...</em></p>")
        
        if market_summary:
            html_lines.append(f"<p><strong>市场概况:</strong> {market_summary}</p>")
        
        html_content = "\n".join(html_lines)
        
        return self.send_alert(title, content, html_content)


# Global notification manager instance
_notifier: Optional[NotificationManager] = None


def get_notifier() -> NotificationManager:
    """Get global notification manager instance."""
    global _notifier
    if _notifier is None:
        _notifier = NotificationManager()
    return _notifier
