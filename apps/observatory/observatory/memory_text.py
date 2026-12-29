"""The same input must be valid at acceptance and at the first provider call."""


def valid_source(value):
    return (isinstance(value, str) and 1 <= len(value) <= 800 and bool(value.strip())
            and 'Observatory ·' not in value
            and all(c.isprintable() or c in '\n\r\t' for c in value))
