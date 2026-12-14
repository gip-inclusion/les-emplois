import datetime

from django.utils import timezone

from itou.utils.templatetags.str_filters import pluralizefr


def monday_of_the_week(value=None):
    the_day = timezone.localdate(value)
    return the_day - datetime.timedelta(days=the_day.weekday())


def nb_days_in_year(start: datetime.date, end: datetime.date, *, year: int):
    if start.year < year:
        start = datetime.date(year, 1, 1)
    elif start.year > year:
        # This shouldn't happen
        return 0
    if end.year < year:
        return 0
    elif end.year > year:
        end = datetime.date(year, 12, 31)
    return (end - start).days + 1


def get_timedelta(start: datetime.date, end: datetime.date, end_inclusive: bool = True) -> datetime.timedelta:
    return max(end - start + datetime.timedelta(int(end_inclusive)), datetime.timedelta(0))


def get_human_readable_estimate(delta: datetime.timedelta) -> str:
    """
    Express a number of days in years, months, weeks and days, showing at most 2 adjacent units
    (e.g. "Environ 1 an et 4 mois", "2 semaines et 1 jour").

    Durations are counted in days (e.g. a PASS IAE lasts 2 * 365 days), so units have a fixed length
    instead of following the calendar: 1 year is 365 days and 1 month is 365 / 12 days. This way,
    730 days is always "2 ans", even when the period includes a 29th of February.
    """
    remaining = delta.days
    units = []
    for size, singular, plural in [
        (365, "an", "ans"),
        (365 / 12, "mois", "mois"),
        (7, "semaine", "semaines"),
        (1, "jour", "jours"),
    ]:
        count, remaining = divmod(remaining, size)
        units.append((int(count), singular if count <= 1 else plural))

    # Start at the largest non-zero unit, and only add the next unit if it is non-zero.
    first = next((i for i, (count, _unit) in enumerate(units) if count), len(units) - 1)
    parts = [units[first]]
    if first + 1 < len(units) and units[first + 1][0]:
        parts.append(units[first + 1])

    display = " et ".join(f"{count}\N{NO-BREAK SPACE}{unit}" for count, unit in parts)
    if first <= 1:  # Years or months are approximate
        return f"Environ {display}"
    return display


def get_delta_in_days_display(delta: datetime.timedelta) -> str:
    display = f"{delta.days} jour{pluralizefr(delta.days)}"
    if delta.days >= 7:  # Prevent displaying "2 jours (2 jours)"
        display += f" ({get_human_readable_estimate(delta)})"
    return display
