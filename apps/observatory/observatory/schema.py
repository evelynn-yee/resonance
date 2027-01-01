"""Schema 22. One receipt per perspective, no synthetic witnesses."""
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
SPACE_SCHEMA = (
    "CREATE TABLE spaces (id TEXT PRIMARY KEY, agent TEXT NOT NULL UNIQUE)",
    "CREATE TABLE steward (singleton INTEGER PRIMARY KEY CHECK(singleton=1), id TEXT NOT NULL, agent TEXT NOT NULL)",
)

EXTERNAL_SCHEMA = (
    """CREATE TABLE external_links (
        id TEXT PRIMARY KEY NOT NULL, space TEXT NOT NULL REFERENCES spaces(id),
        subject TEXT NOT NULL, is_self INTEGER NOT NULL CHECK(is_self IN (0,1)),
        harness TEXT NOT NULL, instance TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('human','agent')),
        external_id TEXT NOT NULL, CHECK(is_self=0 OR kind='agent'),
        UNIQUE(space,harness,instance,kind,external_id))""",
    """CREATE UNIQUE INDEX external_observer ON external_links(harness,instance,kind,external_id)
        WHERE is_self=1""",
)

MEMORY_SCHEMA = (
    '''CREATE TABLE experiences (
        event TEXT PRIMARY KEY, subject TEXT NOT NULL REFERENCES identities(subject),
        perspective TEXT NOT NULL CHECK(perspective IN ('person','self','relationship')),
        scope TEXT NOT NULL CHECK(scope IN ('personal','synthetic')), observed TEXT NOT NULL,
        source TEXT, fingerprint TEXT NOT NULL, replaces TEXT UNIQUE REFERENCES experiences(event),
        state TEXT NOT NULL CHECK(state IN ('pending','kept','review','withdrawn','grouped','abstained')),
        attempts INTEGER NOT NULL DEFAULT 0, reason TEXT)''',
    """CREATE TABLE exchanges (
        event TEXT PRIMARY KEY REFERENCES experiences(event), thread TEXT NOT NULL,
        reply TEXT, arrived REAL NOT NULL, episode TEXT REFERENCES exchanges(event))""",
    'CREATE INDEX exchange_thread ON exchanges(thread,arrived)',
    'CREATE INDEX episode_members ON exchanges(episode)',
    """CREATE TABLE episode_views (event TEXT PRIMARY KEY REFERENCES experiences(event),
        episode TEXT NOT NULL REFERENCES exchanges(event))""",
    'CREATE INDEX views_by_episode ON episode_views(episode)',
    """CREATE TRIGGER immutable_exchange BEFORE UPDATE ON exchanges
        WHEN NEW.event!=OLD.event OR NEW.thread!=OLD.thread OR NEW.arrived!=OLD.arrived
        OR (NEW.episode IS NOT OLD.episode AND OLD.episode IS NOT NULL)
        OR (NEW.reply IS NOT OLD.reply AND NOT (NEW.reply IS NULL AND EXISTS
            (SELECT 1 FROM experiences WHERE event=OLD.event AND state='withdrawn')))
        BEGIN SELECT RAISE(ABORT,'Withdraw the original exchange'); END""",
    'CREATE INDEX work_order ON experiences(state,observed)',
    '''CREATE TABLE memories (
        id INTEGER PRIMARY KEY, subject TEXT NOT NULL REFERENCES identities(subject),
        perspective TEXT NOT NULL CHECK(perspective IN ('person','self','relationship')),
        kind TEXT NOT NULL CHECK(kind IN ('interpretation','card')),
        event TEXT UNIQUE REFERENCES experiences(event), body TEXT NOT NULL, created TEXT NOT NULL,
        salience INTEGER DEFAULT 50 CHECK(typeof(salience)='integer' AND salience BETWEEN 0 AND 100),
        state TEXT NOT NULL CHECK(state IN ('current','retired','review')),
        CHECK((kind='interpretation')=(event IS NOT NULL)))''',
    '''CREATE UNIQUE INDEX one_current_card ON memories(subject,perspective)
       WHERE kind='card' AND state='current' ''',
    'CREATE INDEX local_memories ON memories(subject,perspective,state,kind)',
    '''CREATE TABLE supports (
        derived INTEGER NOT NULL REFERENCES memories, source INTEGER NOT NULL REFERENCES memories,
        PRIMARY KEY(derived,source), CHECK(source < derived))''',
    'CREATE INDEX dependent_memories ON supports(source)',
    '''CREATE TABLE memory_vectors (
        memory INTEGER PRIMARY KEY REFERENCES memories ON DELETE CASCADE,
        model TEXT NOT NULL, revision TEXT NOT NULL, dimensions INTEGER NOT NULL CHECK(dimensions BETWEEN 2 AND 4096),
        embedding BLOB NOT NULL CHECK(length(embedding)=4*dimensions))''',
    '''CREATE TRIGGER retire_embedding AFTER UPDATE OF state ON memories WHEN NEW.state!='current'
       BEGIN DELETE FROM memory_vectors WHERE memory=NEW.id; END''',
    '''CREATE TRIGGER immutable_memory BEFORE UPDATE OF body,kind,event,subject,perspective,created ON memories
       BEGIN SELECT RAISE(ABORT,'Create a new memory revision'); END''',
    """CREATE TRIGGER immutable_receipt BEFORE UPDATE OF source,observed,subject,perspective,event ON experiences
        WHEN NEW.observed IS NOT OLD.observed OR NEW.subject IS NOT OLD.subject OR NEW.event IS NOT OLD.event
          OR NEW.perspective IS NOT OLD.perspective OR (NEW.source IS NOT OLD.source AND
            NOT (NEW.state='withdrawn' AND NEW.source IS NULL))
        BEGIN SELECT RAISE(ABORT,'Supersede the original receipt'); END""",
    """CREATE VIEW memory_content AS SELECT e.source AS experience, m.body AS interpretation,
        m.salience, m.created FROM memories m JOIN experiences e ON m.event=e.event
        WHERE m.kind='interpretation' AND m.state='current' AND e.state='kept'""",
    '''CREATE TABLE reflection_clock (
       singleton INTEGER PRIMARY KEY CHECK(singleton=1), last_success REAL NOT NULL)''',
    'INSERT INTO reflection_clock VALUES(1,0)',
)

# Permission to collect is distinct from worker availability and reader access.
NOTEBOOK_SCHEMA = (
    '''CREATE TABLE notebook (
        singleton INTEGER PRIMARY KEY CHECK(singleton=1),
        capture INTEGER NOT NULL DEFAULT 0 CHECK(capture IN (0,1)),
        episodes INTEGER NOT NULL DEFAULT 0 CHECK(episodes IN (0,1) AND episodes<=capture),
        recall INTEGER NOT NULL DEFAULT 1 CHECK(recall IN (0,1)),
        generation INTEGER NOT NULL DEFAULT 0,
        dream_request TEXT)''',
    'INSERT INTO notebook(singleton) VALUES(1)',
    '''CREATE TABLE dream_runs (
        id INTEGER PRIMARY KEY, finished TEXT NOT NULL, trigger TEXT NOT NULL,
        revised INTEGER, failure TEXT, CHECK((revised IS NULL)!=(failure IS NULL)))''',
    '''CREATE TABLE dream_cards (
        run INTEGER NOT NULL REFERENCES dream_runs, memory INTEGER UNIQUE NOT NULL REFERENCES memories,
        PRIMARY KEY(run,memory))''',
    'CREATE INDEX memory_events ON memories(state,kind,id)',
)

DIRECTORY_SCHEMA = (
    *SPACE_SCHEMA,
    '''CREATE TABLE identities (
        subject TEXT PRIMARY KEY, label TEXT NOT NULL, aliases TEXT NOT NULL,
        version INTEGER NOT NULL DEFAULT 1)''',
)

# Membership controls retrieval, not the validity of an underlying observation.
LIFECYCLE = (
    '''CREATE TABLE lifecycle (
        singleton INTEGER PRIMARY KEY CHECK(singleton=1),
        enabled INTEGER NOT NULL DEFAULT 0 CHECK(enabled IN (0,1)),
        reducing INTEGER NOT NULL DEFAULT 0 CHECK(reducing IN (0,1)),
        threshold INTEGER NOT NULL DEFAULT 5000 CHECK(threshold BETWEEN 3 AND 1000000),
        target INTEGER NOT NULL DEFAULT 3500 CHECK(target BETWEEN 1 AND threshold-1),
        days INTEGER NOT NULL DEFAULT 30 CHECK(days BETWEEN 0 AND 3650))''',
    'INSERT INTO lifecycle(singleton) VALUES(1)',
    'CREATE TABLE memory_pins(memory INTEGER PRIMARY KEY REFERENCES memories(id))',
    """CREATE TABLE relevance (
        memory INTEGER PRIMARY KEY REFERENCES memories(id), fingerprint TEXT NOT NULL,
        redundant INTEGER NOT NULL CHECK(redundant IN (0,1)),
        representative INTEGER REFERENCES memories(id) CHECK(representative!=memory))""",
    'CREATE INDEX representative_links ON relevance(representative)',
    '''CREATE TABLE compact_members (
        memory INTEGER PRIMARY KEY REFERENCES memories(id),
        summary INTEGER NOT NULL REFERENCES memories(id), CHECK(memory!=summary))''',
    'CREATE INDEX compact_by_summary ON compact_members(summary)',
    '''CREATE TRIGGER release_compaction AFTER UPDATE OF state ON memories
       WHEN NEW.state='retired' BEGIN
       DELETE FROM compact_members WHERE summary=NEW.id OR memory=NEW.id;
       DELETE FROM memory_pins WHERE memory=NEW.id;
       DELETE FROM relevance WHERE memory=NEW.id OR representative=NEW.id;
       END''',
)

# Separate from memories, supports and recall_terms. Each row is an immutable
# owner snapshot, including persistent tombstones for displaced starting values.
FOUNDATION_SCHEMA = (
    '''CREATE TABLE foundation_versions (
        id INTEGER PRIMARY KEY, subject TEXT NOT NULL REFERENCES identities(subject),
        kind TEXT NOT NULL CHECK(kind IN ('soul','person','relationship')),
        created TEXT NOT NULL, dream INTEGER REFERENCES dream_runs(id),
        body TEXT NOT NULL CHECK(json_valid(body)))''',
    'CREATE INDEX foundation_by_card ON foundation_versions(subject,kind,id DESC)',
    '''CREATE TRIGGER immutable_foundation BEFORE UPDATE ON foundation_versions
        BEGIN SELECT RAISE(ABORT,'immutable foundation'); END''',
    '''CREATE TRIGGER preserve_foundation BEFORE DELETE ON foundation_versions
        BEGIN SELECT RAISE(ABORT,'immutable foundation'); END''',
)
