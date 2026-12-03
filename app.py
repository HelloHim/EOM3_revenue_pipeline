"""Store revenue dashboard for the store managers.

From this folder, in the JupyterLab terminal:  streamlit run app.py
"""
import pandas as pd
import streamlit as st

from pipeline.db import get_engine, is_postgres
from pipeline.settings import SCHEMA, TABLE

st.set_page_config(page_title="Store revenue", layout="wide")
st.title("Store revenue against target")

# Read the table the pipeline loads, not the old snapshot file that stops at March
engine = get_engine()
if is_postgres(engine):
    table_name = f"{SCHEMA}.{TABLE}"
else:
    table_name = TABLE
report = pd.read_sql(f"SELECT * FROM {table_name}", engine, parse_dates=["month"])

store = st.selectbox("Store", sorted(report["store_id"].unique()))
store_report = report[report["store_id"] == store].sort_values("month")

latest = store_report.iloc[-1]
left, right = st.columns(2)
left.metric(f"Revenue, {latest['month']:%B %Y}", f"£{latest['revenue']:,.2f}")
right.metric("Revenue as % of target", f"{latest['pct_of_target']:.1f}%")

# Year and month as text (like 2007-02), so the chart shows one bar pair per month in the right order
chart_data = store_report.copy()
chart_data["month"] = chart_data["month"].dt.strftime("%Y-%m")
st.bar_chart(chart_data.set_index("month")[["revenue", "target_gbp"]], stack=False)

# Same for the table, and show the money columns with a pound sign
table_data = store_report.copy()
table_data["month"] = table_data["month"].dt.strftime("%B %Y")
st.dataframe(
    table_data,
    hide_index=True,
    column_config={
        "revenue": st.column_config.NumberColumn(format="£%.2f"),
        "target_gbp": st.column_config.NumberColumn(format="£%.0f"),
    },
)
