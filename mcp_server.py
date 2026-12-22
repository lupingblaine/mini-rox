"""Local tools only. No HTTP listener and no tool to approve or sync contacts."""
import sys
import sqlite3
from pathlib import Path
from typing import Literal

from mcp.server.fastmcp import FastMCP

import scoring
import services
import website

server = FastMCP("mini-rox", log_level="ERROR")
ROOT = services.ROOT


def safely(function, *args):
    try:
        return function(*args)
    except services.ServiceError as error:
        return {"error": str(error)}
    except Exception:
        return {"error": "Tool execution failed. Check the input and service configuration."}


@server.tool()
def research_website(domain: str) -> dict:
    """Read public HTTPS pages on one company domain and return attributed excerpts."""
    return safely(website.research_site, domain)


@server.tool()
def google_search(company: str, domain: str = "") -> dict:
    """Request Google Search evidence using Gemini grounding quota."""
    return safely(services.search_company, company, domain)


@server.tool()
def tavily_search(company: str) -> dict:
    """Search for public company facts using Tavily Basic Search."""
    return safely(services.tavily_search, company)


@server.tool()
def score_lead(matches: scoring.Criteria, profile: dict) -> dict:
    """Apply the six fixed qualification weights and return an itemized score."""
    return safely(scoring.calculate, matches.model_dump(), profile)


@server.tool()
def crm_summary(mode: Literal["demo", "live"] = "demo") -> dict:
    """Count approved and synced leads without returning contacts or credentials."""
    path = ROOT / "crm.sqlite"
    if not path.exists():
        return {"approved": 0, "synced": 0}
    db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    try:
        total, synced = db.execute("SELECT count(*), count(remote_id) FROM contacts WHERE mode=?", (mode,)).fetchone()
        return {"approved": total, "synced": synced}
    finally:
        db.close()


if __name__ == "__main__":
    if len(sys.argv) > 1:
        ROOT = Path(sys.argv[1]).resolve()
    server.run(transport="stdio")
