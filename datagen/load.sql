-- SmartAir bulk loader. Loads the CSVs produced by datagen/generate.py.
--
-- Order: run sql/01_schema.sql first, then this file, then the index / role /
-- view scripts (loading before the indexes exist is much faster).
--
-- Run from the PROJECT ROOT (the \copy paths are relative to it):
--   psql -U postgres -d smartair -f datagen/load.sql
--
-- WARNING: this empties every table first, so it replaces the demo users that
-- were inserted by hand. Demo logins afterwards:
--   admin@smartair.com / admin123    demo@smartair.com / demo123

\set ON_ERROR_STOP on
\encoding UTF8

BEGIN;

TRUNCATE planned_outage, fault_report, purchase_order, command, measurement,
         comfort_schedule, battery, air_conditioner, device, device_model, room,
         home_member, home, app_user, district RESTART IDENTITY CASCADE;

\copy district (district_id, city, name) FROM 'datagen/out/district.csv' WITH (FORMAT csv, HEADER true)
\copy app_user (user_id, first_name, last_name, email, phone, password_hash, account_type, registered_at) FROM 'datagen/out/app_user.csv' WITH (FORMAT csv, HEADER true)
\copy home (home_id, name, district_id, address, area_m2, monthly_budget_try) FROM 'datagen/out/home.csv' WITH (FORMAT csv, HEADER true)
\copy home_member (user_id, home_id, member_role) FROM 'datagen/out/home_member.csv' WITH (FORMAT csv, HEADER true)
\copy room (home_id, room_no, name, room_type) FROM 'datagen/out/room.csv' WITH (FORMAT csv, HEADER true)
\copy device_model (model_id, brand, model_name, device_type, price, stock) FROM 'datagen/out/device_model.csv' WITH (FORMAT csv, HEADER true)
\copy device (device_id, serial_no, model_id, home_id, room_no, installed_at, status) FROM 'datagen/out/device.csv' WITH (FORMAT csv, HEADER true)
\copy air_conditioner (device_id, target_temp, mode) FROM 'datagen/out/air_conditioner.csv' WITH (FORMAT csv, HEADER true)
\copy battery (device_id, capacity_kwh, battery_mode, min_reserve_pct) FROM 'datagen/out/battery.csv' WITH (FORMAT csv, HEADER true)
\copy comfort_schedule (schedule_id, device_id, day_of_week, start_time, mode, target_temp, is_active) FROM 'datagen/out/comfort_schedule.csv' WITH (FORMAT csv, HEADER true)
\copy measurement (measurement_id, device_id, metric, measured_at, value) FROM 'datagen/out/measurement.csv' WITH (FORMAT csv, HEADER true)
\copy command (command_id, device_id, user_id, issued_at, command_type, new_value, source) FROM 'datagen/out/command.csv' WITH (FORMAT csv, HEADER true)
\copy purchase_order (order_id, user_id, model_id, quantity, unit_price, ordered_at, status) FROM 'datagen/out/purchase_order.csv' WITH (FORMAT csv, HEADER true)
\copy fault_report (report_id, device_id, user_id, opened_at, description, status, resolved_at) FROM 'datagen/out/fault_report.csv' WITH (FORMAT csv, HEADER true)
\copy planned_outage (outage_id, district_id, starts_at, ends_at) FROM 'datagen/out/planned_outage.csv' WITH (FORMAT csv, HEADER true)

-- ids were loaded explicitly, so move every SERIAL sequence past the max id
SELECT setval(pg_get_serial_sequence('district', 'district_id'),            (SELECT MAX(district_id) FROM district));
SELECT setval(pg_get_serial_sequence('app_user', 'user_id'),                (SELECT MAX(user_id) FROM app_user));
SELECT setval(pg_get_serial_sequence('home', 'home_id'),                    (SELECT MAX(home_id) FROM home));
SELECT setval(pg_get_serial_sequence('device_model', 'model_id'),           (SELECT MAX(model_id) FROM device_model));
SELECT setval(pg_get_serial_sequence('device', 'device_id'),                (SELECT MAX(device_id) FROM device));
SELECT setval(pg_get_serial_sequence('comfort_schedule', 'schedule_id'),    (SELECT MAX(schedule_id) FROM comfort_schedule));
SELECT setval(pg_get_serial_sequence('measurement', 'measurement_id'),      (SELECT MAX(measurement_id) FROM measurement));
SELECT setval(pg_get_serial_sequence('command', 'command_id'),              (SELECT MAX(command_id) FROM command));
SELECT setval(pg_get_serial_sequence('purchase_order', 'order_id'),         (SELECT MAX(order_id) FROM purchase_order));
SELECT setval(pg_get_serial_sequence('fault_report', 'report_id'),          (SELECT MAX(report_id) FROM fault_report));
SELECT setval(pg_get_serial_sequence('planned_outage', 'outage_id'),        (SELECT MAX(outage_id) FROM planned_outage));

COMMIT;

ANALYZE;

-- quick sanity check
SELECT 'app_user' AS tbl, COUNT(*) FROM app_user
UNION ALL SELECT 'home', COUNT(*) FROM home
UNION ALL SELECT 'device', COUNT(*) FROM device
UNION ALL SELECT 'measurement', COUNT(*) FROM measurement
UNION ALL SELECT 'command', COUNT(*) FROM command
UNION ALL SELECT 'purchase_order', COUNT(*) FROM purchase_order;
