"""Reports screen (Mert): this month vs last month, monthly budget and forecast."""
import pandas as pd
import streamlit as st

from common import TARIFF_TL_PER_KWH, current_user, page_header, pick_home, show_db_error
from services import energy

home = pick_home()
home_id = int(home["home_id"])
page_header("Reports", f"{home['district']}, {home['city']}")

if st.session_state.pop("budget_saved", False):
    st.success("Monthly budget saved.")

try:
    s = energy.get_monthly_summary(home_id).iloc[0]
except Exception as e:
    show_db_error(e)
    st.stop()

consumed_this, produced_this = float(s["consumed_this"]), float(s["produced_this"])
consumed_last, produced_last = float(s["consumed_last"]), float(s["produced_last"])


def solar_share(produced, consumed):
    return min(produced / consumed, 1) * 100 if consumed else 0.0


# --- This month and last month ------------------------------------------------
st.subheader("This month and last month")
summary = pd.DataFrame({
    "": ["AC consumption (kWh)", "Solar production (kWh)", "Covered by solar (%)",
         f"AC cost (TL, {TARIFF_TL_PER_KWH:.2f} TL/kWh)"],
    "This month": [consumed_this, produced_this, solar_share(produced_this, consumed_this),
                   consumed_this * TARIFF_TL_PER_KWH],
    "Last month": [consumed_last, produced_last, solar_share(produced_last, consumed_last),
                   consumed_last * TARIFF_TL_PER_KWH],
}).round(1)
st.dataframe(summary, hide_index=True, width="stretch")
st.bar_chart(
    pd.DataFrame(
        {"AC consumption": [consumed_last, consumed_this],
         "Solar production": [produced_last, produced_this]},
        index=["Last month", "This month"],
    ),
    y_label="kWh", stack=False,
)
st.caption("Measurements cover the last 30 days, so last month may be incomplete.")

# --- Monthly budget -------------------------------------------------------------
st.subheader("Monthly budget")
budget = None if pd.isna(home["monthly_budget_try"]) else float(home["monthly_budget_try"])
cost = consumed_this * TARIFF_TL_PER_KWH
days_passed, days_in_month = float(s["days_passed"]), float(s["days_in_month"])
forecast = cost / days_passed * days_in_month if days_passed > 0 else 0.0

col1, col2, col3 = st.columns(3)
col1.metric("Budget", "-" if budget is None else f"{budget:,.0f} TL")
col2.metric("Cost so far", f"{cost:,.0f} TL")
col3.metric("Month-end forecast", f"{forecast:,.0f} TL")
st.caption(
    f"Forecast = cost so far / {days_passed:.1f} days passed × {days_in_month:.0f} days in the month."
)

if budget is None:
    st.info("No monthly budget is set for this home.")
else:
    st.progress(min(forecast / budget, 1.0), text=f"Forecast is {forecast / budget * 100:.0f} % of the budget")
    if forecast > budget:
        st.error("The forecast is above the monthly budget.")
    elif forecast >= 0.8 * budget:
        st.warning("The forecast is above 80 % of the monthly budget.")
    else:
        st.success("The forecast is within the budget.")

if home["member_role"] == "owner":
    with st.form("set_budget"):
        new_budget = st.number_input(
            "Monthly budget (TL)", min_value=1.0, value=budget or 1000.0, step=100.0,
        )
        submitted = st.form_submit_button("Save budget", type="primary")
    if submitted:
        try:
            energy.update_budget(current_user()["user_id"], home_id, new_budget)
            st.session_state["budget_saved"] = True
            st.rerun()
        except Exception as e:
            show_db_error(e)
else:
    st.caption("Only the owner of the home can set the budget.")
