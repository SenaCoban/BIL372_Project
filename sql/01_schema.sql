
SET client_min_messages = warning;
ALTER DATABASE smartair SET timezone TO 'Europe/Istanbul';

DROP TABLE IF EXISTS planned_outage, fault_report, purchase_order, command,
    measurement, comfort_schedule, battery, air_conditioner, device,
    device_model, room, home_member, home, app_user, district CASCADE;

CREATE TABLE district (
    district_id  SERIAL,
    city         VARCHAR(50)  NOT NULL,
    name         VARCHAR(50)  NOT NULL,
    PRIMARY KEY (district_id),
    UNIQUE (city, name)
);

CREATE TABLE app_user (
    user_id        SERIAL,
    first_name     VARCHAR(50)   NOT NULL,
    last_name      VARCHAR(50)   NOT NULL,
    email          VARCHAR(100)  NOT NULL,
    phone          VARCHAR(20),
    password_hash  VARCHAR(255)  NOT NULL,
    account_type   VARCHAR(10)   NOT NULL DEFAULT 'customer'
                   CHECK (account_type IN ('customer', 'admin')),
    registered_at  DATE          NOT NULL DEFAULT CURRENT_DATE,
    PRIMARY KEY (user_id),
    UNIQUE (email)
);

CREATE TABLE home (
    home_id             SERIAL,
    name                VARCHAR(50)    NOT NULL,
    district_id         INTEGER        NOT NULL,
    address             VARCHAR(200),
    area_m2             NUMERIC(6,1)   CHECK (area_m2 > 0),
    monthly_budget_try  NUMERIC(10,2)  CHECK (monthly_budget_try > 0),
    PRIMARY KEY (home_id),
    FOREIGN KEY (district_id) REFERENCES district(district_id) ON DELETE RESTRICT
);

CREATE TABLE home_member (
    user_id      INTEGER,
    home_id      INTEGER,
    member_role  VARCHAR(10)  NOT NULL DEFAULT 'member'
                 CHECK (member_role IN ('owner', 'member', 'guest')),
    PRIMARY KEY (user_id, home_id),
    FOREIGN KEY (user_id) REFERENCES app_user(user_id) ON DELETE CASCADE,
    FOREIGN KEY (home_id) REFERENCES home(home_id)     ON DELETE CASCADE
);

CREATE TABLE room (
    home_id    INTEGER,
    room_no    SMALLINT,
    name       VARCHAR(50)  NOT NULL,
    room_type  VARCHAR(20),
    PRIMARY KEY (home_id, room_no),
    FOREIGN KEY (home_id) REFERENCES home(home_id) ON DELETE CASCADE
);

CREATE TABLE device_model (
    model_id     SERIAL,
    brand        VARCHAR(50)    NOT NULL,
    model_name   VARCHAR(80)    NOT NULL,
    device_type  VARCHAR(10)    NOT NULL
                 CHECK (device_type IN ('ac', 'sensor', 'panel', 'battery')),
    price        NUMERIC(10,2)  NOT NULL CHECK (price > 0),
    stock        INTEGER        NOT NULL DEFAULT 0 CHECK (stock >= 0),
    PRIMARY KEY (model_id)
);

CREATE TABLE device (
    device_id     SERIAL,
    serial_no     VARCHAR(30)  NOT NULL,
    model_id      INTEGER      NOT NULL,
    home_id       INTEGER      NOT NULL,
    room_no       SMALLINT,
    installed_at  DATE,
    status        VARCHAR(10)  NOT NULL DEFAULT 'active'
                  CHECK (status IN ('active', 'faulty', 'inactive')),
    PRIMARY KEY (device_id),
    UNIQUE (serial_no),
    FOREIGN KEY (model_id) REFERENCES device_model(model_id) ON DELETE RESTRICT,
    FOREIGN KEY (home_id)  REFERENCES home(home_id)          ON DELETE CASCADE,
    FOREIGN KEY (home_id, room_no) REFERENCES room(home_id, room_no)
        ON DELETE SET NULL (room_no)
);

CREATE TABLE air_conditioner (
    device_id    INTEGER,
    target_temp  NUMERIC(3,1)  NOT NULL DEFAULT 22
                 CHECK (target_temp BETWEEN 16 AND 30),
    mode         VARCHAR(5)    NOT NULL DEFAULT 'off'
                 CHECK (mode IN ('cool', 'heat', 'eco', 'off')),
    PRIMARY KEY (device_id),
    FOREIGN KEY (device_id) REFERENCES device(device_id) ON DELETE CASCADE
);

CREATE TABLE battery (
    device_id        INTEGER,
    capacity_kwh     NUMERIC(5,2)  NOT NULL CHECK (capacity_kwh > 0),
    battery_mode     VARCHAR(20)   NOT NULL DEFAULT 'self_consumption'
                     CHECK (battery_mode IN ('self_consumption', 'tariff', 'backup')),
    min_reserve_pct  SMALLINT      NOT NULL DEFAULT 20
                     CHECK (min_reserve_pct BETWEEN 0 AND 100),
    PRIMARY KEY (device_id),
    FOREIGN KEY (device_id) REFERENCES device(device_id) ON DELETE CASCADE
);

CREATE TABLE comfort_schedule (
    schedule_id  SERIAL,
    device_id    INTEGER       NOT NULL,
    day_of_week  SMALLINT      NOT NULL CHECK (day_of_week BETWEEN 1 AND 7),
    start_time   TIME          NOT NULL,
    mode         VARCHAR(5)    NOT NULL CHECK (mode IN ('cool', 'heat', 'eco')),
    target_temp  NUMERIC(3,1)  NOT NULL CHECK (target_temp BETWEEN 16 AND 30),
    is_active    BOOLEAN       NOT NULL DEFAULT TRUE,
    PRIMARY KEY (schedule_id),
    UNIQUE (device_id, day_of_week, start_time),
    FOREIGN KEY (device_id) REFERENCES air_conditioner(device_id) ON DELETE CASCADE
);

CREATE TABLE measurement (
    measurement_id  BIGSERIAL,
    device_id       INTEGER        NOT NULL,
    metric          VARCHAR(20)    NOT NULL
                    CHECK (metric IN ('temperature', 'occupancy', 'energy_produced',
                                      'energy_consumed', 'charge_level')),
    measured_at     TIMESTAMPTZ    NOT NULL,
    value           NUMERIC(10,3)  NOT NULL,
    PRIMARY KEY (measurement_id),
    UNIQUE (device_id, metric, measured_at),
    FOREIGN KEY (device_id) REFERENCES device(device_id) ON DELETE CASCADE
);

CREATE TABLE command (
    command_id    BIGSERIAL,
    device_id     INTEGER      NOT NULL,
    user_id       INTEGER,
    issued_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),
    command_type  VARCHAR(20)  NOT NULL,
    new_value     VARCHAR(20),
    source        VARCHAR(10)  NOT NULL DEFAULT 'user'
                  CHECK (source IN ('user', 'schedule', 'system')),
    PRIMARY KEY (command_id),
    FOREIGN KEY (device_id) REFERENCES device(device_id)  ON DELETE CASCADE,
    FOREIGN KEY (user_id)   REFERENCES app_user(user_id)  ON DELETE SET NULL
);

CREATE TABLE purchase_order (
    order_id    SERIAL,
    user_id     INTEGER        NOT NULL,
    model_id    INTEGER        NOT NULL,
    quantity    INTEGER        NOT NULL CHECK (quantity > 0),
    unit_price  NUMERIC(10,2)  NOT NULL CHECK (unit_price > 0),
    ordered_at  TIMESTAMPTZ    NOT NULL DEFAULT now(),
    status      VARCHAR(12)    NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'completed', 'cancelled')),
    PRIMARY KEY (order_id),
    FOREIGN KEY (user_id)  REFERENCES app_user(user_id)       ON DELETE RESTRICT,
    FOREIGN KEY (model_id) REFERENCES device_model(model_id)  ON DELETE RESTRICT
);

CREATE TABLE fault_report (
    report_id    SERIAL,
    device_id    INTEGER      NOT NULL,
    user_id      INTEGER      NOT NULL,
    opened_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    description  TEXT,
    status       VARCHAR(12)  NOT NULL DEFAULT 'open'
                 CHECK (status IN ('open', 'in_progress', 'resolved')),
    resolved_at  TIMESTAMPTZ,
    PRIMARY KEY (report_id),
    FOREIGN KEY (device_id) REFERENCES device(device_id)  ON DELETE CASCADE,
    FOREIGN KEY (user_id)   REFERENCES app_user(user_id)  ON DELETE CASCADE,
    CHECK (resolved_at >= opened_at)
);

CREATE TABLE planned_outage (
    outage_id    SERIAL,
    district_id  INTEGER      NOT NULL,
    starts_at    TIMESTAMPTZ  NOT NULL,
    ends_at      TIMESTAMPTZ  NOT NULL,
    PRIMARY KEY (outage_id),
    FOREIGN KEY (district_id) REFERENCES district(district_id) ON DELETE CASCADE,
    CHECK (ends_at > starts_at)
);

CREATE OR REPLACE FUNCTION check_device_subtype() RETURNS trigger AS $$
DECLARE
    expected VARCHAR(10) := TG_ARGV[0];
    actual   VARCHAR(10);
BEGIN
    SELECT m.device_type INTO actual
    FROM device d
    JOIN device_model m ON m.model_id = d.model_id
    WHERE d.device_id = NEW.device_id;

    IF actual IS DISTINCT FROM expected THEN
                RAISE EXCEPTION 'Device % is of type "%"; only "%" devices can be added to this table',
            NEW.device_id, actual, expected;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_ac_subtype
    BEFORE INSERT OR UPDATE OF device_id ON air_conditioner
    FOR EACH ROW EXECUTE FUNCTION check_device_subtype('ac');

CREATE TRIGGER trg_battery_subtype
    BEFORE INSERT OR UPDATE OF device_id ON battery
    FOR EACH ROW EXECUTE FUNCTION check_device_subtype('battery');