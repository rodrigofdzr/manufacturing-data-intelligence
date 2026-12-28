"""A real database for the tests, set up with the same scripts as the one in Azure."""

import socket
from contextlib import suppress
from pathlib import Path
from socketserver import BaseRequestHandler, ThreadingTCPServer
from threading import Thread
from typing import Any
from uuid import uuid4

import mssql_python
from pydantic import SecretStr

SCRIPTS = Path(__file__).parent.parent / "infra" / "sql"
CREATE_TABLE = (SCRIPTS / "create_analysis_snapshots.sql").read_text(encoding="utf-8")
CHANGE_IDS = (SCRIPTS / "change_analysis_ids_to_uuid.sql").read_text(encoding="utf-8")
GRANT_ACCESS = (SCRIPTS / "grant_api_access.sql").read_text(encoding="utf-8")


class TemporaryDatabase:
    """A new, empty database on the test server, and a login that may only do what the API may."""

    def __init__(self, server: str) -> None:
        """Take the connection string of an administrator of the test server."""
        self.server = server
        self.name = f"mdi_test_{uuid4().hex}"
        # The local server has no managed identities, so a login with a password stands in.
        self.api_user = f"{self.name}_api"
        self._api_password = f"Aa1-{uuid4().hex}"
        self._run_on_server(f"CREATE DATABASE {self.name}")
        # Azure SQL works this way by default: readers don't wait for writers.
        self._run_on_server(f"ALTER DATABASE {self.name} SET READ_COMMITTED_SNAPSHOT ON")
        self._run_on_server(f"CREATE LOGIN {self.api_user} WITH PASSWORD = '{self._api_password}'")
        self.run(f"CREATE USER {self.api_user} FOR LOGIN {self.api_user}")

    @property
    def api_connection_string(self) -> SecretStr:
        login = {"Database": self.name, "UID": self.api_user, "PWD": self._api_password}
        return SecretStr(_with_changes(self.server, login))

    def create_table(self) -> None:
        self.run(CREATE_TABLE)

    def change_ids(self) -> None:
        self.run(CHANGE_IDS)

    def grant_access(self) -> None:
        self.run(GRANT_ACCESS.replace("API_IDENTITY_NAME", self.api_user))

    def run(self, sql: str) -> list[tuple[Any, ...]]:
        """Run a statement as an administrator, and return its rows if it has any."""
        with mssql_python.connect(_with_changes(self.server, {"Database": self.name})) as db:
            cursor = db.cursor().execute(sql)
            return [tuple(row) for row in cursor.fetchall()] if cursor.description else []

    def drop(self) -> None:
        self._run_on_server(f"ALTER DATABASE {self.name} SET SINGLE_USER WITH ROLLBACK IMMEDIATE")
        self._run_on_server(f"DROP DATABASE {self.name}")
        self._run_on_server(f"DROP LOGIN {self.api_user}")

    def _run_on_server(self, sql: str) -> None:
        # Databases can't be created or dropped inside a transaction.
        with mssql_python.connect(self.server, autocommit=True) as db:
            db.cursor().execute(sql)


def _with_changes(connection_string: str, changes: dict[str, str]) -> str:
    parts = _parts(connection_string) | changes
    return ";".join(f"{name}={value}" for name, value in parts.items())


def _parts(connection_string: str) -> dict[str, str]:
    """Split a connection string. It only handles simple ones, without quotes."""
    return dict(part.split("=", 1) for part in connection_string.split(";") if part)


class DatabaseProxy(ThreadingTCPServer):
    """Stands between the API and the test server. At first, it hangs up on everybody.

    To the API, that looks like a database that is paused or can't be reached.
    """

    daemon_threads = True

    def __init__(self, server: str) -> None:
        super().__init__(("127.0.0.1", 0), _ProxyConnection)
        host, port = _parts(server)["Server"].split(",")
        self.database_address = (host, int(port))
        self.lets_through = False
        self.attempts = 0
        Thread(target=self.serve_forever, daemon=True).start()

    def connection_string(self, database: TemporaryDatabase) -> SecretStr:
        address = {"Server": f"127.0.0.1,{self.server_address[1]}"}
        return SecretStr(_with_changes(database.api_connection_string.get_secret_value(), address))


class _ProxyConnection(BaseRequestHandler):
    server: DatabaseProxy

    def handle(self) -> None:
        self.server.attempts += 1
        if not self.server.lets_through:
            return
        with socket.create_connection(self.server.database_address) as database:
            Thread(target=_copy, args=(database, self.request), daemon=True).start()
            _copy(self.request, database)


def _copy(source: socket.socket, target: socket.socket) -> None:
    with suppress(OSError):
        while data := source.recv(65536):
            target.sendall(data)
        target.shutdown(socket.SHUT_WR)
