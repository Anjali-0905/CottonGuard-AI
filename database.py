"""Shared MongoDB access; configuration and driver errors stay private."""

import logging
import os
import socket
import ssl
from pathlib import Path
from threading import Lock

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.database import Database
from pymongo.errors import (
    ConfigurationError,
    ConnectionFailure,
    InvalidName,
    OperationFailure,
    PyMongoError,
)


logger = logging.getLogger("uvicorn.error")
ENV_FILE = Path(__file__).resolve().parent / ".env"


def _failure_category(error: Exception) -> str:
    """Inspect errors privately; return only a fixed, non-sensitive category.

    PyMongo can wrap DNS/TLS failures in server-selection exceptions, so their
    messages are inspected in memory only. Ambiguous timeouts remain ambiguous.
    """
    message = str(error).lower()
    if isinstance(error, ssl.SSLError) or any(
        marker in message for marker in ("ssl", "tls", "certificate verify failed")
    ):
        return "tls"
    if isinstance(error, socket.gaierror) or any(
        marker in message for marker in (
            "dns", "nxdomain", "getaddrinfo", "name resolution",
            "name or service not known", "nodename nor servname",
            "query name does not exist", "no nameservers",
        )
    ):
        return "dns_resolution"
    if isinstance(error, OperationFailure) and error.code == 18:
        return "authentication"
    if "authentication failed" in message or "bad auth" in message:
        return "authentication"
    if isinstance(error, OperationFailure) and error.code == 13:
        return "authorization"
    if isinstance(error, (ConfigurationError, InvalidName, ValueError, TypeError)):
        return "invalid_configuration"
    if isinstance(error, ConnectionFailure) or isinstance(error, TimeoutError):
        return "network_or_timeout"
    return "database_error"


def _log_failure(error: Exception) -> None:
    # Never log exception text, repr, traceback, URI, hostname or credentials.
    logger.warning("MongoDB connection failed: category=%s", _failure_category(error))


class DatabaseUnavailable(Exception):
    """Safe public error for missing configuration or unavailable MongoDB."""


_client: MongoClient | None = None
_database: Database | None = None
_lock = Lock()


def get_database() -> Database:
    """Return a database handle without creating databases or collections."""
    global _client, _database
    with _lock:
        if _database is not None:
            return _database

        try:
            # Resolve from this module, independent of Uvicorn's working directory.
            # Existing process variables retain precedence for deployed environments.
            load_dotenv(dotenv_path=ENV_FILE, override=False, encoding="utf-8-sig")
        except (OSError, UnicodeError):
            logger.warning("MongoDB connection failed: category=env_file_unreadable")
            raise DatabaseUnavailable("Database unavailable") from None
        uri = os.getenv("MONGODB_URI")
        name = os.getenv("MONGODB_DB_NAME")
        if not uri or not uri.strip() or not name or not name.strip():
            logger.warning(
                "MongoDB connection failed: category=missing_configuration "
                "env_file_exists=%s MONGODB_URI_present=%s MONGODB_DB_NAME_present=%s",
                ENV_FILE.is_file(), bool(uri and uri.strip()), bool(name and name.strip()),
            )
            raise DatabaseUnavailable("Database unavailable")

        client = None
        try:
            client = MongoClient(
                uri,
                serverSelectionTimeoutMS=5000,
                connectTimeoutMS=5000,
                socketTimeoutMS=5000,
                timeoutMS=5000,
            )
            database = client[name]
        except (PyMongoError, ValueError, TypeError, OSError) as error:
            _log_failure(error)
            if client is not None:
                client.close()
            raise DatabaseUnavailable("Database unavailable") from None

        _client, _database = client, database
        return database


def ping_database() -> None:
    """Check connectivity using MongoDB's read-only ping command."""
    try:
        get_database().command("ping")
    except (PyMongoError, ValueError, TypeError, OSError) as error:
        _log_failure(error)
        raise DatabaseUnavailable("Database unavailable") from None


def close_database() -> None:
    """Release the shared connection pool at application shutdown."""
    global _client, _database
    with _lock:
        if _client is not None:
            _client.close()
        _client = None
        _database = None
