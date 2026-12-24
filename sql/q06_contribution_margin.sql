-- Q6: contribution margin per order since launch.
-- net revenue = gross_margin*(gmv-discount) + delivery_fee ; minus rider cost (by IST hour) and packaging.
-- Night store cost = night-enabled stores x nights x 2300, incl. store-nights with zero orders,
-- charged entirely to night orders. Refunds not deducted (see assumptions in README).
WITH o AS (
  SELECT o.is_night,
         p.gm * (o.gmv - o.discount) + o.delivery_fee AS net_rev,
         rc.rider_cost_per_order AS rider, p.pack AS pack
  FROM orders o JOIN rider_cost rc ON rc.hour = o.hour_ist, params p
  WHERE o.since_launch = 1),
store AS (
  SELECT COUNT(*) * p.nights * p.store_night_cost AS total_store_cost
  FROM stores s, params p WHERE s.night_enabled = 1)
SELECT CASE o.is_night WHEN 1 THEN 'night' ELSE 'day' END AS period,
       COUNT(*) AS orders,
       ROUND(AVG(o.net_rev),2) AS net_rev_per_order,
       ROUND(AVG(o.rider),2) AS rider_per_order,
       ROUND(AVG(o.pack),2) AS pack_per_order,
       ROUND(CASE WHEN o.is_night=1 THEN (SELECT total_store_cost FROM store)*1.0/COUNT(*) ELSE 0 END,2) AS store_per_order,
       ROUND(AVG(o.net_rev - o.rider - o.pack)
             - CASE WHEN o.is_night=1 THEN (SELECT total_store_cost FROM store)*1.0/COUNT(*) ELSE 0 END, 2) AS cm_per_order
FROM o GROUP BY o.is_night ORDER BY o.is_night DESC;
