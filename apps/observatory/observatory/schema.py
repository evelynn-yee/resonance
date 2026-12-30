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

# Only the owner database lists spaces. Each new child has an immutable
# identity marker, its own runtime, observations, revisions and access grants.
SPACE_SCHEMA = (
    "CREATE TABLE spaces (id TEXT PRIMARY KEY, agent TEXT NOT NULL UNIQUE)",
    "CREATE TABLE steward (singleton INTEGER PRIMARY KEY CHECK(singleton=1), id TEXT NOT NULL, agent TEXT NOT NULL)",
    """CREATE TABLE identities (
        subject TEXT PRIMARY KEY, label TEXT NOT NULL, aliases TEXT NOT NULL,
        version INTEGER NOT NULL DEFAULT 1, reader TEXT UNIQUE, expires TEXT)""",
    "ALTER TABLE card_sources ADD COLUMN destination INTEGER REFERENCES library",
    "ALTER TABLE card_sources ADD COLUMN experienced TEXT",
    "ALTER TABLE changes ADD COLUMN experienced TEXT",
    """CREATE TRIGGER experience_date AFTER INSERT ON changes WHEN EXISTS(SELECT 1 FROM steward)
        BEGIN UPDATE changes SET experienced=(
            SELECT s.experienced FROM readings r JOIN card_sources s USING(grant_id) WHERE r.id=NEW.reading)
            WHERE id=NEW.id; END""",
    """CREATE TRIGGER local_card BEFORE INSERT ON library WHEN EXISTS(SELECT 1 FROM steward)
        AND (NEW.observer != (SELECT agent FROM steward)
        OR NOT EXISTS(SELECT 1 FROM identities WHERE subject=NEW.subject))
        BEGIN SELECT RAISE(ABORT,'Wrong perspective'); END""",
    """CREATE TRIGGER local_source BEFORE INSERT ON card_sources WHEN EXISTS(SELECT 1 FROM steward)
        AND (NEW.experienced IS NULL OR NOT EXISTS(
            SELECT 1 FROM library c JOIN jobs j ON j.id=NEW.job_id WHERE c.id=NEW.destination
            AND c.observer=NEW.observer AND c.subject=NEW.subject
            AND (c.kind='person')=(j.origin='user')))
        BEGIN SELECT RAISE(ABORT,'Wrong source'); END""",
    """CREATE TRIGGER local_change BEFORE INSERT ON changes WHEN EXISTS(SELECT 1 FROM steward)
        AND NOT EXISTS(SELECT 1 FROM readings r JOIN card_sources s USING(grant_id)
            WHERE r.id=NEW.reading AND r.card=NEW.card AND r.field=NEW.field AND s.destination=NEW.card)
        BEGIN SELECT RAISE(ABORT,'Missing source'); END""",
)

REFLECTION_SCHEMA = (
    "ALTER TABLE changes ADD COLUMN turning_point INTEGER NOT NULL DEFAULT 0 CHECK(turning_point IN (0,1))",
)

# Only populated in the owner registry. A responding account selects one
# space; its identity as a contact in another space is a separate decision.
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

# Comparisons are review artifacts, never jobs, facts or future model inputs.
EVIDENCE_SCHEMA = (
    "ALTER TABLE card_sources ADD COLUMN stimulus TEXT NOT NULL DEFAULT 'unknown'",
    """CREATE TABLE reconsiderations (
        id INTEGER PRIMARY KEY, prior INTEGER NOT NULL REFERENCES understandings,
        snapshot TEXT NOT NULL, created TEXT NOT NULL, model TEXT NOT NULL,
        reading TEXT NOT NULL, citations TEXT NOT NULL, verdict TEXT NOT NULL, reason TEXT NOT NULL,
        resolved TEXT, UNIQUE(prior, snapshot))""",
)

# Rolling operator diagnostics. This table cannot serve as an intake source.
REJECTION_SCHEMA = (
    '''CREATE TABLE rejected_inputs (
        id INTEGER PRIMARY KEY, card INTEGER NOT NULL REFERENCES library(id),
        field TEXT NOT NULL, scope TEXT NOT NULL, event TEXT NOT NULL, kind TEXT NOT NULL,
        value TEXT NOT NULL, created TEXT NOT NULL, UNIQUE(card,field,scope,event,kind))''',
)

# Standard float32 blobs keep backups and ordinary store operations independent
# of loading an extension. A vector is a disposable index, never evidence.
INTERPRETATION_SCHEMA = (
    '''CREATE TABLE interpretation_vectors (
        interpretation INTEGER PRIMARY KEY REFERENCES understandings(id) ON DELETE CASCADE,
        model TEXT NOT NULL, revision TEXT NOT NULL, digest TEXT NOT NULL,
        dimensions INTEGER NOT NULL CHECK(dimensions BETWEEN 2 AND 4096),
        embedding BLOB NOT NULL CHECK(length(embedding)=4*dimensions), created TEXT NOT NULL)''',
    '''CREATE TRIGGER drop_reviewed_vector AFTER UPDATE ON understandings
       BEGIN DELETE FROM interpretation_vectors WHERE interpretation=NEW.id; END''',
    '''CREATE TRIGGER drop_changed_vectors AFTER INSERT ON changes
       BEGIN DELETE FROM interpretation_vectors WHERE interpretation IN
       (SELECT id FROM understandings WHERE card=NEW.card AND
        (field=NEW.field OR field IN ('atmosphere','development','enduring','turning_point'))); END''',
    """CREATE TRIGGER drop_source_vectors AFTER DELETE ON card_sources
       BEGIN DELETE FROM interpretation_vectors WHERE interpretation IN
       (SELECT id FROM understandings WHERE card=OLD.destination); END""",
)

# Memory-first path. Never promote a legacy card entry to a fresh observation.
MEMORY_SCHEMA = (
    '''CREATE TABLE experiences (
        event TEXT PRIMARY KEY, subject TEXT NOT NULL REFERENCES identities(subject),
        perspective TEXT NOT NULL CHECK(perspective IN ('person','self','relationship')),
        scope TEXT NOT NULL CHECK(scope IN ('personal','synthetic')), observed TEXT NOT NULL,
        source TEXT, fingerprint TEXT NOT NULL, replaces TEXT UNIQUE REFERENCES experiences(event),
        state TEXT NOT NULL CHECK(state IN ('pending','kept','review','skip','withdrawn')),
        attempts INTEGER NOT NULL DEFAULT 0, reason TEXT)''',
    'CREATE INDEX work_order ON experiences(state,observed)',
    '''CREATE TABLE memories (
        id INTEGER PRIMARY KEY, subject TEXT NOT NULL REFERENCES identities(subject),
        perspective TEXT NOT NULL CHECK(perspective IN ('person','self','relationship')),
        kind TEXT NOT NULL CHECK(kind IN ('interpretation','understanding','card')),
        event TEXT UNIQUE REFERENCES experiences(event), body TEXT NOT NULL, created TEXT NOT NULL,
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
    '''CREATE TRIGGER immutable_memory BEFORE UPDATE OF body,kind,event,subject,perspective ON memories
       BEGIN SELECT RAISE(ABORT,'Create a new memory revision'); END''',
    """CREATE TABLE synthesis_jobs (memory INTEGER PRIMARY KEY REFERENCES memories,
        state TEXT NOT NULL CHECK(state IN ('pending','kept','skip','review')),
        attempts INTEGER NOT NULL DEFAULT 0, reason TEXT)""",
    '''CREATE TABLE reflection_clock (
       singleton INTEGER PRIMARY KEY CHECK(singleton=1), last_success REAL NOT NULL)''',
    'INSERT INTO reflection_clock VALUES(1,0)',
)

# Permission to collect is distinct from worker availability and reader access.
NOTEBOOK_SCHEMA = (
    '''CREATE TABLE notebook (
        singleton INTEGER PRIMARY KEY CHECK(singleton=1),
        capture INTEGER NOT NULL DEFAULT 0 CHECK(capture IN (0,1)),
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
    'ALTER TABLE experiences ADD COLUMN screening TEXT',
    'ALTER TABLE synthesis_jobs ADD COLUMN proposal INTEGER REFERENCES memories(id)',
    'ALTER TABLE synthesis_jobs ADD COLUMN screening TEXT',
    'ALTER TABLE synthesis_jobs ADD COLUMN closed INTEGER NOT NULL DEFAULT 0 CHECK(closed IN (0,1))',
    # Schema 16 synthesized each new focus before processing the next receipt.
    # Attach only unique supported holds, never manufacture an assessment.
    """UPDATE synthesis_jobs SET proposal=(
        SELECT min(u.id) FROM memories u JOIN supports s ON s.derived=u.id
        WHERE s.source=memory AND u.kind='understanding' AND u.state='review'
        AND s.source=(SELECT max(source) FROM supports WHERE derived=u.id)
        HAVING count(*)=1) WHERE state='review' AND reason IS NULL""",
    '''CREATE TRIGGER close_obsolete_review AFTER UPDATE OF state ON memories
       WHEN NEW.kind='understanding' AND NEW.state='retired'
       BEGIN UPDATE synthesis_jobs SET closed=1 WHERE state='review' AND proposal=NEW.id; END''',
    'CREATE INDEX memory_events ON memories(state,kind,id)',
)

# Schema 18: the old evidence graph is an offline archive. SQLite rewrites
# the foreign keys during renames. Remove automatic invalidation triggers
# first so the archive cannot keep running the retired vector pipeline.
ARCHIVED = ('library', 'readings', 'changes', 'understandings', 'reconsiderations',
            'rejected_inputs', 'interpretation_vectors', 'card_sources')
RETIRE_MANUAL = (
    *(f'DROP TRIGGER {name}' for name in (
        'experience_date', 'local_card', 'local_source', 'local_change',
        'drop_reviewed_vector', 'drop_changed_vectors', 'drop_source_vectors')),
    *(f'ALTER TABLE {name} RENAME TO archive_{name}' for name in ARCHIVED),
    'CREATE TABLE archive_settings AS SELECT card_models FROM runtime WHERE card_models IS NOT NULL',
    'ALTER TABLE runtime DROP COLUMN card_models',
    # SQLite cannot drop the UNIQUE reader column in place. Avoid rebuilding
    # identities underneath live evidence FKs. Revoke and seal both columns.
    'UPDATE identities SET reader=NULL, expires=NULL WHERE reader IS NOT NULL OR expires IS NOT NULL',
    *(f'''CREATE TRIGGER revoked_reader_{action} BEFORE {action} ON identities
          WHEN NEW.reader IS NOT NULL OR NEW.expires IS NOT NULL
          BEGIN SELECT RAISE(ABORT,'Retired reader'); END''' for action in ('INSERT', 'UPDATE')),
    # Also prevent cascading changes to archived evidence from a sandbox job.
    *(f'''CREATE TRIGGER frozen_{name}_{action} BEFORE {action} ON archive_{name}
          BEGIN SELECT RAISE(ABORT,'Read-only archive'); END'''
      for name in (*ARCHIVED, 'settings') for action in ('INSERT', 'UPDATE', 'DELETE')),
)

# New stores need neither the old editor schema nor its archive. Share the
# registry definitions and all notebook DDL with the upgrade path.
DIRECTORY_SCHEMA = (
    *SPACE_SCHEMA[:2],
    '''CREATE TABLE identities (
        subject TEXT PRIMARY KEY, label TEXT NOT NULL, aliases TEXT NOT NULL,
        version INTEGER NOT NULL DEFAULT 1)''',
)
