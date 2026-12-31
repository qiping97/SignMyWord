"""One module per outside service. Each has a real adapter and a mock with the same methods."""


class ServiceError(Exception):
    """A service failed. The message is safe to show to users."""
