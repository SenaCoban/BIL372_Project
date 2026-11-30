-- SmartAir roles and privileges (GRANT / REVOKE).
--
-- Run after sql/02_indexes.sql and before sql/04_views.sql:
--   psql -U postgres -d smartair -f sql/03_roles.sql
--
-- Three group roles (NOLOGIN) hold the privileges. The application connects
-- with three login roles, each a member of one group:
--   app_customer / customer123  -> smartair_customer  (home owners, family members)
--   app_admin    / admin123     -> smartair_admin     (SmartAir staff)
--   app_analyst  / analyst123   -> smartair_analyst   (read only, no personal data)
-- The passwords are for local development only.
--
-- Safe to run more than once: roles are created only if missing, and every
-- privilege is revoked first and then granted again.

SET client_min_messages = warning;

-- 1) Roles ------------------------------------------------------------------

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'smartair_customer') THEN
        CREATE ROLE smartair_customer NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'smartair_admin') THEN
        CREATE ROLE smartair_admin NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'smartair_analyst') THEN
        CREATE ROLE smartair_analyst NOLOGIN;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_customer') THEN
        CREATE ROLE app_customer LOGIN PASSWORD 'customer123';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_admin') THEN
        CREATE ROLE app_admin LOGIN PASSWORD 'admin123';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_analyst') THEN
        CREATE ROLE app_analyst LOGIN PASSWORD 'analyst123';
    END IF;
END
$$;

-- Each login role gets the privileges of its group
GRANT smartair_customer TO app_customer;
GRANT smartair_admin    TO app_admin;
GRANT smartair_analyst  TO app_analyst;

-- 2) Start from zero --------------------------------------------------------
-- (also removes column level privileges from earlier runs)

REVOKE ALL ON ALL TABLES    IN SCHEMA public
    FROM PUBLIC, smartair_customer, smartair_admin, smartair_analyst;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public
    FROM PUBLIC, smartair_customer, smartair_admin, smartair_analyst;

GRANT USAGE ON SCHEMA public TO smartair_customer, smartair_admin, smartair_analyst;

-- 3) smartair_admin: full data access -----------------------------------------

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO smartair_admin;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO smartair_admin;

-- 4) smartair_customer ------------------------------------------------------
-- Read every table; the application filters by home with WHERE.
GRANT SELECT ON district, app_user, home, home_member, room, device_model, device,
                air_conditioner, battery, comfort_schedule, measurement, command,
                purchase_order, fault_report, planned_outage
    TO smartair_customer;

-- Only the columns the application changes (least privilege):
-- profile (Account), monthly budget (Reports), home members (Account)
GRANT UPDATE (first_name, last_name, phone) ON app_user    TO smartair_customer;
GRANT UPDATE (monthly_budget_try)           ON home        TO smartair_customer;
GRANT INSERT, UPDATE (member_role)          ON home_member TO smartair_customer;

-- Device control: only the settings columns can be changed
GRANT UPDATE (target_temp, mode)              ON air_conditioner TO smartair_customer;
GRANT UPDATE (battery_mode, min_reserve_pct)  ON battery         TO smartair_customer;

-- Comfort programs
GRANT INSERT, UPDATE, DELETE ON comfort_schedule TO smartair_customer;

-- Commands, orders and fault reports
GRANT INSERT ON command, purchase_order, fault_report TO smartair_customer;

-- Order cancel, and the order transaction lowers the stock
GRANT UPDATE (status) ON purchase_order TO smartair_customer;
GRANT UPDATE (stock)  ON device_model   TO smartair_customer;

GRANT UPDATE (status) ON device         TO smartair_customer;   -- fault report transaction

-- Removing a member from a home
GRANT DELETE ON home_member TO smartair_customer;

-- New rows need the SERIAL sequences
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO smartair_customer;

-- Logs can never be deleted by a customer (stated explicitly)
REVOKE DELETE ON measurement, command FROM smartair_customer;

-- 5) smartair_analyst: read only, no personal data --------------------------

GRANT SELECT ON district, home_member, room, device_model, device, air_conditioner,
                battery, comfort_schedule, measurement, command, purchase_order,
                fault_report, planned_outage
    TO smartair_analyst;

-- Column level: no name, e-mail, phone, password or address
GRANT SELECT (user_id, account_type, registered_at)              ON app_user TO smartair_analyst;
GRANT SELECT (home_id, district_id, area_m2, monthly_budget_try) ON home     TO smartair_analyst;

-- ---------------------------------------------------------------------------
-- Test (pgAdmin new connection, or psql -U app_analyst -d smartair):
--   SELECT email FROM app_user;                -- must fail: permission denied
--   SELECT user_id, account_type FROM app_user; -- must work
-- ---------------------------------------------------------------------------