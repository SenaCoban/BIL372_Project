"""Planned Outages screen (Mert, admin): add, list and delete planned power outages."""
from datetime import date, datetime, time, timedelta

import streamlit as st

from common import page_header, show_db_error
from services import energy

page_header("Planned Outages", "Power outages announced by the distribution companies")

message = st.session_state.pop("outage_message", None)
if message:
    st.success(message)

# --- Add an outage -------------------------------------------------------------
st.subheader("Add an outage")
try:
    cities = energy.list_cities()["city"].tolist()
except Exception as e:
    show_db_error(e)
    st.stop()

col1, col2 = st.columns(2)
city = col1.selectbox("City", cities)
districts = energy.list_districts(city)
district_names = dict(zip(districts["district_id"].astype(int), districts["name"]))
district_id = col2.selectbox("District", list(district_names), format_func=lambda i: district_names[i])

with st.form("add_outage"):
    tomorrow = date.today() + timedelta(days=1)
    col1, col2, col3, col4 = st.columns(4)
    start_day = col1.date_input("Start date", value=tomorrow)
    start_time = col2.time_input("Start time", value=time(10, 0))
    end_day = col3.date_input("End date", value=tomorrow)
    end_time = col4.time_input("End time", value=time(14, 0))
    submitted = st.form_submit_button("Add outage", type="primary")

if submitted:
    try:
        # An end before the start is not checked here on purpose:
        # the CHECK constraint (ends_at > starts_at) rejects it.
        energy.create_outage(
            district_id,
            datetime.combine(start_day, start_time),
            datetime.combine(end_day, end_time),
        )
        st.session_state["outage_message"] = (
            f"Outage added for {district_names[district_id]}, {city}."
        )
        st.rerun()
    except Exception as e:
        show_db_error(e)

# --- Upcoming outages ------------------------------------------------------------
st.subheader("Upcoming outages")
outages = energy.list_upcoming_outages()
if outages.empty:
    st.info("There are no upcoming outages.")
    st.stop()

st.dataframe(
    outages.rename(columns={
        "outage_id": "ID", "city": "City", "district": "District",
        "starts_at": "Start", "ends_at": "End", "homes": "Homes in district",
    }),
    hide_index=True,
    width="stretch",
    column_config={
        "Start": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm"),
        "End": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm"),
    },
)

labels = {
    int(r["outage_id"]): f"#{r['outage_id']} · {r['district']}, {r['city']} · {r['starts_at']:%Y-%m-%d %H:%M}"
    for _, r in outages.iterrows()
}
col1, col2 = st.columns([3, 1], vertical_alignment="bottom")
outage_id = col1.selectbox("Outage to delete", list(labels), format_func=lambda i: labels[i])
if col2.button("Delete", width="stretch"):
    try:
        energy.delete_outage(outage_id)
        st.session_state["outage_message"] = f"Outage #{outage_id} deleted."
        st.rerun()
    except Exception as e:
        show_db_error(e)
