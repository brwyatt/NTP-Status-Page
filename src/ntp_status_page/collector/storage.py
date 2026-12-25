import logging
import sqlite3
from abc import ABC, abstractmethod
from collections import deque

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
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        # uri=True allows for :memory: optimizations if needed
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        # Enable foreign keys for ON DELETE CASCADE
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init_db(self):
        with self._get_connection() as conn:
            # Check for old JSON blob schema and migrate by dropping it
            cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='ntp_status_history'")
            if cursor.fetchone():
                logger.info("Migrating old sqlite JSON schema by dropping it")
                conn.execute("DROP TABLE ntp_status_history")

            conn.execute("""
                CREATE TABLE IF NOT EXISTS ntp_status (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp REAL NOT NULL,
                    is_running BOOLEAN NOT NULL,
                    daemon_name TEXT NOT NULL,
                    tracking_reference_id TEXT,
                    tracking_stratum INTEGER,
                    tracking_system_time_offset_sec REAL,
                    tracking_last_offset_sec REAL,
                    tracking_rms_offset_sec REAL,
                    tracking_frequency_ppm REAL,
                    tracking_root_delay_sec REAL,
                    tracking_root_dispersion_sec REAL,
                    tracking_update_interval_sec REAL,
                    tracking_leap_status TEXT
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_ntp_status_timestamp ON ntp_status(timestamp)")

            conn.execute("""
                CREATE TABLE IF NOT EXISTS ntp_source (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    status_id INTEGER NOT NULL,
                    address TEXT NOT NULL,
                    hostname TEXT,
                    mode TEXT NOT NULL,
                    state TEXT NOT NULL,
                    stratum INTEGER NOT NULL,
                    poll_interval_sec INTEGER NOT NULL,
                    reachability INTEGER NOT NULL,
                    last_rx_sec REAL NOT NULL,
                    offset_sec REAL NOT NULL,
                    delay_sec REAL,
                    dispersion_sec REAL,
                    FOREIGN KEY (status_id) REFERENCES ntp_status(id) ON DELETE CASCADE
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_ntp_source_status_id ON ntp_source(status_id)")
            try:
                conn.execute("ALTER TABLE ntp_source ADD COLUMN hostname TEXT")
            except sqlite3.OperationalError:
                pass

    def append(self, status: NTPDaemonStatus) -> None:
        with self._get_connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO ntp_status (
                    timestamp, is_running, daemon_name,
                    tracking_reference_id, tracking_stratum, tracking_system_time_offset_sec,
                    tracking_last_offset_sec, tracking_rms_offset_sec, tracking_frequency_ppm,
                    tracking_root_delay_sec, tracking_root_dispersion_sec, tracking_update_interval_sec,
                    tracking_leap_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
                (
                    status.timestamp.timestamp(),
                    status.is_running,
                    status.daemon_name,
                    status.tracking.reference_id if status.tracking else None,
                    status.tracking.stratum if status.tracking else None,
                    status.tracking.system_time_offset_sec if status.tracking else None,
                    status.tracking.last_offset_sec if status.tracking else None,
                    status.tracking.rms_offset_sec if status.tracking else None,
                    status.tracking.frequency_ppm if status.tracking else None,
                    status.tracking.root_delay_sec if status.tracking else None,
                    status.tracking.root_dispersion_sec if status.tracking else None,
                    status.tracking.update_interval_sec if status.tracking else None,
                    status.tracking.leap_status if status.tracking else None,
                ),
            )

            status_id = cursor.lastrowid

            if status.sources:
                sources_data = [
                    (
                        status_id,
                        s.address,
                        s.hostname,
                        s.mode.value,
                        s.state.value,
                        s.stratum,
                        s.poll_interval_sec,
                        s.reachability,
                        s.last_rx_sec,
                        s.offset_sec,
                        s.delay_sec,
                        s.dispersion_sec,
                    )
                    for s in status.sources
                ]

                conn.executemany(
                    """
                    INSERT INTO ntp_source (
                        status_id, address, hostname, mode, state, stratum, poll_interval_sec,
                        reachability, last_rx_sec, offset_sec, delay_sec, dispersion_sec
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                    sources_data,
                )

    def _row_to_status(self, status_row: sqlite3.Row, sources_rows: list[sqlite3.Row]) -> NTPDaemonStatus:
        from datetime import UTC, datetime

        from ntp_status_page.models.ntp import NTPSource, NTPTracking, SourceMode, SourceState

        tracking = None
        if status_row["tracking_reference_id"] is not None:
            tracking = NTPTracking(
                reference_id=status_row["tracking_reference_id"],
                stratum=status_row["tracking_stratum"],
                system_time_offset_sec=status_row["tracking_system_time_offset_sec"],
                last_offset_sec=status_row["tracking_last_offset_sec"],
                rms_offset_sec=status_row["tracking_rms_offset_sec"],
                frequency_ppm=status_row["tracking_frequency_ppm"],
                root_delay_sec=status_row["tracking_root_delay_sec"],
                root_dispersion_sec=status_row["tracking_root_dispersion_sec"],
                update_interval_sec=status_row["tracking_update_interval_sec"],
                leap_status=status_row["tracking_leap_status"],
            )

        sources = []
        for s_row in sources_rows:
            sources.append(
                NTPSource(
                    address=s_row["address"],
                    hostname=s_row["hostname"] if "hostname" in s_row.keys() else None,
                    mode=SourceMode(s_row["mode"]),
                    state=SourceState(s_row["state"]),
                    stratum=s_row["stratum"],
                    poll_interval_sec=s_row["poll_interval_sec"],
                    reachability=s_row["reachability"],
                    last_rx_sec=s_row["last_rx_sec"],
                    offset_sec=s_row["offset_sec"],
                    delay_sec=s_row["delay_sec"],
                    dispersion_sec=s_row["dispersion_sec"],
                )
            )

        return NTPDaemonStatus(
            timestamp=datetime.fromtimestamp(status_row["timestamp"], UTC),
            is_running=bool(status_row["is_running"]),
            daemon_name=status_row["daemon_name"],
            tracking=tracking,
            sources=sources,
        )

    def get_current(self) -> NTPDaemonStatus | None:
        with self._get_connection() as conn:
            cursor = conn.execute("SELECT * FROM ntp_status ORDER BY timestamp DESC LIMIT 1")
            status_row = cursor.fetchone()
            if not status_row:
                return None

            cursor = conn.execute("SELECT * FROM ntp_source WHERE status_id = ?", (status_row["id"],))
            sources_rows = cursor.fetchall()

            return self._row_to_status(status_row, sources_rows)

    def get_history(self) -> list[NTPDaemonStatus]:
        with self._get_connection() as conn:
            cursor = conn.execute("SELECT * FROM ntp_status ORDER BY timestamp DESC LIMIT ?", (self.max_items,))
            status_rows = cursor.fetchall()
            if not status_rows:
                return []

            # Get IDs to fetch sources
            status_ids = [row["id"] for row in status_rows]
            placeholders = ",".join("?" * len(status_ids))

            cursor = conn.execute(f"SELECT * FROM ntp_source WHERE status_id IN ({placeholders})", status_ids)
            all_sources_rows = cursor.fetchall()

            sources_by_status = {sid: [] for sid in status_ids}
            for s_row in all_sources_rows:
                sources_by_status[s_row["status_id"]].append(s_row)

            items = []
            for row in reversed(status_rows):
                items.append(self._row_to_status(row, sources_by_status[row["id"]]))
            return items

    def prune(self) -> None:
        with self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT timestamp FROM ntp_status ORDER BY timestamp DESC LIMIT 1 OFFSET ?",
                (self.max_items - 1,),
            )
            row = cursor.fetchone()
            if row:
                cutoff_ts = row["timestamp"]
                # ON DELETE CASCADE will delete associated ntp_source rows
                conn.execute("DELETE FROM ntp_status WHERE timestamp < ?", (cutoff_ts,))
