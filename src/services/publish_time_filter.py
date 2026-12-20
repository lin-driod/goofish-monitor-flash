# -*- coding: utf-8 -*-
"""按任务配置的「新发布范围」过滤 + 按发布时间降序排序。

背景：闲鱼页面上的「新发布」筛选经常超时失效（page.click 后
`expect_response` 等不到接口响应），程序会静默回退到未筛选的
综合排序结果。本模块在解析完列表 JSON 后，本地按 `发布时间`
字段再做一遍过滤，保证送进详情页/AI 的商品一定在时间窗口内。

配置来源：task_config["new_publish_option"]
取值："最新" / "1天内" / "3天内" / "7天内" / "14天内"（或其他含"N天内"）
"""
from datetime import datetime, timedelta
from typing import Iterable

# 与前端下拉选项一一对应的窗口小时数
WINDOW_HOURS = {
    "最新": 12,      # 可改：改这里后重启服务即生效
    "1天内": 24,
    "3天内": 72,
    "7天内": 168,
    "14天内": 336,
}


# 电脑网页版闲鱼「新发布」菜单真实存在的选项只有：3天内 / 7天内 / 14天内。
#「最新」「1天内」这两个只是本项目 UI 里的选项，页面元素不存在，
# 直接 page.click 会找不到元素并卡到 200 秒超时（2026-12-19/20 实测 2 次）。
# 处理方式：任务配置仍保留「最新」作为本地窗口语义，只是点击页面时用「3天内」当入口。
PAGE_OPTION_ALIASES = {
    "最新": "3天内",
    "1天内": "3天内",
}


def resolve_page_click_option(option: str) -> str:
    """把任务配置的选项映射为页面真能点到的选项文案。"""
    if not option:
        return option
    option = option.strip()
    return PAGE_OPTION_ALIASES.get(option, option)


def resolve_window_hours(option: str) -> int | None:
    """把任务选项转成窗口小时数；未知/空值返回 None（表示不过滤）。"""
    if not option:
        return None
    option = option.strip()
    if option in WINDOW_HOURS:
        return WINDOW_HOURS[option]
    # 兜底：兼容 "N天内" 这种写法
    if option.endswith("天内"):
        try:
            return int(option[:-2]) * 24
        except ValueError:
            return None
    return None


def parse_publish_time(value: str) -> datetime | None:
    """解析商品卡片返回的发布时间字符串（格式 YYYY-MM-DD HH:MM）。"""
    if not value:
        return None
    text = str(value).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def filter_and_sort_by_publish_time(
    items: Iterable[dict],
    option: str,
    *,
    now: datetime | None = None,
    drop_unknown: bool = True,
) -> tuple[list[dict], int, int]:
    """按 `new_publish_option` 过滤并按发布时间降序排序。

    返回 (保留后的列表, 被过滤掉的条数, 因时间未知被丢弃的条数)。
    当 option 无法解析为窗口（空/未知）时，仍会做降序排序但不做过滤。
    """
    items = list(items)
    hours = resolve_window_hours(option)
    if hours is None:
        # 无窗口要求：仅按发布时间降序（时间未知的排在最后）
        return _sort_desc(items), 0, 0

    now = now or datetime.now()
    cutoff = now - timedelta(hours=hours)

    kept: list[dict] = []
    dropped_by_age = 0
    dropped_unknown = 0
    for item in items:
        published = parse_publish_time(item.get("发布时间") or "")
        if published is None:
            if drop_unknown:
                dropped_unknown += 1
                continue
            kept.append(item)
            continue
        if published >= cutoff:
            kept.append(item)
        else:
            dropped_by_age += 1
    return _sort_desc(kept), dropped_by_age, dropped_unknown


def _sort_desc(items: list[dict]) -> list[dict]:
    """按发布时间降序（最新在前），时间未知的排最后。"""
    def _key(item: dict):
        t = parse_publish_time(item.get("发布时间") or "")
        return (t is not None, t or datetime.min)
    return sorted(items, key=_key, reverse=True)
