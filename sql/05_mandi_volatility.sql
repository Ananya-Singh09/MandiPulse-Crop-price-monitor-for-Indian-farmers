-- Q: Which mandis have the most unpredictable prices over the last 28 days?
-- Coefficient of variation (CV) = std dev / mean. Higher CV = riskier to plan a sale around.

WITH last_date AS (
    SELECT commodity, MAX(arrival_date) AS max_date
    FROM gold_daily_prices
    GROUP BY commodity
),
recent AS (
    SELECT g.*
    FROM gold_daily_prices g
    JOIN last_date d ON g.commodity = d.commodity
    WHERE g.arrival_date > d.max_date - INTERVAL 28 DAY
)
SELECT
    commodity,
    state,
    market,
    COUNT(*)                                              AS days_reported,
    ROUND(AVG(modal_price), 0)                            AS avg_modal_price,
    ROUND(STDDEV_SAMP(modal_price), 0)                    AS std_dev,
    ROUND(100.0 * STDDEV_SAMP(modal_price) / AVG(modal_price), 1) AS cv_pct
FROM recent
GROUP BY commodity, state, market
HAVING COUNT(*) >= 10
ORDER BY cv_pct DESC;
