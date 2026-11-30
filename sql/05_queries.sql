-- SmartAir analytical queries.
--
-- The project definition asks for at least 5 non-trivial analytical queries:
-- each one JOINs at least 3 tables and uses subqueries, GROUP BY / HAVING or
-- window functions (see the "Techniques" line above each query).
--
-- Every query starts with a "-- name:" line and a one-line description.
-- The Analytics screen splits this file at those lines.
--
--   Q1  Solar self-sufficiency ranking of homes within each city
--   Q2  Energy wasted by air conditioners running in empty rooms
--   Q3  Device models with a fault rate above the overall average
--   Q4  Battery readiness for upcoming planned outages
--   Q5  Rooms that stay far from their target temperature
--
-- Run after the full build order (01_schema ... 04_views). The queries use no
-- personal data, so they work as postgres, app_admin and app_analyst.
--   psql -U postgres -d smartair -f sql/05_queries.sql
--
-- Time windows use now(), so the data should be generated shortly before
-- running (datagen/generate.py produces the last 30 days).


-- ---------------------------------------------------------------------------
-- Q1  Solar self-sufficiency ranking (last 30 days)
--
-- For every home with a solar panel: energy produced by panels, energy
-- consumed by air conditioners, the share of consumption covered by the
-- sun, and the home's rank inside its city.
--
-- Tables: measurement, device, home, district (4)
-- Techniques: CTE (subquery), SUM ... FILTER, GROUP BY, RANK() OVER (PARTITION BY)
-- Index used: idx_measurement_metric_time
-- ---------------------------------------------------------------------------
-- name: Q1 - Solar self-sufficiency ranking
-- Share of AC consumption covered by solar panels (last 30 days), ranked within each city.
WITH home_energy AS (
    SELECT d.home_id,
           SUM(ms.value) FILTER (WHERE ms.metric = 'energy_produced') AS produced_kwh,
           SUM(ms.value) FILTER (WHERE ms.metric = 'energy_consumed') AS consumed_kwh
    FROM measurement ms
    JOIN device d ON d.device_id = ms.device_id
    WHERE ms.metric IN ('energy_produced', 'energy_consumed')
      AND ms.measured_at >= now() - INTERVAL '30 days'
    GROUP BY d.home_id
)
SELECT dt.city,
       dt.name                                                  AS district,
       h.home_id,
       ROUND(e.produced_kwh, 1)                                 AS produced_kwh,
       ROUND(e.consumed_kwh, 1)                                 AS consumed_kwh,
       ROUND(100 * LEAST(e.produced_kwh / e.consumed_kwh, 1), 1) AS solar_share_pct,
       RANK() OVER (PARTITION BY dt.city
                    ORDER BY e.produced_kwh / e.consumed_kwh DESC) AS rank_in_city
FROM home_energy e
JOIN home h      ON h.home_id      = e.home_id
JOIN district dt ON dt.district_id = h.district_id
WHERE e.produced_kwh > 0
  AND e.consumed_kwh > 0
ORDER BY dt.city, rank_in_city;


-- ---------------------------------------------------------------------------
-- Q2  Energy wasted in empty rooms (last 30 days)
--
-- An air conditioner's hourly consumption is matched with the occupancy
-- reading of the sensor in the same room at the same hour. Consumption while
-- the room is empty (occupancy = 0) is counted as waste. Lists the homes
-- that wasted more than 10 % of their AC energy AND more than the average
-- waste ratio of all homes (the average comes from a subquery).
--
-- Tables: measurement (x2), device (x2), device_model, home, district (7)
-- Techniques: CTE, self join on measurement, composite join on (home_id, room_no),
--             GROUP BY / HAVING, subquery (average waste ratio)
-- Index used: idx_measurement_metric_time, UNIQUE (device_id, metric, measured_at)
-- ---------------------------------------------------------------------------
-- name: Q2 - Energy wasted in empty rooms
-- Homes that wasted more than 10 % of their AC energy in empty rooms and more than the average home (last 30 days).
WITH home_waste AS (
    SELECT h.home_id,
           dt.city,
           COUNT(DISTINCT acd.device_id)                                AS ac_count,
           SUM(c.value)                                                 AS ac_kwh,
           COALESCE(SUM(c.value) FILTER (WHERE o.value = 0), 0)         AS wasted_kwh
    FROM measurement c
    JOIN device acd       ON acd.device_id  = c.device_id
    JOIN device sd        ON sd.home_id     = acd.home_id      -- sensor in the same room
                         AND sd.room_no     = acd.room_no
    JOIN device_model sm  ON sm.model_id    = sd.model_id
                         AND sm.device_type = 'sensor'
    JOIN measurement o    ON o.device_id    = sd.device_id      -- occupancy at the same hour
                         AND o.metric       = 'occupancy'
                         AND o.measured_at  = c.measured_at
    JOIN home h           ON h.home_id      = acd.home_id
    JOIN district dt      ON dt.district_id = h.district_id
    WHERE c.metric = 'energy_consumed'
      AND c.measured_at >= now() - INTERVAL '30 days'
    GROUP BY h.home_id, dt.city
    HAVING SUM(c.value) > 0
)
SELECT home_id,
       city,
       ac_count,
       ROUND(ac_kwh, 1)                       AS ac_kwh,
       ROUND(wasted_kwh, 1)                   AS wasted_kwh,
       ROUND(100 * wasted_kwh / ac_kwh, 1)    AS wasted_pct
FROM home_waste
WHERE wasted_kwh > 0.10 * ac_kwh
  AND wasted_kwh / ac_kwh > (SELECT AVG(wasted_kwh / ac_kwh) FROM home_waste)   -- above the average home
ORDER BY wasted_kwh DESC
LIMIT 20;

-- ---------------------------------------------------------------------------
-- Q3  Fault-prone device models (last 365 days)
--
-- Faults per 100 installed devices for every model. Only models whose rate
-- is above the average rate of all devices are listed.
--
-- Tables: device_model, device, fault_report (3)
-- Techniques: LEFT JOIN, GROUP BY / HAVING, scalar subquery in HAVING,
--             DENSE_RANK() OVER
-- Index used: idx_device_model, idx_fault_device
-- ---------------------------------------------------------------------------
-- name: Q3 - Fault-prone device models
-- Models whose faults per 100 devices are above the average of all devices (last 365 days).
SELECT m.model_id,
       m.brand,
       m.model_name,
       m.device_type,
       COUNT(DISTINCT d.device_id)                                       AS installed,
       COUNT(f.report_id)                                                AS faults,
       ROUND(100.0 * COUNT(f.report_id) / COUNT(DISTINCT d.device_id), 1) AS faults_per_100,
       DENSE_RANK() OVER (ORDER BY 1.0 * COUNT(f.report_id)
                                   / COUNT(DISTINCT d.device_id) DESC)  AS fault_rank
FROM device_model m
JOIN device d            ON d.model_id  = m.model_id
LEFT JOIN fault_report f ON f.device_id = d.device_id
                        AND f.opened_at >= now() - INTERVAL '365 days'
GROUP BY m.model_id, m.brand, m.model_name, m.device_type
HAVING 1.0 * COUNT(f.report_id) / COUNT(DISTINCT d.device_id) >
       (SELECT 1.0 * COUNT(*) / (SELECT COUNT(*) FROM device)
        FROM fault_report
        WHERE opened_at >= now() - INTERVAL '365 days')
ORDER BY fault_rank, m.model_id;


-- ---------------------------------------------------------------------------
-- Q4  Battery readiness for planned outages (next 14 days)
--
-- For every home with a battery in a district that has an upcoming planned
-- outage: the latest charge level, the energy usable above the reserve, the
-- home's average hourly AC load (last 7 days, hours when an AC was running)
-- and how many hours the battery could keep the air conditioners running.
-- covers_outage = TRUE when that is at least the outage duration.
--
-- Tables: planned_outage, district, home, device, battery, measurement (6)
-- Techniques: CTE, LATERAL subqueries (latest reading, average load),
--             GROUP BY inside a subquery, calculated columns
-- Index used: idx_outage_district_time, idx_home_district, idx_device_home,
--             UNIQUE (device_id, metric, measured_at)
-- ---------------------------------------------------------------------------
-- name: Q4 - Battery readiness for planned outages
-- Homes with a battery and an outage in the next 14 days: how many hours the battery can run the ACs.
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


-- ---------------------------------------------------------------------------
-- Q5  Rooms far from their target temperature (last 7 days)
--
-- For every room whose air conditioner is on, the room temperature is
-- smoothed with a 3-hour moving average, then compared with the AC's target
-- temperature. Lists the rooms whose average deviation is above 1 degree.
--
-- Tables: measurement, device (x2), device_model, room, air_conditioner (6)
-- Techniques: CTE, AVG() OVER (... RANGE BETWEEN INTERVAL '3 hours' PRECEDING
--             AND CURRENT ROW) window function, GROUP BY / HAVING
-- Index used: UNIQUE (device_id, metric, measured_at), idx_measurement_metric_time
-- ---------------------------------------------------------------------------
-- name: Q5 - Rooms far from their target temperature
-- Rooms whose 3-hour moving average temperature is more than 1 degree away from the AC target (last 7 days).
WITH smoothed AS (
    SELECT sd.home_id,
           sd.room_no,
           t.measured_at,
           t.value AS temp_c,
           AVG(t.value) OVER (PARTITION BY t.device_id
                              ORDER BY t.measured_at
                              RANGE BETWEEN INTERVAL '3 hours' PRECEDING
                                        AND CURRENT ROW) AS moving_avg_c
    FROM measurement t
    JOIN device sd       ON sd.device_id   = t.device_id
    JOIN device_model sm ON sm.model_id    = sd.model_id
                        AND sm.device_type = 'sensor'
    WHERE t.metric = 'temperature'
      AND t.measured_at >= now() - INTERVAL '7 days'
)
SELECT s.home_id,
       r.room_no,
       r.name                                              AS room_name,
       ac.mode,
       ac.target_temp,
       ROUND(AVG(s.temp_c), 1)                             AS avg_temp_c,
       ROUND(AVG(ABS(s.moving_avg_c - ac.target_temp)), 2) AS avg_deviation_c,
       ROUND(MAX(ABS(s.moving_avg_c - ac.target_temp)), 2) AS max_deviation_c
FROM smoothed s
JOIN room r             ON r.home_id    = s.home_id     -- at most one AC per room
                       AND r.room_no    = s.room_no
JOIN device acd         ON acd.home_id  = s.home_id
                       AND acd.room_no  = s.room_no
JOIN air_conditioner ac ON ac.device_id = acd.device_id
WHERE ac.mode <> 'off'
GROUP BY s.home_id, r.room_no, r.name, ac.mode, ac.target_temp
HAVING AVG(ABS(s.moving_avg_c - ac.target_temp)) > 1
ORDER BY avg_deviation_c DESC
LIMIT 20;