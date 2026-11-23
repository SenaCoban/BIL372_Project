"""Device Control screen (Merve): change air conditioner settings, see the command log."""
import streamlit as st

from common import current_user, page_header, pick_home, show_db_error, show_steps
from services import device

home = pick_home()
page_header("Device Control", f"{home['district']}, {home['city']}")

# Result of the last "Apply" click, kept over the page refresh (see below)
result = st.session_state.pop("control_result", None)
if result:
    st.success("Settings saved.")
    show_steps(result)

acs = device.list_air_conditioners(int(home["home_id"]))
if acs.empty:
    st.info("There are no air conditioners in this home.")
    st.stop()

st.dataframe(
    acs.rename(columns={
        "device_id": "Device", "room_name": "Room", "brand": "Brand",
        "model_name": "Model", "status": "Status",
        "target_temp": "Target (°C)", "mode": "Mode",
    }),
    hide_index=True,
    width="stretch",
)

# Air conditioner selector: shows "room · brand model", returns the device_id
labels = {
    int(r["device_id"]): f"{r['room_name'] or 'No room'} · {r['brand']} {r['model_name']}"
    for _, r in acs.iterrows()
}
device_id = st.selectbox("Air conditioner", list(labels), format_func=lambda i: labels[i])
ac = acs[acs["device_id"] == device_id].iloc[0]

can_control = home["member_role"] in ("owner", "member")
with st.form("set_ac"):
    col1, col2 = st.columns(2)
    # 10-35 on purpose: a value outside 16-30 breaks the CHECK constraint and
    # the transaction is rolled back. This is shown in the demo.
    target = col1.number_input(
        "Target temperature (°C)", min_value=10.0, max_value=35.0,
        value=float(ac["target_temp"]), step=0.5,
    )
    modes = ["cool", "heat", "eco", "off"]
    mode = col2.selectbox("Mode", modes, index=modes.index(ac["mode"]))
    submitted = st.form_submit_button("Apply", type="primary", disabled=not can_control)

if not can_control:
    st.caption("Guests can view devices but cannot change them.")

if submitted:
    try:
        steps = device.set_ac(current_user()["user_id"], device_id, target, mode)
        # Refresh the page so the table shows the new settings; the result is shown at the top
        st.session_state["control_result"] = steps
        st.rerun()
    except Exception as e:
        show_db_error(e)

st.subheader("Recent commands")
commands = device.list_commands(device_id)
st.dataframe(
    commands.rename(columns={
        "issued_at": "Time", "command_type": "Command", "new_value": "Value",
        "source": "Source", "issued_by": "Issued by",
    }),
    hide_index=True,
    width="stretch",
    column_config={"Time": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm")},
)