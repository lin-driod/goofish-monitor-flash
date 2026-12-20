"""
调度服务
负责管理定时任务的调度
"""
from datetime import datetime
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from typing import List

from src.core.cron_utils import build_cron_trigger
from src.domain.models.task import Task
from src.services.process_service import ProcessService

# 2026-12-20：账号登录状态自动巡检（每 30 分钟一次，任一账号失效即推 PushPlus）
LOGIN_PATROL_JOB_ID = "account_login_patrol"
LOGIN_PATROL_INTERVAL_MINUTES = 60
# 2026-12-20：账号「自动续期」每小时一次（用户要求：与任务脱钩，永久每小时续 Cookie）
COOKIE_AUTO_RENEW_JOB_ID = "account_cookie_auto_renew"
COOKIE_AUTO_RENEW_INTERVAL_MINUTES = 60


class SchedulerService:
    """调度服务"""

    def __init__(self, process_service: ProcessService):
        self.scheduler = AsyncIOScheduler(timezone="Asia/Shanghai")
        self.process_service = process_service

    def start(self):
        """启动调度器"""
        if not self.scheduler.running:
            self.scheduler.start()
            print("调度器已启动")

    def stop(self):
        """停止调度器"""
        if self.scheduler.running:
            self.scheduler.shutdown()
            print("调度器已停止")

    def get_next_run_time(self, task_id: int):
        job = self.scheduler.get_job(f"task_{task_id}")
        if job is None:
            return None

        next_run_time = getattr(job, "next_run_time", None)
        if next_run_time is not None:
            return next_run_time

        trigger = getattr(job, "trigger", None)
        if trigger is None or not hasattr(trigger, "get_next_fire_time"):
            return None

        try:
            now = datetime.now(self.scheduler.timezone)
            return trigger.get_next_fire_time(None, now)
        except Exception:
            return None

    async def reload_jobs(self, tasks: List[Task]):
        """重新加载所有定时任务"""
        print("正在重新加载定时任务...")
        self.scheduler.remove_all_jobs()

        for task in tasks:
            if task.enabled and task.cron:
                try:
                    trigger = build_cron_trigger(
                        task.cron,
                        timezone=self.scheduler.timezone,
                    )
                    self.scheduler.add_job(
                        self._run_task,
                        trigger=trigger,
                        args=[task.id, task.task_name],
                        id=f"task_{task.id}",
                        name=f"Scheduled: {task.task_name}",
                        replace_existing=True
                    )
                    print(f"  -> 已为任务 '{task.task_name}' 添加定时规则: '{task.cron}'")
                except ValueError as e:
                    print(f"  -> [警告] 任务 '{task.task_name}' 的 Cron 表达式无效: {e}")

        # 2026-12-20：账号登录状态自动巡检（独立于任务 cron）
        try:
            from apscheduler.triggers.interval import IntervalTrigger

            self.scheduler.add_job(
                self._patrol_account_logins,
                trigger=IntervalTrigger(minutes=LOGIN_PATROL_INTERVAL_MINUTES),
                id=LOGIN_PATROL_JOB_ID,
                name="Account login state patrol",
                replace_existing=True,
                max_instances=1,
            )
            print(
                f"  -> 已注册账号登录状态巡检: 每 {LOGIN_PATROL_INTERVAL_MINUTES} 分钟一次"
            )
        except Exception as exc:
            print(f"  -> [警告] 注册账号登录巡检失败: {exc}")

        # 2026-12-20：账号 Cookie 自动续期（与任务脱钩，每小时一次）
        try:
            from apscheduler.triggers.interval import IntervalTrigger

            self.scheduler.add_job(
                self._renew_auto_cookie_accounts,
                trigger=IntervalTrigger(minutes=COOKIE_AUTO_RENEW_INTERVAL_MINUTES),
                id=COOKIE_AUTO_RENEW_JOB_ID,
                name="Account cookie auto renew",
                replace_existing=True,
                max_instances=1,
            )
            print(
                f"  -> 已注册账号 Cookie 自动续期: 每 {COOKIE_AUTO_RENEW_INTERVAL_MINUTES} 分钟检查一次（仅开启的账号）"
            )
        except Exception as exc:
            print(f"  -> [警告] 注册账号自动续期失败: {exc}")

        print("定时任务加载完成")

    async def _patrol_account_logins(self):
        """每 30 分钟巡检所有账号的登录状态；发现失效立刻推 PushPlus（同账号当天只推一次）。"""
        try:
            import asyncio as _asyncio
            import os as _os

            from src.services.account_login_check_service import check_account_login
            from src.services.login_expiry_notifier import notify_login_expired
            from src.infrastructure.config.env_manager import env_manager

            raw_dir = env_manager.get_value("ACCOUNT_STATE_DIR", "state") or "state"
            state_dir = str(raw_dir).strip().strip('"').strip("'") or "state"
            if not _os.path.isdir(state_dir):
                return
            for fn in sorted(_os.listdir(state_dir)):
                if not fn.endswith(".json"):
                    continue
                name = fn[:-5]
                try:
                    result = await _asyncio.to_thread(check_account_login, name, state_dir)
                except Exception as exc:
                    print(f"[登录巡检] 账号 {name} 检测异常: {exc}")
                    continue
                if result.get("status") == "expired":
                    print(f"[登录巡检] 账号 {name} 登录已失效 → 推通知")
                    await notify_login_expired(name, result.get("message", ""))
        except Exception as exc:
            print(f"[登录巡检] 巡检异常: {exc}")

    async def _renew_auto_cookie_accounts(self):
        """每小时：对开启「账号自动续期」的账号各跑一次 Cookie 续期（与任务无关）。"""
        try:
            import asyncio as _asyncio
            from src.services.cookie_auto_renew_service import (
                list_enabled_accounts,
                renew_account_now,
            )
            from src.infrastructure.config.env_manager import env_manager

            raw_dir = env_manager.get_value("ACCOUNT_STATE_DIR", "state") or "state"
            state_dir = str(raw_dir).strip().strip('"').strip("'") or "state"
            accounts = list_enabled_accounts()
            if not accounts:
                return
            print(f"[自动续期] 本轮检查 {len(accounts)} 个开启账号: {', '.join(accounts)}")
            for name in accounts:
                try:
                    res = await _asyncio.to_thread(renew_account_now, name, state_dir)
                    print(
                        f"[自动续期] 账号 {name}: ok={res.get('ok')} status={res.get('status')} "
                        f"changed={res.get('changed', 0)}"
                    )
                except Exception as exc:
                    print(f"[自动续期] 账号 {name} 异常: {exc}")
        except Exception as exc:
            print(f"[自动续期] 本轮异常: {exc}")

    async def _run_task(self, task_id: int, task_name: str):
        """执行定时任务"""
        print(f"定时任务触发: 正在为任务 '{task_name}' 启动爬虫...")
        await self.process_service.start_task(task_id, task_name)
