-- Q: Where should a farmer sell this week? Top 5 mandis per crop and state,
-- with their premium over the state average.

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
        AVG(g.modal_price) AS avg_modal_price,
        COUNT(*)           AS days_reported
    FROM gold_daily_prices g
    JOIN last_date d
      ON g.commodity = d.commodity
     AND g.state = d.state
    WHERE g.arrival_date > d.max_date - INTERVAL 7 DAY
    GROUP BY g.commodity, g.state, g.district, g.market, d.max_date
),
scored AS (
    SELECT
        *,
        AVG(avg_modal_price) OVER (PARTITION BY commodity, state) AS state_avg,
        ROW_NUMBER() OVER (PARTITION BY commodity, state ORDER BY avg_modal_price DESC) AS price_rank
    FROM weekly
)
SELECT
    commodity,
    state,
    price_rank,
    market,
    district,
    ROUND(avg_modal_price, 0)                                    AS avg_modal_price,
    ROUND(100.0 * (avg_modal_price - state_avg) / state_avg, 1)  AS premium_vs_state_pct,
    days_reported,
    window_end
FROM scored
WHERE price_rank <= 5
ORDER BY commodity, state, price_rank;
