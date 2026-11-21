-- SmartAir index performance demo (Execution Plan with and without an index).
--
-- Run with psql from the project root, after the full build order:
--   psql -U postgres -d smartair -f sql/demo_index.sql
--
-- Each test runs the same query twice with EXPLAIN ANALYZE:
--   1) WITH the index (this run also warms the cache, so the comparison is fair)
--   2) WITHOUT the index: the index is dropped inside a transaction and the
--      transaction is rolled back, so the index comes back immediately and the
--      database is left unchanged.
-- Compare the plan type (Seq Scan vs Index Scan), cost and Execution Time.
--
-- Note for the report: queries that read almost the whole table (for example
-- the 30-day reports Q1 and Q2 in 05_queries.sql) gain little from an index,
-- because a sequential scan is already the cheapest way to read most rows.
-- Indexes pay off for selective queries, like the three tests below.

\set ON_ERROR_STOP on
\pset pager off
SET client_min_messages = warning;
ANALYZE;


\echo
\echo '=================================================================='
\echo 'TEST 1  Latest 20 commands of one device (Device Control screen)'
\echo '        Index: idx_command_device_time ON command (device_id, issued_at DESC)'
\echo '=================================================================='

\echo '--- WITH index'
EXPLAIN ANALYZE
SELECT * FROM command WHERE device_id = 1 ORDER BY issued_at DESC LIMIT 20;

\echo '--- WITHOUT index'
BEGIN;
DROP INDEX idx_command_device_time;
EXPLAIN ANALYZE
SELECT * FROM command WHERE device_id = 1 ORDER BY issued_at DESC LIMIT 20;
ROLLBACK;


\echo
\echo '=================================================================='
\echo 'TEST 2  Average room temperature per sensor, last 24 hours'
\echo '        Index: idx_measurement_metric_time ON measurement (metric, measured_at)'
\echo '=================================================================='

\echo '--- WITH index'
EXPLAIN ANALYZE
SELECT device_id, ROUND(AVG(value), 1) AS avg_temp_c
FROM measurement
WHERE metric = 'temperature'
  AND measured_at >= now() - INTERVAL '24 hours'
GROUP BY device_id;

\echo '--- WITHOUT index'
BEGIN;
DROP INDEX idx_measurement_metric_time;
EXPLAIN ANALYZE
SELECT device_id, ROUND(AVG(value), 1) AS avg_temp_c
FROM measurement
WHERE metric = 'temperature'
  AND measured_at >= now() - INTERVAL '24 hours'
GROUP BY device_id;
ROLLBACK;


\echo
\echo '=================================================================='
\echo 'TEST 3  Complex query Q4 (05_queries.sql): battery readiness for'
\echo '        planned outages. 6 tables, 2 LATERAL subqueries.'
\echo '        Index: UNIQUE (device_id, metric, measured_at) on measurement'
\echo '        (created by the UNIQUE constraint, used by both LATERAL subqueries)'
\echo '=================================================================='

\echo '--- WITH index'
EXPLAIN ANALYZE
    WITH upcoming AS (
        SELECT outage_id, district_id, starts_at, ends_at
        FROM planned_outage
        WHERE starts_at BETWEEN now() AND now() + INTERVAL '14 days'
    )
    SELECT u.starts_at,
           ROUND(EXTRACT(EPOCH FROM u.ends_at - u.starts_at) / 3600, 1)   AS outage_hours,
           dt.city,
           dt.name                                                        AS district,
           h.home_id,
           b.capacity_kwh,
           lc.charge_pct,
           b.min_reserve_pct,
           ROUND(b.capacity_kwh * GREATEST(lc.charge_pct - b.min_reserve_pct, 0) / 100, 2)
                                                                          AS usable_kwh,
           ROUND(al.avg_ac_kwh_per_hour, 2)                               AS avg_ac_kwh_per_hour,
           ROUND(b.capacity_kwh * GREATEST(lc.charge_pct - b.min_reserve_pct, 0) / 100
                 / NULLIF(al.avg_ac_kwh_per_hour, 0), 1)                  AS backup_hours,
           b.capacity_kwh * GREATEST(lc.charge_pct - b.min_reserve_pct, 0) / 100
                 / NULLIF(al.avg_ac_kwh_per_hour, 0)
             >= EXTRACT(EPOCH FROM u.ends_at - u.starts_at) / 3600        AS covers_outage
    FROM upcoming u
    JOIN district dt ON dt.district_id = u.district_id
    JOIN home h      ON h.district_id  = u.district_id
    JOIN device bd   ON bd.home_id     = h.home_id
    JOIN battery b   ON b.device_id    = bd.device_id
    -- latest charge level of this battery
    CROSS JOIN LATERAL (
        SELECT ms.value AS charge_pct
        FROM measurement ms
        WHERE ms.device_id = b.device_id
          AND ms.metric    = 'charge_level'
        ORDER BY ms.measured_at DESC
        LIMIT 1
    ) lc
    -- average hourly AC consumption of the home while running
    LEFT JOIN LATERAL (
        SELECT AVG(hourly.kwh) AS avg_ac_kwh_per_hour
        FROM (
            SELECT ms.measured_at, SUM(ms.value) AS kwh
            FROM measurement ms
            JOIN device acd ON acd.device_id = ms.device_id
            WHERE acd.home_id    = h.home_id
              AND ms.metric      = 'energy_consumed'
              AND ms.measured_at >= now() - INTERVAL '7 days'
            GROUP BY ms.measured_at
            HAVING SUM(ms.value) > 0
        ) hourly
    ) al ON TRUE
    WHERE bd.status = 'active'
    ORDER BY u.starts_at, covers_outage, h.home_id;

\echo '--- WITHOUT index'
BEGIN;
ALTER TABLE measurement DROP CONSTRAINT measurement_device_id_metric_measured_at_key;
EXPLAIN ANALYZE
    WITH upcoming AS (
        SELECT outage_id, district_id, starts_at, ends_at
        FROM planned_outage
        WHERE starts_at BETWEEN now() AND now() + INTERVAL '14 days'
    )
    SELECT u.starts_at,
           ROUND(EXTRACT(EPOCH FROM u.ends_at - u.starts_at) / 3600, 1)   AS outage_hours,
           dt.city,
           dt.name                                                        AS district,
           h.home_id,
           b.capacity_kwh,
           lc.charge_pct,
           b.min_reserve_pct,
           ROUND(b.capacity_kwh * GREATEST(lc.charge_pct - b.min_reserve_pct, 0) / 100, 2)
                                                                          AS usable_kwh,
           ROUND(al.avg_ac_kwh_per_hour, 2)                               AS avg_ac_kwh_per_hour,
           ROUND(b.capacity_kwh * GREATEST(lc.charge_pct - b.min_reserve_pct, 0) / 100
                 / NULLIF(al.avg_ac_kwh_per_hour, 0), 1)                  AS backup_hours,
           b.capacity_kwh * GREATEST(lc.charge_pct - b.min_reserve_pct, 0) / 100
                 / NULLIF(al.avg_ac_kwh_per_hour, 0)
             >= EXTRACT(EPOCH FROM u.ends_at - u.starts_at) / 3600        AS covers_outage
    FROM upcoming u
    JOIN district dt ON dt.district_id = u.district_id
    JOIN home h      ON h.district_id  = u.district_id
    JOIN device bd   ON bd.home_id     = h.home_id
    JOIN battery b   ON b.device_id    = bd.device_id
    -- latest charge level of this battery
    CROSS JOIN LATERAL (
        SELECT ms.value AS charge_pct
        FROM measurement ms
        WHERE ms.device_id = b.device_id
          AND ms.metric    = 'charge_level'
        ORDER BY ms.measured_at DESC
        LIMIT 1
    ) lc
    -- average hourly AC consumption of the home while running
    LEFT JOIN LATERAL (
        SELECT AVG(hourly.kwh) AS avg_ac_kwh_per_hour
        FROM (
            SELECT ms.measured_at, SUM(ms.value) AS kwh
            FROM measurement ms
            JOIN device acd ON acd.device_id = ms.device_id
            WHERE acd.home_id    = h.home_id
              AND ms.metric      = 'energy_consumed'
              AND ms.measured_at >= now() - INTERVAL '7 days'
            GROUP BY ms.measured_at
            HAVING SUM(ms.value) > 0
        ) hourly
    ) al ON TRUE
    WHERE bd.status = 'active'
    ORDER BY u.starts_at, covers_outage, h.home_id;
ROLLBACK;

\echo
\echo 'Done. All indexes are still in place (every DROP was rolled back).'
