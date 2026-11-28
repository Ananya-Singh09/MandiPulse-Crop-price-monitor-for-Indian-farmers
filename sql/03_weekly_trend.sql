-- Q: Is each crop getting dearer or cheaper week on week, state by state?

WITH weekly AS (
    SELECT
        commodity,
        state,
        week_start,
        AVG(modal_price)        AS avg_modal_price,
        COUNT(DISTINCT market)  AS mandis_reporting
    FROM gold_daily_prices
    GROUP BY commodity, state, week_start
),
with_prev AS (
    SELECT
        *,
        LAG(avg_modal_price) OVER (PARTITION BY commodity, state ORDER BY week_start) AS prev_week_price
    FROM weekly
)
SELECT
    commodity,
    state,
    week_start,
    ROUND(avg_modal_price, 0) AS avg_modal_price,
    ROUND(prev_week_price, 0) AS prev_week_price,
    ROUND(100.0 * (avg_modal_price - prev_week_price) / prev_week_price, 1) AS wow_change_pct,
    CASE
        WHEN prev_week_price IS NULL THEN NULL
        WHEN avg_modal_price > prev_week_price * 1.05 THEN 'rising'
        WHEN avg_modal_price < prev_week_price * 0.95 THEN 'falling'
        ELSE 'flat'
    END AS trend,
    mandis_reporting
FROM with_prev
ORDER BY commodity, state, week_start;
