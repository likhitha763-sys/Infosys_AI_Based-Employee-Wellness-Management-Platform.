"""Check the screen-time helper functions and charts (no Streamlit needed).

Run from the project root:
    python frontend/tests/check_screen_time_helpers.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import charts
from screen_time_helpers import (
    activity_label,
    day_label,
    describe_insight,
    format_duration,
    month_label,
)

failures = []


def check(name, condition):
    print(("PASS  " if condition else "FAIL  ") + name)
    if not condition:
        failures.append(name)


check("0 seconds shows '0 min'", format_duration(0) == "0 min")
check("nothing (None) shows '0 min'", format_duration(None) == "0 min")
check("45 seconds shows '< 1 min'", format_duration(45) == "< 1 min")
check("90 seconds shows '1 min'", format_duration(90) == "1 min")
check("3600 seconds shows '1 h 00 min'", format_duration(3600) == "1 h 00 min")
check("5400 seconds shows '1 h 30 min'", format_duration(5400) == "1 h 30 min")
check("14400 seconds shows '4 h 00 min'", format_duration(14400) == "4 h 00 min")
check("month label", month_label(2026, 11) == "November 2026")
check("day label", day_label("2026-11-09") == "09 Nov")
check("activity label", activity_label("journal") == "Journaling")
check("unknown activity is capitalised", activity_label("music") == "Music")

drop = describe_insight({"code": "usage_down", "params": {"percent": 28}})
check("insight fills in the percentage", drop is not None and "28%" in drop and "lower" in drop)
check("insight without numbers works", describe_insight({"code": "no_data"}) is not None)
check("unknown insight code is skipped", describe_insight({"code": "mystery"}) is None)
translated = describe_insight(
    {"code": "usage_up", "params": {"percent": 5}}, lambda key, default: "UP {percent}"
)
check("a translated template is used", translated == "UP 5")
broken = describe_insight(
    {"code": "usage_up", "params": {"percent": 5}}, lambda key, default: "UP {wrong}"
)
check("a broken translation falls back to English", broken is not None and "5%" in broken)

days = [
    {"date": "2026-11-01", "seconds": 1800},
    {"date": "2026-11-02", "seconds": 3600},
    {"date": "2026-11-03", "seconds": 0},
]
bar = charts.build_screen_time_daily_bar(days)
check("daily bar has one bar per day", bar is not None and len(bar.data[0].x) == 3)
check("daily bar shows minutes", list(bar.data[0].y) == [30.0, 60.0, 0.0])
check("no usage means no daily chart", charts.build_screen_time_daily_bar([{"date": "2026-11-01", "seconds": 0}]) is None)
check("no days means no daily chart", charts.build_screen_time_daily_bar([]) is None)
line = charts.build_screen_time_line(days, 2700)
check("line chart has the average line", line is not None and len(line.layout.shapes) == 1)
weeks = [{"week_start": "2026-11-02", "seconds": 5400, "days_with_data": 2}]
check("weekly bar shows 90 minutes", list(charts.build_screen_time_weekly_bar(weeks).data[0].y) == [90.0])
check("no weekly usage means no chart", charts.build_screen_time_weekly_bar([{"week_start": "2026-11-02", "seconds": 0, "days_with_data": 0}]) is None)
activity = charts.build_screen_time_activity_bar({"journal": 600, "goals": 0, "other": 1200}, {"journal": "Journaling"})
check("activity chart leaves out zero-time activities", len(activity.data[0].y) == 2)
check("activity chart puts the longest first", activity.data[0].y[0] == "other")
check("activity chart uses readable names", "Journaling" in list(activity.data[0].y))
check("no activities means no chart", charts.build_screen_time_activity_bar({}) is None)

if failures:
    print(f"\n{len(failures)} check(s) FAILED.")
    sys.exit(1)
print("\nAll checks passed.")