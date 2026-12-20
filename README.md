# mini-Rox

mini-Rox is a local sales research assistant built with Python, Streamlit and LangGraph. Enter a company domain and contact notes to see a lead profile, the website excerpts behind it and a six-part score. For leads that score at least 60 out of 100, mini-Rox drafts an introductory email and saves the record locally. It never sends email.

## How it works

```mermaid
flowchart TD
    A[Streamlit or CLI] --> B{Research source}
    B -->|Company website| C[Extract public HTML with Beautiful Soup]
    B -->|Google Search| D[Collect cited evidence with Gemini]
    B -->|Notes only| E[Build lead profile]
    C --> E
    D --> E
    E --> F[Model evaluates six criteria]
    F --> G{Python calculates score}
    G -->|Below 60| H[Show analysis]
    G -->|60 or higher| I[Draft email and save to JSON]
    I --> H
```

LangGraph routes each lead through research, qualification and drafting. Pydantic validates the model output. Python applies the scoring weights so the total always matches the individual awards.

## Quick start

Use Python 3.14 on macOS or Linux. The offline demo works without an API key.

```bash
git clone https://github.com/lupingblaine/mini-rox.git
cd mini-rox
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/streamlit run app.py
```

Open [mini-Rox](http://127.0.0.1:8501). Press Control + C in the terminal to stop the server. For live analysis, [configure a model](#configure-a-model).

## Try both outcomes

Choose **Offline demo** and click **Analyze lead**. Microsoft and Walmart are real companies. The demo contacts, job roles, purchasing needs and scores are fictional. The offline demo uses preset results and makes no API calls.

- **Microsoft** scores 70. The sales operations director wants to automate weekly CRM updates. Open **CRM records** to review the saved profile and email draft.
- **Walmart** scores 0. The retail intern has no purchasing authority or stated automation need. The workflow stops after scoring.

In **Live analysis**, choose Gemini or OpenAI and enter a contact, company, title, email and optional notes. Include any known headcount, funding stage, purchase authority and workflow problems. The provider receives the contact details and notes. Only share data you have permission to use. API charges may apply.

A score of 60 or higher generates an email draft and saves the lead. A matching email updates the existing record. Lower scores leave existing records unchanged. Each mode has its own JSON file. This app is intended for local use by one person. Avoid simultaneous writes from multiple windows.

## Research a company

Choose **Live analysis** and select **Company website**. Enter the company name and official domain, such as Rox and rox.com. Fill in the contact details, add notes about buying authority and workflow needs, then click **Analyze lead**. Open **Website evidence** to compare the profile with the page excerpts and original links.

The app reads the HTTPS homepage and up to two linked company, funding, news or team pages. It sends no contact information to those sites. Only the selected model processes the excerpts and contact details, in separate requests. Industry, headcount and funding come from the website. Contact responsibilities and needs come from your notes. This mode makes three model requests plus a fourth for a qualifying draft. Ordinary model usage applies. It needs no separate search API or search quota.

Each excerpt is limited to 4,000 characters. Public HTML can be incomplete, outdated or unavailable on JavaScript-heavy sites. Verify the domain and check the sources. Missing facts should appear as Unknown. Select **Notes only** to skip the website and use your inputs. If the website cannot be read, the workflow stops without saving a new record.

For a single matching company in a custom file, run:

```bash
.venv/bin/python main.py --live --file prospects.json --website --domain rox.com
```

### Optional Google Search

Choose **Google Search** instead of **Company website** to use Gemini grounding. Enter a company and, for names that may match several businesses, its official domain (for example, Rox and rox.com). Keep unverified headcount guesses out of Notes. Complete the contact fields and click **Analyze lead**.

The Google Search step uses the [Gemini Google Search tool](https://ai.google.dev/gemini-api/docs/google-search) and your existing GEMINI_API_KEY, even if you select OpenAI for analysis. It sends only the company name and optional domain as company identifiers. The selected model receives the contact details and cited search evidence. Google may charge for search and model usage. A 429 response means you should check [Google AI Studio limits](https://aistudio.google.com/rate-limit). If search fails or returns no citations, the workflow stops before saving. Select **Notes only** to run a separate notes-only analysis.

Inspect **Google Search evidence** for the statements and links behind the research. Sources can be outdated or refer to a different business. The model is instructed to mark missing or contradictory company facts as Unknown. Review estimates before relying on them. Saved links are snapshots and may expire.

## How scoring works

The model returns six yes/no decisions. Python applies the weights in scoring.py, adds the points, and compares the sum with the 60-point threshold. Unknowns earn zero. A lead title alone does not prove management responsibility.

| Criterion | Points |
| --- | ---: |
| 20–500 employees | 20 |
| Seed through Series C | 10 |
| Target industry | 20 |
| Medium or high buying authority | 20 |
| Manager or above | 10 |
| Process inefficiency or automation need | 20 |

The rubric fixes arithmetic errors. Individual judgments can still be wrong. Historical records retain their original score until a new qualifying analysis replaces them.

## Configure a model

Get a key from [Google AI Studio](https://aistudio.google.com/apikey) or the [OpenAI platform](https://platform.openai.com/api-keys). To add or replace a Gemini key, run the first command, paste the key at the hidden prompt and press Enter. Use the second command to check which keys are present locally.

```bash
.venv/bin/python main.py --setup
.venv/bin/python main.py --check
```

For OpenAI, add `--provider openai` to the setup command. See `.env.example` for the variable names. Keep `.env` private. The local check does not validate keys online.

## Run from the command line

```bash
.venv/bin/python main.py
.venv/bin/python main.py --live
.venv/bin/python main.py --live --file prospects.json --all
```

The first command runs both offline examples. The second sends the first example to Gemini. For the third, create `prospects.json` using the structure in `prospects.example.json`. The command processes all entries and may incur multiple API charges. Add `--provider openai` to use OpenAI.

To search for the first contact in a custom file, run `.venv/bin/python main.py --live --file prospects.json --search --domain rox.com` with the matching domain. For a batch, use --search --all without a shared domain.

Run `.venv/bin/python -m unittest test_version1` to test scoring, search handling and the UI using mock responses and temporary files.

## Project files

- `main.py` defines the shared state, three agents, scoring threshold and JSON storage.
- `scoring.py` defines the six criteria and calculates the total.
- `website.py` loads public HTTPS pages and extracts text and source links.
- `services.py` reads settings and creates model clients.
- `app.py` displays the input form, analysis and saved leads.
- `demo_crm_records.json` holds offline examples. `crm_records.json` holds results from live analysis.


## Background

This learning project builds on the [Analytics Vidhya sales workflow tutorial](https://www.analyticsvidhya.com/blog/2026/05/ai-workflows-for-sales-teams-using-langgraph/) with a Streamlit interface, website research, Gemini support and itemized scoring.
