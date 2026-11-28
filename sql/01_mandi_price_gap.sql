-- Q: Over the last 7 days of data, how far apart are the dearest and cheapest mandis in each state?
-- A big gap means a farmer who picks the right mandi earns noticeably more.

WITH last_date AS (
    SELECT commodity, state, MAX(arrival_date) AS max_date
    FROM gold_daily_prices
    GROUP BY commodity, state
),
weekly AS (
    SELECT
        g.commodity,
        g.state,
        g.district,
        g.market,
        d.max_date AS window_end,
        AVG(g.modal_price) AS avg_modal_price
    FROM gold_daily_prices g
    JOIN last_date d
      ON g.commodity = d.commodity
     AND g.state = d.state
    WHERE g.arrival_date > d.max_date - INTERVAL 7 DAY
    GROUP BY g.commodity, g.state, g.district, g.market, d.max_date
),
ranked AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY commodity, state ORDER BY avg_modal_price DESC) AS rank_high,
        ROW_NUMBER() OVER (PARTITION BY commodity, state ORDER BY avg_modal_price ASC) AS rank_low
    FROM weekly
)
SELECT
    commodity,
    state,
    window_end,
    MAX(CASE WHEN rank_high = 1 THEN market END)               AS best_mandi,
    ROUND(MAX(avg_modal_price), 0)                             AS best_price,
    MAX(CASE WHEN rank_low = 1 THEN market END)                AS cheapest_mandi,
    ROUND(MIN(avg_modal_price), 0)                             AS cheapest_price,
    ROUND(MAX(avg_modal_price) - MIN(avg_modal_price), 0)      AS gap_rs_per_quintal,
    ROUND(100.0 * (MAX(avg_modal_price) - MIN(avg_modal_price))
          / MIN(avg_modal_price), 1)                           AS gap_pct,
    COUNT(*)                                                   AS mandis_reporting
FROM ranked
GROUP BY commodity, state, window_end
ORDER BY gap_pct DESC;
