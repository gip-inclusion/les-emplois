import datetime

import freezegun
import pytest

from itou.utils.date import get_human_readable_estimate, monday_of_the_week, nb_days_in_year


def test_monday_of_the_week_with_arguments():
    mondays = set()
    for day in range(1, 32):
        mondays.add(monday_of_the_week(datetime.datetime(2024, 8, day, tzinfo=datetime.UTC)))
    assert mondays == {
        datetime.date(2024, 7, 29),
        datetime.date(2024, 8, 5),
        datetime.date(2024, 8, 12),
        datetime.date(2024, 8, 19),
        datetime.date(2024, 8, 26),
    }


def test_monday_of_the_week_without_arguments():
    with freezegun.freeze_time(datetime.date(2024, 8, 1)):
        assert monday_of_the_week() == datetime.date(2024, 7, 29)


@pytest.mark.parametrize(
    "start, end, year, expected",
    [
        ("2023-01-01", "2023-03-31", 2023, 90),
        ("2023-01-01", "2023-03-31", 2024, 0),
        ("2022-01-01", "2023-03-31", 2023, 90),
        ("2022-01-02", "2023-01-31", 2023, 31),
        ("2023-10-01", "2024-03-31", 2023, 92),
        ("2023-10-02", "2024-01-31", 2023, 91),
        ("2023-02-14", "2023-05-13", 2023, 89),
        ("2023-06-14", "2023-09-12", 2023, 91),
        ("2023-06-14", "2023-06-14", 2023, 1),
    ],
)
def test_nb_days_in_year(start, end, year, expected):
    start = datetime.date.fromisoformat(start)
    end = datetime.date.fromisoformat(end)
    assert nb_days_in_year(start, end, year=year) == expected


# Units have a fixed length: 1 year is 365 days and 1 month is 365 / 12 days.
# 730 days is the default duration of a PASS IAE (2 * 365 days) and must always be displayed as "2 ans",
# even though it is 1 day short of 2 calendar years when the period includes a leap year.
@pytest.mark.parametrize(
    "days, expected_display",
    [
        (731, "Environ 2 ans"),
        (730, "Environ 2 ans"),
        (729, "Environ 1 an et 11 mois"),
        (512, "Environ 1 an et 4 mois"),
        (375, "Environ 1 an"),
        (366, "Environ 1 an"),
        (365, "Environ 1 an"),
        (364, "Environ 11 mois et 4 semaines"),
        (238, "Environ 7 mois et 3 semaines"),
        (161, "Environ 5 mois et 1 semaine"),
        (123, "Environ 4 mois"),
        (31, "Environ 1 mois"),
        (30, "4 semaines et 2 jours"),
        (15, "2 semaines et 1 jour"),
        (14, "2 semaines"),
        (13, "1 semaine et 6 jours"),
        (7, "1 semaine"),
        (6, "6 jours"),
        (1, "1 jour"),
        (0, "0 jour"),
    ],
)
def test_human_readable_estimate(days, expected_display):
    assert get_human_readable_estimate(datetime.timedelta(days=days)) == expected_display
