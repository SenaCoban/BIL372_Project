-- SmartAir secondary indexes.
--
-- Run after datagen/load.sql (the speed tests need data):
--   psql -U postgres -d smartair -f sql/02_indexes.sql
--
-- PostgreSQL already creates an index for every PRIMARY KEY and UNIQUE
-- constraint, so those are not repeated here. For example
-- measurement (device_id, metric, measured_at) is UNIQUE and therefore indexed.
-- PostgreSQL does NOT index foreign key columns automatically; the FK indexes
-- below speed up JOINs and the ON DELETE CASCADE checks.
--
-- Safe to run more than once (IF NOT EXISTS).

SET client_min_messages = warning;

-- "Last 24 hours / this month" style time range queries on the main log table
CREATE INDEX IF NOT EXISTS idx_measurement_metric_time
    ON measurement (metric, measured_at);

-- Latest commands of one air conditioner (Device Control screen)
CREATE INDEX IF NOT EXISTS idx_command_device_time
    ON command (device_id, issued_at DESC);

-- Foreign keys used in JOINs
CREATE INDEX IF NOT EXISTS idx_device_home
    ON device (home_id);

CREATE INDEX IF NOT EXISTS idx_device_model
    ON device (model_id);

-- FK, JOIN (matching homes to planned outages by district)
CREATE INDEX IF NOT EXISTS idx_home_district
    ON home (district_id);

-- The primary key (user_id, home_id) starts with user_id, so it cannot be used
-- to find the members of one home
CREATE INDEX IF NOT EXISTS idx_home_member_home
    ON home_member (home_id);

-- "My Orders" screen
CREATE INDEX IF NOT EXISTS idx_order_user
    ON purchase_order (user_id);

-- FK, JOIN
CREATE INDEX IF NOT EXISTS idx_fault_device
    ON fault_report (device_id);

-- Partial index: only open faults (resolved ones are most of the table)
CREATE INDEX IF NOT EXISTS idx_fault_open
    ON fault_report (opened_at)
    WHERE status <> 'resolved';

-- Upcoming outages of one district
CREATE INDEX IF NOT EXISTS idx_outage_district_time
    ON planned_outage (district_id, starts_at);

-- Refresh planner statistics so EXPLAIN uses the new indexes
ANALYZE;

-- ---------------------------------------------------------------------------
-- Speed test (Execution Plan), run by hand in pgAdmin Query Tool or psql:
--
-- 1) Without the index:
--      DROP INDEX idx_command_device_time;
--      EXPLAIN ANALYZE
--      SELECT * FROM command WHERE device_id = 1 ORDER BY issued_at DESC LIMIT 20;
--
-- 2) With the index:
--      CREATE INDEX idx_command_device_time ON command (device_id, issued_at DESC);
--      ANALYZE command;
--      EXPLAIN ANALYZE
--      SELECT * FROM command WHERE device_id = 1 ORDER BY issued_at DESC LIMIT 20;
--
-- Note the plan type (Seq Scan -> Index Scan), cost and Execution Time.
-- ---------------------------------------------------------------------------
