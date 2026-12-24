-- Q11: raw rows stamped in UTC (ISO strings ending in 'Z' = legacy_pos)
SELECT COUNT(*) AS utc_raw_rows FROM raw_orders WHERE created_at LIKE '%Z';
