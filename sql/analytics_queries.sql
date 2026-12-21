-- analytics_queries.sql
-- Example analytical queries for the CIC-IDS2017 PostgreSQL warehouse.
--
-- Run interactively:
--   docker exec -it ids_postgres psql -U ids_user -d ids_warehouse
-- or run this whole file:
--   Get-Content sql/analytics_queries.sql | docker exec -i ids_postgres psql -P pager=off -U ids_user -d ids_warehouse
--
-- Schema (star schema):
--   dim_attack_type(attack_type_id, attack_type, is_attack)   15 rows
--   fact_flows(flow_id, attack_type_id, <47 numeric features>) 2,520,798 rows


-- 1. Row count (expected: 2520798)
SELECT COUNT(*) AS total_flows FROM fact_flows;


-- 2. Attack vs benign traffic (expected: 83.11% benign, 16.89% attack)
--    SUM(COUNT(*)) OVER () is a window function: every group can see the grand total.
SELECT d.is_attack,
       COUNT(*) AS flows,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct
FROM fact_flows f
JOIN dim_attack_type d USING (attack_type_id)
GROUP BY d.is_attack;


-- 3. Rare attack classes (expected: Heartbleed 11, Sql Injection 21, Infiltration 36)
--    WHERE filters rows before grouping; HAVING filters groups after counting.
SELECT d.attack_type, COUNT(*) AS flows
FROM fact_flows f
JOIN dim_attack_type d USING (attack_type_id)
WHERE d.is_attack
GROUP BY d.attack_type
HAVING COUNT(*) < 100
ORDER BY flows;


-- 4. Average flow duration per attack type (raw, unscaled values)
SELECT d.attack_type,
       COUNT(*) AS flows,
       ROUND(AVG(f.flow_duration)::numeric, 0) AS avg_duration
FROM fact_flows f
JOIN dim_attack_type d USING (attack_type_id)
GROUP BY d.attack_type
ORDER BY avg_duration DESC;


-- 5. Index check: the plan should show "Index Only Scan using idx_fact_flows_attack"
EXPLAIN ANALYZE
SELECT COUNT(*)
FROM fact_flows
WHERE attack_type_id = (SELECT attack_type_id
                        FROM dim_attack_type
                        WHERE attack_type = 'Heartbleed');
