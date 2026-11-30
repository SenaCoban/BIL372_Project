"""SQL for the Device & Control module (Merve): air conditioners, schedules, fault reports."""
import db
 
# A customer may change a device only as 'owner' or 'member' of its home.
# Guests can only view. Used as an extra WHERE condition in UPDATE statements.
_CAN_CONTROL = """device_id IN (
    SELECT d.device_id
    FROM device d
    JOIN home_member hm ON hm.home_id = d.home_id
    WHERE hm.user_id = ? AND hm.member_role IN ('owner', 'member'))"""
 
 
def list_air_conditioners(home_id):
    """Air conditioners of a home with their current settings."""
    return db.query(
        "customer",
        """SELECT device_id, room_name, brand, model_name, status, target_temp, mode
           FROM v_device_overview
           WHERE home_id = ? AND device_type = 'ac'
           ORDER BY room_no""",
        (home_id,),
    )
 
 
def set_ac(user_id, device_id, target_temp, mode):
    """TRANSACTION: change an air conditioner's settings and log the commands.
 
    BEGIN -> UPDATE air_conditioner -> INSERT command (x2) -> COMMIT
    A target outside 16-30 breaks the CHECK constraint, so everything is
    rolled back and nothing is written to the command log either.
    Returns the steps for the demo screen.
    """
    steps = ["BEGIN"]
    with db.transaction("customer") as cur:
 
                # A faulty or inactive device cannot receive commands.
        cur.execute("SELECT status FROM device WHERE device_id = ?", (device_id,))
        status = cur.fetchone()[0]
        if status != "active":
            raise PermissionError(f"This air conditioner is {status}. Only active devices can be controlled.")
        cur.execute(
            f"UPDATE air_conditioner SET target_temp = ?, mode = ? "
            f"WHERE device_id = ? AND {_CAN_CONTROL}",
            (target_temp, mode, device_id, user_id),
        )
        if cur.rowcount == 0:
            raise PermissionError("You cannot change this device. Guests can only view devices.")
        steps.append(f"UPDATE air_conditioner  -> {cur.rowcount} row")
        for command_type, value in (("set_temp", f"{target_temp:g}"), ("set_mode", mode)):
            cur.execute(
                "INSERT INTO command (device_id, user_id, command_type, new_value, source) "
                "VALUES (?, ?, ?, ?, 'user')",
                (device_id, user_id, command_type, value),
            )
            steps.append(f"INSERT INTO command  ({command_type} = {value})")
    steps.append("COMMIT")
    return steps
 
 
def list_commands(device_id, limit=20):
    """Latest commands of one device (uses the index idx_command_device_time)."""
    return db.query(
        "customer",
        """SELECT c.issued_at, c.command_type, c.new_value, c.source,
                  COALESCE(u.first_name || ' ' || u.last_name, '-') AS issued_by
           FROM command c
           LEFT JOIN app_user u ON u.user_id = c.user_id
           WHERE c.device_id = ?
           ORDER BY c.issued_at DESC
           LIMIT ?""",
        (device_id, limit),
    )
 
 
def get_energy_summary(home_id):
    """Solar production and AC consumption of a home in the 24 hours up to its latest reading,
    plus the latest battery level. Returns one row (a pandas Series)."""
    df = db.query(
        "customer",
        """WITH last AS (
               SELECT max(ms.measured_at) AS t
               FROM measurement ms
               JOIN device d ON d.device_id = ms.device_id
               WHERE d.home_id = ?
           )
           SELECT
               (SELECT t FROM last) AS last_reading,
               COALESCE(SUM(ms.value) FILTER (WHERE ms.metric = 'energy_produced'), 0) AS produced_kwh,
               COALESCE(SUM(ms.value) FILTER (WHERE ms.metric = 'energy_consumed'), 0) AS consumed_kwh,
               (SELECT count(*) FROM device p
                JOIN device_model m ON m.model_id = p.model_id
                WHERE p.home_id = ? AND m.device_type = 'panel') AS panels,
               (SELECT b_ms.value
                FROM device bd
                JOIN battery b      ON b.device_id = bd.device_id
                JOIN measurement b_ms ON b_ms.device_id = bd.device_id
                WHERE bd.home_id = ? AND b_ms.metric = 'charge_level'
                ORDER BY b_ms.measured_at DESC
                LIMIT 1) AS battery_pct
           FROM measurement ms
           JOIN device d ON d.device_id = ms.device_id
           CROSS JOIN last
           WHERE d.home_id = ?
             AND ms.metric IN ('energy_produced', 'energy_consumed')
             AND ms.measured_at > last.t - INTERVAL '24 hours'""",
        (home_id, home_id, home_id, home_id),
    )
    return df.iloc[0]
 
 
def list_room_conditions(home_id):
    """Every room of a home with the latest temperature and occupancy from its sensor
    and the settings of its air conditioner (empty when the room has no device)."""
    return db.query(
        "customer",
        """SELECT r.name AS room, t.value AS temperature, o.value AS occupancy,
                  ac.target_temp, ac.mode, t.measured_at
           FROM room r
           LEFT JOIN (device s JOIN device_model sm
                        ON sm.model_id = s.model_id AND sm.device_type = 'sensor')
                  ON s.home_id = r.home_id AND s.room_no = r.room_no
           LEFT JOIN LATERAL (
               SELECT value, measured_at FROM measurement
               WHERE device_id = s.device_id AND metric = 'temperature'
               ORDER BY measured_at DESC LIMIT 1) t ON TRUE
           LEFT JOIN LATERAL (
               SELECT value FROM measurement
               WHERE device_id = s.device_id AND metric = 'occupancy'
               ORDER BY measured_at DESC LIMIT 1) o ON TRUE
           LEFT JOIN (device a JOIN air_conditioner ac ON ac.device_id = a.device_id)
                  ON a.home_id = r.home_id AND a.room_no = r.room_no
           WHERE r.home_id = ?
           ORDER BY r.room_no""",
        (home_id,),
    )
 
    # Day numbers used in comfort_schedule.day_of_week (1 = Monday ... 7 = Sunday)
DAY_NAMES = {1: "Monday", 2: "Tuesday", 3: "Wednesday", 4: "Thursday",
             5: "Friday", 6: "Saturday", 7: "Sunday"}
 
 
def list_schedules(device_id):
    """Weekly comfort schedule of one air conditioner, ordered by day and time."""
    return db.query(
        "customer",
        """SELECT schedule_id, day_of_week, start_time, mode, target_temp,
                  CASE WHEN is_active THEN 'On' ELSE 'Off' END AS status
           FROM comfort_schedule
           WHERE device_id = ?
           ORDER BY day_of_week, start_time""",
        (device_id,),
    )
 
 
def add_schedules(user_id, device_id, days, start_time, mode, target_temp, steps):
    """TRANSACTION: add the same program for several days in one go.
 
    BEGIN -> INSERT comfort_schedule (one row per day) -> COMMIT
    If one day already has a program at that time, UNIQUE (device_id, day_of_week,
    start_time) is broken and every row of this call is rolled back.
    'steps' is filled while running, so the screen can show it even after an error.
    """
    steps.append("BEGIN")
    try:
        with db.transaction("customer") as cur:
            # Only the owner or a member of the home may add a program.
            cur.execute(
                f"SELECT 1 FROM air_conditioner WHERE device_id = ? AND {_CAN_CONTROL}",
                (device_id, user_id),
            )
            if cur.fetchone() is None:
                raise PermissionError("You cannot change this device. Guests can only view devices.")
            for day in days:
                steps.append(f"INSERT INTO comfort_schedule  ({DAY_NAMES[day]} {start_time:%H:%M})")
                cur.execute(
                    "INSERT INTO comfort_schedule (device_id, day_of_week, start_time, mode, target_temp) "
                    "VALUES (?, ?, CAST(? AS TIME), ?, ?)",
                    (device_id, day, start_time.strftime("%H:%M"), mode, target_temp),
                )
    except Exception:
        steps.append("ERROR -> ROLLBACK (no row was saved)")
        raise
    steps.append("COMMIT")
 
 
def set_schedule_active(user_id, schedule_id, active):
    """Turn one program on or off. Returns False when the user may not change it."""
    return db.execute(
        "customer",
        f"UPDATE comfort_schedule SET is_active = ? WHERE schedule_id = ? AND {_CAN_CONTROL}",
        (active, schedule_id, user_id),
    ) > 0
 
 
def delete_schedule(user_id, schedule_id):
    """Delete one program. Returns False when the user may not change it."""
    return db.execute(
        "customer",
        f"DELETE FROM comfort_schedule WHERE schedule_id = ? AND {_CAN_CONTROL}",
        (schedule_id, user_id),
    ) > 0
 
def update_schedule(user_id, schedule_id, mode, target_temp):
    """Change the mode and the target temperature of one program.
 
    Returns False when the user may not change it. A target outside 16-30
    breaks the CHECK constraint and raises a database error.
    """
    return db.execute(
        "customer",
        f"UPDATE comfort_schedule SET mode = ?, target_temp = ? WHERE schedule_id = ? AND {_CAN_CONTROL}",
        (mode, target_temp, schedule_id, user_id),
    ) > 0
 
def list_devices(home_id):
    """All devices of a home (air conditioners, sensors, panels, batteries)."""
    return db.query(
        "customer",
        """SELECT device_id, device_type, COALESCE(room_name, '-') AS room_name, brand, model_name, serial_no, status
           FROM v_device_overview
           WHERE home_id = ?
           ORDER BY device_type, room_no""",
        (home_id,),
    )
 
 
def list_fault_reports(home_id):
    """Fault reports of the devices of a home, newest first."""
    return db.query(
        "customer",
        """SELECT fr.report_id, fr.opened_at, v.device_type, COALESCE(v.room_name, '-') AS room_name,
                  v.brand || ' ' || v.model_name AS device,
                  fr.description, fr.status, fr.resolved_at,
                  u.first_name || ' ' || u.last_name AS reported_by
           FROM fault_report fr
           JOIN v_device_overview v ON v.device_id = fr.device_id
           JOIN app_user u ON u.user_id = fr.user_id
           WHERE v.home_id = ?
           ORDER BY fr.opened_at DESC""",
        (home_id,),
    )
 
 
def report_fault(user_id, device_id, description, steps):
    """TRANSACTION: open a fault report and mark the device as faulty.
 
    BEGIN -> INSERT fault_report -> UPDATE device (status = 'faulty') -> COMMIT
    Both changes are saved together or not at all: there is never a report
    for an 'active' device, or a 'faulty' device without a report.
    'steps' is filled while running, so the screen can show it even after an error.
    """
    steps.append("BEGIN")
    try:
        with db.transaction("customer") as cur:
            # Business rule: one unresolved report per device is enough.
            cur.execute(
                "SELECT count(*) FROM fault_report WHERE device_id = ? AND status <> 'resolved'",
                (device_id,),
            )
            if cur.fetchone()[0] > 0:
                raise ValueError("This device already has an open fault report.")
 
            cur.execute(
                "INSERT INTO fault_report (device_id, user_id, description) VALUES (?, ?, ?)",
                (device_id, user_id, description),
            )
            steps.append("INSERT INTO fault_report  (status = open)")
 
            cur.execute(
                f"UPDATE device SET status = 'faulty' WHERE device_id = ? AND {_CAN_CONTROL}",
                (device_id, user_id),
            )
            steps.append(f"UPDATE device SET status = 'faulty'  -> {cur.rowcount} row")
            if cur.rowcount == 0:
                raise PermissionError("Only the owner or a member of the home can report a fault.")
    except Exception:
        steps.append("ERROR -> ROLLBACK (nothing was saved)")
        raise
    steps.append("COMMIT")