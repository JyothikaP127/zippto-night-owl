-- Q10: duplicate order rows removed = raw rows sharing an order_id minus distinct order_ids
SELECT COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows_removed FROM raw_orders;
