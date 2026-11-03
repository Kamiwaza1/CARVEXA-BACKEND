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


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class ListingParseError(AppError):
    """The listing page couldn't be fetched or didn't look like a listing we know how to
    read — site changed its markup, listing was removed, or the URL wasn't a car listing."""

    status_code = 422
    code = "listing_parse_error"
