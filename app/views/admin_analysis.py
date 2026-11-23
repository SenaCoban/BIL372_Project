"""Analytics screen (Mert, admin): analytical queries, SQL console and index list."""
import streamlit as st

from common import page_header, show_db_error
from services import energy

page_header("Analytics", "Analytical queries, SQL console and indexes")

tab_queries, tab_console, tab_indexes = st.tabs(["Analytical queries", "SQL console", "Indexes"])

# --- Analytical queries (sql/05_queries.sql, run as analyst) ------------------
with tab_queries:
    try:
        queries = energy.list_analytical_queries()
    except Exception as e:
        show_db_error(e)
        queries = []

    if queries:
        index = st.selectbox(
            "Query", range(len(queries)), format_func=lambda i: queries[i]["name"]
        )
        q = queries[index]
        st.caption(q["description"])
        with st.expander("SQL"):
            st.code(q["sql"], language="sql")
        st.caption("Runs as the analyst role (app_analyst).")

        col1, col2, _ = st.columns([1, 1, 3])
        run = col1.button("Run", type="primary", key="run_query", width="stretch")
        explain = col2.button("EXPLAIN ANALYZE", key="explain_query", width="stretch")

        if run:
            try:
                df, seconds = energy.run_query("analyst", q["sql"])
                st.success(f"{len(df)} rows in {seconds * 1000:,.0f} ms")
                st.dataframe(df, hide_index=True, width="stretch")
            except Exception as e:
                show_db_error(e)
        if explain:
            try:
                st.code(energy.explain_analyze("analyst", q["sql"]), language=None)
            except Exception as e:
                show_db_error(e)

# --- SQL console (free SQL for the teacher) ----------------------------------
with tab_console:
    role = st.radio(
        "Role", ["analyst", "admin"], horizontal=True,
        format_func=lambda r: {"analyst": "analyst (app_analyst)", "admin": "admin (app_admin)"}[r],
    )
    sql = st.text_area(
        "SQL",
        value="SELECT d.city, COUNT(*) AS homes\nFROM home h\nJOIN district d ON d.district_id = h.district_id\n"
              "GROUP BY d.city\nORDER BY homes DESC",
        height=180,
    )
    st.caption(
        "One statement at a time. SELECT shows its rows; other statements are committed. "
        "EXPLAIN ANALYZE is always rolled back. What is allowed depends on the role's privileges."
    )
    col1, col2, _ = st.columns([1, 1, 3])
    run = col1.button("Run", type="primary", key="run_console", width="stretch")
    explain = col2.button("EXPLAIN ANALYZE", key="explain_console", width="stretch")

    if run and sql.strip():
        try:
            result = energy.run_console(role, sql)
            if result["rows"] is not None:
                st.success(f"{result['rowcount']} rows in {result['seconds'] * 1000:,.0f} ms")
                st.dataframe(result["rows"], hide_index=True, width="stretch")
            else:
                st.success(f"Done: {result['rowcount']} rows affected, committed "
                           f"({result['seconds'] * 1000:,.0f} ms).")
        except Exception as e:
            show_db_error(e)
    if explain and sql.strip():
        try:
            st.code(energy.explain_analyze(role, sql), language=None)
        except Exception as e:
            show_db_error(e)

# --- Indexes (sql/02_indexes.sql) ---------------------------------------------
with tab_indexes:
    try:
        indexes = energy.list_indexes()
        st.dataframe(
            indexes.rename(columns={
                "index_name": "Index", "table_name": "Table", "size": "Size",
                "definition": "Definition",
            }),
            hide_index=True,
            width="stretch",
        )
        st.caption(
            "Secondary indexes from sql/02_indexes.sql. Indexes of primary keys and UNIQUE "
            "constraints are created by PostgreSQL and not listed. The with/without index "
            "comparison is in sql/demo_index.sql."
        )
    except Exception as e:
        show_db_error(e)
