import csv
import sqlite3
from datetime import date
from decimal import Decimal
from pathlib import Path
from urllib.request import urlopen

from risk.backtest import breach_clusters, evaluate


def read_series(name, raw):
    records = csv.reader(raw.decode("utf-8-sig").splitlines())
    if next(records) != ["observation_date", name]:
        raise ValueError(f"Unexpected columns for {name}")
    values = {}
    previous = date.min
    for day, value in records:
        current = date.fromisoformat(day)
        if current <= previous:
            raise ValueError(f"Unordered or duplicate date {day}")
        previous = current
        if value not in ("", "."):
            bp = Decimal(value) * 100
            if not bp.is_finite() or bp != bp.to_integral_value():
                raise ValueError(f"Unexpected precision on {day}")
            values[day] = int(bp)
    return values


def align(short, long):
    dates = sorted(short.keys() & long.keys())
    if not dates or max(short) != max(long):
        raise ValueError("Wait for both releases before publishing")
    return [(d, short[d], long[d], long[d] - short[d]) for d in dates]


def episodes(rows):
    db = sqlite3.connect(":memory:")
    try:
        db.execute("CREATE TABLE curve(day TEXT PRIMARY KEY, y2 INT, y10 INT, spread INT)")
        db.executemany("INSERT INTO curve VALUES(?,?,?,?)", rows)
        return db.execute(Path("inversions/episodes.sql").read_text()).fetchall()
    finally:
        db.close()


def report(rows):
    runs = episodes(rows)
    day, short, long, spread = rows[-1]
    lines = [
        f"# Treasury curve through {day}", "",
        f"{len(rows):,} paired observations since {rows[0][0]}. "
        f"The two-year yield was {short/100:.2f}% and the ten-year yield was "
        f"{long/100:.2f}%. The spread was {spread:+d} bp, "
        f"a change of {spread-rows[-2][3]:+d} bp since {rows[-2][0]}.", "",
        "## Absolute spread moves", "",
        "Window | First test | Tests | Above limit | Rate | Last limit (bp)",
        "---:|---|---:|---:|---:|---:",
    ]
    scores_by_window = {window: list(evaluate(rows, window)) for window in (63, 252, 504)}
    for window, scores in scores_by_window.items():
        hits = sum(s[3] for s in scores)
        lines.append(f"{window} | {scores[0][0]} | {len(scores):,} | {hits:,} | "
                     f"{hits/len(scores):.2%} | {scores[-1][2]}")
    clusters = list(breach_clusters(scores_by_window[252]))
    repeated = sum(count for _, _, count, _ in clusters if count > 1)
    lines.extend([
        "", "## Consecutive breaches of the 252-observation limit", "",
        f"{len(clusters):,} runs, with {repeated:,} breaches in runs of two or more.",
        "A run follows consecutive scored observations across weekends or holidays.",
        "The table ranks the five longest multi-breach runs by length, breaking ties",
        "by peak excess above the daily limit and then by earliest start.", "",
        "Start | Last breach | Breaches | Peak excess (bp)",
        "---|---|---:|---:",
    ])
    longest = sorted(
        (run for run in clusters if run[2] > 1),
        key=lambda run: (-run[2], -run[3], run[0]),
    )
    lines.extend(" | ".join(map(str, run)) for run in longest[:5])
    lines.extend(["", "## Inversion episodes", ""])
    if not runs:
        lines.append("No negative spreads were observed.")
        return "\n".join(lines) + "\n"
    latest = max(runs, key=lambda run: run[0])
    deepest = min(runs, key=lambda run: (run[3], run[5]))
    latest_status = f"the first nonnegative observation was {latest[6]}" if latest[6] else (
        "the spread was still negative at the cutoff"
    )
    lines.extend([
        f"{len(runs)} episodes across {sum(run[2] for run in runs):,} inverted observations.",
        f"The latest began on {latest[0]} and {latest_status}.",
        f"The deepest spread was {deepest[3]} bp, first observed on {deepest[5]}.", "",
        "### Five longest episodes by observation count", "",
        "Start | Last negative | Observations | Trough (bp) | Trough date | First nonnegative | Status",
        "---|---|---:|---:|---|---|---",
    ])
    for start, last_negative, count, trough, status, trough_day, first_nonnegative in runs[:5]:
        lines.append(f"{start} | {last_negative} | {count} | {trough} | {trough_day} | "
                     f"{first_nonnegative or '—'} | {status}")
    return "\n".join(lines) + "\n"


def verify_published_report(rows, published):
    cutoff = published.splitlines()[0].split()[-1]
    historical = [row for row in rows if row[0] <= cutoff]
    if not historical or historical[-1][0] != cutoff:
        raise ValueError(f"FRED is missing the published cutoff {cutoff}; report kept")
    if report(historical) != published:
        raise ValueError(f"Report replay differs through {cutoff}; report kept")


if __name__ == "__main__":
    series = []
    for name in ("DGS2", "DGS10"):
        with urlopen(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={name}",
                     timeout=45) as response:
            series.append(read_series(name, response.read()))
    rows = align(*series)
    output = Path("reports/latest.md")
    if output.exists():
        verify_published_report(rows, output.read_text(encoding="utf-8"))
    result = report(rows)
    for name, values in zip(("DGS2", "DGS10"), series):
        print(name, len(values), "unpaired", len(values) - len(rows))
    output.parent.mkdir(exist_ok=True)
    output.write_text(result, encoding="utf-8")
    print(result)
