# Cronwise

**Code Olympics Winter Championship 2026 — Precision track.**
A strict 5-field cron expression parser and next-fire calculator.
Python 3.10+, standard library only, no dependencies, no network.

Cron expressions look trivial and bite in production: the day-of-month /
day-of-week OR rule, Sunday being both 0 and 7, February 29th, the 31st
of a 30-day month, and schedules that can never fire. Cronwise gets those
right, rejects everything ambiguous with a precise error, and ships a test
suite that proves it.

## Run the tests (judges: this is the command)

```bash
python3 -m unittest discover -s tests -v
```

27 tests, all passing, covering valid syntax, every rejection class,
next-fire edge cases (leap day, month/year rollover, impossible dates),
and the CLI.

## Use it

```bash
python3 cronwise.py "*/15 9-17 * * MON-FRI" --after 2026-12-21T09:07 --count 5
# 2026-12-21 09:15 Mon
# 2026-12-21 09:30 Mon
# ...

python3 cronwise.py "0 0 13 * FRI" --after 2026-12-21 --json
```

Or as a library:

```python
from cronwise import parse
expr = parse("30 9 * * MON-FRI")
expr.next_after(some_datetime)   # first fire strictly after
expr.next_n(some_datetime, 5)    # next five
expr.matches(some_datetime)      # does it fire in this minute?
expr.describe()                  # machine-readable field summary
```

Invalid input exits with code 2 and a field-specific message, e.g.
`error: minute: value 60 out of range 0-59`.

## Supported syntax

Per field: `*`, `a`, `a-b`, `a,b,c`, `*/n`, `a-b/n`, `a/n` (= `a-max/n`),
month names `JAN`–`DEC`, weekday names `SUN`–`SAT` (case-insensitive).
Weekday `0` and `7` both mean Sunday, including inside ranges (`5-7` =
Fri, Sat, Sun).

Day matching uses classic Vixie cron semantics: if **both** day-of-month
and day-of-week are restricted, a day matches when **either** matches
(`0 0 13 * FRI` fires every Friday *and* every 13th — not only
Friday-the-13ths). If one is `*`, the other alone decides.

## Edge cases handled

- Leap day: `0 12 29 FEB *` from 2026-03-01 → 2028-02-29 12:00.
- Impossible schedules (`0 0 31 2 *`) raise `CronError` after a bounded
  5-year search instead of looping forever.
- 31st skips 30-day months; month/year rollover; strictly-after semantics
  (a fire time equal to the start is not returned).
- Seconds/microseconds in the start time are handled (next minute up).
- Malformed input: wrong field count, out-of-range values, zero/negative/
  non-numeric steps, reversed ranges, empty list items, `@daily` aliases,
  `L`/`W`/`#`/`?` extensions, unknown names — all rejected with the
  offending field named.

## Known limitations (deliberate)

- Naive datetimes only; timezone/DST handling is the caller's job
  (`--after` with an offset is rejected rather than silently converted).
- No seconds or year field, no `@reboot`-style aliases, no `L`/`W`/`#`.
- `next_after` searches at most ~5 years ahead.

## Design decisions

- **Strictness over leniency.** A scheduler that silently misreads
  `0 0 * * FUNDAY` is worse than one that refuses. Every rejection names
  the field and the problem.
- **Jump, don't scan.** `next_after` jumps by month/day/hour instead of
  stepping minute-by-minute, so leap-day and impossible schedules resolve
  in microseconds (the impossible-date test runs instantly).
- **One file, stdlib only.** Fresh clone → tests pass with zero setup.
- The live demo page (`docs/index.html`, GitHub Pages) re-implements the
  same rules in vanilla JS so judges can poke it without installing
  anything; the Python module is the source of truth.

## AI use disclosure

Built during the Code Olympics Winter 2026 window (2026-12-18 18:00 UTC –
2026-12-21 18:00 UTC) with AI assistance (Muse) for implementation and
tests, per the brief's AI-tools rule. All code was written fresh for this
event; no pre-existing project code was reused. The author can explain
every line.

## Licence

MIT.
