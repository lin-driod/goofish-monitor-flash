# -*- coding: utf-8 -*-
"""失效扫描服务：手动触发的一键检查。

对某个结果文件（filename）下所有 status='active' 的商品，
逐个调用闲鱼详情 HTTP 接口（mtop.taobao.idle.pc.detail）
读取 itemDO.itemStatus / itemStatusStr：

  itemStatus = 0 → 在线
  itemStatus = 1 → 卖掉了（已售出）
  其他 / 缺失 itemDO → 视为下架/失效

判定为「非在线」的 → UPDATE result_items SET status='expired'

风控（FAIL_SYS_USER_VALIDATE）或登录失效时立刻中止本轮，不做任何标记。
每个请求之间固定间隔约 1 秒。
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import random
import time
from datetime import datetime
from typing import Optional

import requests

from src.infrastructure.persistence.sqlite_bootstrap import bootstrap_sqlite_storage
from src.infrastructure.persistence.sqlite_connection import sqlite_connection

DETAIL_API = "https://h5api.m.goofish.com/h5/mtop.taobao.idle.pc.detail/1.0/"
APP_KEY = "34839810"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)

# 请求间隔（秒）
REQUEST_INTERVAL_SECONDS = 1.0

# 扫描状态（进程内单例，供轮询用）
SCAN_STATE: dict = {
    "running": False,
    "filename": None,
    "started_at": None,
    "finished_at": None,
    "total": 0,
    "checked": 0,
    "expired": 0,
    "active": 0,
    "errors": 0,
    "aborted_reason": None,
    "last_error": None,
    "changed_ids": [],
}


class _RiskControlAbort(Exception):
    """触发风控，必须立刻中止本轮扫描。"""


def _load_state_file_candidates() -> list[str]:
    """按优先级返回可用的登录态文件列表。"""
    candidates: list[str] = []
    # 与 scraper 的账号轮换设置保持一致：ACCOUNT_STATE_DIR 下的 *.json
    state_dir = os.getenv("ACCOUNT_STATE_DIR", "state")
    if os.path.isdir(state_dir):
        for name in sorted(os.listdir(state_dir)):
            if name.endswith(".json"):
                candidates.append(os.path.join(state_dir, name))
    root_state = os.getenv("STATE_FILE", "xianyu_state.json")
    if os.path.exists(root_state):
        candidates.append(root_state)
    return candidates


def _load_cookies(state_path: str) -> list[dict]:
    with open(state_path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    return data.get("cookies") or []


def _build_params(cookies: dict[str, str], item_id: str) -> dict:
    tk = str(cookies.get("_m_h5_tk", "")).split("_")[0]
    data = json.dumps({"itemId": str(item_id)}, separators=(",", ":"))
    t = str(int(time.time() * 1000))
    sign = hashlib.md5(f"{tk}&{t}&{APP_KEY}&{data}".encode()).hexdigest()
    return {
        "jsv": "2.7.2",
        "appKey": APP_KEY,
        "t": t,
        "sign": sign,
        "api": "mtop.taobao.idle.pc.detail",
        "v": "1.0",
        "type": "originaljson",
        "dataType": "json",
        "data": data,
    }


def _call_detail(session: requests.Session, item_id: str) -> dict:
    """调一次详情接口，处理 token 过期重试；遇到风控抛 _RiskControlAbort。"""
    cookies = {c.name: c.value for c in session.cookies}
    last = {}
    for attempt in range(3):
        params = _build_params(cookies, item_id)
        try:
            resp = session.get(
                DETAIL_API,
                params=params,
                headers={"User-Agent": UA, "Referer": "https://www.goofish.com/"},
                timeout=15,
            )
            data = resp.json()
        except Exception as exc:  # 网络/解析异常视作单条失败
            last = {"ret": ["NETWORK_ERROR::" + str(exc)]}
            time.sleep(1.2)
            continue
        ret = str(data.get("ret", ""))
        last = data
        if "SUCCESS" in ret:
            return data
        if "FAIL_SYS_TOKEN_EXOIRED" in ret or "FAIL_SYS_TOKEN_EXPIRED" in ret:
            # token 过期：刷新 session cookie 后重试
            cookies = {c.name: c.value for c in session.cookies}
            time.sleep(1.2)
            continue
        if "FAIL_SYS_USER_VALIDATE" in ret or "RGV587_ERROR" in ret:
            raise _RiskControlAbort(ret)
        if "FAIL_SYS_SESSION_EXPIRED" in ret or "SESSION" in ret.upper():
            raise _RiskControlAbort(ret)
        time.sleep(1.2)
    return last


def _read_active_items(filename: str) -> list[tuple[str, str]]:
    """返回 [(item_id, title), ...] 仅 status='active'。"""
    bootstrap_sqlite_storage()
    with sqlite_connection() as conn:
        rows = conn.execute(
            """
            SELECT item_id, title FROM result_items
            WHERE result_filename = ? AND status = 'active' AND item_id IS NOT NULL AND item_id != ''
            ORDER BY id
            """,
            (filename,),
        ).fetchall()
    return [(str(r["item_id"]), str(r["title"] or "")) for r in rows]


def _mark_expired(filename: str, item_id: str) -> bool:
    bootstrap_sqlite_storage()
    with sqlite_connection() as conn:
        cur = conn.execute(
            "UPDATE result_items SET status = 'expired' WHERE result_filename = ? AND item_id = ? AND status = 'active'",
            (filename, item_id),
        )
        conn.commit()
        return cur.rowcount > 0


def _set_state(**kwargs) -> None:
    SCAN_STATE.update(kwargs)


def _is_online(detail_json: dict) -> Optional[bool]:
    """返回 True=在线, False=失效, None=无法判定（不标）。"""
    data = detail_json.get("data") or {}
    if not isinstance(data, dict):
        return None
    item_do = data.get("itemDO")
    if not item_do:
        return None
    status = item_do.get("itemStatus")
    if status == 0:
        return True
    if status == 1:
        return False
    # 其他状态值一律按失效处理（例如 2=已下架 等）
    if status is None:
        return None
    return False


def _run_scan_sync(filename: str) -> None:
    """同步执行扫描（在线程池中运行）。"""
    items = _read_active_items(filename)
    state_dir_files = _load_state_file_candidates()
    if not state_dir_files:
        _set_state(
            running=False,
            finished_at=datetime.now().isoformat(),
            aborted_reason="no_state_file",
            last_error="未找到登录态文件（state/*.json 或 xianyu_state.json）",
        )
        return

    _set_state(
        running=True,
        filename=filename,
        started_at=datetime.now().isoformat(),
        finished_at=None,
        total=len(items),
        checked=0,
        expired=0,
        active=0,
        errors=0,
        aborted_reason=None,
        last_error=None,
        changed_ids=[],
    )

    # 线性轮换多个账号登录态（当前只用第一个；多账号并发列在待办）
    state_path = state_dir_files[0]
    try:
        cookies_list = _load_cookies(state_path)
    except Exception as exc:
        _set_state(
            running=False,
            finished_at=datetime.now().isoformat(),
            aborted_reason="state_file_error",
            last_error=f"读取登录态失败: {exc}",
        )
        return

    session = requests.Session()
    for c in cookies_list:
        session.cookies.set(
            c.get("name", ""), c.get("value", ""), domain=c.get("domain") or ".goofish.com"
        )

    try:
        for idx, (item_id, title) in enumerate(items):
            detail = _call_detail(session, item_id)
            online = _is_online(detail)
            if online is False:
                if _mark_expired(filename, item_id):
                    SCAN_STATE["changed_ids"].append(item_id)
                    SCAN_STATE["expired"] = SCAN_STATE.get("expired", 0) + 1
            elif online is True:
                SCAN_STATE["active"] = SCAN_STATE.get("active", 0) + 1
            else:
                ret = str(detail.get("ret", ""))
                SCAN_STATE["errors"] = SCAN_STATE.get("errors", 0) + 1
                SCAN_STATE["last_error"] = f"{item_id}: {ret[:120]}"
            SCAN_STATE["checked"] = idx + 1

            if idx < len(items) - 1:
                # 间隔 1s，加一点抖动避免太机械
                time.sleep(REQUEST_INTERVAL_SECONDS + random.uniform(0.0, 0.4))
    except _RiskControlAbort as exc:
        _set_state(
            aborted_reason="risk_control",
            last_error=str(exc)[:200],
        )
    except Exception as exc:
        _set_state(
            aborted_reason="exception",
            last_error=str(exc)[:200],
        )
    finally:
        _set_state(
            running=False,
            finished_at=datetime.now().isoformat(),
        )


async def run_status_scan(filename: str) -> None:
    """异步入口（FastAPI 后台任务）。"""
    await asyncio.to_thread(_run_scan_sync, filename)


def begin_scan(filename: str) -> None:
    """在后台线程真正开始前，先把 running 置 True（避免前端首次轮询误判已结束）。"""
    SCAN_STATE.update(
        running=True,
        filename=filename,
        started_at=datetime.now().isoformat(),
        finished_at=None,
        total=0,
        checked=0,
        expired=0,
        active=0,
        errors=0,
        aborted_reason=None,
        last_error=None,
        changed_ids=[],
    )


def get_scan_state() -> dict:
    return dict(SCAN_STATE)


def is_scan_running() -> bool:
    return bool(SCAN_STATE.get("running"))
