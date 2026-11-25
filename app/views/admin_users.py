"""User Management screen (Sena, admin): find a user, see their homes and orders."""
import streamlit as st

from common import as_text, page_header
from services import user_store

page_header("User Management")

term = st.text_input("Search users", placeholder="Name or email")
users = user_store.search_users(term)
if users.empty:
    st.info("No users found.")
    st.stop()

if len(users) == 100:
    st.caption("Showing the first 100 matches. Type more of the name or email to narrow the search.")
st.dataframe(
    as_text(users, {"registered_at": "{:%Y-%m-%d}"}).rename(columns={
        "user_id": "ID", "name": "Name", "email": "Email", "phone": "Phone",
        "account_type": "Account", "registered_at": "Registered",
    }),
    hide_index=True,
    width="stretch",
)

labels = {int(r["user_id"]): f"{r['name']} · {r['email']}" for _, r in users.iterrows()}
user_id = st.selectbox("User", list(labels), format_func=lambda i: labels[i])

st.subheader("Homes")
homes = user_store.list_user_homes(user_id)
if homes.empty:
    st.info("This user is not a member of any home.")
else:
    st.dataframe(
        as_text(homes, {"area_m2": "{} m²", "monthly_budget_try": "{:,.2f} TL"}).rename(columns={
            "home_id": "Home", "location": "Location", "member_role": "Role",
            "area_m2": "Area", "monthly_budget_try": "Monthly budget", "devices": "Devices",
        }),
        hide_index=True,
        width="stretch",
    )

st.subheader("Orders")
orders = user_store.list_orders(user_id, "admin")
if orders.empty:
    st.info("This user has not placed any orders.")
else:
    st.dataframe(
        as_text(orders, {
            "ordered_at": "{:%Y-%m-%d %H:%M}",
            "unit_price": "{:,.2f} TL",
            "total": "{:,.2f} TL",
        }).rename(columns={
            "order_id": "Order", "ordered_at": "Time", "brand": "Brand", "model_name": "Model",
            "quantity": "Qty", "unit_price": "Unit price", "total": "Total", "status": "Status",
        }),
        hide_index=True,
        width="stretch",
    )
