-- Q4: average order value (gross GMV) night vs day since launch
SELECT CASE is_night WHEN 1 THEN 'night' ELSE 'day' END AS period,
       ROUND(AVG(gmv),2) AS aov, COUNT(*) AS orders
FROM orders WHERE since_launch = 1 GROUP BY is_night ORDER BY is_night DESC;
