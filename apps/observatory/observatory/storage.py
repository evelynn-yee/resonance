"""SQLite connections, fresh baseline and synthetic diagnostics."""
import json
import os
import sqlite3
import tempfile
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field
from .search import SCHEMA as SEARCH_SCHEMA
from .schema import (PROCESSOR_SCHEMA, LIVE_SCHEMA, OPERATOR_SCHEMA, DIRECTORY_SCHEMA,
                     EXTERNAL_SCHEMA, MEMORY_SCHEMA, NOTEBOOK_SCHEMA, LIFECYCLE, FOUNDATION_SCHEMA)


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    instance_name: str = Field(min_length=1, max_length=48, pattern=r"^[^\x00-\x1f\x7f]+$")


def mock_score() -> dict:
    """Fixed output for one built-in fixture. No network, user input or routing."""
    return dict(E=0, R=0, P=1, D=1, N=1, V=1, F=0, challenge=False, seed=True,
                uncertain=False, why="A specific creative question remains open.")


FIXTURE = "Could a pause in a melody sound like a question?"
# Breaking development baseline. Do not replay the retired manual-card schema or
# silently initialize over unversioned data. The caller chooses new mounts.
SCHEMA_VERSION = 22
BASELINE = (
    "CREATE TABLE checks (id INTEGER PRIMARY KEY, token TEXT NOT NULL UNIQUE, "
    "created_utc TEXT NOT NULL, fixture TEXT NOT NULL, output TEXT NOT NULL)",
    *PROCESSOR_SCHEMA, *LIVE_SCHEMA, *OPERATOR_SCHEMA, *DIRECTORY_SCHEMA,
    *EXTERNAL_SCHEMA, *MEMORY_SCHEMA, *NOTEBOOK_SCHEMA, *LIFECYCLE, *SEARCH_SCHEMA, *FOUNDATION_SCHEMA,
)


class Store:
    def __init__(self, config: Path, data: Path):
        self.config, self.data = config.resolve(), data.resolve()
        self.settings_file = self.config / "settings.json"
        self.db = self.data / "asterkeep.db"
        self.lock = Lock()

    def start(self):
        if (self.config == self.data or self.config in self.data.parents
                or self.data in self.config.parents):
            raise ValueError("Use separate, non-nested configuration and data directories")
        for folder in (self.config, self.data):
            folder.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryFile(dir=folder):
                pass
        if not self.settings_file.exists():
            self._save(Settings(instance_name="Observatory"), create=True)
        self.settings()
        with self.connection(create=True) as db:
            if db.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
                raise RuntimeError("SQLite WAL unavailable; check the local data mount")
            db.execute("BEGIN IMMEDIATE")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0 and not db.execute('SELECT 1 FROM sqlite_master LIMIT 1').fetchone():
                for statement in BASELINE:
                    db.execute(statement)
                db.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            elif version != SCHEMA_VERSION:
                raise RuntimeError('Unsupported database version; use fresh configuration and data directories')
            db.commit()
        self.status()

    @contextmanager
    def connection(self, *, create=False):
        # Never silently create a new empty database if the running mount disappears.
        uri = self.db.as_uri() + ("?mode=rwc" if create else "?mode=rw")
        with closing(sqlite3.connect(uri, uri=True, timeout=3)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db

    def settings(self):
        return Settings.model_validate_json(self.settings_file.read_bytes())

    def update(self, settings: Settings):
        with self.lock:
            self.settings()  # Refuse to cover up an invalid or missing config.
            self._save(settings)

    def _save(self, settings: Settings, *, create=False):
        with tempfile.NamedTemporaryFile(dir=self.config, delete=False) as tmp:
            path = Path(tmp.name)
            try:
                tmp.write((settings.model_dump_json(indent=2) + "\n").encode())
                tmp.flush()
                os.fsync(tmp.fileno())
                if create:
                    os.link(path, self.settings_file)
                else:
                    os.replace(path, self.settings_file)
            finally:
                path.unlink(missing_ok=True)

    def status(self):
        settings = self.settings()
        if not all(os.access(d, os.W_OK | os.X_OK) for d in (self.data, self.config)):
            raise PermissionError("Check mount ownership")
        with self.connection() as db:
            db.execute("BEGIN")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version != SCHEMA_VERSION:
                raise RuntimeError("Unexpected schema version")
            total = db.execute("SELECT count(*) FROM checks").fetchone()[0]
            rows = db.execute("SELECT * FROM checks ORDER BY id DESC LIMIT 5").fetchall()
        recent = [dict(row) | {"output": json.loads(row["output"])} for row in rows]
        return dict(instance_name=settings.instance_name, schema_version=version,
                    scorer="mock", profile=None, checks=total, recent=recent)

    def run_check(self):
        token = uuid4().hex
        now = datetime.now(UTC).isoformat(timespec="seconds")
        with self.connection() as db:
            db.execute("INSERT INTO checks(token,created_utc,fixture,output) VALUES(?,?,?,?)",
                       (token, now, FIXTURE, json.dumps(mock_score())))
        return token
