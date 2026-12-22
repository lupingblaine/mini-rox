"""Run .venv/bin/streamlit run app.py"""
import json
import streamlit as st

import services
import mcp_client
from storage import workspace
from main import EXAMPLE, THRESHOLD, crm_path, load_records

st.set_page_config(page_title="mini-Rox · Sales Workspace", layout="wide")


def details(data, run_id):
    c = data["contact"]
    st.subheader(c["company"])
    st.text(f'{c["name"]}  /  {c["role"]}  ·  {c["email"]}')
    if c.get("notes"):
        st.text(c["notes"])
    score = data["rating"]["score"]
    left, right = st.columns([1, 3])
    left.metric("Lead score", f"{score} / 100")
    right.caption(f"Score breakdown · Review at {THRESHOLD}+")
    right.text(data["rating"]["reason"])
    if rows := data["rating"].get("breakdown"):
        st.dataframe(rows, hide_index=True, width="stretch",
                     column_config={"criterion": "Criterion", "points": "Points", "max": "Max"})
    else:
        st.caption("Historical score. Run a new analysis for an itemized breakdown.")
    p = data["profile"]
    st.divider()
    st.markdown("#### Lead profile")
    for col, label, key in zip(st.columns(4), ["Industry", "Company size", "Funding stage", "Buying authority"],
                               ["industry", "company_size", "funding_stage", "buying_power"]):
        col.caption(label)
        col.text(p[key])
    for label, key in [("Pain points", "pain_points"), ("Tech stack", "tech_stack")]:
        st.text(label + " · " + (", ".join(p[key]) or "Unknown"))
    if data.get("sources"):
        website = data.get("source_type") == "website"
        title = {"website": "Website evidence", "tavily": "Tavily results"}.get(data.get("source_type"), "Google Search evidence")
        st.markdown("#### " + title)
        st.caption("Check the company, dates and estimates before relying on these claims.")
        if data.get("suggestions"):
            st.components.v1.html(data["suggestions"], height=120, scrolling=True)
        for i, source in enumerate(data["sources"], 1):
            if website:
                with st.expander(f"Page excerpt {i}"):
                    st.text(source["text"])
            else:
                st.text(source["text"])
            st.link_button(f"{i}. {source['title']}", source["url"], key=f"link-{run_id}-{i}")
    if data.get("draft"):
        draft = data["draft"]
        st.divider()
        st.markdown("#### Email draft")
        st.text(draft["subject"])
        st.text(draft["body"])
        st.caption("Suggested next step")
        st.text(draft["next_steps"])
        st.caption("Draft only. No email has been sent.")


SOURCES = {"Company website": "website", "Auto · website or notes": "auto",
           "Notes only": "notes", "Google Search": "google", "Tavily Search": "tavily"}


def analyze(store, mode):
    demo = mode == "demo"
    left, right = st.columns([2, 3], gap="large")
    with left:
        st.subheader("New analysis")
        domain, source, provider = "", "notes", "demo"
        if demo:
            examples = json.loads(EXAMPLE.read_text())
            idx = st.selectbox("Example company", range(len(examples)), format_func=lambda i: examples[i]["company"])
            contact = examples[idx]
            st.text(contact["notes"])
        else:
            provider = st.selectbox("Model provider", list(services.KEYS),
                                    format_func={"gemini": "Gemini", "openai": "OpenAI"}.get)
            source = SOURCES[st.selectbox("Research source", list(SOURCES))]
            company = st.text_input("Company name")
            if source in ("auto", "website", "google"):
                label = "Official domain (optional)" if source == "google" else "Official domain"
                domain = st.text_input(label, placeholder="rox.com")
            if source == "auto":
                st.caption("The model can request your website through MCP or rely on notes alone.")
            elif source == "tavily":
                st.caption("Tavily receives the company name. Requires TAVILY_API_KEY.")
            elif source == "google":
                st.caption("Google Search uses Gemini search quota, even with OpenAI selected.")
            contact = dict(company=company, name=st.text_input("Contact name"),
                           role=st.text_input("Job title"), email=st.text_input("Email"),
                           notes=st.text_area("Notes", placeholder="Buying authority, workflows and needs"))
        st.caption(f"Leads scoring {THRESHOLD}+ wait for your approval before entering the CRM.")
        if st.button("Analyze lead", type="primary", width="stretch"):
            with st.spinner("Running research and scoring tools…"):
                st.session_state[mode] = store.start(contact, provider, source, domain)
            st.rerun()
        st.divider()
        st.subheader("Research history")
        rows = store.db.execute("SELECT * FROM runs WHERE mode=? ORDER BY rowid DESC", (mode,)).fetchall()
        if not rows:
            st.caption("No saved runs yet.")
        for row in rows:
            snap = store.snapshot(row["id"])
            status = "Pending" if snap.interrupts else {"approved": "Approved", "rejected": "Rejected"}.get(
                snap.values.get("decision"), "Below threshold")
            if st.button(f'{status} · {row["company"]} · {row["created"]} UTC', key=row["id"], width="stretch"):
                st.session_state[mode] = row["id"]
    with right:
        if not rows:
            st.info("Choose a lead and run an analysis to see evidence, scores and a draft.")
            return
        run = st.session_state.get(mode)
        if run not in {r["id"] for r in rows}:
            run = rows[0]["id"]
        snap = store.snapshot(run)
        with st.container(border=True):
            st.caption("Selected run · " + snap.values.get("provider", mode) + " · " + snap.values.get("source_type", "notes") + " · MCP tools · " +
                       " → ".join(snap.values.get("tools", [])))
            details(snap.values, run)
            if snap.interrupts:
                st.warning("Review the evidence, score and email draft before saving. A matching email replaces the existing local record.")
                yes, no = st.columns(2)
                approve = yes.button("Approve & save", type="primary", key="yes"+run, width="stretch")
                reject = no.button("Reject", key="no"+run, width="stretch")
                if approve or reject:
                    store.review(run, approve)
                    st.rerun()
            elif snap.values.get("decision") == "approved":
                st.success("Approved. Open CRM records to see the latest saved version.")
            elif snap.values.get("decision") == "rejected":
                st.info("Rejected. No CRM changes.")
            else:
                st.info("Below threshold. No CRM changes.")


def crm(store, mode):
    rows = store.records(mode)
    st.subheader(f"Approved contacts · {len(rows)}")
    if rows:
        payload = [dict(json.loads(r["data"]), hubspot_id=r["remote_id"]) for r in rows]
        st.download_button("Export JSON", json.dumps(payload, ensure_ascii=False, indent=2),
                           f"{mode}_crm_records.json", "application/json")
    else:
        st.info("Approved analyses will appear here.")
    for row in rows:
        data = json.loads(row["data"])
        with st.expander(f'{data["contact"]["company"]} · {row["email"]} · {data["rating"]["score"]}/100'):
            details(data, row["run_id"])
            if row["remote_id"]:
                st.success("HubSpot contact ID " + row["remote_id"])
            elif mode == "live":
                st.caption("HubSpot matches by email and updates first name (full name), company and job title. Notes, score and draft remain local.")
                if not services.setting("HUBSPOT_ACCESS_TOKEN"):
                    st.info("Set HUBSPOT_ACCESS_TOKEN to enable optional sync.")
                else:
                    confirmed = st.checkbox("I verified this email and authorize HubSpot changes.", key="sync"+row["run_id"])
                    if st.button("Sync to HubSpot", disabled=not confirmed, key="push"+row["run_id"]):
                        store.sync(row["run_id"])
                        st.rerun()
    old = crm_path(mode == "demo")
    if old.exists():
        with st.expander("Version 1 archive · read only"):
            st.json(load_records(old))


def tools_page(mode):
    st.subheader("Local MCP server")
    st.caption("The app starts a local server over stdio for each call. No public port or MCP API key is needed.")
    if st.button("Discover tools & check CRM", type="primary"):
        with st.spinner("Connecting to mini-rox…"):
            tools = mcp_client.call()
            summary = mcp_client.call("crm_summary", mode=mode)
        st.success(f'{len(tools)} tools available · {summary["approved"]} approved · {summary["synced"]} synced')
        for name, description in tools.items():
            st.markdown(f"**`{name}`**")
            st.text(description)
    st.subheader("Service configuration")
    for service, key in (services.KEYS | services.INTEGRATIONS).items():
        st.text(f"{service}  ·  {'Configured' if services.setting(key) else 'Not configured'}")
    st.caption("This checks local settings only. See README.md for setup.")


st.sidebar.title("mini-Rox")
st.sidebar.caption("Version 2 · MCP Sales Workspace")
mode = "demo" if st.sidebar.radio("Mode", ["Offline demo", "Live analysis"]) == "Offline demo" else "live"
page = st.sidebar.radio("Navigation", ["Lead analysis", "CRM records", "MCP tools"])
st.title(page)
st.caption("Offline demo · Fictional scenarios, preset answers and real local MCP scoring." if mode == "demo" else
           "Live analysis · Use authorized data only. Model and search requests may incur charges.")
try:
    with workspace() as store:
        if page == "MCP tools":
            tools_page(mode)
        elif page == "CRM records":
            crm(store, mode)
        else:
            analyze(store, mode)
except Exception as error:
    st.error(services.explain(error))
