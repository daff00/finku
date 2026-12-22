from datetime import date, datetime, timedelta, timezone


UTC = timezone.utc
WIB = timezone(timedelta(hours=7))


def utc_now() -> datetime:
    return datetime.now(UTC)


def today_in_jakarta() -> date:
    return datetime.now(WIB).date()


def jakarta_day_start_utc(day: date | None = None) -> datetime:
    jakarta_day = day or today_in_jakarta()
    return datetime.combine(jakarta_day, datetime.min.time(), tzinfo=WIB).astimezone(UTC)


def month_range(year: int, month: int) -> tuple[date, date]:
    if month < 1 or month > 12:
        raise ValueError("Month must be between 1 and 12")
    start = date(year, month, 1)
    if month == 12:
        end = date(year + 1, 1, 1) - timedelta(days=1)
    else:
        end = date(year, month + 1, 1) - timedelta(days=1)
    return start, end


def parse_month(value: str) -> tuple[int, int]:
    parts = value.split("-")
    if len(parts) != 2:
        raise ValueError("Month must use YYYY-MM")
    year, month = (int(part) for part in parts)
    month_range(year, month)
    return year, month
