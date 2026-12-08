"""Shared pytest configuration.

Hypothesis profiles (SPEC 14.1):
  default   modest example counts, used by scripts/check.sh
  thorough  longer runs: pytest --hypothesis-profile=thorough
"""

from __future__ import annotations

import os

from hypothesis import HealthCheck, settings

# GUI tests always run headless.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

settings.register_profile(
    "default",
    max_examples=50,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.register_profile(
    "thorough",
    max_examples=2000,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.load_profile("default")
