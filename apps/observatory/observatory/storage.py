"""SQLite connections, migrations and synthetic diagnostics."""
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
from .schema import (PROCESSOR_SCHEMA, LIVE_SCHEMA, OPERATOR_SCHEMA, CARD_SCHEMA,
                     LIBRARY_SCHEMA, TIER_SCHEMA, TIMELINE_SCHEMA, UNDERSTANDING_SCHEMA, SPACE_SCHEMA, REFLECTION_SCHEMA,
                     EXTERNAL_SCHEMA, EVIDENCE_SCHEMA, REJECTION_SCHEMA, INTERPRETATION_SCHEMA, MEMORY_SCHEMA, NOTEBOOK_SCHEMA,
                     DIRECTORY_SCHEMA, RETIRE_MANUAL)


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    instance_name: str = Field(min_length=1, max_length=48, pattern=r"^[^\x00-\x1f\x7f]+$")


def mock_score() -> dict:
    """Fixed output for one built-in fixture. No network, user input or routing."""
    return dict(E=0, R=0, P=1, D=1, N=1, V=1, F=0, challenge=False, seed=True,
                uncertain=False, why="A specific creative question remains open.")


FIXTURE = "Could a pause in a melody sound like a question?"
MIGRATIONS = (
    ("CREATE TABLE checks (id INTEGER PRIMARY KEY, token TEXT NOT NULL UNIQUE, "
     "created_utc TEXT NOT NULL, fixture TEXT NOT NULL, output TEXT NOT NULL)",),
    PROCESSOR_SCHEMA, LIVE_SCHEMA, OPERATOR_SCHEMA, CARD_SCHEMA, LIBRARY_SCHEMA, TIER_SCHEMA,
    TIMELINE_SCHEMA, UNDERSTANDING_SCHEMA, SPACE_SCHEMA, REFLECTION_SCHEMA, EXTERNAL_SCHEMA, EVIDENCE_SCHEMA, REJECTION_SCHEMA,
    INTERPRETATION_SCHEMA, MEMORY_SCHEMA, NOTEBOOK_SCHEMA, RETIRE_MANUAL,
)

# Pin this baseline to v18. Future migrations are still applied in order.
BASELINE_VERSION = 18
BASELINE = (*MIGRATIONS[0], *PROCESSOR_SCHEMA, *LIVE_SCHEMA, *OPERATOR_SCHEMA,
            *DIRECTORY_SCHEMA, *EXTERNAL_SCHEMA, *MEMORY_SCHEMA, *NOTEBOOK_SCHEMA)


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
            if not 0 <= version <= len(MIGRATIONS):
                raise RuntimeError("Unsupported database version; check your image and backup")
            if version == 0 and len(MIGRATIONS) >= BASELINE_VERSION:
                for statement in BASELINE:
                    db.execute(statement)
                version = BASELINE_VERSION
                db.execute(f"PRAGMA user_version={version}")
            for index, statements in enumerate(MIGRATIONS[version:], start=version + 1):
                for statement in statements:
                    db.execute(statement)
                if index == BASELINE_VERSION and db.execute('PRAGMA foreign_key_check').fetchone():
                    raise RuntimeError('Broken foreign keys during archive migration')
                db.execute(f"PRAGMA user_version={index}")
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
            if version != len(MIGRATIONS):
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
