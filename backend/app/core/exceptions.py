class AppError(Exception):
    """Base class for errors that map to an HTTP response."""

    status_code = 500
    code = "internal_error"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class ModelUnavailableError(AppError):
    status_code = 503
    code = "model_unavailable"


class DatabaseUnavailableError(AppError):
    status_code = 503
    code = "database_unavailable"
