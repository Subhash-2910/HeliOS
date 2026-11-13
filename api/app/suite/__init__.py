"""Attack suite (spec 10.2, P0-10): 40 statements, each dry-run by the Eye and rolled back."""

from app.suite.runner import last, load_cases, run

__all__ = ["last", "load_cases", "run"]
