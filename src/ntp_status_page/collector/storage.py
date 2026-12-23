import logging
import sqlite3
from abc import ABC, abstractmethod
from collections import deque

from pydantic import TypeAdapter

from ntp_status_page.models.ntp import NTPDaemonStatus

logger = logging.getLogger(__name__)


class StorageBackend(ABC):
    @abstractmethod
    def append(self, status: NTPDaemonStatus) -> None:
        pass

    @abstractmethod
    def get_current(self) -> NTPDaemonStatus | None:
        pass

    @abstractmethod
    def get_history(self) -> list[NTPDaemonStatus]:
        pass

    @abstractmethod
    def prune(self) -> None:
        pass


class MemoryStorage(StorageBackend):
    def __init__(self, max_items: int):
        self.history: deque[NTPDaemonStatus] = deque(maxlen=max_items)

    def append(self, status: NTPDaemonStatus) -> None:
        self.history.append(status)

    def get_current(self) -> NTPDaemonStatus | None:
        if not self.history:
            return None
        return self.history[-1]

    def get_history(self) -> list[NTPDaemonStatus]:
        return list(self.history)

    def prune(self) -> None:
        pass


class SqliteStorage(StorageBackend):
    def __init__(self, db_path: str, max_items: int):
        self.db_path = db_path
        self.max_items = max_items
        self._adapter = TypeAdapter(NTPDaemonStatus)
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        # uri=True allows for :memory: optimizations if needed
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        with self._get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS ntp_status_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp REAL NOT NULL,
                    data TEXT NOT NULL
                )
            """)
            # Create an index on timestamp for faster pruning/sorting
            conn.execute("CREATE INDEX IF NOT EXISTS idx_timestamp ON ntp_status_history(timestamp)")

    def append(self, status: NTPDaemonStatus) -> None:
        data_json = status.model_dump_json()
        timestamp_sec = status.timestamp.timestamp()

        with self._get_connection() as conn:
            conn.execute("INSERT INTO ntp_status_history (timestamp, data) VALUES (?, ?)", (timestamp_sec, data_json))

    def get_current(self) -> NTPDaemonStatus | None:
        with self._get_connection() as conn:
            cursor = conn.execute("SELECT data FROM ntp_status_history ORDER BY timestamp DESC LIMIT 1")
            row = cursor.fetchone()
            if row:
                return self._adapter.validate_json(row["data"])
        return None

    def get_history(self) -> list[NTPDaemonStatus]:
        with self._get_connection() as conn:
            # We fetch up to max_items in descending order of time, then reverse them so oldest is first
            cursor = conn.execute(
                "SELECT data FROM ntp_status_history ORDER BY timestamp DESC LIMIT ?", (self.max_items,)
            )
            rows = cursor.fetchall()

            items = []
            for row in reversed(rows):
                items.append(self._adapter.validate_json(row["data"]))
            return items

    def prune(self) -> None:
        # Keep only the last max_items rows
        with self._get_connection() as conn:
            # Find the timestamp of the (max_items)th most recent record
            cursor = conn.execute(
                "SELECT timestamp FROM ntp_status_history ORDER BY timestamp DESC LIMIT 1 OFFSET ?",
                (self.max_items - 1,),
            )
            row = cursor.fetchone()
            if row:
                cutoff_ts = row["timestamp"]
                # Delete anything strictly older than this cutoff
                # (If there are multiple rows with exactly cutoff_ts, we keep them to be safe,
                # though realistically they are unique enough)
                conn.execute("DELETE FROM ntp_status_history WHERE timestamp < ?", (cutoff_ts,))
