# mini-Rox | Version 2

A local sales research workspace built with Python, Streamlit, LangGraph, SQLite and the Model Context Protocol (MCP). Research a company, inspect the evidence behind a lead profile, review a six-part score and decide whether to keep the email draft in your CRM. The app never sends email.

## What's new in 2.0

Qualified leads now wait for your approval. Resume a review after restarting the app, inspect five local MCP tools, and export approved contacts from SQLite. Auto mode lets the model choose between your notes and the company website. Tavily research and HubSpot sync are optional.

[Read the changelog and Version 1 upgrade guide](CHANGELOG.md)

## Start locally

From the project directory on macOS or Linux, use Python 3.14. Skip environment creation if you already have a working virtual environment.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/streamlit run app.py
```

Open [the local workspace](http://127.0.0.1:8501). Streamlit starts the MCP server automatically for each tool call. There is no separate server setup or MCP key.

1. Choose **Offline demo** and run Microsoft. The fictional scenario scores 70. The workflow pauses before saving.
2. Refresh the page and select the pending run under **Research history**. Review the draft and click **Approve & save** or **Reject**.
3. Try Walmart. Its fictional intern scores zero, so the workflow skips drafting and approval. Offline mode uses preset model decisions and real MCP scoring, with no network calls.
4. Open **CRM records** for approved leads and JSON export. The **Version 1 archive** displays original JSON files read-only. They are never automatically approved, imported or synced.
5. Open **MCP tools** and click **Discover tools & check CRM** for a live protocol check.

## Workflow

```mermaid
flowchart TD
    A[Streamlit or CLI] --> B{Research choice}
    B -->|Website, Google or Tavily| C[MCP research tool]
    B -->|Notes| D[Research]
    B -->|Auto| M{Model tool selection}
    M -->|Approved domain| C
    M -->|Use notes| D
    C --> D
    D --> E[Classify six criteria]
    E --> F[MCP score_lead]
    F -->|Below 60| G[History only]
    F -->|60 or higher| H[Draft email]
    H --> I{LangGraph interrupt}
    I -->|Reject| G
    I -->|Approve| J[SQLite CRM]
    J -->|Separate confirmation| K[HubSpot contact]
```

Each analysis has a unique thread ID. The local LangGraph checkpointer resumes pending reviews after a restart without repeating research or model calls. Duplicate approvals for a completed run are rejected. A new approved run for the same email replaces its record in that mode. Rejection and low scores leave earlier approvals intact.

## Live analysis and credentials

Choose Gemini (default) or OpenAI. Register only for the services you use. Use [Google AI Studio](https://aistudio.google.com/apikey) or the [OpenAI dashboard](https://platform.openai.com/api-keys) for model credentials. Existing .env values still work. Paste new values at the hidden terminal prompt. Run the setup command only for the key you need to add or replace.

```bash
.venv/bin/python main.py --setup --service gemini
.venv/bin/python main.py --setup --service openai
.venv/bin/python main.py --setup --service tavily
.venv/bin/python main.py --setup --service hubspot
.venv/bin/python main.py --check
```

The check reports local configuration only. See [.env.example](.env.example) for names. Never commit credentials or customer files. Live requests may cost money. Submit only information you have permission to process.

| Source | How it works |
| --- | --- |
| Company website | Enter a domain such as rox.com. Python reads up to three public HTTPS pages. No search API key is needed. |
| Auto | The selected model sees the company, domain and notes and selects either the website tool or notes. Only your entered domain can be fetched. |
| Notes only | The model uses your supplied information without external retrieval. |
| Google Search | Gemini grounding uses the company name and optional domain. A 429 error may indicate insufficient search quota. |
| Tavily Search | Add TAVILY_API_KEY from the [Tavily console](https://app.tavily.com/). One basic request uses the company name and fixed search terms to retrieve up to five excerpts. |

For external research, the model receives company evidence and contact notes in separate calls. Inspect source links and dates before approval. Website excerpts are limited to 4,000 characters per page. Dynamic content, conflicting sources and incomplete data can affect the profile. If retrieval fails, choose another source explicitly.

## Scoring and review

The model returns six booleans. Python applies fixed weights in [scoring.py](scoring.py). Missing evidence should earn zero. The sum is deterministic for the same inputs, while individual model decisions may vary.

| Criterion | Points |
| --- | ---: |
| 20–500 employees | 20 |
| Seed through Series C | 10 |
| SaaS, B2B technology, marketing agency or professional services | 20 |
| Medium or high buying authority | 20 |
| Manager or above | 10 |
| Process inefficiency or automation need | 20 |

## MCP integration

The Python SDK connects [mcp_client.py](mcp_client.py) to [mcp_server.py](mcp_server.py) over stdio. It initializes a session, discovers tool schemas and invokes the requested tool. The model can choose the website in Auto mode. The workflow explicitly dispatches the other tools. The MCP server cannot approve leads, push to HubSpot or send email.

| Tool | Inputs | Returns |
| --- | --- | --- |
| research_website | domain | Public excerpts and source URLs |
| google_search | company, optional domain | Cited Google results |
| tavily_search | company | Search excerpts and links |
| score_lead | matches, profile | Per-criterion points and sum |
| crm_summary | demo or live mode | Approved and synced counts only |

Run `.venv/bin/python main.py --tools` to discover the tools. To attach a trusted local MCP host, replace both paths in this example with absolute paths on your machine. Search tools can use your configured API quotas.

```json
{
  "mcpServers": {
    "mini-rox": {
      "command": "/absolute/path/mini-rox/.venv/bin/python",
      "args": ["/absolute/path/mini-rox/mcp_server.py"]
    }
  }
}
```

## HubSpot and storage

Use a test account first. Create a [HubSpot service key](https://developers.hubspot.com/changelog/legacy-private-app-creation-sunset) with contact write access (crm.objects.contacts.write). Set HUBSPOT_ACCESS_TOKEN. In **Live analysis → CRM records**, verify the email, confirm the change and select **Sync to HubSpot**. The app updates by email, creates on HTTP 404 and stores the returned ID. Sync writes the contact's full name into firstname, company and job title. It leaves notes, scores and drafts local. Demo and reserved example addresses are excluded. After a timeout, check HubSpot before retrying.

For single-user local operation only. The app stores workflow checkpoints, including rejected and unfinished analyses, in workflow.sqlite. The run index and approved contacts are in crm.sqlite. Data is stored in plaintext. Keep both databases private and back them up together. Rejection does not erase history. The web app has no multi-user authentication.

## CLI and tests

```bash
.venv/bin/python main.py
.venv/bin/python main.py --live --file prospects.json --website --domain rox.com
.venv/bin/python main.py --live --file prospects.json --auto --domain rox.com
.venv/bin/python main.py --live --file prospects.json --tavily --all
.venv/bin/python -m pytest -q
```

Use [prospects.example.json](prospects.example.json) as a template for your own prospects.json. The CLI defaults to notes for live input. Use --search for optional Google grounding. Enter y to approve, n to reject, or press Enter to review later in the web app. Tests use synthetic data, mocked cloud services, temporary databases and a real local MCP subprocess.

Inspired by the [Analytics Vidhya sales automation tutorial](https://www.analyticsvidhya.com/blog/2026/05/ai-workflows-for-sales-teams-using-langgraph/).
