"""SQL for the Energy & Analytics module (Mert): energy, reports, planned outages, analytics."""
import time
from pathlib import Path

import pandas as pd

import db

QUERIES_FILE = Path(__file__).resolve().parents[2] / "sql" / "05_queries.sql"

BATTERY_MODES = ["self_consumption", "tariff", "backup"]

# A customer may change a battery only as 'owner' or 'member' of its home.
# Guests can only view. Used as an extra WHERE condition in the UPDATE.
_CAN_CONTROL = """device_id IN (
    SELECT d.device_id
    FROM device d
    JOIN home_member hm ON hm.home_id = d.home_id
    WHERE hm.user_id = ? AND hm.member_role IN ('owner', 'member'))"""


# ---------------------------------------------------------------------------
# Energy screen (customer)
# ---------------------------------------------------------------------------

def list_daily_energy(home_id, days):
    """Daily energy produced (panels) and consumed (air conditioners) for the last N days."""
    return db.query(
        "customer",
        """SELECT day, produced_kwh, consumed_kwh
           FROM v_home_daily_energy
           WHERE home_id = ?
             AND day > CURRENT_DATE - CAST(? AS integer)
           ORDER BY day""",
        (home_id, days),
    )


def get_battery(home_id):
    """The home's battery with its settings and latest charge level (empty if none)."""
    return db.query(
        "customer",
        """SELECT v.device_id, v.brand, v.model_name, v.status, v.capacity_kwh,
                  v.battery_mode, v.min_reserve_pct, lc.charge_pct, lc.measured_at
           FROM v_device_overview v
           LEFT JOIN LATERAL (
               SELECT ms.value AS charge_pct, ms.measured_at
               FROM measurement ms
               WHERE ms.device_id = v.device_id
                 AND ms.metric = 'charge_level'
               ORDER BY ms.measured_at DESC
               LIMIT 1
           ) lc ON TRUE
           WHERE v.home_id = ? AND v.device_type = 'battery'
           ORDER BY v.device_id""",
        (home_id,),
    )


def set_battery_mode(user_id, device_id, battery_mode, min_reserve_pct):
    """TRANSACTION: change the battery mode and reserve, and log the commands.

    BEGIN -> UPDATE battery -> INSERT command (set_battery_mode, set_reserve) -> COMMIT
    A reserve outside 0-100 breaks the CHECK constraint, so everything is
    rolled back and nothing is written to the command log either.
    Returns the steps for the demo screen.
    """
    steps = ["BEGIN"]
    with db.transaction("customer") as cur:
        cur.execute(
            f"UPDATE battery SET battery_mode = ?, min_reserve_pct = ? "
            f"WHERE device_id = ? AND {_CAN_CONTROL}",
            (battery_mode, min_reserve_pct, device_id, user_id),
        )
        if cur.rowcount == 0:
            raise PermissionError("You cannot change this battery. Guests can only view devices.")
        steps.append(f"UPDATE battery  -> {cur.rowcount} row")
        for command_type, value in (("set_battery_mode", battery_mode),
                                    ("set_reserve", str(min_reserve_pct))):
            cur.execute(
                "INSERT INTO command (device_id, user_id, command_type, new_value, source) "
                "VALUES (?, ?, ?, ?, 'user')",
                (device_id, user_id, command_type, value),
            )
            steps.append(f"INSERT INTO command  ({command_type} = {value})")
    steps.append("COMMIT")
    return steps


def list_home_outages(home_id, days=7):
    """Planned outages in the home's district in the next N days, with battery backup hours.

    backup_hours = (latest charge - minimum reserve) / 100 * capacity
                   / average hourly AC consumption of the last 7 days
    (Q4 of 05_queries.sql for one home; the average uses the hours when an AC was running.)
    Battery columns are empty when the home has no active battery.
    """
    return db.query(
        "customer",
        """WITH bat AS (
               SELECT b.capacity_kwh, b.min_reserve_pct, lc.charge_pct
               FROM device d
               JOIN battery b ON b.device_id = d.device_id
               CROSS JOIN LATERAL (
                   SELECT ms.value AS charge_pct
                   FROM measurement ms
                   WHERE ms.device_id = b.device_id AND ms.metric = 'charge_level'
                   ORDER BY ms.measured_at DESC
                   LIMIT 1
               ) lc
               WHERE d.home_id = ? AND d.status = 'active'
               ORDER BY d.device_id
               LIMIT 1
           ),
           load AS (
               SELECT AVG(hourly.kwh) AS avg_ac_kwh_per_hour
               FROM (
                   SELECT ms.measured_at, SUM(ms.value) AS kwh
                   FROM measurement ms
                   JOIN device d ON d.device_id = ms.device_id
                   WHERE d.home_id = ?
                     AND ms.metric = 'energy_consumed'
                     AND ms.measured_at >= now() - INTERVAL '7 days'
                   GROUP BY ms.measured_at
                   HAVING SUM(ms.value) > 0
               ) hourly
           )
           SELECT o.starts_at, o.ends_at,
                  EXTRACT(EPOCH FROM o.ends_at - o.starts_at) / 3600 AS outage_hours,
                  bat.charge_pct,
                  bat.capacity_kwh * GREATEST(bat.charge_pct - bat.min_reserve_pct, 0) / 100
                      AS usable_kwh,
                  load.avg_ac_kwh_per_hour,
                  bat.capacity_kwh * GREATEST(bat.charge_pct - bat.min_reserve_pct, 0) / 100
                      / NULLIF(load.avg_ac_kwh_per_hour, 0) AS backup_hours
           FROM planned_outage o
           JOIN home h ON h.district_id = o.district_id
           LEFT JOIN bat ON TRUE
           CROSS JOIN load
           WHERE h.home_id = ?
             AND o.starts_at BETWEEN now() AND now() + make_interval(days => CAST(? AS integer))
           ORDER BY o.starts_at""",
        (home_id, home_id, home_id, days),
    )


# ---------------------------------------------------------------------------
# Reports screen (customer)
# ---------------------------------------------------------------------------

def get_monthly_summary(home_id):
    """This month and last month: AC consumption and solar production (kWh).

    Also returns the calendar facts the budget forecast needs:
    days passed in this month (fractional) and the number of days in the month.
    """
    return db.query(
        "customer",
        """WITH months AS (
               SELECT date_trunc('month', now())                      AS this_month,
                      date_trunc('month', now()) - INTERVAL '1 month' AS last_month
           )
           SELECT
               COALESCE(SUM(ms.value) FILTER (WHERE ms.metric = 'energy_consumed'
                                               AND ms.measured_at >= m.this_month), 0) AS consumed_this,
               COALESCE(SUM(ms.value) FILTER (WHERE ms.metric = 'energy_produced'
                                               AND ms.measured_at >= m.this_month), 0) AS produced_this,
               COALESCE(SUM(ms.value) FILTER (WHERE ms.metric = 'energy_consumed'
                                               AND ms.measured_at <  m.this_month), 0) AS consumed_last,
               COALESCE(SUM(ms.value) FILTER (WHERE ms.metric = 'energy_produced'
                                               AND ms.measured_at <  m.this_month), 0) AS produced_last,
               EXTRACT(EPOCH FROM now() - m.this_month) / 86400                       AS days_passed,
               EXTRACT(DAY FROM m.this_month + INTERVAL '1 month' - INTERVAL '1 day') AS days_in_month
           FROM months m
           LEFT JOIN device d       ON d.home_id = ?
           LEFT JOIN measurement ms ON ms.device_id = d.device_id
                                   AND ms.metric IN ('energy_consumed', 'energy_produced')
                                   AND ms.measured_at >= m.last_month
           GROUP BY m.this_month""",
        (home_id,),
    )


def update_budget(user_id, home_id, budget_try):
    """Set the home's monthly budget. Only the owner of the home may do this."""
    count = db.execute(
        "customer",
        """UPDATE home SET monthly_budget_try = ?
           WHERE home_id = ?
             AND home_id IN (SELECT home_id FROM home_member
                             WHERE user_id = ? AND member_role = 'owner')""",
        (budget_try, home_id, user_id),
    )
    if count == 0:
        raise PermissionError("Only the owner of the home can set the budget.")
    return count


# ---------------------------------------------------------------------------
# Planned Outages screen (admin)
# ---------------------------------------------------------------------------

def list_cities():
    """Cities that have districts in the system."""
    return db.query("admin", "SELECT DISTINCT city FROM district ORDER BY city")


def list_districts(city):
    """Districts of one city."""
    return db.query(
        "admin",
        "SELECT district_id, name FROM district WHERE city = ? ORDER BY name",
        (city,),
    )


def create_outage(district_id, starts_at, ends_at):
    """Add a planned outage. An end before the start breaks the CHECK constraint."""
    try:
        return db.execute(
            "admin",
            "INSERT INTO planned_outage (district_id, starts_at, ends_at) VALUES (?, ?, ?)",
            (district_id, starts_at, ends_at),
        )
    except Exception as e:
        if "planned_outage_check" in str(e):
            raise ValueError(
                "The end time must be after the start time "
                "(CHECK constraint planned_outage_check). Nothing was saved."
            ) from e
        raise


def list_upcoming_outages():
    """Outages that have not ended yet, with the number of homes in the district."""
    return db.query(
        "admin",
        """SELECT o.outage_id, d.city, d.name AS district, o.starts_at, o.ends_at,
                  (SELECT COUNT(*) FROM home h WHERE h.district_id = o.district_id) AS homes
           FROM planned_outage o
           JOIN district d ON d.district_id = o.district_id
           WHERE o.ends_at >= now()
           ORDER BY o.starts_at""",
    )


def delete_outage(outage_id):
    """Delete one planned outage."""
    return db.execute("admin", "DELETE FROM planned_outage WHERE outage_id = ?", (outage_id,))


# ---------------------------------------------------------------------------
# Analytics screen (analyst / admin)
# ---------------------------------------------------------------------------

def list_analytical_queries():
    """Split sql/05_queries.sql at its '-- name:' lines.

    Returns a list of {"name", "description", "sql"}. The description is the
    comment block right under the name line; trailing comments of a block
    (the header of the next query) are not part of the SQL.
    """
    queries = []
    current = None
    for line in QUERIES_FILE.read_text(encoding="utf-8").splitlines():
        if line.startswith("-- name:"):
            current = {"name": line[len("-- name:"):].strip(), "description": [], "lines": []}
            queries.append(current)
        elif current is not None:
            if not current["lines"] and line.startswith("--"):
                current["description"].append(line.lstrip("-").strip())
            else:
                current["lines"].append(line)
    result = []
    for q in queries:
        lines = q["lines"]
        while lines and (not lines[-1].strip() or lines[-1].lstrip().startswith("--")):
            lines.pop()
        sql = "\n".join(lines).strip().rstrip(";")
        result.append({"name": q["name"], "description": " ".join(q["description"]), "sql": sql})
    return result


def _clean(sql):
    """Remove spaces and the trailing semicolon of a typed statement."""
    return sql.strip().rstrip(";").strip()


def run_query(role, sql):
    """Run a SELECT with the given role. Returns (DataFrame, seconds)."""
    start = time.perf_counter()
    df = db.query(role, _clean(sql))
    return df, time.perf_counter() - start


def explain_analyze(role, sql):
    """EXPLAIN ANALYZE of a statement. Returns the plan as text.

    EXPLAIN ANALYZE really runs the statement; db.query always ends with a
    rollback, so a statement that changes data leaves nothing behind.
    """
    df = db.query(role, "EXPLAIN ANALYZE " + _clean(sql))
    return "\n".join(df.iloc[:, 0].astype(str))


def run_console(role, sql):
    """SQL console: run any single statement with the given role.

    The text is typed by the teacher, so it is run as it is (no parameters).
    A SELECT returns its rows; other statements are committed and return the
    number of affected rows. The role's privileges decide what is allowed.
    Returns {"rows": DataFrame or None, "rowcount": int, "seconds": float}.
    """
    start = time.perf_counter()
    with db.transaction(role) as cur:
        cur.execute(_clean(sql))
        if cur.description is not None:
            columns = [col[0] for col in cur.description]
            rows = pd.DataFrame([tuple(r) for r in cur.fetchall()], columns=columns)
            count = len(rows)
        else:
            rows, count = None, cur.rowcount
    return {"rows": rows, "rowcount": count, "seconds": time.perf_counter() - start}


def list_indexes():
    """Indexes added in sql/02_indexes.sql (names starting with idx_)."""
    return db.query(
        "admin",
        r"""SELECT indexname AS index_name, tablename AS table_name,
                  pg_size_pretty(pg_relation_size(format('%I', indexname)::regclass)) AS size,
                  indexdef AS definition
           FROM pg_indexes
           WHERE schemaname = 'public' AND indexname LIKE 'idx\_%'
           ORDER BY tablename, indexname""",
    )
