# -*- coding: utf-8 -*-
"""账号登录状态检测服务。

对 state/<name>.json 里的登录态，调用闲鱼「当前登录用户」接口：
    mtop.taobao.idlemessage.pc.loginuser.get
- 返回 SUCCESS 且有 data.userId  → 登录有效（绿灯）
- 返回 FAIL_SYS_SESSION_EXPIRED  → 登录失效（红灯）
- 其他（风控/网络错误）          → 未知/错误（黄灯）

与之前实测过的扫描服务一致：用 requests 直连 h5api，不走浏览器。
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from typing import Optional

import requests

LOGINUSER_API = "mtop.taobao.idlemessage.pc.loginuser.get"
APP_KEY = "34839810"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)


def _persist_session_cookies(state_path: str, session: "requests.Session") -> int:
    """把登录检测请求后 session 里（闲鱼可能续期了的）cookies 写回 state 文件。

    返回写回变化的 cookie 个数；失败返回 0，不影响检测结果。
    """
    try:
        fresh = []
        for c in session.cookies:
            item = {
                "name": c.name,
                "value": c.value,
                "domain": c.domain or ".goofish.com",
                "path": c.path or "/",
            }
            if c.expires is not None:
                item["expires"] = c.expires
            # 不伪造 httpOnly / sameSite：merge 时会按 cookie 名从旧 state 继承
            if hasattr(c, "secure"):
                item["secure"] = bool(c.secure)
            fresh.append(item)
        if not fresh:
            return 0
        from src.services.cookie_sync_service import merge_cookies_into_state

        result = merge_cookies_into_state(state_path, fresh)
        if result and result.get("changed"):
            return len(result["changed"])
        return 0
    except Exception:
        return 0


def check_account_login(name: str, state_dir: str = "state") -> dict:
    """返回 {status: 'valid'|'expired'|'unknown', message: str, checked_at: str}"""
    path = os.path.join(state_dir, f"{name}.json")
    if not os.path.exists(path):
        return {"status": "unknown", "message": "账号文件不存在", "checked_at": _now()}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception as exc:
        return {"status": "unknown", "message": f"读取失败: {exc}", "checked_at": _now()}

    cookies = data.get("cookies") or []
    if not cookies:
        return {"status": "expired", "message": "登录态不含 cookie", "checked_at": _now()}

    session = requests.Session()
    for c in cookies:
        try:
            session.cookies.set(
                c.get("name", ""),
                c.get("value", ""),
                domain=c.get("domain") or ".goofish.com",
            )
        except Exception:
            continue

    headers_ua = (data.get("headers") or {}).get("User-Agent") or UA
    last_ret = ""
    for attempt in range(3):
        try:
            ret, payload = _call_loginuser(session, headers_ua)
        except Exception as exc:
            return {"status": "unknown", "message": f"请求失败: {exc}", "checked_at": _now()}
        last_ret = ret
        if "SUCCESS" in ret:
            uid = (payload.get("data") or {}).get("userId")
            if uid:
                # 2026-12-20：登录有效时顺便把这次请求续期到的新 cookie 写回 state 文件
                changed_n = _persist_session_cookies(path, session)
                return {
                    "status": "valid",
                    "message": f"登录有效 (userId={uid})",
                    "user_id": str(uid),
                    "checked_at": _now(),
                    "cookies_updated": changed_n,
                }
            return {"status": "unknown", "message": "接口成功但无 userId", "checked_at": _now()}
        if "SESSION_EXPIRED" in ret.upper() or "SESSION" in ret.upper():
            return {"status": "expired", "message": "登录已失效（session 过期）", "checked_at": _now()}
        if "FAIL_SYS_USER_VALIDATE" in ret or "RGV587" in ret:
            return {"status": "unknown", "message": "触发风控，稍后再试", "checked_at": _now()}
        # TOKEN_EXOIRED 等可重试错误
        if attempt < 2:
            time.sleep(1.2)
    return {"status": "unknown", "message": f"接口返回: {last_ret[:120]}", "checked_at": _now()}


def _now() -> str:
    from datetime import datetime

    return datetime.now().isoformat(timespec="seconds")


def _call_loginuser(session: requests.Session, ua: str) -> tuple[str, dict]:
    tk = session.cookies.get("_m_h5_tk", "") or ""
    tk = tk.split("_")[0]
    data = "{}"
    t = str(int(time.time() * 1000))
    sign = hashlib.md5(f"{tk}&{t}&{APP_KEY}&{data}".encode()).hexdigest()
    params = {
        "jsv": "2.7.2",
        "appKey": APP_KEY,
        "t": t,
        "sign": sign,
        "api": LOGINUSER_API,
        "v": "1.0",
        "type": "originaljson",
        "dataType": "json",
        "data": data,
    }
    url = f"https://h5api.m.goofish.com/h5/{LOGINUSER_API}/1.0/"
    r = session.get(
        url,
        params=params,
        headers={"User-Agent": ua, "Referer": "https://www.goofish.com/"},
        timeout=15,
    )
    j = r.json()
    return str(j.get("ret", "")), j