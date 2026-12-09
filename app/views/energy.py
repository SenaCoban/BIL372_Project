"""Energy screen (Mert): daily production/consumption, battery settings, planned outages."""
import pandas as pd
import streamlit as st

from common import current_user, page_header, pick_home, show_db_error, show_steps
from services import energy

MODE_LABELS = {
    "self_consumption": "Self consumption (use solar and battery first)",
    "tariff": "Tariff optimization (use the battery in expensive hours)",
    "backup": "Backup (always keep the reserve)",
}

home = pick_home()
home_id = int(home["home_id"])
page_header("Energy", f"{home['district']}, {home['city']}")

# Result of the last "Save" click, kept over the page refresh
result = st.session_state.pop("energy_result", None)
if result:
    st.success("Battery settings saved.")
    show_steps(result)

# --- Daily production and consumption (v_home_daily_energy) -----------------
st.subheader("Daily production and consumption")
days = st.radio("Period", [7, 30], format_func=lambda d: f"Last {d} days", horizontal=True)
try:
    daily = energy.list_daily_energy(home_id, days)
except Exception as e:
    show_db_error(e)
    st.stop()

if daily.empty:
    st.info("There are no energy measurements for this period.")
else:
    chart = daily.rename(columns={
        "day": "Day", "produced_kwh": "Produced (kWh)", "consumed_kwh": "Consumed (kWh)",
    }).set_index("Day").astype(float).fillna(0)
    produced = chart["Produced (kWh)"].sum()
    consumed = chart["Consumed (kWh)"].sum()
    col1, col2, col3 = st.columns(3)
    col1.metric("Solar production", f"{produced:,.1f} kWh")
    col2.metric("AC consumption", f"{consumed:,.1f} kWh")
    col3.metric("Covered by solar", f"{min(produced / consumed, 1) * 100:.0f} %" if consumed else "-")
    st.line_chart(chart, y_label="kWh")
    st.caption("Values are hourly measurements summed per day; today is not complete yet.")

# --- Battery (transaction: UPDATE battery + INSERT command) ------------------
st.subheader("Battery")
battery = energy.get_battery(home_id)
if battery.empty:
    st.info("This home has no battery.")
else:
    b = battery.iloc[0]
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Charge level", "-" if pd.isna(b["charge_pct"]) else f"{float(b['charge_pct']):.0f} %")
    col2.metric("Capacity", f"{float(b['capacity_kwh']):g} kWh")
    col3.metric("Mode", b["battery_mode"])
    col4.metric("Minimum reserve", f"{int(b['min_reserve_pct'])} %")
    caption = f"{b['brand']} {b['model_name']} · status: {b['status']}"
    if not pd.isna(b["measured_at"]):
        caption += f" · last reading: {b['measured_at']:%Y-%m-%d %H:%M}"
    st.caption(caption)

    can_control = home["member_role"] in ("owner", "member")
    with st.form("set_battery"):
        col1, col2 = st.columns(2)
        modes = energy.BATTERY_MODES
        mode = col1.selectbox(
            "Battery mode", modes, index=modes.index(b["battery_mode"]),
            format_func=lambda m: MODE_LABELS[m],
        )
        # 0-120 on purpose: a value above 100 breaks the CHECK constraint and
        # the transaction is rolled back. This is shown in the demo.
        reserve = col2.number_input(
            "Minimum reserve (%)", min_value=0, max_value=120,
            value=int(b["min_reserve_pct"]), step=5,
        )
        submitted = st.form_submit_button("Save", type="primary", disabled=not can_control)

    if not can_control:
        st.caption("Guests can view the battery but cannot change it.")

    if submitted:
        try:
            steps = energy.set_battery_mode(current_user()["user_id"], int(b["device_id"]),
                                            mode, int(reserve))
            st.session_state["energy_result"] = steps
            st.rerun()
        except Exception as e:
            show_db_error(e)

# --- Planned outages in the home's district ----------------------------------
st.subheader("Planned outages in the next 7 days")
outages = energy.list_home_outages(home_id)
if outages.empty:
    st.success("There are no planned outages in your district in the next 7 days.")
else:
    has_battery = not pd.isna(outages.iloc[0]["usable_kwh"])
    table = pd.DataFrame({
        "Start": outages["starts_at"],
        "End": outages["ends_at"],
        "Duration (h)": outages["outage_hours"].astype(float).round(1),
    })
    if has_battery:
        backup = outages["backup_hours"].astype(float)
        table["Battery can run the ACs (h)"] = backup.round(1)
        table["Covers the outage"] = [
            "-" if pd.isna(b) else ("Yes" if b >= h else "No")
            for b, h in zip(backup, table["Duration (h)"])
        ]
    st.dataframe(
        table, hide_index=True, width="stretch",
        column_config={
            "Start": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm"),
            "End": st.column_config.DatetimeColumn(format="YYYY-MM-DD HH:mm"),
            "Duration (h)": st.column_config.NumberColumn(format="%.1f"),
            "Battery can run the ACs (h)": st.column_config.NumberColumn(format="%.1f"),
        },
    )
    if has_battery:
        first = outages.iloc[0]
        load = first["avg_ac_kwh_per_hour"]
        load_text = ("no AC use in the last 7 days" if pd.isna(load)
                     else f"{float(load):.2f} kWh per hour")
        st.caption(
            f"Usable energy = (charge {float(first['charge_pct']):.0f} % − reserve) × capacity "
            f"= {float(first['usable_kwh']):.2f} kWh. Average AC load while running "
            f"(last 7 days) = {load_text}."
        )
    else:
        st.caption("This home has no battery, so the air conditioners will stop during the outage.")
