# -*- coding: utf-8 -*-
"""
登录态 Cookie 写回服务。

问题（2026-12-20 定性）：state/<账号>.json 是「导出那一刻」的静态快照；
程序只读不写 —— 跑任务时闲鱼在响应里下发的 Set-Cookie（续期后的 _m_h5_tk 等）
全部被丢掉，所以快照永远停在导出时刻，_m_h5_tk 一过期就掉登录。

做法：每轮任务结束前，把浏览器 context 里「此刻的 cookies」写回对应 state 文件。
只更新 cookies 数组，其余字段（env / headers / storage / meta / page ...）原样保留。

安全措施：
- 写前备份 `<file>.bak.cookieSync`
- 原子写（临时文件 + os.replace），防止写一半损坏原文件
- 只写「确实发生了变化」的 cookie 名（日志能看清改了哪些）
- 写回失败时只打印警告，绝不影响任务结果
"""
from __future__ import annotations

import json
import os
import shutil
import time
from typing import Any, Dict, List, Optional

# 关键 cookie 名（日志里优先提示这些的变化）
_KEY_COOKIES = ("_m_h5_tk", "_m_h5_tk_enc", "unb", "xlly_s", "tracknick", "sgcookie")


def _cookie_map(cookies: List[dict]) -> Dict[str, str]:
    return {str(c.get("name")): str(c.get("value")) for c in cookies or [] if c.get("name")}


def merge_cookies_into_state(
    state_file: str,
    fresh_cookies: List[dict],
    *,
    captured_at: Optional[str] = None,
    backup: bool = True,
) -> Optional[dict]:
    """把 fresh_cookies 写回 state_file 的 cookies 字段，其它字段不动。

    返回 {"changed": [...names], "total": n} ；失败返回 None。
    """
    if not state_file or not os.path.exists(state_file):
        return None
    if not fresh_cookies:
        return None
    try:
        with open(state_file, "r", encoding="utf-8") as fh:
            state = json.load(fh)
        if not isinstance(state, dict):
            return None

        old_cookies = state.get("cookies") or []
        old_map = _cookie_map(old_cookies)
        new_map = _cookie_map(fresh_cookies)

        # 如果浏览器给回来的 cookie 少得离谱（比如只有 1-2 个），认为不可信，不写回
        if len(new_map) < max(3, len(old_map) // 2):
            print(
                f"   [cookie写回] 跳过：浏览器返回 cookie 数 {len(new_map)} 明显少于旧值 {len(old_map)}"
            )
            return None

        changed = sorted(
            name for name, val in new_map.items() if old_map.get(name) != val
        )
        if not changed:
            return {"changed": [], "total": len(new_map)}

        # 合并：以浏览器当前 cookies 为准（Playwright storage_state 格式）
        # 注意：登录检测走 requests.Session，它只带 name/value/domain/path，
        # expires / httpOnly / sameSite 会丢 —— 这里按 name 用旧 cookie 补回这些属性。
        old_by_name = {
            str(c.get("name")): c for c in old_cookies if c.get("name")
        }
        merged = []
        for c in fresh_cookies:
            prev = old_by_name.get(str(c.get("name"))) or {}
            item = {
                "name": c.get("name"),
                "value": c.get("value"),
                "domain": c.get("domain") or prev.get("domain", ".goofish.com"),
                "path": c.get("path") or prev.get("path", "/"),
            }
            exp = c.get("expires")
            if exp is None:
                exp = prev.get("expires")
            if exp is not None and exp != -1:
                item["expires"] = exp
            for flag in ("httpOnly", "secure", "sameSite"):
                if flag in c and c.get(flag) is not None:
                    item[flag] = c.get(flag)
                elif flag in prev:
                    item[flag] = prev.get(flag)
            merged.append(item)

        state["cookies"] = merged
        if captured_at:
            # 只改 capturedAt 用来记录「这是程序回写的」，原生字段名保持一致
            state["capturedAt"] = captured_at

        if backup:
            try:
                bak = state_file + ".bak.cookieSync"
                if not os.path.exists(bak):
                    shutil.copy2(state_file, bak)
            except Exception:
                pass

        tmp = state_file + ".tmp.cookieSync"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(state, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, state_file)

        key_changed = [c for c in changed if c in _KEY_COOKIES]
        return {"changed": changed, "key_changed": key_changed, "total": len(merged)}
    except Exception as exc:  # 写回失败绝不影响任务
        print(f"   [cookie写回] 失败: {exc}")
        return None


async def sync_cookies_from_context(state_file: str, context: Any) -> Optional[dict]:
    """异步：从 Playwright browser context 取当前 cookies 并同步回 state 文件。"""
    try:
        cookies = await context.cookies()  # type: ignore[attr-defined]
    except Exception as exc:
        print(f"   [cookie写回] 读取 context cookies 失败: {exc}")
        return None
    if not cookies:
        return None
    result = merge_cookies_into_state(
        state_file,
        cookies,
        captured_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    )
    if result:
        changed = result.get("changed") or []
        if changed:
            print(f"   [cookie写回] 已更新 {state_file}：{len(changed)} 个 cookie 变化")
        else:
            print(f"   [cookie写回] {state_file} 无变化（{result.get('total', 0)} 个 cookie）")
    return result


def format_cookie_expiry_report(state_dir: str = "state") -> str:
    """给诊断用：列出每个 state 文件关键 cookie 的到期时间。"""
    lines = []
    now = time.time()
    for name in sorted(os.listdir(state_dir)) if os.path.isdir(state_dir) else []:
        if not name.endswith(".json"):
            continue
        path = os.path.join(state_dir, name)
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception:
            continue
        parts = []
        for c in data.get("cookies", []):
            if c.get("name") in ("_m_h5_tk", "unb", "xlly_s"):
                e = c.get("expires")
                if e:
                    left = (e - now) / 3600
                    parts.append(f"{c['name']}={left:.1f}h")
        lines.append(f"{name}: " + ", ".join(parts))
    return "\n".join(lines)
