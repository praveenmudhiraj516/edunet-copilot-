from datetime import date
import streamlit as st
import pandas as pd
import plotly.express as px
import config
from services.budget_service import (
    create_event,
    add_budget_item,
    record_expense,
    decide_event_approval,
    get_all_events,
    get_budget_items,
    get_event_variance_df,
    get_event_expenses,
    get_approval_history,
    get_notifications,
    export_variance_excel,
)


def render_admin_view(user: dict) -> None:
    st.header("Event & Budget Management Dashboard")

    # Notifications bar
    alerts = get_notifications()
    if alerts:
        with st.expander(f"Active Alerts & Notifications ({len(alerts)})", expanded=True):
            for a in alerts:
                if a["type"] == "error":
                    st.markdown(f'<div class="alert-over">{a["message"]}</div>', unsafe_allow_html=True)
                else:
                    st.warning(a["message"])

    tab1, tab2, tab3, tab4 = st.tabs([
        "Budget Variance Dashboard",
        "Create Event & Planned Budget",
        "Record Expenses & Receipts",
        "Approvals & Audit Log",
    ])

    events = get_all_events()

    # --- TAB 1: DETERMINISTIC VARIANCE DASHBOARD ---
    with tab1:
        if not events:
            st.info("No events created yet. Use 'Create Event & Planned Budget' to add one.")
        else:
            ev_options = {"All Events (Institutional Overview)": None}
            for e in events:
                ev_options[f"{e['event_name']} ({e['event_date']} | {e['status'].upper()})"] = e["event_id"]

            selected_ev_label = st.selectbox("Filter by Event", list(ev_options.keys()))
            selected_ev_id = ev_options[selected_ev_label]

            df = get_event_variance_df(selected_ev_id)
            if df.empty:
                st.info("No budget line items recorded for this selection yet.")
            else:
                total_plan = float(df["planned_amount"].sum())
                total_actual = float(df["actual_spent"].sum())
                net_var = total_actual - total_plan

                c1, c2, c3 = st.columns(3)
                c1.metric("Total Planned Budget", f"{config.CURRENCY_SYMBOL} {total_plan:,.2f}")
                c2.metric("Total Actual Spend", f"{config.CURRENCY_SYMBOL} {total_actual:,.2f}")
                c3.metric(
                    "Net Variance (Actual - Planned)",
                    f"{config.CURRENCY_SYMBOL} {net_var:+,.2f}",
                    delta="Over Budget" if net_var > 0 else "Within Budget",
                    delta_color="inverse",
                )

                over_items = df[df["variance"] > 0]
                if not over_items.empty:
                    cats = ", ".join(over_items["category"].unique().tolist())
                    st.markdown(
                        f'<div class="alert-over">Budget Alert: Overspending detected in {cats}.</div>',
                        unsafe_allow_html=True,
                    )

                st.subheader("Planned vs. Actual Spend by Category")
                chart_df = df.melt(
                    id_vars=["event_name", "category"],
                    value_vars=["planned_amount", "actual_spent"],
                    var_name="Metric",
                    value_name="Amount",
                )
                fig = px.bar(
                    chart_df,
                    x="category",
                    y="Amount",
                    color="Metric",
                    barmode="group",
                    hover_data=["event_name"],
                    color_discrete_map={"planned_amount": "#1f3a52", "actual_spent": "#d97706"},
                )
                st.plotly_chart(fig, use_container_width=True)

                st.subheader("Category-Wise Variance Table (Live SQL View)")
                display_cols = ["event_name", "status", "category", "planned_amount", "actual_spent", "variance", "budget_status"]
                st.dataframe(df[display_cols], use_container_width=True, hide_index=True)

                dl1, dl2 = st.columns(2)
                dl1.download_button(
                    "Download CSV Report",
                    data=df[display_cols].to_csv(index=False).encode("utf-8"),
                    file_name="edupilot_budget_variance.csv",
                    mime="text/csv",
                )
                dl2.download_button(
                    "Download Excel Report (.xlsx)",
                    data=export_variance_excel(df[display_cols]),
                    file_name="edupilot_budget_variance.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )

    # --- TAB 2: CREATE EVENT & PLANNED BUDGET ---
    with tab2:
        col_left, col_right = st.columns(2)
        with col_left:
            st.subheader("1. Create New Event Proposal")
            with st.form("create_event_form"):
                ev_name = st.text_input("Event Name", placeholder="e.g., Faculty Development Program 2026")
                ev_date = st.date_input("Event Date", value=date.today())
                ev_status = st.selectbox("Initial Status", ["pending", "draft"])
                if st.form_submit_button("Create Event", type="primary") and ev_name.strip():
                    create_event(user["user_id"], ev_name, str(ev_date), ev_status)
                    st.success(f"Event '{ev_name}' created ({ev_status}).")
                    st.rerun()

        with col_right:
            st.subheader("2. Add Planned Budget Line Item")
            if events:
                ev_pick = {f"{e['event_name']} ({e['event_date']})": e["event_id"] for e in events}
                with st.form("add_budget_form"):
                    chosen_ev = st.selectbox("Select Event", list(ev_pick.keys()))
                    cat = st.text_input("Budget Category", placeholder="e.g., Venue & AV, Catering, Travel, Printing")
                    planned_amt = st.number_input(f"Planned Amount ({config.CURRENCY_SYMBOL})", min_value=0.0, step=500.0)
                    if st.form_submit_button("Add Category Allocation") and cat.strip():
                        add_budget_item(ev_pick[chosen_ev], cat, planned_amt)
                        st.success(f"Added '{cat}' ({config.CURRENCY_SYMBOL} {planned_amt:,.2f}).")
                        st.rerun()
            else:
                st.info("Create an event first.")

    # --- TAB 3: RECORD EXPENSES & RECEIPTS ---
    with tab3:
        st.subheader("Log Actual Expense & Attach Receipt")
        if not events:
            st.info("Create an event first.")
        else:
            ev_pick = {f"{e['event_name']} ({e['status'].upper()})": e["event_id"] for e in events}
            chosen_ev_label = st.selectbox("Event for Expense", list(ev_pick.keys()), key="exp_ev_sel")
            ev_id = ev_pick[chosen_ev_label]
            items = get_budget_items(ev_id)

            if not items:
                st.warning("Add at least one planned budget category to this event first.")
            else:
                item_map = {f"{i['category']} (Planned: {config.CURRENCY_SYMBOL} {i['planned_amount']:,.2f})": i["item_id"] for i in items}
                with st.form("expense_entry_form"):
                    chosen_item = st.selectbox("Budget Category", list(item_map.keys()))
                    amt = st.number_input(f"Actual Expense Amount ({config.CURRENCY_SYMBOL})", min_value=0.0, step=250.0)
                    desc = st.text_input("Expense Description", placeholder="e.g., Catering advance invoice")
                    receipt_file = st.file_uploader("Upload Receipt (PDF / PNG / JPG)", type=["pdf", "png", "jpg", "jpeg"])
                    receipt_ref = st.text_input("Or Receipt Reference ID", placeholder="e.g., INV-204.pdf")
                    if st.form_submit_button("Save Expense Entry", type="primary") and amt > 0:
                        r_name = receipt_file.name if receipt_file else receipt_ref
                        r_bytes = receipt_file.getvalue() if receipt_file else None
                        record_expense(ev_id, item_map[chosen_item], amt, desc, r_name, r_bytes)
                        st.success("Expense recorded and variance recalculated.")
                        st.rerun()

                st.markdown("**Recorded Expenses for Selected Event**")
                exps = get_event_expenses(ev_id)
                if exps:
                    st.dataframe(pd.DataFrame(exps), use_container_width=True, hide_index=True)
                else:
                    st.caption("No expenses logged for this event yet.")

    # --- TAB 4: APPROVAL QUEUE & AUDIT LOG ---
    with tab4:
        st.subheader("Pending Event Budget Approvals")
        pending_events = [e for e in events if e["status"] in ("pending", "draft")]
        if not pending_events:
            st.success("All event proposals have been reviewed.")
        else:
            for ev in pending_events:
                ev_df = get_event_variance_df(ev["event_id"])
                total_req = float(ev_df["planned_amount"].sum()) if not ev_df.empty else 0.0
                with st.container(border=True):
                    st.markdown(
                        f"**{ev['event_name']}** | Date: `{ev['event_date']}` | "
                        f"Requested Budget: **{config.CURRENCY_SYMBOL} {total_req:,.2f}** | Organizer: {ev['organizer_name']}"
                    )
                    remarks = st.text_input("Approver Remarks", key=f"rem_{ev['event_id']}", placeholder="Optional approval/rejection note")
                    b_app, b_rej = st.columns(2)
                    if b_app.button("Approve Budget", key=f"app_{ev['event_id']}", type="primary"):
                        decide_event_approval(ev["event_id"], user["user_id"], "approved", remarks)
                        st.success(f"Approved '{ev['event_name']}'.")
                        st.rerun()
                    if b_rej.button("Reject Proposal", key=f"rej_{ev['event_id']}"):
                        decide_event_approval(ev["event_id"], user["user_id"], "rejected", remarks)
                        st.error(f"Rejected '{ev['event_name']}'.")
                        st.rerun()

        st.divider()
        st.subheader("Approval Audit History")
        hist = get_approval_history()
        if hist:
            st.dataframe(pd.DataFrame(hist), use_container_width=True, hide_index=True)
        else:
            st.caption("No approval decisions logged yet.")
