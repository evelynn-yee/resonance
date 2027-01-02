"""Notebook card schema. New owner fields never confer provider access."""

# Fixed wire keys, model-generated labels inside values only. No journal on the wire.
FOUNDATIONS = {
    'soul': ('identity', 'designed_role', 'values', 'aspirations', 'self_understanding'),
    'person': ('identity', 'preferred_name', 'preferences', 'context', 'boundaries'),
    'relationship': ('nature', 'closeness', 'understanding', 'boundaries', 'interaction'),
}
THEMES = tuple(f'theme_{i:02}' for i in range(1, 16))
PROJECTED = {kind: names + THEMES for kind, names in FOUNDATIONS.items()}
