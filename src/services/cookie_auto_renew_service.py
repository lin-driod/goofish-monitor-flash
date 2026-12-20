# -*- coding: utf-8 -*-
"""账号 Cookie 自动续期服务（2026-12-20 用户哥要求）。

背景：以前 cookie 续期只发生在「任务跑完一轮顺手写回」，任务不跑 = cookie 不续。
用户要求：账号管理页每个账号一个「账号自动续期」按钮；按下后与任务完全脱钩，
每小时用该账号的登录态访问一次闲鱼 loginuser 接口，把续期后的 cookie 写回 state 文件。

设计：
- 开启状态存 logs/cookie_auto_renew.json：{"<account>": {"enabled": true,
  "last_run_at": "...", "last_ok": true/false, "last_error": "...", "last_changed": n}}
- 调度器 SchedulerService 每 60 分钟触发 renew_all_enabled_accounts()，
  对每个 enabled 账号调 check_account_login()（它内部已实现：loginuser 接口 +
  _persist_session_cookies 写回新 cookie）。
- 状态灯（前端显示用）由 /api/accounts 列表接口附带：running/ok/error。
  这里约定：
    enabled=false → 灯灭（灰）
    enabled=true 且 last_ok=true  → 绿灯（脚本在跑且正常）
    enabled=true 且 last_ok=false → 红灯（脚本出错）
"""
from __future__ import annotations

import json
import os
import time
from typing import Optional

_STATE_FILE = os.path.join("logs", "cookie_auto_renew.json")


def _load() -> dict:
    try:
        with open(_STATE_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save(state: dict) -> None:
    try:
        os.makedirs(os.path.dirname(_STATE_FILE) or ".", exist_ok=True)
        tmp = _STATE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(state, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, _STATE_FILE)
    except Exception as exc:  # 状态文件写失败只打印，不影响主流程
        print(f"[自动续期] 保存状态失败: {exc}")


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def get_auto_renew_state(account_name: str) -> dict:
    """返回某账号的自动续期状态（enabled / last_run_at / last_ok / last_error / last_changed）。"""
    st = _load().get(account_name) or {}
    return {
        "enabled": bool(st.get("enabled")),
        "last_run_at": st.get("last_run_at"),
        "last_ok": st.get("last_ok"),
        "last_error": st.get("last_error"),
        "last_changed": st.get("last_changed"),
    }


def is_auto_renew_enabled(account_name: str) -> bool:
    return bool(get_auto_renew_state(account_name).get("enabled"))


def set_auto_renew_enabled(account_name: str, enabled: bool) -> dict:
    """开/关某账号的自动续期。返回最新状态。

    刚开启时：last_ok 记 None（还没跑过）→ 前端可显示"刚刚开启"。
    """
    state = _load()
    entry = state.get(account_name)
    entry = dict(entry) if isinstance(entry, dict) else {}
    entry["enabled"] = bool(enabled)
    if not enabled:
        # 关闭时保留最后一次运行记录？不需要，清掉灯的判断依赖 enabled
        entry.pop("last_ok", None)
        entry.pop("last_error", None)
    state[account_name] = entry
    _save(state)
    return get_auto_renew_state(account_name)


def list_enabled_accounts() -> list[str]:
    state = _load()
    return sorted(
        name for name, st in state.items() if isinstance(st, dict) and st.get("enabled")
    )


def record_run(account_name: str, ok: bool, changed: int = 0, error: str = "") -> dict:
    """续期跑一次后记录结果（last_run_at / last_ok / last_error / last_changed）。"""
    state = _load()
    entry = state.get(account_name)
    entry = dict(entry) if isinstance(entry, dict) else {}
    entry["enabled"] = entry.get("enabled", True)
    entry["last_run_at"] = _now()
    entry["last_ok"] = bool(ok)
    entry["last_changed"] = int(changed or 0)
    entry["last_error"] = (error or "")[:300] if not ok else ""
    state[account_name] = entry
    _save(state)
    return get_auto_renew_state(account_name)


def renew_account_now(account_name: str, state_dir: str = "state") -> dict:
    """对单个账号立即跑一次 Cookie 续期（同步函数，供调度器/to_thread 调用）。

    直接复用 check_account_login：它内部调 loginuser 接口，
    登录成功时会顺手把 session 里续期后的 cookie 写回 state/<name>.json。
    """
    try:
        from src.services.account_login_check_service import check_account_login
        result = check_account_login(account_name, state_dir)
    except Exception as exc:
        record_run(account_name, False, 0, str(exc))
        return {"ok": False, "error": str(exc), "status": "error"}

    status = result.get("status")
    changed = int(result.get("cookies_updated") or 0)
    if status == "valid":
        record_run(account_name, True, changed, "")
        return {"ok": True, "status": status, "changed": changed, "message": result.get("message", "")}
    if status == "expired":
        # 登录失效不是"脚本出错"——灯应亮红？用户说"脚本运行出错就亮红灯"。
        # 续期主流程本身正常执行了，只是这个账号登录态已经失效，需要用户重新导 cookie。
        # 这里记 ok=False 让灯变红，把错误信息带上，用户就知道要处理了。
        record_run(account_name, False, changed, result.get("message", "登录已失效"))
        return {"ok": False, "status": status, "changed": changed, "message": result.get("message", "")}
    # unknown：接口异常/风控等，算脚本出错 → 红灯
    record_run(account_name, False, changed, result.get("message", "未知错误"))
    return {"ok": False, "status": status or "unknown", "changed": changed, "message": result.get("message", "")}
