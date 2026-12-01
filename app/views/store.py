"""Store screen (Sena): product catalog, ordering, my orders, cancelling a pending order."""
import streamlit as st

from common import as_text, current_user, page_header, show_db_error, show_steps
from services import user_store

TYPE_NAMES = {"ac": "Air conditioner", "sensor": "Sensor", "panel": "Solar panel", "battery": "Battery"}

page_header("Store", "Order SmartAir devices")
user_id = current_user()["user_id"]

# Result of the last order or cancel, kept over the page refresh (see below)
result = st.session_state.pop("store_result", None)
if result:
    st.success(result["message"])
    show_steps(result["steps"])

# --- Catalog -----------------------------------------------------------------
st.subheader("Catalog")
# The box shows readable names; the database still gets the code value ('ac', 'sensor', ...)
type_filter = st.selectbox("Device type", ["All", *TYPE_NAMES],
                           format_func=lambda t: TYPE_NAMES.get(t, t))
models = user_store.list_models(None if type_filter == "All" else type_filter)
st.dataframe(
    as_text(models.drop(columns="model_id").assign(device_type=models["device_type"].map(TYPE_NAMES)),
            {"price": "{:,.2f} TL"}).rename(columns={
        "brand": "Brand", "model_name": "Model", "device_type": "Type",
        "price": "Price", "stock": "In stock",
    }),
    hide_index=True,
    width="stretch",
)

# --- Place an order ------------------------------------------------------------
if not models.empty:
    st.subheader("Place an order")
    labels = {
        int(r["model_id"]): f"{r['brand']} {r['model_name']} · {r['price']:,.2f} TL · stock {r['stock']}"
        for _, r in models.iterrows()
    }
    with st.form("place_order"):
        model_id = st.selectbox("Product", list(labels), format_func=lambda i: labels[i])
        quantity = st.number_input("Quantity", min_value=1, max_value=100, value=1, step=1)
        submitted = st.form_submit_button("Place order", type="primary")

    if submitted:
        steps = []
        try:
            message = user_store.place_order(user_id, model_id, int(quantity), steps)
            # Refresh the page so the catalog shows the new stock; the result is shown at the top
            st.session_state["store_result"] = {"message": message, "steps": steps}
            st.rerun()
        except Exception as e:
            show_db_error(e)
            show_steps(steps)

# --- My orders -----------------------------------------------------------------
st.subheader("My orders")
orders = user_store.list_orders(user_id)
if orders.empty:
    st.info("You have not placed any orders yet.")
    st.stop()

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

# --- Cancel a pending order ----------------------------------------------------
pending = orders[orders["status"] == "pending"]
if not pending.empty:
    st.subheader("Cancel a pending order")
    cancel_labels = {
        int(r["order_id"]): f"#{r['order_id']} · {r['brand']} {r['model_name']} x {r['quantity']}"
        for _, r in pending.iterrows()
    }
    with st.form("cancel_order"):
        order_id = st.selectbox("Order", list(cancel_labels), format_func=lambda i: cancel_labels[i])
        cancelled = st.form_submit_button("Cancel order")

    if cancelled:
        steps = []
        try:
            user_store.cancel_order("customer", order_id, steps, user_id=user_id)
            st.session_state["store_result"] = {"message": "Order cancelled. The items are back in stock.",
                                                "steps": steps}
            st.rerun()
        except Exception as e:
            show_db_error(e)
            show_steps(steps)