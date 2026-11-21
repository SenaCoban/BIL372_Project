"""SmartAir entry point: login screen and (later) role-based menus."""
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


user = st.session_state.get("user")

if user is None:
    show_login()
else:
    st.title(f"Welcome, {user['name']}")
    st.write("Account type:", user["account_type"])
    if st.button("Sign out"):
        st.session_state.clear()
        st.rerun()