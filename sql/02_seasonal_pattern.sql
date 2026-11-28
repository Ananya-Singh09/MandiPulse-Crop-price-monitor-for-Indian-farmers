-- Q: Which months are crops cheapest and dearest?
-- seasonal_index = 100 means an average month; 130 means prices run 30% above the yearly average.
-- Needs at least a year of history to be meaningful (backfill with import-csv).

WITH monthly AS (
    SELECT commodity, year, month, AVG(modal_price) AS avg_price
    FROM gold_daily_prices
    GROUP BY commodity, year, month
),
by_month AS (
    SELECT
        commodity,
        month,
        AVG(avg_price)        AS avg_modal_price,
        COUNT(DISTINCT year)  AS years_of_data
    FROM monthly
    GROUP BY commodity, month
),
crop_avg AS (
    SELECT commodity, AVG(avg_modal_price) AS overall_avg
    FROM by_month
    GROUP BY commodity
)
SELECT
    b.commodity,
    b.month,
    ROUND(b.avg_modal_price, 0)                         AS avg_modal_price,
    ROUND(100.0 * b.avg_modal_price / c.overall_avg, 1) AS seasonal_index,
    b.years_of_data
FROM by_month b
JOIN crop_avg c ON b.commodity = c.commodity
ORDER BY b.commodity, b.month;
