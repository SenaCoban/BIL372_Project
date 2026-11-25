"""SQL for Store, Account, User Management, Products & Stock and Fault Management (Sena).

Screens never write SQL: they call the functions of this file.
Functions that change several rows take a 'steps' list and fill it while they run,
so the screen can show the transaction (BEGIN ... COMMIT / ROLLBACK) even after an error.
"""
import db

ROLES = ("owner", "member", "guest")
FAULT_STATUSES = ("open", "in_progress", "resolved")


# ============================================================ Store (customer)

def list_models(device_type=None, role="customer"):
    """Device catalog. device_type = 'ac', 'sensor', 'panel', 'battery' or None for all."""
    sql = "SELECT model_id, brand, model_name, device_type, price, stock FROM device_model"
    params = ()
    if device_type:
        sql += " WHERE device_type = ?"
        params = (device_type,)
    return db.query(role, sql + " ORDER BY device_type, brand, model_name", params)


def place_order(user_id, model_id, quantity, steps):
    """TRANSACTION: order a product.

    BEGIN -> SELECT stock FOR UPDATE -> check stock -> UPDATE stock -> INSERT purchase_order -> COMMIT
    The row lock keeps two customers from buying the last item at the same time.
    Not enough stock raises an error and everything is rolled back.
    Returns a message for the screen.
    """
    steps.append("BEGIN")
    try:
        with db.transaction("customer") as cur:
            cur.execute(
                "SELECT brand, model_name, price, stock FROM device_model "
                "WHERE model_id = ? FOR UPDATE",
                (model_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise ValueError("This product does not exist.")
            brand, model_name, price, stock = row
            steps.append(f"SELECT stock FOR UPDATE  (stock = {stock})")
            if stock < quantity:
                raise ValueError(f"Not enough stock: only {stock} left of {brand} {model_name}.")

            cur.execute(
                "UPDATE device_model SET stock = stock - ? WHERE model_id = ?",
                (quantity, model_id),
            )
            steps.append(f"UPDATE device_model SET stock = stock - {quantity}  -> {cur.rowcount} row")

            cur.execute(
                "INSERT INTO purchase_order (user_id, model_id, quantity, unit_price) "
                "VALUES (?, ?, ?, ?)",
                (user_id, model_id, quantity, price),
            )
            steps.append("INSERT INTO purchase_order  (status = pending)")
    except Exception:
        steps.append("ERROR -> ROLLBACK (nothing was saved)")
        raise
    steps.append("COMMIT")
    return f"Order placed: {quantity} x {brand} {model_name}, total {price * quantity:,.2f} TL."


def list_orders(user_id, role="customer"):
    """Orders of one user with the product name and the total, newest first."""
    return db.query(
        role,
        """SELECT o.order_id, o.ordered_at, m.brand, m.model_name, o.quantity,
                  o.unit_price, o.quantity * o.unit_price AS total, o.status
           FROM purchase_order o
           JOIN device_model m ON m.model_id = o.model_id
           WHERE o.user_id = ?
           ORDER BY o.ordered_at DESC, o.order_id DESC""",
        (user_id,),
    )


def cancel_order(role, order_id, steps, user_id=None):
    """TRANSACTION: cancel a pending order and put its items back into stock.

    BEGIN -> SELECT order FOR UPDATE -> UPDATE purchase_order (cancelled) -> UPDATE stock (+quantity) -> COMMIT
    A customer passes user_id and can only cancel their own order; an admin leaves it out.
    """
    steps.append("BEGIN")
    try:
        with db.transaction(role) as cur:
            cur.execute(
                "SELECT user_id, model_id, quantity, status FROM purchase_order "
                "WHERE order_id = ? FOR UPDATE",
                (order_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise ValueError("Order not found.")
            owner_id, model_id, quantity, status = row
            if user_id is not None and owner_id != user_id:
                raise PermissionError("You can only cancel your own orders.")
            if status != "pending":
                raise ValueError(f"Only pending orders can be cancelled. This order is {status}.")
            steps.append(f"SELECT order FOR UPDATE  (status = {status})")

            cur.execute(
                "UPDATE purchase_order SET status = 'cancelled' WHERE order_id = ?",
                (order_id,),
            )
            steps.append(f"UPDATE purchase_order SET status = 'cancelled'  -> {cur.rowcount} row")

            cur.execute(
                "UPDATE device_model SET stock = stock + ? WHERE model_id = ?",
                (quantity, model_id),
            )
            steps.append(f"UPDATE device_model SET stock = stock + {quantity}  -> {cur.rowcount} row")
    except Exception:
        steps.append("ERROR -> ROLLBACK (nothing was saved)")
        raise
    steps.append("COMMIT")


# ========================================================== Account (customer)

def get_profile(user_id):
    """Name, email and phone of one user. Returns one row (a pandas Series)."""
    df = db.query(
        "customer",
        "SELECT first_name, last_name, email, phone FROM app_user WHERE user_id = ?",
        (user_id,),
    )
    return df.iloc[0]


def update_profile(user_id, first_name, last_name, phone):
    """Save the profile of the logged-in user. An empty phone is stored as NULL."""
    first_name, last_name, phone = first_name.strip(), last_name.strip(), phone.strip()
    if not first_name or not last_name:
        raise ValueError("First name and last name cannot be empty.")
    db.execute(
        "customer",
        "UPDATE app_user SET first_name = ?, last_name = ?, phone = ? WHERE user_id = ?",
        (first_name, last_name, phone or None, user_id),
    )


def list_members(home_id):
    """Members of a home, owners first."""
    return db.query(
        "customer",
        """SELECT u.user_id, u.first_name || ' ' || u.last_name AS name, u.email, hm.member_role
           FROM home_member hm
           JOIN app_user u ON u.user_id = hm.user_id
           WHERE hm.home_id = ?
           ORDER BY CASE hm.member_role WHEN 'owner' THEN 1 WHEN 'member' THEN 2 ELSE 3 END,
                    u.first_name, u.last_name""",
        (home_id,),
    )


def _lock_members(cur, home_id):
    """Lock the member rows of a home. Returns {user_id: role}."""
    cur.execute(
        "SELECT user_id, member_role FROM home_member WHERE home_id = ? FOR UPDATE",
        (home_id,),
    )
    return {int(user_id): role for user_id, role in cur.fetchall()}


def _require_owner(roles, actor_id):
    if roles.get(actor_id) != "owner":
        raise PermissionError("Only an owner of the home can manage its members.")


def _require_one_owner(cur, home_id, steps):
    """A home must always keep at least one owner. Raising here rolls the change back."""
    cur.execute(
        "SELECT count(*) FROM home_member WHERE home_id = ? AND member_role = 'owner'",
        (home_id,),
    )
    owners = cur.fetchone()[0]
    steps.append(f"CHECK owners left  -> {owners}")
    if owners == 0:
        raise ValueError("A home must keep at least one owner.")


def add_member(actor_id, home_id, email, role, steps):
    """TRANSACTION: add a user to a home (owners only).

    BEGIN -> lock members -> find user by email -> INSERT home_member -> COMMIT
    """
    steps.append("BEGIN")
    try:
        with db.transaction("customer") as cur:
            roles = _lock_members(cur, home_id)
            steps.append(f"SELECT home_member FOR UPDATE  ({len(roles)} members)")
            _require_owner(roles, actor_id)

            cur.execute(
                "SELECT user_id, account_type FROM app_user WHERE lower(email) = ?",
                (email.strip().lower(),),
            )
            row = cur.fetchone()
            if row is None:
                raise ValueError("There is no user with this email address.")
            new_id, account_type = int(row[0]), row[1]
            if account_type != "customer":
                raise ValueError("Staff accounts cannot be added to a home.")
            if new_id in roles:
                raise ValueError("This user is already a member of the home.")

            cur.execute(
                "INSERT INTO home_member (user_id, home_id, member_role) VALUES (?, ?, ?)",
                (new_id, home_id, role),
            )
            steps.append(f"INSERT INTO home_member  (role = {role})")
    except Exception:
        steps.append("ERROR -> ROLLBACK (nothing was saved)")
        raise
    steps.append("COMMIT")


def change_member_role(actor_id, home_id, member_id, new_role, steps):
    """TRANSACTION: change the role of a member (owners only).

    BEGIN -> lock members -> UPDATE home_member -> check that an owner is left -> COMMIT
    """
    steps.append("BEGIN")
    try:
        with db.transaction("customer") as cur:
            roles = _lock_members(cur, home_id)
            steps.append(f"SELECT home_member FOR UPDATE  ({len(roles)} members)")
            _require_owner(roles, actor_id)
            if member_id not in roles:
                raise ValueError("This user is not a member of the home.")

            cur.execute(
                "UPDATE home_member SET member_role = ? WHERE home_id = ? AND user_id = ?",
                (new_role, home_id, member_id),
            )
            steps.append(f"UPDATE home_member SET member_role = '{new_role}'  -> {cur.rowcount} row")
            _require_one_owner(cur, home_id, steps)
    except Exception:
        steps.append("ERROR -> ROLLBACK (nothing was saved)")
        raise
    steps.append("COMMIT")


def remove_member(actor_id, home_id, member_id, steps):
    """TRANSACTION: remove a member from a home (owners only).

    BEGIN -> lock members -> DELETE home_member -> check that an owner is left -> COMMIT
    """
    steps.append("BEGIN")
    try:
        with db.transaction("customer") as cur:
            roles = _lock_members(cur, home_id)
            steps.append(f"SELECT home_member FOR UPDATE  ({len(roles)} members)")
            _require_owner(roles, actor_id)
            if member_id not in roles:
                raise ValueError("This user is not a member of the home.")

            cur.execute(
                "DELETE FROM home_member WHERE home_id = ? AND user_id = ?",
                (home_id, member_id),
            )
            steps.append(f"DELETE FROM home_member  -> {cur.rowcount} row")
            _require_one_owner(cur, home_id, steps)
    except Exception:
        steps.append("ERROR -> ROLLBACK (nothing was saved)")
        raise
    steps.append("COMMIT")


# ====================================================== User Management (admin)

def search_users(term):
    """Users whose name or email contains the text (all users, first 100, when empty)."""
    pattern = f"%{term.strip()}%"
    return db.query(
        "admin",
        """SELECT user_id, first_name || ' ' || last_name AS name, email, phone,
                  account_type, registered_at
           FROM app_user
           WHERE first_name ILIKE ? OR last_name ILIKE ? OR email ILIKE ?
                 OR (first_name || ' ' || last_name) ILIKE ?
           ORDER BY user_id
           LIMIT 100""",
        (pattern, pattern, pattern, pattern),
    )


def list_user_homes(user_id):
    """Homes of one user with the role and the number of devices."""
    return db.query(
        "admin",
        """SELECT h.home_id, d.name || ', ' || d.city AS location, hm.member_role,
                  h.area_m2, h.monthly_budget_try,
                  (SELECT count(*) FROM device dv WHERE dv.home_id = h.home_id) AS devices
           FROM home_member hm
           JOIN home h     ON h.home_id = hm.home_id
           JOIN district d ON d.district_id = h.district_id
           WHERE hm.user_id = ?
           ORDER BY h.home_id""",
        (user_id,),
    )


# ====================================================== Products & Stock (admin)

def add_model(brand, model_name, device_type, price, stock):
    """Add a product to the catalog."""
    brand, model_name = brand.strip(), model_name.strip()
    if not brand or not model_name:
        raise ValueError("Brand and model name cannot be empty.")
    with db.transaction("admin") as cur:
        cur.execute(
            "SELECT 1 FROM device_model WHERE lower(brand) = lower(?) AND lower(model_name) = lower(?)",
            (brand, model_name),
        )
        if cur.fetchone() is not None:
            raise ValueError("This model is already in the catalog.")
        cur.execute(
            "INSERT INTO device_model (brand, model_name, device_type, price, stock) "
            "VALUES (?, ?, ?, ?, ?)",
            (brand, model_name, device_type, round(price, 2), stock),
        )


def update_model(model_id, price, stock):
    """Change the price and the stock of a product."""
    db.execute(
        "admin",
        "UPDATE device_model SET price = ?, stock = ? WHERE model_id = ?",
        (round(price, 2), stock, model_id),
    )


def list_pending_orders():
    """Orders waiting to be completed or cancelled, oldest first."""
    return db.query(
        "admin",
        """SELECT o.order_id, o.ordered_at, u.first_name || ' ' || u.last_name AS customer,
                  u.email, m.brand, m.model_name, o.quantity, o.unit_price,
                  o.quantity * o.unit_price AS total
           FROM purchase_order o
           JOIN app_user u     ON u.user_id  = o.user_id
           JOIN device_model m ON m.model_id = o.model_id
           WHERE o.status = 'pending'
           ORDER BY o.ordered_at, o.order_id""",
    )


def complete_order(order_id, steps):
    """TRANSACTION: mark a pending order as completed (the stock was already lowered at order time).

    BEGIN -> SELECT order FOR UPDATE -> UPDATE purchase_order (completed) -> COMMIT
    """
    steps.append("BEGIN")
    try:
        with db.transaction("admin") as cur:
            cur.execute(
                "SELECT status FROM purchase_order WHERE order_id = ? FOR UPDATE",
                (order_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise ValueError("Order not found.")
            if row[0] != "pending":
                raise ValueError(f"Only pending orders can be completed. This order is {row[0]}.")
            steps.append(f"SELECT order FOR UPDATE  (status = {row[0]})")

            cur.execute(
                "UPDATE purchase_order SET status = 'completed' WHERE order_id = ?",
                (order_id,),
            )
            steps.append(f"UPDATE purchase_order SET status = 'completed'  -> {cur.rowcount} row")
    except Exception:
        steps.append("ERROR -> ROLLBACK (nothing was saved)")
        raise
    steps.append("COMMIT")


# ======================================================= Fault Management (admin)

def list_open_faults():
    """Fault reports that are not resolved yet (view v_open_faults), oldest first."""
    return db.query(
        "admin",
        """SELECT report_id, opened_at, status, description, device_id, serial_no,
                  brand, model_name, district, city, reported_by
           FROM v_open_faults
           ORDER BY opened_at""",
    )


def set_fault_status(report_id, new_status, steps):
    """TRANSACTION: change the status of a fault report.

    'in_progress' / 'open':  BEGIN -> SELECT report FOR UPDATE -> UPDATE fault_report -> COMMIT
    'resolved': also sets resolved_at and puts the device back to 'active', both or neither:
                BEGIN -> UPDATE fault_report -> UPDATE device -> COMMIT
    """
    if new_status not in FAULT_STATUSES:
        raise ValueError("Unknown status.")
    steps.append("BEGIN")
    try:
        with db.transaction("admin") as cur:
            cur.execute(
                "SELECT device_id, status FROM fault_report WHERE report_id = ? FOR UPDATE",
                (report_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise ValueError("Fault report not found.")
            device_id, current = row
            if current == "resolved":
                raise ValueError("This fault report is already resolved.")
            if current == new_status:
                raise ValueError(f"The report is already '{current}'.")
            steps.append(f"SELECT report FOR UPDATE  (status = {current})")

            if new_status == "resolved":
                cur.execute(
                    "UPDATE fault_report SET status = 'resolved', resolved_at = now() "
                    "WHERE report_id = ?",
                    (report_id,),
                )
                steps.append(f"UPDATE fault_report SET status = 'resolved'  -> {cur.rowcount} row")
                cur.execute(
                    "UPDATE device SET status = 'active' WHERE device_id = ?",
                    (device_id,),
                )
                steps.append(f"UPDATE device SET status = 'active'  -> {cur.rowcount} row")
            else:
                cur.execute(
                    "UPDATE fault_report SET status = ? WHERE report_id = ?",
                    (new_status, report_id),
                )
                steps.append(f"UPDATE fault_report SET status = '{new_status}'  -> {cur.rowcount} row")
    except Exception:
        steps.append("ERROR -> ROLLBACK (nothing was saved)")
        raise
    steps.append("COMMIT")
