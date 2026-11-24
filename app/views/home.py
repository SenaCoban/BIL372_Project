
"""Home screen (Merve): energy summary and room conditions of the selected home."""
import streamlit as st
from common import as_text, page_header, pick_home
from services import device

home = pick_home()
page_header("Home", f"{home['district']}, {home['city']}")

summary = device.get_energy_summary(int(home["home_id"]))
produced = float(summary["produced_kwh"])
consumed = float(summary["consumed_kwh"])
has_panel = int(summary["panels"]) > 0
battery = summary["battery_pct"]

# Four summary boxes: solar, air conditioning, solar share, battery
col1, col2, col3, col4 = st.columns(4)
col1.metric("Solar production", f"{produced:.1f} kWh" if has_panel else "No panel")
col2.metric("AC consumption", f"{consumed:.1f} kWh")
if has_panel and consumed > 0:
    col3.metric("Covered by solar", f"{min(produced / consumed, 1) * 100:.0f} %")
else:
    col3.metric("Covered by solar", "-")
col4.metric("Battery", "No battery" if battery is None else f"{float(battery):.0f} %")

if summary["last_reading"] is not None:
    st.caption(f"Last 24 hours, up to the latest reading at {summary['last_reading']:%Y-%m-%d %H:%M}")

st.subheader("Rooms")
rooms = device.list_room_conditions(int(home["home_id"]))
st.dataframe(
    as_text(rooms, {
        "temperature": "{:.1f} °C", "occupancy": "{:.0f}",
        "target_temp": "{:.1f} °C", "measured_at": "{:%Y-%m-%d %H:%M}",
    }).rename(columns={
        "room": "Room", "temperature": "Temperature", "occupancy": "People",
        "target_temp": "AC target", "mode": "AC mode", "measured_at": "Measured at",
    }),
    hide_index=True,
    width="stretch",
    column_config={
        # Numbers became text, so align them to the right again
        "Temperature": st.column_config.TextColumn(alignment="right"),
        "People": st.column_config.TextColumn(alignment="right"),
        "AC target": st.column_config.TextColumn(alignment="right"),
    },
)
st.caption("Rooms without a sensor or an air conditioner are shown empty.")