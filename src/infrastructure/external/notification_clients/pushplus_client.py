"""
PushPlus 通知客户端
https://www.pushplus.plus
"""
import asyncio
import html
import requests
from typing import Dict
from .base import NotificationClient, NotificationMessage


class PushPlusClient(NotificationClient):
    """PushPlus 通知客户端"""

    channel_key = "pushplus"
    display_name = "PushPlus"

    def __init__(
        self,
        token: str = None,
        topic: str = None,
        pcurl_to_mobile: bool = True,
    ):
        super().__init__(enabled=bool(token), pcurl_to_mobile=pcurl_to_mobile)
        self.token = token
        self.topic = topic
        self.api_url = "https://www.pushplus.plus/send"

    def _build_html_content(self, message: NotificationMessage) -> str:
        """生成 html 模板正文：两个链接都显示为「点击跳转」超链接。"""
        lines = []
        price_line = f"价格: {html.escape(str(message.price))}"
        if message.value_score:
            price_line += f"  推荐指数: {html.escape(str(message.value_score))}"
        lines.append(f"<p>{price_line}</p>")
        reason_html = html.escape(str(message.reason)).replace("\n", "<br/>")
        lines.append(f"<p>原因: {reason_html}</p>")
        if message.mobile_link:
            href = html.escape(message.mobile_link, quote=True)
            lines.append(f'<p>手机端链接: <a href="{href}">点击跳转</a></p>')
        if message.desktop_link and message.desktop_link != "#":
            href = html.escape(message.desktop_link, quote=True)
            lines.append(f'<p>电脑端链接: <a href="{href}">点击跳转</a></p>')
        return "".join(lines)

    async def send(self, product_data: Dict, reason: str) -> None:
        """发送 PushPlus 通知"""
        if not self.is_enabled():
            raise RuntimeError("PushPlus 未启用或未配置 token")

        message = self._build_message(product_data, reason)

        payload = {
            "token": self.token,
            "title": message.notification_title,
            "content": self._build_html_content(message),
            # 用 html 模板才能把链接渲染成可点击的超链接
            "template": "html",
        }

        if self.topic:
            payload["topic"] = self.topic

        loop = asyncio.get_running_loop()
        response = await loop.run_in_executor(
            None,
            lambda: requests.post(
                self.api_url,
                json=payload,
                timeout=10,
            ),
        )
        response.raise_for_status()
        try:
            result = response.json()
        except ValueError as exc:
            raise RuntimeError("PushPlus 返回了无法解析的响应") from exc
        # token 无效或额度用完时 HTTP 仍是 200，失败写在 code 里。
        if not isinstance(result, dict) or result.get("code") != 200:
            detail = result.get("msg") if isinstance(result, dict) else None
            raise RuntimeError(detail or "PushPlus 返回未知错误")
