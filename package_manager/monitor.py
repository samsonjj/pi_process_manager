import threading
import time
import sqlite3
from datetime import datetime

import psutil


class ProcessMonitor:
    """Background monitor that checks process health."""

    def __init__(self, db_path: str, scripts_dir: str, interval: int = 5):
        self.db_path = db_path
        self.scripts_dir = scripts_dir
        self.interval = interval
        self._stop_event = threading.Event()
        self._thread: threading.Thread = None

    def start(self):
        """Start the background monitoring thread."""
        if self._thread and self._thread.is_alive():
            return

        self._stop_event.clear()
        self._thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self._thread.start()

    def stop(self):
        """Stop the background monitoring thread."""
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=10)

    def _monitor_loop(self):
        """Main monitoring loop."""
        while not self._stop_event.is_set():
            try:
                self._check_processes()
            except Exception as e:
                print(f"Monitor error: {e}")

            # Sleep in small increments to allow quick shutdown
            for _ in range(self.interval * 10):
                if self._stop_event.is_set():
                    break
                time.sleep(0.1)

    def _check_processes(self):
        """Check all running processes and update their status."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row

        try:
            # Get all processes marked as running
            running = conn.execute(
                '''SELECT ps.package_id, ps.pid, p.auto_restart, p.script_path
                   FROM processes ps
                   JOIN packages p ON ps.package_id = p.id
                   WHERE ps.status = 'running' AND ps.pid IS NOT NULL'''
            ).fetchall()

            for row in running:
                package_id = row['package_id']
                pid = row['pid']
                auto_restart = row['auto_restart']
                script_path = row['script_path']

                if not psutil.pid_exists(pid):
                    # Process died unexpectedly
                    conn.execute(
                        '''UPDATE processes
                           SET status = 'crashed', stopped_at = ?
                           WHERE package_id = ? AND pid = ?''',
                        (datetime.now(), package_id, pid)
                    )
                    conn.commit()

                    # Auto-restart if enabled
                    if auto_restart:
                        self._restart_process(conn, package_id, script_path)

        finally:
            conn.close()

    def _restart_process(self, conn, package_id: int, script_path: str):
        """Restart a crashed process."""
        import subprocess
        import os

        if not os.path.exists(script_path):
            return

        try:
            process = subprocess.Popen(
                ['/bin/bash', script_path],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                start_new_session=True
            )

            conn.execute(
                '''UPDATE processes
                   SET pid = ?, status = 'running', started_at = ?, stopped_at = NULL
                   WHERE package_id = ?''',
                (process.pid, datetime.now(), package_id)
            )
            conn.commit()
        except Exception as e:
            print(f"Failed to auto-restart package {package_id}: {e}")
