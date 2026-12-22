"""Domain errors for the Algorithm Register.

These are raised from the service and repository layers and translated
to HTTP responses by the exception handler in the router/middleware layer.
"""


class DomainError(Exception):
    """Base class for all domain errors."""

    message: str = "An error occurred"

    def __init__(self, message: str | None = None):
        self.message = message or self.__class__.message
        super().__init__(self.message)


class EntityNotFoundError(DomainError):
    """Raised when a requested entity does not exist."""

    message = "Entity not found"


class EntityConflictError(DomainError):
    """Raised when an operation would create a conflict (e.g., duplicate)."""

    message = "Entity conflict"


class EntityValidationError(DomainError):
    """Raised when entity data fails business-rule validation."""

    message = "Entity validation failed"


class AuthenticationError(DomainError):
    """Raised when authentication fails or is missing."""

    message = "Authentication required"


class PermissionDeniedError(DomainError):
    """Raised when the authenticated user lacks required permissions."""

    message = "Permission denied"


class RateLimitError(DomainError):
    """Raised when rate limiting is triggered."""

    message = "Rate limit exceeded"


class ExternalServiceError(DomainError):
    """Raised when an external service (translation, embeddings) fails."""

    message = "External service error"


class InternalError(DomainError):
    """Raised for unexpected internal errors that are not user-facing."""

    message = "Internal error"
