"""Fault Management screen (Sena, admin): open fault reports and their status."""
import streamlit as st

from common import as_text, page_header, show_db_error, show_steps
from services import user_store

page_header("Fault Management", "Open fault reports of all homes")

# Result of the last status change, kept over the page refresh (see below)
result = st.session_state.pop("faults_result", None)
if result:
    st.success(result["message"])
    show_steps(result["steps"])

faults = user_store.list_open_faults()
if faults.empty:
    st.success("There are no open fault reports.")
    st.stop()

faults["location"] = faults["district"] + ", " + faults["city"]
st.dataframe(
    as_text(faults[["report_id", "opened_at", "status", "brand", "model_name", "serial_no",
                    "location", "reported_by", "description"]],
            {"opened_at": "{:%Y-%m-%d %H:%M}"}).rename(columns={
        "report_id": "Report", "opened_at": "Opened", "status": "Status", "brand": "Brand",
        "model_name": "Model", "serial_no": "Serial no", "location": "Location",
        "reported_by": "Reported by", "description": "Description",
    }),
    hide_index=True,
    width="stretch",
)

labels = {
    int(r["report_id"]): f"#{r['report_id']} · {r['brand']} {r['model_name']} · {r['location']} · {r['status']}"
    for _, r in faults.iterrows()
}
with st.form("fault_status"):
    report_id = st.selectbox("Fault report", list(labels), format_func=lambda i: labels[i])
    new_status = st.selectbox("New status", ["in_progress", "resolved", "open"])
    st.caption("Resolving a report also sets the device back to active.")
    changed = st.form_submit_button("Update status", type="primary")

if changed:
    steps = []
    try:
        user_store.set_fault_status(report_id, new_status, steps)
        st.session_state["faults_result"] = {
            "message": f"Report #{report_id} is now {new_status}.", "steps": steps}
        st.rerun()
    except Exception as e:
        show_db_error(e)
        show_steps(steps)
