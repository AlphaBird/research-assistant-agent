"""系统时间上下文，注入各 Agent 避免 LLM 时间认知错乱。"""

from datetime import date, datetime, timezone


def get_current_date() -> date:
    return date.today()


def get_current_year() -> int:
    return get_current_date().year


def get_time_context() -> str:
    today = get_current_date()
    now = datetime.now(timezone.utc).astimezone()
    return (
        f"【系统时间上下文】今天是 {today.isoformat()}（{today.year}年{today.month}月{today.day}日，"
        f"本地时间 {now.strftime('%H:%M')}）。"
        f"所有涉及「今年」「最近」「最新」「当前」的时间表述必须以 {today.year} 年为基准。"
        f"不得假设当前仍是 2024 或 2025 年；不得将 {today.year} 年及更早的年份称为「未来」。"
    )


def is_future_year(year: int) -> bool:
    return year > get_current_year()


def parse_year_from_range(time_range: str | None) -> int | None:
    if not time_range:
        return None
    import re
    match = re.search(r"(20\d{2})", time_range)
    if match:
        return int(match.group(1))
    return None
