-- SmartAir views.
--
-- Run after sql/03_roles.sql (this file grants the view privileges):
--   psql -U postgres -d smartair -f sql/04_views.sql
--
-- Safe to run more than once (CREATE OR REPLACE VIEW).

SET client_min_messages = warning;

-- One row per device with its model, room and subtype settings.
-- target_temp / mode are filled only for air conditioners,
-- capacity_kwh / battery_mode / min_reserve_pct only for batteries.
CREATE OR REPLACE VIEW v_device_overview AS
SELECT d.device_id,
       d.serial_no,
       d.home_id,
       d.room_no,
       r.name            AS room_name,
       m.device_type,
       m.brand,
       m.model_name,
       d.status,
       d.installed_at,
       ac.target_temp,
       ac.mode,
       b.capacity_kwh,
       b.battery_mode,
       b.min_reserve_pct
FROM device d
JOIN device_model m          ON m.model_id   = d.model_id
LEFT JOIN room r             ON r.home_id    = d.home_id
                            AND r.room_no    = d.room_no
LEFT JOIN air_conditioner ac ON ac.device_id = d.device_id
LEFT JOIN battery b          ON b.device_id  = d.device_id;

-- Daily energy produced (panels) and consumed (air conditioners) per home.
-- The day is taken in Istanbul time, not UTC.
CREATE OR REPLACE VIEW v_home_daily_energy AS
SELECT d.home_id,
       (ms.measured_at AT TIME ZONE 'Europe/Istanbul')::date              AS day,
       SUM(ms.value) FILTER (WHERE ms.metric = 'energy_produced')         AS produced_kwh,
       SUM(ms.value) FILTER (WHERE ms.metric = 'energy_consumed')         AS consumed_kwh
FROM measurement ms
JOIN device d ON d.device_id = ms.device_id
WHERE ms.metric IN ('energy_produced', 'energy_consumed')
GROUP BY d.home_id, (ms.measured_at AT TIME ZONE 'Europe/Istanbul')::date;

-- Fault reports that are not resolved yet, with device, location and reporter.
-- Contains personal data (reporter name), so only admins can read it.
CREATE OR REPLACE VIEW v_open_faults AS
SELECT f.report_id,
       f.opened_at,
       f.status,
       f.description,
       d.device_id,
       d.serial_no,
       m.brand,
       m.model_name,
       h.home_id,
       dt.city,
       dt.name                              AS district,
       u.first_name || ' ' || u.last_name   AS reported_by
FROM fault_report f
JOIN device d        ON d.device_id   = f.device_id
JOIN device_model m  ON m.model_id    = d.model_id
JOIN home h          ON h.home_id     = d.home_id
JOIN district dt     ON dt.district_id = h.district_id
JOIN app_user u      ON u.user_id     = f.user_id
WHERE f.status <> 'resolved';

-- Privileges (revoked first so the file can be run again)
REVOKE ALL ON v_device_overview, v_home_daily_energy, v_open_faults
    FROM PUBLIC, smartair_customer, smartair_admin, smartair_analyst;

GRANT SELECT ON v_device_overview, v_home_daily_energy
    TO smartair_customer, smartair_admin, smartair_analyst;

GRANT SELECT ON v_open_faults TO smartair_admin;
