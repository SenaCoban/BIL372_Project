"""Products & Stock screen (Sena, admin): catalog, new models, price/stock, pending orders."""
import streamlit as st

from common import as_text, page_header, show_db_error, show_steps
from services import user_store

page_header("Products & Stock")

# Result of the last action, kept over the page refresh (see below)
result = st.session_state.pop("products_result", None)
if result:
    st.success(result["message"])
    if result["steps"]:
        show_steps(result["steps"])

# --- Catalog -----------------------------------------------------------------
st.subheader("Catalog")
models = user_store.list_models(role="admin")
st.dataframe(
    as_text(models, {"price": "{:,.2f} TL"}).rename(columns={
        "model_id": "ID", "brand": "Brand", "model_name": "Model", "device_type": "Type",
        "price": "Price", "stock": "In stock",
    }),
    hide_index=True,
    width="stretch",
)

# --- Add a model ---------------------------------------------------------------
st.subheader("Add a model")
with st.form("add_model"):
    col1, col2 = st.columns(2)
    brand = col1.text_input("Brand")
    model_name = col2.text_input("Model name")
    col3, col4, col5 = st.columns(3)
    device_type = col3.selectbox("Type", ["ac", "sensor", "panel", "battery"])
    price = col4.number_input("Price (TL)", min_value=0.0, value=1000.0, step=100.0)
    stock = col5.number_input("Stock", min_value=0, value=10, step=1)
    added = st.form_submit_button("Add model", type="primary")

if added:
    try:
        user_store.add_model(brand, model_name, device_type, price, int(stock))
        st.session_state["products_result"] = {"message": f"Model added: {brand.strip()} {model_name.strip()}.",
                                               "steps": None}
        st.rerun()
    except Exception as e:
        show_db_error(e)

# --- Update price and stock ----------------------------------------------------
st.subheader("Update price and stock")
labels = {int(r["model_id"]): f"{r['brand']} {r['model_name']}" for _, r in models.iterrows()}
model_id = st.selectbox("Model", list(labels), format_func=lambda i: labels[i])
current = models[models["model_id"] == model_id].iloc[0]
# The keys contain the model id, so the fields show the values of the selected model
with st.form("update_model"):
    col1, col2 = st.columns(2)
    new_price = col1.number_input("Price (TL)", min_value=0.0, value=float(current["price"]),
                                  step=100.0, key=f"price_{model_id}")
    new_stock = col2.number_input("Stock", min_value=0, value=int(current["stock"]),
                                  step=1, key=f"stock_{model_id}")
    updated = st.form_submit_button("Save", type="primary")

if updated:
    try:
        user_store.update_model(model_id, new_price, int(new_stock))
        st.session_state["products_result"] = {"message": f"Saved: {labels[model_id]}.", "steps": None}
        st.rerun()
    except Exception as e:
        show_db_error(e)

# --- Pending orders -------------------------------------------------------------
st.subheader("Pending orders")
pending = user_store.list_pending_orders()
if pending.empty:
    st.info("There are no pending orders.")
    st.stop()

st.dataframe(
    as_text(pending, {
        "ordered_at": "{:%Y-%m-%d %H:%M}",
        "unit_price": "{:,.2f} TL",
        "total": "{:,.2f} TL",
    }).rename(columns={
        "order_id": "Order", "ordered_at": "Time", "customer": "Customer", "email": "Email",
        "brand": "Brand", "model_name": "Model", "quantity": "Qty",
        "unit_price": "Unit price", "total": "Total",
    }),
    hide_index=True,
    width="stretch",
)

order_labels = {
    int(r["order_id"]): f"#{r['order_id']} · {r['customer']} · {r['brand']} {r['model_name']} x {r['quantity']}"
    for _, r in pending.iterrows()
}
with st.form("pending_orders"):
    order_id = st.selectbox("Order", list(order_labels), format_func=lambda i: order_labels[i])
    col1, col2, _ = st.columns([1, 1, 4])
    complete = col1.form_submit_button("Complete", type="primary")
    cancel = col2.form_submit_button("Cancel order")

if complete or cancel:
    steps = []
    try:
        if complete:
            user_store.complete_order(order_id, steps)
            message = "Order completed."
        else:
            user_store.cancel_order("admin", order_id, steps)
            message = "Order cancelled. The items are back in stock."
        st.session_state["products_result"] = {"message": message, "steps": steps}
        st.rerun()
    except Exception as e:
        show_db_error(e)
        show_steps(steps)
