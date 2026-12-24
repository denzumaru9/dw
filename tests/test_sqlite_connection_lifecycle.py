import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dw_engine.cli import _read_only_memory_sync_status
from dw_engine.github_memory import _checkpoint as checkpoint_github_memory
from dw_engine.knowledge import KnowledgeStore
from dw_engine.memory import EngineeringMemory
from dw_engine.task_ledger import TaskLedger
from dw_engine.terminal import TerminalMailbox
from dw_engine.workflow_memory import checkpoint as checkpoint_memory


class SQLiteConnectionLifecycleTests(unittest.TestCase):
    def assert_connections_close(self, operation):
        original_connect = sqlite3.connect
        opened = []

        def tracked_connect(*args, **kwargs):
            connection = original_connect(*args, **kwargs)
            opened.append(connection)
            return connection

        with patch("sqlite3.connect", side_effect=tracked_connect):
            operation()

        self.assertGreater(len(opened), 0)
        for connection in opened:
            with self.assertRaises(sqlite3.ProgrammingError):
                connection.execute("SELECT 1")

    def test_engineering_memory_closes_every_connection(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "memory.sqlite3"
            self.assert_connections_close(lambda: EngineeringMemory(path).verify())

    def test_knowledge_store_closes_every_connection(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "knowledge.sqlite3"
            self.assert_connections_close(
                lambda: KnowledgeStore(path, journal=object()).export()
            )

    def test_task_ledger_closes_every_connection(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tasks.sqlite3"
            self.assert_connections_close(lambda: TaskLedger(path).list())

    def test_terminal_mailbox_closes_every_connection(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "terminal.sqlite3"
            self.assert_connections_close(lambda: TerminalMailbox(path).list_history())


    def test_workflow_memory_checkpoint_closes_every_connection(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "memory.sqlite3"
            self.assert_connections_close(lambda: checkpoint_memory(path))

    def test_cli_read_only_memory_status_closes_every_connection(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "memory.sqlite3"
            EngineeringMemory(path)
            self.assert_connections_close(
                lambda: _read_only_memory_sync_status(path, None, False)
            )


    def test_github_memory_checkpoint_closes_every_connection(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "memory.sqlite3"
            EngineeringMemory(path)
            self.assert_connections_close(lambda: checkpoint_github_memory(path))


if __name__ == "__main__":
    unittest.main()
