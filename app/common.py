"""Shared helpers used by every screen."""
import pyodbc
import streamlit as st
import db
import pandas as pd

# Electricity price assumption used in all cost and budget calculations
TARIFF_TL_PER_KWH = 3.00


def current_user():
    """The logged-in user: {"user_id", "name", "email", "account_type"}."""
    return st.session_state["user"]


def page_header(title, subtitle=None):
    """Title at the top of every screen. Styled by the app theme."""
    st.title(title)
    if subtitle:
        st.caption(subtitle)


def show_db_error(error):
    """Show an error in a red box. Database errors mean the transaction was rolled back."""
    if isinstance(error, pyodbc.Error):
        st.error("Database error, changes were rolled back: " + db.error_text(error))
    else:
        st.error(str(error))


def show_steps(steps):
    """Show the steps of a transaction (BEGIN ... COMMIT) in a collapsed box, for the demo."""
    with st.expander("Transaction details"):
        st.code("\n".join(steps), language=None)


def pick_home():
    """Home selector in the sidebar. Returns the selected home of the logged-in user."""
    homes = db.query(
        "customer",
        """SELECT h.home_id, h.name, h.address, h.district_id, d.city, d.name AS district,
                  hm.member_role, h.monthly_budget_try
           FROM home_member hm
           JOIN home h     ON h.home_id = hm.home_id
           JOIN district d ON d.district_id = h.district_id
           WHERE hm.user_id = ?
           ORDER BY h.home_id""",
        (current_user()["user_id"],),
    )
    if homes.empty:
        st.info("You are not a member of any home yet.")
        st.stop()
    # Homes are shown by location. If two homes are in the same district, the address is added.
    places = [f"{r['district']}, {r['city']}" for _, r in homes.iterrows()]
    labels = [
        f"{place} · {homes.iloc[i]['address']}" if places.count(place) > 1 else place
        for i, place in enumerate(places)
    ]
    index = st.sidebar.selectbox(
        "Home", range(len(labels)), format_func=lambda i: labels[i], key="home_index"
    )
    return homes.iloc[index]

def as_text(df, formats):
    """Turn a table into text for display: format the values and show '–' in empty cells.

    formats: {column: format}, e.g. {"temperature": "{:.1f} °C"}. Other columns are shown as they are.
    """
    out = df.copy()
    for column in out.columns:
        fmt = formats.get(column, "{}")
        out[column] = ["–" if pd.isna(value) else fmt.format(value) for value in out[column]]
    return out