"""Test suite for cronwise. Run: python3 -m unittest discover -s tests -v"""

import os
import sys
import unittest
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from cronwise import CronError, parse  # noqa: E402


class ParseValidTests(unittest.TestCase):
    def test_star_fields(self):
        e = parse("* * * * *")
        self.assertEqual(len(e.minutes), 60)
        self.assertEqual(len(e.hours), 24)
        self.assertEqual(e.days_of_week, frozenset(range(7)))

    def test_lists_ranges_steps(self):
        e = parse("0,30 9-17/2 * * *")
        self.assertEqual(e.minutes, frozenset({0, 30}))
        self.assertEqual(e.hours, frozenset({9, 11, 13, 15, 17}))

    def test_step_from_value(self):
        self.assertEqual(parse("5/20 * * * *").minutes,
                         frozenset({5, 25, 45}))

    def test_names_case_insensitive(self):
        e = parse("0 0 * jan mon")
        self.assertEqual(e.months, frozenset({1}))
        self.assertEqual(e.days_of_week, frozenset({1}))

    def test_name_range(self):
        self.assertEqual(parse("0 9 * * MON-FRI").days_of_week,
                         frozenset({1, 2, 3, 4, 5}))

    def test_sunday_zero_and_seven(self):
        self.assertEqual(parse("0 0 * * 7").days_of_week, frozenset({0}))
        self.assertEqual(parse("0 0 * * 0").days_of_week, frozenset({0}))
        self.assertEqual(parse("0 0 * * 5-7").days_of_week,
                         frozenset({5, 6, 0}))

    def test_extra_whitespace_normalised(self):
        self.assertEqual(parse("  0   9 *  *  * ").source, "0 9 * * *")

    def test_describe_day_rule(self):
        self.assertEqual(parse("* * * * *").describe()["day_rule"], "every day")
        self.assertEqual(parse("* * 1 * *").describe()["day_rule"], "dom")
        self.assertEqual(parse("* * * * 1").describe()["day_rule"], "dow")
        self.assertEqual(parse("* * 1 * 1").describe()["day_rule"], "dom OR dow")


class ParseInvalidTests(unittest.TestCase):
    def assert_bad(self, expr):
        with self.assertRaises(CronError, msg=expr):
            parse(expr)

    def test_wrong_field_count(self):
        for expr in ["", "* * * *", "* * * * * *", "@daily", "0 0 * *"]:
            self.assert_bad(expr)

    def test_out_of_range(self):
        for expr in ["60 * * * *", "* 24 * * *", "* * 0 * *", "* * 32 * *",
                     "* * * 0 *", "* * * 13 *", "* * * * 8"]:
            self.assert_bad(expr)

    def test_bad_steps(self):
        for expr in ["*/0 * * * *", "*/-1 * * * *", "*/x * * * *", "*/ * * * *"]:
            self.assert_bad(expr)

    def test_bad_ranges_and_lists(self):
        for expr in ["10-5 * * * *", "1,,2 * * * *", ",1 * * * *",
                     "1, * * * *", "1-2-3 * * * *", "-5 * * * *"]:
            self.assert_bad(expr)

    def test_unsupported_extensions(self):
        for expr in ["0 0 L * *", "0 0 15W * *", "0 0 * * 5#3",
                     "0 0 ? * *", "0 0 * FOO *", "0 0 * * FUNDAY"]:
            self.assert_bad(expr)

    def test_non_string(self):
        with self.assertRaises(CronError):
            parse(None)


class NextAfterTests(unittest.TestCase):
    def test_every_minute_strictly_after(self):
        e = parse("* * * * *")
        self.assertEqual(e.next_after(datetime(2026, 12, 21, 9, 16, 45)),
                         datetime(2026, 12, 21, 9, 17))

    def test_daily_rollover(self):
        e = parse("30 9 * * *")
        self.assertEqual(e.next_after(datetime(2026, 12, 21, 9, 30)),
                         datetime(2026, 12, 22, 9, 30))

    def test_weekday_only_skips_weekend(self):
        # 2026-12-18 is a Friday; next weekday 09:00 is Monday 2026-12-21.
        e = parse("0 9 * * MON-FRI")
        self.assertEqual(e.next_after(datetime(2026, 12, 18, 9, 0)),
                         datetime(2026, 12, 21, 9, 0))

    def test_dom_or_dow_semantics(self):
        # 13th OR Friday: from Mon 2026-12-21, next is Fri 2026-12-25,
        # not the next Friday-the-13th.
        e = parse("0 0 13 * FRI")
        self.assertEqual(e.next_after(datetime(2026, 12, 21)),
                         datetime(2026, 12, 25))

    def test_dom_only(self):
        e = parse("0 0 1 * *")
        self.assertEqual(e.next_after(datetime(2026, 12, 21)),
                         datetime(2026, 1, 1) if False else datetime(2027, 1, 1))

    def test_month_jump_and_year_rollover(self):
        e = parse("0 0 1 JAN *")
        self.assertEqual(e.next_after(datetime(2026, 12, 21)),
                         datetime(2027, 1, 1))

    def test_leap_day(self):
        e = parse("0 12 29 FEB *")
        self.assertEqual(e.next_after(datetime(2026, 3, 1)),
                         datetime(2028, 2, 29, 12, 0))

    def test_impossible_date_raises(self):
        with self.assertRaises(CronError):
            parse("0 0 31 2 *").next_after(datetime(2026, 1, 1))

    def test_short_month_skips_31st(self):
        e = parse("0 0 31 * *")
        self.assertEqual(e.next_after(datetime(2026, 4, 1)),
                         datetime(2026, 5, 31))

    def test_quarter_hours(self):
        e = parse("*/15 * * * *")
        self.assertEqual(
            e.next_n(datetime(2026, 12, 21, 9, 7), 4),
            [datetime(2026, 12, 21, 9, m) for m in (15, 30, 45)]
            + [datetime(2026, 12, 21, 10, 0)])

    def test_next_n_zero_and_negative(self):
        e = parse("* * * * *")
        self.assertEqual(e.next_n(datetime(2026, 1, 1), 0), [])
        with self.assertRaises(CronError):
            e.next_n(datetime(2026, 1, 1), -1)

    def test_matches(self):
        e = parse("0 9 * * MON")
        self.assertTrue(e.matches(datetime(2026, 12, 21, 9, 0)))   # Monday
        self.assertFalse(e.matches(datetime(2026, 12, 22, 9, 0)))  # Tuesday
        self.assertFalse(e.matches(datetime(2026, 12, 21, 9, 1)))


class CliTests(unittest.TestCase):
    def test_cli_ok_and_error(self):
        from cronwise import main
        self.assertEqual(
            main(["0 9 * * MON-FRI", "--after", "2026-12-21T08:00",
                  "--count", "2"]), 0)
        self.assertEqual(main(["bogus"]), 2)
        self.assertEqual(
            main(["0 9 * * *", "--after", "2026-12-21T08:00+08:00"]), 2)


if __name__ == "__main__":
    unittest.main()
