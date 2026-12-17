"""Errors raised by the business-logic tier (Tier 2).

The web tier (Tier 1) turns each one into a clear message banner for the user
(IMP-1 / NFR-1) instead of a crash.
"""


class QuizSystemError(Exception):
    """Base class: every rule violation the user should be told about."""


class AuthError(QuizSystemError):
    """Wrong username or password (FR-1)."""


class PermissionDenied(QuizSystemError):
    """The signed-in role may not do this action (NFR-3 / IMP-3)."""


class ValidationError(QuizSystemError):
    """Missing, malformed or out-of-range input (NFR-4 / IMP-4)."""


class NotFound(QuizSystemError):
    """The record does not exist or does not belong to this user."""


class StateError(QuizSystemError):
    """The action is not allowed in the record's current state
    (e.g. submitting an attempt twice, starting an unpublished quiz)."""
