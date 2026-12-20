"""Run .venv/bin/streamlit run app.py"""
import json
import streamlit as st

import services
from main import EXAMPLE, THRESHOLD, build_graph, crm_path, load_records, validate_contact

st.set_page_config(page_title="mini-Rox · Sales Workspace", layout="wide")


def details(data):
    c = data["contact"]
    st.subheader(c["company"])
    st.text(f'{c["name"]}  /  {c["role"]}  ·  {c["email"]}')
    if c.get("notes"):
        st.text(c["notes"])
    score = data["rating"]["score"]
    left, right = st.columns([1, 3])
    left.metric("Lead score", f"{score} / 100")
    right.caption(f"Score breakdown · Auto-save at {THRESHOLD}+")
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
        st.markdown("#### Website evidence" if website else "#### Google Search evidence")
        st.caption("Check the company, dates and estimates before relying on these claims.")
        if data.get("suggestions"):
            st.components.v1.html(data["suggestions"], height=120, scrolling=True)
        for i, source in enumerate(data["sources"], 1):
            if website:
                with st.expander(f"Page excerpt {i}"):
                    st.text(source["text"])
            else:
                st.text(source["text"])
            st.link_button(f"{i}. {source['title']}", source["url"])
    if data.get("draft"):
        draft = data["draft"]
        st.divider()
        st.markdown("#### Email draft")
        st.text(draft["subject"])
        st.text(draft["body"])
        st.caption("Suggested next step")
        st.text(draft["next_steps"])
        st.caption("Draft only. No email has been sent.")


st.sidebar.title("mini-Rox")
st.sidebar.caption("Version 1 · Sales Workspace")
demo = st.sidebar.radio("Mode", ["Offline demo", "Live analysis"]) == "Offline demo"
page = st.sidebar.radio("Navigation", ["Lead analysis", "CRM records"])
path = crm_path(demo)
st.sidebar.caption(f"Local file · {path.name}")
st.title(page)
st.caption("Microsoft and Walmart are real companies. The contacts, roles, needs and scores in this demo are fictional." if demo else
           "Model and search requests may incur charges. Share only data you have permission to use.")
try:
    if page == "CRM records":
        records = load_records(path)
        st.subheader(f"Saved leads · {len(records)}")
        for record in reversed(records):
            c = record["contact"]
            with st.expander(f'{c["company"]} · {c["name"]} · {record["rating"]["score"]}/100'):
                details(record)
    else:
        a, b = st.columns([2, 3], gap="large")
        source, domain = "Notes only", ""
        with a:
            if demo:
                examples = json.loads(EXAMPLE.read_text())
                idx = st.selectbox("Example company", range(len(examples)), format_func=lambda i: examples[i]["company"])
                contact = examples[idx]
                st.text(contact["notes"])
                provider = "demo"
            else:
                provider = st.selectbox("Model provider", list(services.KEYS), format_func={"gemini": "Gemini", "openai": "OpenAI"}.get)
                contact = dict(company=st.text_input("Company name"), name=st.text_input("Contact name"),
                               role=st.text_input("Job title"), email=st.text_input("Email"),
                               notes=st.text_area("Notes", placeholder="Headcount, purchasing responsibilities, current workflows and needs"))
                source = st.radio("Research source", ["Company website", "Notes only", "Google Search"])
                if source == "Company website":
                    domain = st.text_input("Official domain", placeholder="rox.com")
                    st.caption("Reads up to three public pages. Only the selected model receives contact details and page excerpts. No Google Search needed.")
                elif source == "Google Search":
                    domain = st.text_input("Official domain (optional)", placeholder="rox.com")
                    st.caption("Google Search uses Gemini and requires search quota. Only the company name and domain go to the search step.")
            st.caption(f"Leads scoring {THRESHOLD} or higher are saved automatically. A matching email updates the existing record.")
            if st.button("Analyze lead", type="primary", width="stretch"):
                st.session_state.pop("analysis_en", None)
                with st.spinner("Building the profile and scoring the lead…"):
                    customer = validate_contact(contact)
                    model = None if demo else services.make_model(provider)
                    result = build_graph(model, path, search=source == "Google Search",
                                         domain=domain, use_website=source == "Company website").invoke({"contact": customer})
                    st.session_state.analysis_en = (provider, contact, source, domain, result)
        with b:
            previous = st.session_state.get("analysis_en")
            if previous and previous[:4] == (provider, contact, source, domain):
                result = previous[4]
                with st.container(border=True):
                    details(result)
                    if "draft" in result:
                        st.success("Saved to CRM records.")
                    else:
                        st.info("Below the score threshold. No record saved.")
            else:
                st.info("Select Analyze lead to see the profile, score and any email draft.")
except Exception as error:
    st.error(services.explain(error))
