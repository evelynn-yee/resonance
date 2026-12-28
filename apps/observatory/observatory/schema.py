"""Additive SQLite migration. No raw model output or transcript table."""
PROCESSOR_SCHEMA = (
    """CREATE TABLE jobs (
        id TEXT PRIMARY KEY, scope TEXT NOT NULL, event_id TEXT NOT NULL,
        candidate_id TEXT NOT NULL, fingerprint TEXT NOT NULL, revision TEXT NOT NULL,
        created TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('queued','running','done')),
        case_number INTEGER, origin TEXT, decision TEXT, rule TEXT, finished TEXT,
        UNIQUE(scope,event_id,candidate_id))""",
    """CREATE TABLE pending_samples (
        job_id TEXT PRIMARY KEY REFERENCES jobs(id), payload TEXT NOT NULL)""",
    "CREATE INDEX queue_order ON jobs(state,created)",
    """CREATE TABLE attempts (
        id INTEGER PRIMARY KEY, job_id TEXT NOT NULL REFERENCES jobs(id),
        started TEXT NOT NULL, finished TEXT, outcome TEXT)""",
    "CREATE INDEX attempts_by_job ON attempts(job_id)",
    """CREATE TABLE records (
        seq INTEGER PRIMARY KEY, job_id TEXT UNIQUE NOT NULL REFERENCES jobs(id),
        evidence TEXT NOT NULL, score TEXT, protected INTEGER NOT NULL,
        seed INTEGER NOT NULL, prior_evidence TEXT,
        superseded_by TEXT REFERENCES jobs(id))""",
    """CREATE TABLE reviews (
        job_id TEXT PRIMARY KEY REFERENCES jobs(id), evidence TEXT NOT NULL,
        score TEXT, protected INTEGER NOT NULL, prior_evidence TEXT)""",
    """CREATE TABLE links (
        job_id TEXT NOT NULL REFERENCES jobs(id), target TEXT NOT NULL REFERENCES jobs(id),
        relation TEXT NOT NULL, PRIMARY KEY(job_id,target,relation))""",
    "CREATE INDEX linked_to ON links(target)",
)

LIVE_SCHEMA = (
    "ALTER TABLE attempts ADD COLUMN model TEXT",
    "ALTER TABLE attempts ADD COLUMN mode TEXT",
    "ALTER TABLE attempts ADD COLUMN latency_ms INTEGER",
    "ALTER TABLE reviews ADD COLUMN verified_f INTEGER",
    "CREATE TABLE runtime (id INTEGER PRIMARY KEY, active TEXT, paused TEXT)",
    "INSERT INTO runtime(id) VALUES(1)",
)

OPERATOR_SCHEMA = (
    """CREATE TABLE activations (
        seq INTEGER PRIMARY KEY, revision TEXT NOT NULL, created TEXT NOT NULL)""",
    """CREATE TABLE resolutions (
        job_id TEXT PRIMARY KEY REFERENCES jobs(id), disposition TEXT NOT NULL,
        note TEXT NOT NULL, created TEXT NOT NULL)""",
    "CREATE INDEX job_history ON jobs(created DESC)",
)

# No existing record is automatically available for person-card interpretation.
CARD_SCHEMA = (
    """CREATE TABLE card_sources (
        job_id TEXT PRIMARY KEY REFERENCES records(job_id) ON DELETE CASCADE,
        observer TEXT NOT NULL, subject TEXT NOT NULL, CHECK(observer <> subject))""",
    "CREATE INDEX card_pair ON card_sources(observer,subject)",
)

# A fresh grant on every assignment prevents old suggestions from resurfacing.
LIBRARY_SCHEMA = (
    "ALTER TABLE card_sources RENAME TO old_sources",
    """CREATE TABLE card_sources (
        job_id TEXT PRIMARY KEY REFERENCES records(job_id) ON DELETE CASCADE,
        observer TEXT NOT NULL, subject TEXT NOT NULL,
        grant_id TEXT UNIQUE NOT NULL DEFAULT (lower(hex(randomblob(16)))))""",
    "INSERT INTO card_sources(job_id,observer,subject) SELECT * FROM old_sources",
    "DROP TABLE old_sources",
    "CREATE INDEX card_pair ON card_sources(observer,subject)",
    """CREATE TABLE library (
        id INTEGER PRIMARY KEY, observer TEXT NOT NULL, subject TEXT NOT NULL,
        kind TEXT NOT NULL CHECK(kind IN ('soul','person','relationship')),
        CHECK((observer=subject)=(kind='soul')), UNIQUE(observer,subject,kind))""",
    "INSERT OR IGNORE INTO library(observer,subject,kind) SELECT observer,observer,'soul' FROM card_sources",
    *("INSERT OR IGNORE INTO library(observer,subject,kind) "
      f"SELECT observer,subject,'{kind}' FROM card_sources" for kind in ('person','relationship')),
    """CREATE TABLE readings (
        id INTEGER PRIMARY KEY, card INTEGER NOT NULL REFERENCES library,
        grant_id TEXT NOT NULL, started TEXT NOT NULL, finished TEXT,
        revision TEXT, model TEXT NOT NULL, state TEXT NOT NULL, error TEXT,
        field TEXT, value TEXT, basis TEXT, reason TEXT, reviewed TEXT)""",
    """CREATE TABLE changes (
        id INTEGER PRIMARY KEY, card INTEGER NOT NULL REFERENCES library,
        field TEXT NOT NULL, value TEXT, author TEXT NOT NULL, created TEXT NOT NULL,
        reading INTEGER REFERENCES readings)""",
    "CREATE INDEX card_history ON changes(card,field,id)",
)

TIER_SCHEMA = (
    "ALTER TABLE runtime ADD COLUMN card_models TEXT",
    "ALTER TABLE readings ADD COLUMN pipeline TEXT",
    "ALTER TABLE readings ADD COLUMN router TEXT",
    "ALTER TABLE readings ADD COLUMN route TEXT",
)

# Legacy changes were replacements within a field, never independent facts.
TIMELINE_SCHEMA = (
    "ALTER TABLE changes ADD COLUMN fact TEXT NOT NULL DEFAULT 'legacy'",
    "ALTER TABLE changes ADD COLUMN valid_from TEXT",
    "ALTER TABLE changes ADD COLUMN valid_until TEXT",
    "ALTER TABLE changes ADD COLUMN disputed INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE changes ADD COLUMN recorded TEXT",
    "UPDATE changes SET recorded=created",
    "CREATE INDEX fact_history ON changes(card,field,fact,id)",
)

UNDERSTANDING_SCHEMA = (
    """CREATE TABLE understandings (
        id INTEGER PRIMARY KEY, card INTEGER NOT NULL REFERENCES library, field TEXT NOT NULL,
        context TEXT NOT NULL, model TEXT NOT NULL, created TEXT NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('pending','approved','dismissed','retired')),
        hypothesis TEXT NOT NULL, reason TEXT NOT NULL, citations TEXT NOT NULL, reviewed TEXT)""",
    "CREATE INDEX understanding_field ON understandings(card,field,context,state)",
)
