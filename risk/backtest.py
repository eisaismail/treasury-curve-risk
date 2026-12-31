from itertools import groupby
from math import ceil


def evaluate(rows, window=252):
    """Score each absolute spread move against strictly earlier moves."""
    moves = [abs(b[3] - a[3]) for a, b in zip(rows, rows[1:])]
    if not 1 <= window < len(moves):
        raise ValueError("Insufficient history for the requested window")
    rank = ceil(0.95 * window) - 1
    for i in range(window, len(moves)):
        limit = sorted(moves[i-window:i])[rank]
        yield rows[i+1][0], moves[i], limit, moves[i] > limit


def breach_clusters(scores):
    """Summarize runs of consecutive breaches in scoring order."""
    for breached, group in groupby(scores, key=lambda score: score[3]):
        if breached:
            run = list(group)
            yield run[0][0], run[-1][0], len(run), max(
                move - limit for _, move, limit, _ in run
            )
