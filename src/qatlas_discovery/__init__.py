"""Paper discovery commands. API access is supplied by the command host."""

from .api import Client, RequestError

__all__ = ["Client", "RequestError"]
