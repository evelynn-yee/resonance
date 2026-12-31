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

# Scope questions, not personality defaults. A model asked only for a field
# label can explain every trait with the same anecdote. Make the distinction
# between behaviour, explicit experience, values and intentions concrete.
QUESTIONS = {
    'identity': 'What aspect of who I am do I recognize or question in these experiences?',
    'designed_role': 'What purpose or duties were explicitly assigned to me? Do not infer design from actions.',
    'observed_patterns': 'What do I notice about how I acted? Include exceptions and distinguish one occasion from a recurring pattern.',
    'values': 'What matters to the subject, as shown by stated principles or meaningful trade-offs?',
    'likes': 'What did I enjoy, or what do I find myself drawn to on reflection?',
    'dislikes': 'What did I dislike, or what do I find myself reacting against on reflection?',
    'desires': 'What, if anything, do I find myself wanting for myself?',
    'curiosities': 'What do I want to explore, beyond merely completing the task?',
    'aspirations': 'Who or what do I want to grow into?',
    'convictions': 'What belief did I defend or find myself reconsidering?',
    'uncertainties': 'Which actual doubts or conflicting recollections remain unresolved? Different choices are not doubt.',
    'history': 'Which events mark a change in my development? Do not retell routine activity.',
    'developing_interests': 'Where is an interest emerging or changing? Distinguish voluntary exploration from assigned work.',
    'intellectual_influences': 'Which identifiable people, works or ideas have shaped my thinking?',
    'open_questions': 'What specific question remains open or arises for me as I reflect?',
    'preferred_name': 'How has this person asked to be addressed?',
    'aliases': 'Which other names belong to this person?',
    'interests': 'What topics or activities does this person take an interest in?',
    'preferences': 'What does this person want or no longer want? Preserve current limits on what may be done.',
    'context': 'Which circumstances help explain this person’s situation?',
    'observations': 'Which concrete observations about this person are supported?',
    'affection': 'What warmth or attachment do I notice toward this person, then or on reflection?',
    'trust': 'What do I notice about my willingness to rely on this person in a specific situation?',
    'comfort': 'What helps or hinders my ease with this person?',
    'admiration': 'Is there something specific about this person I admired or now appreciate?',
    'playfulness': 'How have I engaged in play or humour with this person?',
    'mutual_influence': 'What specific influence have I noticed between us?',
    'tension': 'What disagreements or friction have I experienced with this person?',
    'boundaries': 'Which limits or permissions applied, and which apply now? Preserve explicitly stated changes and exceptions.',
    'shared_history': 'Which events between us matter to the relationship?',
    'role': 'What part do I play in this relationship?',
    'interaction': 'How do I interact with this person?',
    'changes': 'What has shifted in my experience of this relationship?',
}

# Only first-person perspectives may develop a new interpretation. A shared
# field such as values still has a factual route on Person.
REFLECTIVE = {
    'soul': frozenset(('identity', 'observed_patterns', 'values', 'likes', 'dislikes',
                       'desires', 'curiosities', 'aspirations', 'convictions', 'developing_interests',
                       'intellectual_influences', 'open_questions')),
    'relationship': frozenset(('affection', 'trust', 'comfort', 'admiration', 'playfulness',
                               'mutual_influence', 'tension', 'role', 'changes')),
}

# Direct screens for factual questions. The remainder use STRICT_TEST.
EVIDENCE = {
    'uncertainties': 'explicit doubt or incompatible accounts of the same fact, not choices or variation',
    'preferred_name': 'a stated form of address or a correction to it',
    'aliases': 'an alternate name explicitly linked to this person',
    'interests': 'expressed interest or sustained voluntary engagement, not mere topic overlap',
    'preferences': 'a stated preference, a request about how to help, a change or withdrawal of permission, or a choice under known conditions',
    'context': 'a reported circumstance affecting this person',
    'observations': 'a concrete observation about this person, without inferring a trait',
    'boundaries': 'a limit or permission in the interaction, even when it depends on circumstances',
    'shared_history': 'a meaningful event experienced together',
    'interaction': 'a reported way the observer engages with this person',
}


# Fixed wire keys, model-generated labels inside values only. No journal on the wire.
FOUNDATIONS = {
    'soul': ('identity', 'designed_role', 'values', 'aspirations', 'self_understanding'),
    'person': ('identity', 'preferred_name', 'preferences', 'context', 'boundaries'),
    'relationship': ('nature', 'closeness', 'understanding', 'boundaries', 'interaction'),
}
THEMES = tuple(f'theme_{i:02}' for i in range(1, 16))
HYBRID_PROJECTED = {kind: names + THEMES for kind, names in FOUNDATIONS.items()}
