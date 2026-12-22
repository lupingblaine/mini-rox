"""Persist workflow checkpoints and approved records separately."""
import json
import sqlite3
from contextlib import contextmanager
from uuid import uuid4
from functools import cached_property

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

import services


@contextmanager
def workspace(root=None):
    root = root or services.ROOT
    with SqliteSaver.from_conn_string(str(root / "workflow.sqlite")) as saver:
        db = sqlite3.connect(root / "crm.sqlite", timeout=10)
        db.row_factory = sqlite3.Row
        try:
            yield Workspace(db, saver)
        finally:
            db.close()


class Workspace:
    def __init__(self, db, saver):
        self.db, self.saver = db, saver
        db.executescript("""
            CREATE TABLE IF NOT EXISTS runs (
                id TEXT PRIMARY KEY, mode TEXT, company TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS contacts (
                mode TEXT, email TEXT, data TEXT, run_id TEXT, remote_id TEXT,
                updated TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(mode,email)
            );
        """)

    def save(self, state, run_id):
        if state.get("decision") != "approved":
            raise services.ServiceError("Approval required before saving.")
        state = {k: v for k, v in state.items() if k != "suggestions"}
        mode = state["mode"]
        email = state["contact"]["email"].strip().lower()
        with self.db:
            self.db.execute("""INSERT INTO contacts(mode,email,data,run_id) VALUES (?,?,?,?)
                ON CONFLICT(mode,email) DO UPDATE SET data=excluded.data, run_id=excluded.run_id,
                updated=CURRENT_TIMESTAMP, remote_id=NULL WHERE contacts.run_id != excluded.run_id""",
                (mode, email, json.dumps(state, ensure_ascii=False), run_id))

    def records(self, mode):
        return self.db.execute("SELECT * FROM contacts WHERE mode=? ORDER BY updated DESC", (mode,)).fetchall()

    def sync(self, run_id):
        row = self.db.execute("SELECT * FROM contacts WHERE mode='live' AND run_id=?", (run_id,)).fetchone()
        if not row or row["remote_id"]:
            raise services.ServiceError("Only approved, unsynced live leads can be synced.")
        contact = json.loads(row["data"])["contact"]
        if contact["email"].lower().split("@")[-1] in ("example.com", "example.org", "example.net"):
            raise services.ServiceError("Example addresses cannot be synced.")
        remote_id = services.sync_contact(contact)
        with self.db:
            self.db.execute("UPDATE contacts SET remote_id=? WHERE run_id=?", (remote_id, run_id))
        return remote_id

    def start(self, contact, provider="demo", source="notes", domain=""):
        from main import build_graph, validate_contact, EXAMPLE
        contact = validate_contact(contact)
        mode = "demo" if provider == "demo" else "live"
        if mode == "demo" and (source != "notes" or contact not in json.loads(EXAMPLE.read_text())):
            raise services.ServiceError("Offline mode only accepts the bundled examples.")
        if source not in ("notes", "website", "auto", "google", "tavily"):
            raise services.ServiceError("Unsupported research source.")
        if source in ("website", "auto"):
            from website import site_host
            domain = site_host(domain)
        model = None if mode == "demo" else services.make_model(provider)
        run_id = uuid4().hex
        graph = build_graph(self, model)
        graph.invoke({"contact": contact, "mode": mode, "source": source,
                      "domain": domain.strip(), "provider": provider},
                     {"configurable": {"thread_id": run_id}})
        with self.db:
            self.db.execute("INSERT INTO runs(id,mode,company) VALUES (?,?,?)",
                            (run_id, mode, contact["company"]))
        return run_id

    @cached_property
    def reviewer(self):
        from main import build_graph
        return build_graph(self)

    def snapshot(self, run_id):
        return self.reviewer.get_state({"configurable": {"thread_id": run_id}})

    def review(self, run_id, approve):
        if not self.snapshot(run_id).interrupts:
            raise services.ServiceError("This run is no longer awaiting review.")
        return self.reviewer.invoke(Command(resume=approve), {"configurable": {"thread_id": run_id}})
