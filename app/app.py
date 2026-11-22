"""SmartAir entry point: login screen and role-based menus."""
import streamlit as st

import auth
import db

st.set_page_config(page_title="SmartAir", layout="wide")


def show_login():
    st.title("SmartAir")
    st.caption("Smart home climate and energy management")
    with st.form("login"):
        email = st.text_input("Email")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Sign in")
    if submitted:
        try:
            user = auth.login(email, password)
        except Exception as e:
            st.error("Could not connect to the database: " + db.error_text(e))
            return
        if user is None:
            st.error("Wrong email or password.")
        else:
            st.session_state["user"] = user
            st.rerun()


def sign_out():
    st.session_state.clear()
    st.rerun()


CUSTOMER_MENU = {
    "My home": [
        st.Page("views/home.py", title="Home", icon=":material/home:", default=True),
        st.Page("views/control.py", title="Device Control", icon=":material/thermostat:"),
        st.Page("views/schedules.py", title="Comfort Schedules", icon=":material/schedule:"),
        st.Page("views/energy.py", title="Energy", icon=":material/bolt:"),
        st.Page("views/reports.py", title="Reports", icon=":material/bar_chart:"),
    ],
    "Services": [
        st.Page("views/store.py", title="Store", icon=":material/shopping_cart:"),
        st.Page("views/faults.py", title="Fault Reports", icon=":material/build:"),
        st.Page("views/account.py", title="Account", icon=":material/person:"),
    ],
}

ADMIN_MENU = {
    "Management": [
        st.Page("views/admin_users.py", title="User Management", icon=":material/group:", default=True),
        st.Page("views/admin_products.py", title="Products & Stock", icon=":material/inventory_2:"),
        st.Page("views/admin_faults.py", title="Fault Management", icon=":material/build:"),
        st.Page("views/admin_outages.py", title="Planned Outages", icon=":material/power_off:"),
        st.Page("views/admin_analysis.py", title="Analytics", icon=":material/analytics:"),
    ],
}

user = st.session_state.get("user")

if user is None:
    page = st.navigation([st.Page(show_login, title="Sign in", icon=":material/login:")])
else:
    menu = ADMIN_MENU if user["account_type"] == "admin" else CUSTOMER_MENU
    menu = {**menu, "Session": [st.Page(sign_out, title="Sign out", icon=":material/logout:")]}
    page = st.navigation(menu)
    st.sidebar.markdown(f"**{user['name']}**  \n{user['email']}")

page.run()