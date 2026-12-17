from datetime import date, datetime, timedelta

FIELD_LIMITS = [(0, 59), (0, 23), (1, 31), (1, 12), (0, 6)]


def _number(text, low, high):
    if not (text.isascii() and text.isdigit()):
        raise ValueError(f"not a number: {text!r}")
    value = int(text)
    if not low <= value <= high:
        raise ValueError(f"{value} is outside {low}-{high}")
    return value


def _parse_field(field, low, high):
    values = set()
    for part in field.split(","):
        step = 1
        if "/" in part:
            base, step_text = part.split("/", 1)
            if base != "*" and "-" not in base:
                raise ValueError("a step needs * or a range")
            if not (step_text.isascii() and step_text.isdigit()) or int(step_text) < 1:
                raise ValueError(f"bad step: {step_text!r}")
            step = int(step_text)
        else:
            base = part

        if base == "*":
            start, end = low, high
        elif "-" in base:
            first, last = base.split("-", 1)
            start = _number(first, low, high)
            end = _number(last, low, high)
            if start > end:
                raise ValueError("range start is after range end")
        else:
            start = end = _number(base, low, high)

        values.update(range(start, end + 1, step))
    return values


def next_run(expression, after):
    fields = expression.split(" ")
    if len(fields) != 5:
        raise ValueError("expected 5 fields separated by single spaces")

    minutes, hours, days, months, weekdays = (
        _parse_field(field, low, high)
        for field, (low, high) in zip(fields, FIELD_LIMITS)
    )
    day_restricted = fields[2] != "*"
    weekday_restricted = fields[4] != "*"

    def day_matches(day):
        day_ok = day.day in days
        weekday_ok = (day.weekday() + 1) % 7 in weekdays
        if day_restricted and weekday_restricted:
            return day_ok or weekday_ok
        if day_restricted:
            return day_ok
        if weekday_restricted:
            return weekday_ok
        return True

    start = after.replace(second=0, microsecond=0) + timedelta(minutes=1)
    first_day = start.date()

    for offset in range(3660):
        day = first_day + timedelta(days=offset)
        if day.month not in months or not day_matches(day):
            continue
        for hour in sorted(hours):
            for minute in sorted(minutes):
                candidate = datetime(day.year, day.month, day.day, hour, minute)
                if candidate >= start:
                    return candidate

    raise ValueError("no matching time within 10 years")
