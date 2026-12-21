"""Cronwise: a strict 5-field cron expression parser and next-fire calculator.

Precision-track entry for Code Olympics Winter Championship 2026.
Standard library only. All datetimes are naive (caller owns timezones).

Supported syntax per field: ``*``, ``a``, ``a-b``, ``a,b,c``, ``*/n``,
``a-b/n``, ``a/n`` (meaning a-max/n), month names JAN-DEC and weekday
names SUN-SAT (case-insensitive). Weekday 0 and 7 both mean Sunday.

Day matching follows classic Vixie cron semantics: when both day-of-month
and day-of-week are restricted (not ``*``), a day matches if EITHER matches;
when one is ``*``, the other alone decides.

Deliberately rejected (raise CronError): seconds/year fields, ``@daily``
aliases, ``L``/``W``/``#`` extensions, out-of-range values, zero/negative
steps, reversed ranges, empty list items, non-integer tokens.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta

__all__ = ["CronError", "CronExpression", "parse", "main"]


class CronError(ValueError):
    """Raised for any malformed or out-of-range cron expression."""


_MONTHS = {name: i + 1 for i, name in enumerate(
    ["JAN", "FEB", "MAR", "APR", "MAY", "JUN",
     "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"])}
_WEEKDAYS = {name: i for i, name in enumerate(
    ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"])}

# (name, min, max, aliases)
_FIELDS = [
    ("minute", 0, 59, None),
    ("hour", 0, 23, None),
    ("day-of-month", 1, 31, None),
    ("month", 1, 12, _MONTHS),
    ("day-of-week", 0, 7, _WEEKDAYS),
]

_MAX_SEARCH_DAYS = 366 * 5  # covers Feb-29-only schedules across leap gaps


def _value(token: str, field: str, lo: int, hi: int, aliases) -> int:
    if aliases and token.upper() in aliases:
        return aliases[token.upper()]
    if not token.isdigit():
        raise CronError(f"{field}: invalid value {token!r}")
    value = int(token)
    if not lo <= value <= hi:
        raise CronError(f"{field}: value {value} out of range {lo}-{hi}")
    return value


def _parse_field(text: str, field: str, lo: int, hi: int, aliases) -> frozenset:
    if text == "":
        raise CronError(f"{field}: empty field")
    values: set[int] = set()
    for item in text.split(","):
        if item == "":
            raise CronError(f"{field}: empty list item in {text!r}")
        base, slash, step_text = item.partition("/")
        if slash:
            if not step_text.isdigit() or int(step_text) == 0:
                raise CronError(f"{field}: invalid step {step_text!r}")
            step = int(step_text)
        else:
            step = 1
        if base == "*":
            start, end = lo, hi
        elif "-" in base:
            low_text, _, high_text = base.partition("-")
            if not low_text or not high_text or "-" in high_text:
                raise CronError(f"{field}: invalid range {base!r}")
            start = _value(low_text, field, lo, hi, aliases)
            end = _value(high_text, field, lo, hi, aliases)
            if start > end:
                raise CronError(f"{field}: reversed range {base!r}")
        else:
            start = _value(base, field, lo, hi, aliases)
            end = hi if slash else start
        values.update(range(start, end + 1, step))
    if field == "day-of-week" and 7 in values:
        values.discard(7)
        values.add(0)
    return frozenset(values)


@dataclass(frozen=True)
class CronExpression:
    """A parsed cron expression. Construct via :func:`parse`."""

    source: str
    minutes: frozenset
    hours: frozenset
    days_of_month: frozenset
    months: frozenset
    days_of_week: frozenset  # 0=Sunday .. 6=Saturday
    dom_restricted: bool
    dow_restricted: bool

    def _day_matches(self, moment: datetime) -> bool:
        dom_ok = moment.day in self.days_of_month
        cron_dow = (moment.weekday() + 1) % 7  # Python Mon=0 -> cron Sun=0
        dow_ok = cron_dow in self.days_of_week
        if self.dom_restricted and self.dow_restricted:
            return dom_ok or dow_ok
        if self.dom_restricted:
            return dom_ok
        if self.dow_restricted:
            return dow_ok
        return True

    def matches(self, moment: datetime) -> bool:
        """True if the expression fires in ``moment``'s minute."""
        return (
            moment.minute in self.minutes
            and moment.hour in self.hours
            and moment.month in self.months
            and self._day_matches(moment)
        )

    def next_after(self, moment: datetime) -> datetime:
        """First fire time strictly after ``moment`` (minute resolution).

        Raises CronError if nothing fires within five years
        (e.g. ``0 0 31 2 *`` — February 31st never exists).
        """
        candidate = moment.replace(second=0, microsecond=0) + timedelta(minutes=1)
        deadline = candidate + timedelta(days=_MAX_SEARCH_DAYS)
        hours_sorted = sorted(self.hours)
        minutes_sorted = sorted(self.minutes)
        while candidate <= deadline:
            if candidate.month not in self.months:
                # Jump to the first minute of next month.
                year = candidate.year + (candidate.month == 12)
                month = candidate.month % 12 + 1
                candidate = candidate.replace(year=year, month=month, day=1,
                                              hour=0, minute=0)
                continue
            if not self._day_matches(candidate):
                candidate = (candidate + timedelta(days=1)).replace(hour=0, minute=0)
                continue
            later_hours = [h for h in hours_sorted if h >= candidate.hour]
            if not later_hours:
                candidate = (candidate + timedelta(days=1)).replace(hour=0, minute=0)
                continue
            if later_hours[0] > candidate.hour:
                candidate = candidate.replace(hour=later_hours[0], minute=0)
                continue
            later_minutes = [m for m in minutes_sorted if m >= candidate.minute]
            if not later_minutes:
                candidate = (candidate + timedelta(hours=1)).replace(minute=0)
                continue
            return candidate.replace(minute=later_minutes[0])
        raise CronError(
            f"{self.source!r} never fires within {_MAX_SEARCH_DAYS} days")

    def next_n(self, moment: datetime, count: int) -> list:
        """The next ``count`` fire times strictly after ``moment``."""
        if count < 0:
            raise CronError("count must be >= 0")
        results = []
        cursor = moment
        for _ in range(count):
            cursor = self.next_after(cursor)
            results.append(cursor)
        return results

    def describe(self) -> dict:
        """Machine-readable summary of the parsed fields."""
        return {
            "expression": self.source,
            "minutes": sorted(self.minutes),
            "hours": sorted(self.hours),
            "days_of_month": sorted(self.days_of_month),
            "months": sorted(self.months),
            "days_of_week": sorted(self.days_of_week),
            "day_rule": ("dom OR dow" if self.dom_restricted and self.dow_restricted
                         else "dom" if self.dom_restricted
                         else "dow" if self.dow_restricted else "every day"),
        }


def parse(expression: str) -> CronExpression:
    """Parse a 5-field cron expression, raising CronError on any problem."""
    if not isinstance(expression, str):
        raise CronError("expression must be a string")
    parts = expression.split()
    if len(parts) != 5:
        raise CronError(
            f"expected 5 fields (minute hour day-of-month month day-of-week), "
            f"got {len(parts)}")
    parsed = [_parse_field(text, name, lo, hi, aliases)
              for text, (name, lo, hi, aliases) in zip(parts, _FIELDS)]
    return CronExpression(
        source=" ".join(parts),
        minutes=parsed[0], hours=parsed[1], days_of_month=parsed[2],
        months=parsed[3], days_of_week=parsed[4],
        dom_restricted=parts[2] != "*",
        dow_restricted=parts[4] != "*",
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="cronwise",
        description="Parse a cron expression and list its next fire times.")
    parser.add_argument("expression", help='e.g. "*/15 9-17 * * MON-FRI"')
    parser.add_argument("--after", default=None,
                        help="ISO datetime to start from (default: now)")
    parser.add_argument("--count", type=int, default=5,
                        help="how many fire times to list (default 5)")
    parser.add_argument("--json", action="store_true", help="JSON output")
    args = parser.parse_args(argv)
    try:
        expr = parse(args.expression)
        start = (datetime.fromisoformat(args.after) if args.after
                 else datetime.now())
        if start.tzinfo is not None:
            raise CronError("--after must be naive (no timezone offset)")
        fires = expr.next_n(start, args.count)
    except (CronError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({
            "parsed": expr.describe(),
            "after": start.isoformat(timespec="minutes"),
            "next": [f.isoformat(timespec="minutes") for f in fires],
        }, indent=2))
    else:
        for fire in fires:
            print(fire.strftime("%Y-%m-%d %H:%M %a"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
