"""Shared clock and cache policy for the private transports."""
import time

NO_STORE = {"Cache-Control": "no-store"}


def millis():
    return time.time_ns() // 1_000_000
