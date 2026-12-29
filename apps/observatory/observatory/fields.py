"""Notebook card schema. New owner fields never confer provider access."""

FIELDS = {
    "soul": ["identity", "designed_role", "observed_patterns", "values", "likes", "dislikes",
             "desires", "curiosities", "aspirations", "convictions", "uncertainties", "history",
             "developing_interests", "intellectual_influences", "open_questions"],
    "person": ["preferred_name", "aliases", "interests", "preferences", "values", "context",
               "observations", "uncertainties"],
    "relationship": ["affection", "trust", "comfort", "admiration", "playfulness", "mutual_influence",
                     "tension", "boundaries", "shared_history", "role", "interaction", "changes", "uncertainties"],
}

# This explicit wire allowlist is mirrored by the connector. History and
# changes belong to the owner even if the model selected them in a dream.
PROJECTED = {
    'soul': ('identity', 'designed_role', 'observed_patterns', 'values', 'likes', 'dislikes',
             'desires', 'curiosities', 'aspirations', 'convictions', 'uncertainties',
             'developing_interests', 'intellectual_influences', 'open_questions'),
    'person': ('preferred_name', 'aliases', 'interests', 'preferences', 'values', 'context',
               'observations', 'uncertainties'),
    'relationship': ('affection', 'trust', 'comfort', 'admiration', 'playfulness', 'mutual_influence',
                     'tension', 'boundaries', 'role', 'interaction', 'uncertainties'),
}
