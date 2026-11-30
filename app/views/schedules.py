"""Comfort Schedules screen (Merve): weekly automatic programs of an air conditioner."""
from datetime import time

import pyodbc
import streamlit as st

from common import current_user, page_header, pick_home, show_db_error, show_steps
from services import device

DAY_NAMES = device.DAY_NAMES

home = pick_home()
page_header("Comfort Schedules", f"{home['district']}, {home['city']}")
user_id = current_user()["user_id"]
can_edit = home["member_role"] in ("owner", "member")

# Message of the last successful action, kept across st.rerun()
result = st.session_state.pop("schedule_result", None)
if result:
    st.success(result["message"])
    if result.get("steps"):
        show_steps(result["steps"])

# 1. Choose an air conditioner of the home
acs = device.list_air_conditioners(int(home["home_id"]))
if acs.empty:
    st.info("This home has no air conditioner.")
    st.stop()
index = st.selectbox(
    "Air conditioner",
    range(len(acs)),
    format_func=lambda i: f"{acs.iloc[i]['room_name']} · {acs.iloc[i]['brand']} {acs.iloc[i]['model_name']}",
)
device_id = int(acs.iloc[index]["device_id"])

# 2. Its weekly program. Select a row to turn it on/off or delete it.
st.subheader("Weekly program")
schedules = device.list_schedules(device_id)
if schedules.empty:
    st.info("This air conditioner has no program yet.")
else:
    table = schedules.assign(day=schedules["day_of_week"].map(DAY_NAMES))
    # The key changes after every action and for every air conditioner,
    # so an old row selection never points to a different program.
    version = st.session_state.get("schedule_table_version", 0)
    event = st.dataframe(
        table[["day", "start_time", "mode", "target_temp", "status"]].rename(columns={
            "day": "Day", "start_time": "Start", "mode": "Mode",
            "target_temp": "Target", "status": "Status",
        }),
        hide_index=True,
        width="stretch",
        column_config={
            "Start": st.column_config.TimeColumn(format="HH:mm"),
            "Target": st.column_config.NumberColumn(format="%.1f °C"),
        },
        on_select="rerun",
        selection_mode="single-row",
        key=f"schedule_table_{device_id}_{version}",
    )

    selected = event.selection.rows          # positions of the selected rows, e.g. [3]
    if not selected:
        st.caption("Select a row in the table to turn it on/off, edit or delete it.")
    else:
        row = schedules.iloc[selected[0]]
        schedule_id = int(row["schedule_id"])
        label = f"{DAY_NAMES[row['day_of_week']]} {row['start_time']:%H:%M} · {row['mode']} {float(row['target_temp']):g} °C"
        is_on = row["status"] == "On"
        st.write(f"Selected: **{label}** ({row['status']})")

        col1, col2 = st.columns(2)
        if col1.button("Turn off" if is_on else "Turn on", disabled=not can_edit, width="stretch"):
            if device.set_schedule_active(user_id, schedule_id, not is_on):
                st.session_state["schedule_result"] = {"message": f"Turned {'off' if is_on else 'on'}: {label}"}
                st.session_state["schedule_table_version"] = version + 1
                st.rerun()
            st.error("You cannot change this program.")
        if col2.button("Delete", disabled=not can_edit, width="stretch"):
            if device.delete_schedule(user_id, schedule_id):
                st.session_state["schedule_result"] = {"message": f"Deleted: {label}"}
                st.session_state["schedule_table_version"] = version + 1
                st.rerun()
            st.error("You cannot change this program.")

        # Edit the mode and the target temperature of the selected program.
        # Day and time are not editable: delete the program and add it again instead.
        modes = ["heat", "cool", "eco"]
        with st.form(f"edit_schedule_{schedule_id}"):
            col1, col2 = st.columns(2)
            new_mode = col1.selectbox("Mode", modes, index=modes.index(row["mode"]),
                                      key=f"edit_mode_{schedule_id}")
            new_target = col2.number_input("Target (°C)", min_value=10.0, max_value=35.0,
                                           value=float(row["target_temp"]), step=0.5,
                                           key=f"edit_target_{schedule_id}")
            saved = st.form_submit_button("Save changes", disabled=not can_edit)
        if saved:
            try:
                if device.update_schedule(user_id, schedule_id, new_mode, new_target):
                    st.session_state["schedule_result"] = {
                        "message": f"Updated: {label} -> {new_mode} {new_target:g} °C"}
                    st.session_state["schedule_table_version"] = version + 1
                    st.rerun()
                st.error("You cannot change this program.")
            except pyodbc.Error as error:
                show_db_error(error)

# 3. Add the same program for several days (one transaction)
st.subheader("Add a program")
with st.form("add_schedule"):
    days = st.multiselect("Days", list(DAY_NAMES), default=[1, 2, 3, 4, 5], format_func=DAY_NAMES.get)
    col1, col2, col3 = st.columns(3)
    start = col1.time_input("Start time", value=time(7, 0), step=1800)
    mode = col2.selectbox("Mode", ["heat", "cool", "eco"])
    target = col3.number_input("Target (°C)", min_value=10.0, max_value=35.0, value=22.0, step=0.5)
    submitted = st.form_submit_button("Add", disabled=not can_edit)
if not can_edit:
    st.caption("Guests can only view programs.")

if submitted:
    if not days:
        st.warning("Select at least one day.")
    else:
        steps = []
        try:
            device.add_schedules(user_id, device_id, sorted(days), start, mode, target, steps)
        except (pyodbc.Error, PermissionError) as error:
            show_db_error(error)
            show_steps(steps)
        else:
            st.session_state["schedule_result"] = {"message": f"{len(days)} program(s) added.", "steps": steps}
            st.session_state["schedule_table_version"] = st.session_state.get("schedule_table_version", 0) + 1
            st.rerun()