-- M2: contribution margin per order by hour band and city since launch.
-- Store cost (night-enabled stores x nights x 2300, incl. empty store-nights) is charged to the 00-04 band.
WITH base AS (
  SELECT o.city,
         CASE WHEN o.hour_ist < 4 THEN '1. Night 00-04'
              WHEN o.hour_ist < 7 THEN '2. Early 04-07'
              WHEN o.hour_ist < 12 THEN '3. Morning 07-12'
              WHEN o.hour_ist < 17 THEN '4. Afternoon 12-17'
              WHEN o.hour_ist < 22 THEN '5. Evening 17-22'
              ELSE '6. Late 22-24' END AS band,
         p.gm*(o.gmv-o.discount)+o.delivery_fee - rc.rider_cost_per_order - p.pack AS var_margin
  FROM orders o JOIN rider_cost rc ON rc.hour=o.hour_ist, params p WHERE o.since_launch=1),
agg AS (SELECT city, band, COUNT(*) AS orders, SUM(var_margin) AS var_margin FROM base GROUP BY city, band),
sc AS (SELECT s.city, COUNT(*)*p.nights*p.store_night_cost AS store_cost
       FROM stores s, params p WHERE s.night_enabled=1 GROUP BY s.city)
SELECT a.city, a.band, a.orders,
       ROUND((a.var_margin - CASE WHEN a.band LIKE '1.%' THEN sc.store_cost ELSE 0 END)*1.0/a.orders, 2) AS cm_per_order
FROM agg a JOIN sc USING (city) ORDER BY a.city, a.band;
