import itertools
import unittest
from pathlib import Path
from urllib.request import urlopen

from risk.backtest import breach_clusters, evaluate
from run import align, episodes, read_series, report, verify_published_report


def series(name):
    with urlopen(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={name}",
                 timeout=45) as response:
        return read_series(name, response.read())


class TreasuryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = align(series("DGS2"), series("DGS10"))

    def test_published_yields(self):
        self.assertIn(("2023-07-03", 494, 386, -108), self.rows)
        self.assertEqual(self.rows[0], ("1976-06-01", 726, 794, 68))

    def test_holiday_excluded(self):
        self.assertNotIn("2023-12-25", {r[0] for r in self.rows})

    def test_sql_matches_consecutive_negative_groups(self):
        expected = []
        following_day = {a[0]: b[0] for a, b in zip(self.rows, self.rows[1:])}
        for negative, group in itertools.groupby(self.rows, lambda r: r[3] < 0):
            if negative:
                run = list(group)
                trough = min(run, key=lambda row: row[3])
                first_nonnegative = following_day.get(run[-1][0])
                status = "ended" if first_nonnegative else "ongoing"
                expected.append((run[0][0], run[-1][0], len(run), trough[3],
                                 status, trough[0], first_nonnegative))
        self.assertEqual(sorted(expected, key=lambda run: (-run[2], run[0])), episodes(self.rows))

    def test_sql_inversion_still_open_at_historical_cutoff(self):
        rows = [r for r in self.rows if r[0] <= "2024-08-26"]
        latest = max(episodes(rows), key=lambda run: run[0])
        self.assertEqual(latest, ("2022-07-06", "2024-08-26", 537, -108,
                                  "ongoing", "2023-07-03", None))

    def test_window_excludes_scored_move(self):
        scores = list(evaluate(self.rows))
        self.assertEqual(len(scores), len(self.rows) - 253)
        for i in range(0, len(scores), 83):
            past = self.rows[i:i+253]
            moves = [abs(a[3]-b[3]) for a, b in zip(past, past[1:])]
            day, move, limit, hit = scores[i]
            self.assertEqual(day, self.rows[i+253][0])
            self.assertLess(sum(m < limit for m in moves), 0.95 * 252)
            self.assertGreaterEqual(sum(m <= limit for m in moves), 0.95 * 252)
            self.assertEqual(hit, move > limit)

    def test_clusters_partition_real_breaches(self):
        scores = list(evaluate(self.rows))
        clusters = list(breach_clusters(scores))
        positions = {score[0]: i for i, score in enumerate(scores)}
        clustered_days = []
        for start, end, size, excess in clusters:
            left, right = positions[start], positions[end]
            run = scores[left:right + 1]
            self.assertEqual(len(run), size)
            self.assertEqual(max(score[1] - score[2] for score in run), excess)
            if left:
                self.assertFalse(scores[left - 1][3])
            if right + 1 < len(scores):
                self.assertFalse(scores[right + 1][3])
            clustered_days.extend(score[0] for score in run)
        self.assertEqual(clustered_days, [score[0] for score in scores if score[3]])
        self.assertTrue(any(cluster[2] > 1 for cluster in clusters))

    def test_committed_report_replays_to_cutoff(self):
        saved = Path("reports/latest.md").read_text(encoding="utf-8")
        verify_published_report(self.rows, saved)

    def test_refresh_rejects_stale_fred_response(self):
        historical = [r for r in self.rows if r[0] <= "2024-08-27"]
        self.assertEqual(historical[-1][0], "2024-08-27")
        with self.assertRaisesRegex(ValueError, "missing the published cutoff 2024-08-27"):
            verify_published_report(historical[:-1], report(historical))

    def test_refresh_rejects_gap_before_cutoff(self):
        historical = [r for r in self.rows if r[0] <= "2024-08-27"]
        self.assertEqual(historical[-2][0], "2024-08-26")
        with self.assertRaisesRegex(ValueError, "Report replay differs through 2024-08-27"):
            verify_published_report(historical[:-2] + historical[-1:], report(historical))
