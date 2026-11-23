"""Fault Reports screen (Merve): report a broken device and follow the reports of the home."""
import pyodbc
import streamlit as st

from common import current_user, page_header, pick_home, show_db_error, show_steps
from services import device

TYPE_NAMES = {"ac": "Air conditioner", "sensor": "Sensor", "panel": "Solar panel", "battery": "Battery"}

home = pick_home()
page_header("Fault Reports", f"{home['district']}, {home['city']}")
user_id = current_user()["user_id"]
can_edit = home["member_role"] in ("owner", "member")
home_id = int(home["home_id"])

# Message of the last successful report, kept across st.rerun()
result = st.session_state.pop("fault_result", None)
if result:
    st.success(result["message"])
    show_steps(result["steps"])

# 1. Report a fault (one transaction: INSERT fault_report + UPDATE device)
st.subheader("Report a fault")
devices = device.list_devices(home_id)
if devices.empty:
    st.info("This home has no device.")
    st.stop()


def device_label(i):
    row = devices.iloc[i]
    return (f"{TYPE_NAMES[row['device_type']]} · {row['room_name']} · "
            f"{row['brand']} {row['model_name']} ({row['status']})")


with st.form("report_fault", clear_on_submit=True):
    index = st.selectbox("Device", range(len(devices)), format_func=device_label)
    description = st.text_area("What is wrong?", max_chars=500,
                               placeholder="For example: the air conditioner does not start.")
    submitted = st.form_submit_button("Send report", disabled=not can_edit)
if not can_edit:
    st.caption("Guests cannot report faults. Please ask the owner of the home.")

if submitted:
    if not description.strip():
        st.warning("Please describe the problem.")
    else:
        steps = []
        try:
            device.report_fault(user_id, int(devices.iloc[index]["device_id"]), description.strip(), steps)
        except (pyodbc.Error, PermissionError, ValueError) as error:
            show_db_error(error)
            show_steps(steps)
        else:
            chosen = devices.iloc[index]
            st.session_state["fault_result"] = {
                "message": f"Report sent. {TYPE_NAMES[chosen['device_type']]} "
                           f"({chosen['room_name']}) is now marked as faulty.",
                "steps": steps,
            }
            st.rerun()

# 2. Reports of this home, newest first
st.subheader("Fault reports of this home")
reports = device.list_fault_reports(home_id)
if reports.empty:
    st.info("No fault report yet.")
else:
    st.dataframe(
        reports.assign(device_type=reports["device_type"].map(TYPE_NAMES)).rename(columns={
            "report_id": "No", "opened_at": "Opened at", "device_type": "Type", "room_name": "Room",
            "device": "Device", "description": "Problem", "status": "Status",
            "resolved_at": "Resolved at", "reported_by": "Reported by",
        }),
        hide_index=True,
        width="stretch",
        column_config={
            "Opened at": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm"),
            "Resolved at": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm"),
        },
    )
    st.caption("A technician (admin) updates the status. When a report is resolved, the device becomes active again.")