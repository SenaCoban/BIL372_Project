"""Login helpers: password hashing and user verification."""
import hashlib
import secrets

import db


def hash_password(password, salt):
    """Return the stored form of a password: sha256$<salt>$<hex digest>."""
    digest = hashlib.sha256((salt + password).encode("utf-8")).hexdigest()
    return f"sha256${salt}${digest}"


def check_password(password, stored):
    """Compare a typed password with the stored hash."""
    try:
        _, salt, _ = stored.split("$")
    except ValueError:
        return False
    return secrets.compare_digest(hash_password(password, salt), stored)


def login(email, password):
    """Return the user as a dict if email and password are correct, otherwise None."""
    df = db.query(
        "customer",
        "SELECT user_id, first_name, last_name, email, password_hash, account_type "
        "FROM app_user WHERE email = ?",
        (email.strip().lower(),),
    )
    if df.empty:
        return None
    row = df.iloc[0]
    if not check_password(password, row["password_hash"]):
        return None
    return {
        "user_id": int(row["user_id"]),
        "name": f"{row['first_name']} {row['last_name']}",
        "email": row["email"],
        "account_type": row["account_type"],
    }