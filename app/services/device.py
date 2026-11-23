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