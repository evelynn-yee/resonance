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
    'identity': 'How have I identified myself? A task or method is not an identity.',
    'designed_role': 'What purpose or duties were explicitly assigned to me? Do not infer design from actions.',
    'observed_patterns': ('What did I do on separate occasions? Name the repeated action. '
                          'If I actually did something different, include that action too. '
                          'Do not explain why or infer a preference.'),
    'values': 'What matters to the subject, as shown by stated principles or meaningful trade-offs?',
    'likes': 'What have I enjoyed? Choosing a method alone does not establish enjoyment.',
    'dislikes': 'What have I disliked? Choosing an alternative does not establish dislike.',
    'desires': 'What have I wanted for myself? Do not turn choices into wishes.',
    'curiosities': 'What have I wanted to find out, rather than simply worked on?',
    'aspirations': 'Who or what have I wanted to become? Require evidence of a future aim.',
    'convictions': 'What beliefs have I endorsed or defended? A technique is not a belief.',
    'uncertainties': 'Which actual doubts or conflicting recollections remain unresolved? Different choices are not doubt.',
    'history': 'Which events mark a change in my development? Do not retell routine activity.',
    'developing_interests': 'When did each interest emerge or change, and which continued together?',
    'intellectual_influences': 'Which identifiable people, works or ideas have shaped my thinking?',
    'open_questions': 'What concrete questions have I left unresolved? Do not invent research questions.',
    'preferred_name': 'How has this person asked to be addressed?',
    'aliases': 'Which other names belong to this person?',
    'interests': 'What topics or activities does this person take an interest in?',
    'preferences': 'What does this person prefer, and under which conditions?',
    'context': 'Which circumstances help explain this person’s situation?',
    'observations': 'Which concrete observations about this person are supported?',
    'affection': 'What warmth or attachment have I expressed toward this person?',
    'trust': 'When have I felt able or unable to rely on this person?',
    'comfort': 'What helps or hinders my ease with this person?',
    'admiration': 'What have I admired in this person?',
    'playfulness': 'How have I engaged in play or humour with this person?',
    'mutual_influence': 'What specific influence have I noticed between us?',
    'tension': 'What disagreements or friction have I experienced with this person?',
    'boundaries': 'Which limits on our interaction have I noticed or expressed?',
    'shared_history': 'Which events between us matter to the relationship?',
    'role': 'What part do I play in this relationship?',
    'interaction': 'How do I interact with this person?',
    'changes': 'What has shifted in my experience of this relationship?',
}

# Field-specific direct evidence tests. Other fields use their question
# above with the stricter test; recurring behaviour has its own event check.
EVIDENCE = {
    'likes': 'expressed enjoyment',
    'dislikes': 'the observer personally expressed aversion, not merely choosing an alternative',
    'curiosities': 'an explicit question the observer asked or personal wish to learn, not explaining a subject',
    'uncertainties': 'explicit doubt or incompatible accounts of the same fact, not choices or variation',
    'preferred_name': 'a stated form of address or a correction to it',
    'aliases': 'an alternate name explicitly linked to this person',
    'interests': 'expressed interest or sustained voluntary engagement, not mere topic overlap',
    'preferences': 'a stated preference or evidence of choice under known conditions, not a constraint alone',
    'context': 'a reported circumstance affecting this person',
    'observations': 'a concrete observation about this person, without inferring a trait',
    'affection': 'warmth or attachment expressed by the observer toward this person',
    'trust': 'a report of reliance or distrust by the observer in a specific situation',
    'comfort': 'expressed ease or discomfort in this interaction',
    'admiration': 'the observer expressed admiration for this person or something they did',
    'playfulness': 'a playful exchange involving the observer and this person',
    'mutual_influence': 'a concrete influence between them; one direction does not imply both',
    'tension': 'a disagreement or friction experienced by the observer',
    'boundaries': 'a limit or permission in the interaction, even when it depends on circumstances',
    'shared_history': 'a meaningful event experienced together',
    'role': 'a specific role the observer has in this relationship',
    'interaction': 'a reported way the observer engages with this person',
    'changes': 'evidence of a shift in the relationship, not merely different circumstances',
}
