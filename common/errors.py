"""Domain errors. Views turn them into JSON responses with the matching HTTP status.

Both modules raise these, so an error raised by Inventory behind a contract
reaches an Orders view as the same type.
"""


class DomainError(Exception):
    """A business rule was broken or the input is invalid."""

    status = 400

    def __init__(self, message: str, **details):
        super().__init__(message)
        self.message = message
        self.details = details


class NotFound(DomainError):
    status = 404


class Conflict(DomainError):
    """The request is valid but clashes with the current state (e.g. PO already sent)."""

    status = 409


class Forbidden(DomainError):
    status = 403


class PaymentFailed(DomainError):
    """The payment provider declined or could not take the payment."""

    status = 402


class UpstreamError(DomainError):
    """An outside system (courier, payment provider) failed; the request can be retried."""

    status = 502
