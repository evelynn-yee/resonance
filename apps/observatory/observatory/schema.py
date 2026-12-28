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
