# -*- coding: utf-8 -*-
"""登录失效通知：任一账号登录失效 → 立刻推一条 PushPlus 微信提醒。

用户哥 2026-12-20 要求：只要有一个账号失效就要通知，不要等三个账号都失效才通知。

去重：同一个账号同一天最多提醒一次（state 文件记在 logs/login_expiry_notify_state.json）。
"""
from __future__ import annotations

import json
import os
import time
from typing import Optional

_STATE_FILE = os.path.join("logs", "login_expiry_notify_state.json")


def _load_state() -> dict:
    try:
        with open(_STATE_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_state(state: dict) -> None:
    try:
        os.makedirs(os.path.dirname(_STATE_FILE), exist_ok=True)
        tmp = _STATE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(state, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, _STATE_FILE)
    except Exception:
        pass


def _today() -> str:
    return time.strftime("%Y-%m-%d")


async def notify_login_expired(account_name: str, detail: str = "", *, force: bool = False) -> bool:
    """推一条登录失效的 PushPlus 通知；同账号同天只推一次（force=True 可无视去重）。

    返回是否真的发了通知。
    """
    state = _load_state()
    last = state.get(account_name)
    today = _today()
    already = isinstance(last, dict) and last.get("date") == today
    if already and not force:
        return False

    # 用现有通知服务（PushPlus 已配）
    try:
        from src.services.notification_service import build_notification_service

        service = build_notification_service()
        if not service.clients:
            print(f"[登录失效通知] 无可用通知渠道，跳过（账号 {account_name}）")
            return False

        product_data = {
            "商品标题": f"[登录失效] 账号 {account_name}",
            "当前售价": "N/A",
            "商品链接": "#",
        }
        reason = (
            f"账号 {account_name} 的闲鱼登录态已失效，需要重新导出 cookie。\n"
            f"详情：{detail or 'loginuser 接口返回 session 过期'}\n"
            f"操作：打开 账号管理 → {account_name} → 更新登录态。\n"
            f"（同账号当天只提醒这一次）"
        )
        results = await service.send_notification(product_data, reason)
        ok = any(bool(r.get("success")) for r in results.values()) if results else False
        print(f"[登录失效通知] 账号 {account_name} 通知发送: {'成功' if ok else '失败'}")
        if ok:
            state[account_name] = {"date": today, "at": time.strftime("%Y-%m-%d %H:%M:%S")}
            _save_state(state)
        return ok
    except Exception as exc:
        print(f"[登录失效通知] 发送异常: {exc}")
        return False