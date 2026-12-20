"""
闲鱼账号管理路由
"""
import json
import os
import re
import aiofiles
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List
from src.infrastructure.config.env_manager import env_manager
from src.services.account_login_check_service import check_account_login


router = APIRouter(prefix="/api/accounts", tags=["accounts"])

ACCOUNT_NAME_RE = re.compile(r"^[a-zA-Z0-9_-]{1,50}$")


class AccountCreate(BaseModel):
    name: str
    content: str


class AccountUpdate(BaseModel):
    content: str


def _strip_quotes(value: str) -> str:
    if not value:
        return value
    if value.startswith(("\"", "'")) and value.endswith(("\"", "'")):
        return value[1:-1]
    return value


def _state_dir() -> str:
    raw = env_manager.get_value("ACCOUNT_STATE_DIR", "state") or "state"
    return _strip_quotes(raw.strip())


def _ensure_state_dir(path: str) -> None:
    os.makedirs(path, exist_ok=True)


def _validate_name(name: str) -> str:
    trimmed = name.strip()
    if not trimmed or not ACCOUNT_NAME_RE.match(trimmed):
        raise HTTPException(status_code=400, detail="账号名称只能包含字母、数字、下划线或短横线。")
    return trimmed


def _account_path(name: str) -> str:
    filename = f"{name}.json"
    return os.path.join(_state_dir(), filename)


def _validate_json(content: str) -> None:
    try:
        json.loads(content)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="提供的内容不是有效的JSON格式。")


@router.get("", response_model=List[dict])
async def list_accounts():
    state_dir = _state_dir()
    if not os.path.isdir(state_dir):
        return []
    files = [f for f in os.listdir(state_dir) if f.endswith(".json")]
    accounts = []
    from src.services.cookie_auto_renew_service import get_auto_renew_state

    for filename in sorted(files):
        name = filename[:-5]
        accounts.append({
            "name": name,
            "path": os.path.join(state_dir, filename),
            # 2026-12-20：自动续期状态（前端按钮的灯用它）
            "auto_renew": get_auto_renew_state(name),
        })
    return accounts


@router.get("/{name}", response_model=dict)
async def get_account(name: str):
    account_name = _validate_name(name)
    path = _account_path(account_name)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="账号不存在")
    async with aiofiles.open(path, "r", encoding="utf-8") as f:
        content = await f.read()
    return {"name": account_name, "path": path, "content": content}


@router.post("", response_model=dict)
async def create_account(data: AccountCreate):
    account_name = _validate_name(data.name)
    _validate_json(data.content)
    state_dir = _state_dir()
    _ensure_state_dir(state_dir)
    path = _account_path(account_name)
    if os.path.exists(path):
        raise HTTPException(status_code=409, detail="账号已存在")
    async with aiofiles.open(path, "w", encoding="utf-8") as f:
        await f.write(data.content)
    return {"message": "账号已添加", "name": account_name, "path": path}


@router.put("/{name}", response_model=dict)
async def update_account(name: str, data: AccountUpdate):
    account_name = _validate_name(name)
    _validate_json(data.content)
    state_dir = _state_dir()
    _ensure_state_dir(state_dir)
    path = _account_path(account_name)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="账号不存在")
    async with aiofiles.open(path, "w", encoding="utf-8") as f:
        await f.write(data.content)
    return {"message": "账号已更新", "name": account_name, "path": path}


@router.delete("/{name}", response_model=dict)
async def delete_account(name: str):
    account_name = _validate_name(name)
    path = _account_path(account_name)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="账号不存在")
    os.remove(path)
    return {"message": "账号已删除"}

@router.post("/{name}/check-login", response_model=dict)
async def check_account_login_status(name: str):
    """检测某个账号的登录状态（调闲鱼 loginuser 接口）。"""
    account_name = _validate_name(name)
    path = _account_path(account_name)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="账号不存在")
    import asyncio

    result = await asyncio.to_thread(check_account_login, account_name, _state_dir())

    # 2026-12-20：任一账号登录失效 → 立刻推 PushPlus 通知（不等其他账号一起）
    if result.get("status") == "expired":
        try:
            from src.services.login_expiry_notifier import notify_login_expired

            await notify_login_expired(account_name, result.get("message", ""))
        except Exception as exc:  # 通知失败不影响检测接口
            print(f"[账号{'%s' % account_name}] 登录失效通知发送失败: {exc}")

    return result


class AutoRenewRequest(BaseModel):
    enabled: bool


@router.post("/{name}/auto-renew", response_model=dict)
async def set_account_auto_renew(name: str, data: AutoRenewRequest):
    """开/关某账号的「账号自动续期」（Cookie 每小时续期，与任务脱钩）。

    开启后会立即跑一次，返回 {auto_renew, run}；关闭直接返回 {auto_renew}。
    """
    account_name = _validate_name(name)
    path = _account_path(account_name)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="账号不存在")

    from src.services.cookie_auto_renew_service import (
        set_auto_renew_enabled,
        renew_account_now,
    )

    state = set_auto_renew_enabled(account_name, bool(data.enabled))
    run_result = None
    if data.enabled:
        import asyncio

        try:
            run_result = await asyncio.to_thread(
                renew_account_now, account_name, _state_dir()
            )
            from src.services.cookie_auto_renew_service import get_auto_renew_state

            state = get_auto_renew_state(account_name)
        except Exception as exc:  # 立即跑失败不影响开启开关
            print(f"[自动续期] 立即续期失败（账号 {account_name}）: {exc}")
    return {"auto_renew": state, "run": run_result}
