"""Conversion of dates from other calendars. Plain Python, without database access.

Language models are not reliable at this arithmetic, so programs must do it.
"""
from datetime import date

CALENDARS = ('ethiopian', 'hijri', 'minguo')
# Number of the day 0001-01-01 of Python in the count of Julian days, minus one.
JULIAN_DAY_OFFSET = 1721425


def to_gregorian(calendar, year, month, day):
    """Convert a date to a Gregorian :class:`datetime.date`.

    ``hijri`` uses the arithmetic calendar. Official calendars follow the moon and can differ by a day.

    :raise ValueError: if the date does not exist
    """
    if not 1 <= year <= 9999:
        raise ValueError("The year must be between 1 and 9999.")
    if calendar == 'ethiopian':
        longest = 30 if month <= 12 else 6 if year % 4 == 3 else 5
        if not (1 <= month <= 13 and 1 <= day <= longest):
            raise ValueError("This day does not exist in the Ethiopian calendar.")
        julian_day = 1723856 + 365 * year + year // 4 + 30 * month + day - 31
        return date.fromordinal(julian_day - JULIAN_DAY_OFFSET)
    if calendar == 'hijri':
        if not (1 <= month <= 12 and 1 <= day <= 30):
            raise ValueError("This day does not exist in the Hijri calendar.")
        julian_day = (11 * year + 3) // 30 + 354 * year + 30 * month - (month - 1) // 2 + day + 1948440 - 385
        return date.fromordinal(julian_day - JULIAN_DAY_OFFSET)
    if calendar == 'minguo':
        return date(year + 1911, month, day)
    raise ValueError(f"calendar must be one of {', '.join(CALENDARS)}.")
