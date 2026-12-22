# mini-Rox changelog

## 2.0.0 · 2026-12-22

**Review qualified leads before they enter the CRM.** In Version 1, a score of 60 or higher automatically saved the lead. Version 2 drafts the email and pauses for your decision. You can close the app, return to **Research history** and finish the review without repeating model calls.

### What changed

| Area | Version 1 | Version 2 |
| --- | --- | --- |
| Research | Manually choose notes, a website or Google Search | Also choose Tavily or let the model select between notes and the domain you provide |
| Scoring | Python calculates six weighted criteria | The same rules run through a local MCP tool, including in the offline demo |
| Approval | Qualifying leads save automatically | Approve or reject each draft. Scores below 60 skip drafting and stay in history |
| Storage | Local JSON files | SQLite checkpoints and contact records, with JSON export |
| HubSpot | Local records only | Optional, separately confirmed sync for approved live contacts |

### MCP tools

The app now uses the official Python MCP SDK over stdio. Run `.venv/bin/python main.py --tools` or open **MCP tools → Discover tools & check CRM** to inspect the five tools.

- `research_website` reads public pages on the supplied domain.
- `google_search` and `tavily_search` retrieve external evidence when explicitly selected.
- `score_lead` applies the fixed weights and returns the breakdown.
- `crm_summary` returns approved and synced counts for the selected mode.

Auto mode cannot choose a paid search tool. Approval and HubSpot writes remain under user control. The app never sends email.

### Upgrade from Version 1

1. Stop the previous Streamlit process. From the project root, run `.venv/bin/python -m pip install -r requirements.txt` and restart with `.venv/bin/streamlit run app.py`.
2. Keep your existing `.env`. Website research uses your existing model key. Tavily and HubSpot each require a separate credential only if you enable them. See the [setup guide](README.md#live-analysis-and-credentials).
3. Open **CRM records → Version 1 archive** in the matching mode to view old JSON records. They remain read-only and are never automatically imported or synced.
4. Back up both `crm.sqlite` and `workflow.sqlite` together after stopping the app. They contain plaintext customer data, including pending and rejected research. Keep both files private.

### Verification and limits

Run `.venv/bin/python -m pytest -q` to check scoring, routing, approval and resume, website extraction, Streamlit interactions, external API error handling and local MCP communication. The suite uses temporary databases and mocks cloud requests. Live Google Search depends on project quota. Verify HubSpot writes in a test account before using real contacts.

## 1.0.0 · 2026-12-19

[Initial GitHub version](https://github.com/lupingblaine/mini-rox/commit/22c6080) introduced the Streamlit and CLI workflows, company website extraction, Gemini and OpenAI support, six weighted criteria, email drafts and JSON storage.
