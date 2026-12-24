-- Q5: on-time % (delivered_minutes <= promised_minutes) since launch
SELECT CASE is_night WHEN 1 THEN 'night' ELSE 'day' END AS period,
       ROUND(100.0 * AVG(delivered_minutes <= promised_minutes), 2) AS on_time_pct
FROM orders WHERE since_launch = 1 GROUP BY is_night ORDER BY is_night DESC;
