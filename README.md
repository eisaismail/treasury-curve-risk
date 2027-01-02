# US Treasury curve research

Two studies share a daily series of ten-year minus two-year Treasury yields.
[Read the latest results](reports/latest.md).

## How often does the curve move beyond a historical limit?

[risk/backtest.py](risk/backtest.py) compares each absolute change in the spread
with the 95th percentile of the preceding 63, 252 or 504 observed changes.
The rank is rounded up. Ties stay inside the limit. Each forecast excludes
the move it scores. Integer basis points produce many ties, so a 5% breach
rate is only a reference. Windows have different start dates. These are
yield movements, not portfolio losses or trading returns.

The report also shows where breaches of the 252-observation limit cluster.
A cluster continues through consecutive scored observations and ends at the
first move at or below its limit. Peak excess measures the largest gap
between the observed absolute move and its date-specific limit in a run.

## How long do inversions last?

[inversions/episodes.sql](inversions/episodes.sql) groups consecutive negative
spreads with a cumulative count of nonnegative observations. A flat day
ends an inversion. The longest observed run lasted 537 paired observations
from July 2022 to August 2024. The table shows both the last negative reading
and the first observed nonnegative spread. The trough date is the earliest
observation at the episode's minimum spread. An episode is ongoing if the
last paired observation still has a negative spread. Missing days cannot
establish whether a run continued.

## Reproduce

From the repository root with Python 3.12 and internet access, run

    python run.py
    python -m unittest -v

[run.py](run.py) fetches Federal Reserve Board H.15 series
[DGS2](https://fred.stlouisfed.org/series/DGS2) and
[DGS10](https://fred.stlouisfed.org/series/DGS10) via FRED, Federal Reserve
Bank of St. Louis. One percentage point equals 100 basis points. Only dates
with both yields enter SQLite. No forward filling. The program checks
dates and precision and stops if the latest releases are out of sync.
Adjacent observations can span weekends or holidays.

Each refresh replays the saved report through its published cutoff before
writing updated results. It stops if the cutoff is missing or the replay
differs. Check source coverage and revisions before replacing a report that
fails this check. Tests download the published series and compare SQL against
Python grouping. The backtest uses current historical data and cannot recover
earlier vintages or detect revisions that leave the report unchanged.

## Cross-check the data feeds

Run `python compare_treasury.py 2026` to compare FRED's 2-year and 10-year
yields with the [U.S. Treasury daily par yield feed][treasury-xml]. The feed
starts in 1990. The comparison checks each maturity in integer basis points,
flags missing pairs and differing values through the earlier feed's last
observation, and lists later dates separately. A difference within shared
coverage returns exit status 1. This checks two publication feeds for the
same underlying rates and leaves the FRED report untouched.

[treasury-xml]: https://home.treasury.gov/treasury-daily-interest-rate-xml-feed

## Maintenance

The daily review runs outside GitHub at 18:00 Europe/Dublin. Check the
source dates, review the report diff and rerun tests before publishing.
Monday compares backtests, Tuesday checks inputs, Wednesday examines risk,
Thursday reviews SQL findings and Friday covers engineering. Weekends
focus on replication and documenting limitations. Skip unchanged outputs.
