-- A flat or positive spread ends a run. Missing publication days are skipped.
WITH marked AS (
    SELECT day, spread,
           LEAD(day) OVER (ORDER BY day) AS next_day,
           LEAD(spread) OVER (ORDER BY day) AS next_spread,
           SUM(CASE WHEN spread >= 0 THEN 1 ELSE 0 END)
               OVER (ORDER BY day) AS episode
    FROM curve
),
negative AS (
    SELECT *,
           ROW_NUMBER() OVER (PARTITION BY episode ORDER BY spread, day) AS trough_rank
    FROM marked WHERE spread < 0
),
runs AS (
    SELECT MIN(day) AS first_day, MAX(day) AS last_negative,
           COUNT(*) AS observations, MIN(spread) AS trough_bp,
           MAX(CASE WHEN trough_rank = 1 THEN day END) AS trough_day,
           MAX(CASE WHEN next_spread >= 0 THEN next_day END) AS first_nonnegative
    FROM negative
    GROUP BY episode
)
SELECT first_day, last_negative, observations, trough_bp,
       CASE WHEN first_nonnegative IS NULL THEN 'ongoing' ELSE 'ended' END AS status,
       trough_day, first_nonnegative
FROM runs ORDER BY observations DESC, first_day;
