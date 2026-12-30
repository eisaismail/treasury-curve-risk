-- A flat or positive spread ends a run. Missing publication days are skipped.
WITH marked AS (
    SELECT day, spread,
           SUM(CASE WHEN spread >= 0 THEN 1 ELSE 0 END)
               OVER (ORDER BY day) AS episode
    FROM curve
),
runs AS (
    SELECT MIN(day) AS first_day, MAX(day) AS last_negative,
           COUNT(*) AS observations, MIN(spread) AS trough_bp
    FROM marked WHERE spread < 0
    GROUP BY episode
)
SELECT *, CASE WHEN last_negative = (SELECT MAX(day) FROM curve)
               THEN 'ongoing' ELSE 'ended' END AS status
FROM runs ORDER BY observations DESC, first_day;
