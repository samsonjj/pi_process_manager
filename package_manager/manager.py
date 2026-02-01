import os
import signal
import subprocess
import shutil
from datetime import datetime
from typing import Optional
from werkzeug.utils import secure_filename

import psutil

from .models import get_db


class PackageManager:
    """Manages packages and their running processes."""

    def __init__(self, scripts_dir: str):
        self.scripts_dir = scripts_dir
        self._running_processes: dict[int, subprocess.Popen] = {}
        os.makedirs(scripts_dir, exist_ok=True)

    def register(self, name: str, script_file, description: str = None,
                 auto_restart: bool = False) -> dict:
        """Register a new package by uploading a .sh file."""
        # Validate filename
        filename = secure_filename(script_file.filename)
        if not filename.endswith('.sh'):
            raise ValueError("Only .sh files are allowed")

        # Save script to scripts directory
        script_path = os.path.join(self.scripts_dir, f"{secure_filename(name)}.sh")

        # Handle both Flask FileStorage and file-like objects
        if hasattr(script_file, 'save'):
            script_file.save(script_path)
        else:
            # File-like object (e.g., BytesIO for testing)
            with open(script_path, 'wb') as f:
                script_file.seek(0)
                f.write(script_file.read())

        # Validate it's a shell script (check for shebang)
        with open(script_path, 'r') as f:
            first_line = f.readline()
            if not first_line.startswith('#!'):
                os.remove(script_path)
                raise ValueError("Script must start with a shebang (e.g., #!/bin/bash)")

        # Make executable
        os.chmod(script_path, 0o755)

        # Insert into database
        db = get_db()
        try:
            cursor = db.execute(
                '''INSERT INTO packages (name, script_path, description, auto_restart)
                   VALUES (?, ?, ?, ?)''',
                (name, script_path, description, auto_restart)
            )
            db.commit()
            package_id = cursor.lastrowid

            # Create initial process state
            db.execute(
                '''INSERT INTO processes (package_id, status)
                   VALUES (?, 'stopped')''',
                (package_id,)
            )
            db.commit()

            return self.get_package(package_id)
        except Exception as e:
            os.remove(script_path)
            raise e

    def unregister(self, package_id: int) -> bool:
        """Unregister a package and stop its process if running."""
        package = self.get_package(package_id)
        if not package:
            return False

        # Stop process if running
        self.stop_process(package_id)

        # Remove script file
        if os.path.exists(package['script_path']):
            os.remove(package['script_path'])

        # Delete from database (cascades to processes)
        db = get_db()
        db.execute('DELETE FROM packages WHERE id = ?', (package_id,))
        db.commit()

        return True

    def get_package(self, package_id: int) -> Optional[dict]:
        """Get package details with current process status."""
        db = get_db()
        row = db.execute(
            '''SELECT p.*, ps.pid, ps.status, ps.started_at, ps.stopped_at
               FROM packages p
               LEFT JOIN processes ps ON p.id = ps.package_id
               WHERE p.id = ?
               ORDER BY ps.id DESC LIMIT 1''',
            (package_id,)
        ).fetchone()

        if row:
            return dict(row)
        return None

    def list_packages(self) -> list[dict]:
        """List all packages with their current process status."""
        db = get_db()
        rows = db.execute(
            '''SELECT p.*, ps.pid, ps.status, ps.started_at, ps.stopped_at
               FROM packages p
               LEFT JOIN processes ps ON p.id = ps.package_id
               WHERE ps.id = (
                   SELECT MAX(id) FROM processes WHERE package_id = p.id
               ) OR ps.id IS NULL
               ORDER BY p.name'''
        ).fetchall()

        return [dict(row) for row in rows]

    def start_process(self, package_id: int) -> bool:
        """Start a process for the given package."""
        package = self.get_package(package_id)
        if not package:
            return False

        # Check if already running
        if package['status'] == 'running':
            pid = package['pid']
            if pid and psutil.pid_exists(pid):
                return True  # Already running

        # Start the process
        script_path = package['script_path']
        if not os.path.exists(script_path):
            raise FileNotFoundError(f"Script not found: {script_path}")

        try:
            # Start process in background
            process = subprocess.Popen(
                ['/bin/bash', script_path],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                start_new_session=True
            )

            # Track the process
            self._running_processes[package_id] = process

            # Update database
            db = get_db()
            db.execute(
                '''UPDATE processes
                   SET pid = ?, status = 'running', started_at = ?, stopped_at = NULL
                   WHERE package_id = ?''',
                (process.pid, datetime.now(), package_id)
            )
            db.commit()

            return True
        except Exception as e:
            raise RuntimeError(f"Failed to start process: {e}")

    def stop_process(self, package_id: int) -> bool:
        """Stop the running process for the given package."""
        package = self.get_package(package_id)
        if not package:
            return False

        pid = package['pid']
        if not pid:
            return True  # No process to stop

        # Try to terminate gracefully, then kill if needed
        try:
            if psutil.pid_exists(pid):
                proc = psutil.Process(pid)
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except psutil.TimeoutExpired:
                    proc.kill()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass

        # Remove from tracked processes
        self._running_processes.pop(package_id, None)

        # Update database
        db = get_db()
        db.execute(
            '''UPDATE processes
               SET pid = NULL, status = 'stopped', stopped_at = ?
               WHERE package_id = ?''',
            (datetime.now(), package_id)
        )
        db.commit()

        return True

    def restart_process(self, package_id: int) -> bool:
        """Restart the process for the given package."""
        self.stop_process(package_id)
        return self.start_process(package_id)

    def get_process_status(self, package_id: int) -> dict:
        """Get current status of the process for a package."""
        package = self.get_package(package_id)
        if not package:
            return {'status': 'unknown', 'pid': None}

        pid = package['pid']
        status = package['status']

        # Verify process is actually running
        if status == 'running' and pid:
            if not psutil.pid_exists(pid):
                # Process died unexpectedly
                db = get_db()
                db.execute(
                    '''UPDATE processes
                       SET status = 'crashed', stopped_at = ?
                       WHERE package_id = ? AND pid = ?''',
                    (datetime.now(), package_id, pid)
                )
                db.commit()
                status = 'crashed'

        return {
            'status': status,
            'pid': pid if status == 'running' else None,
            'started_at': package.get('started_at'),
            'stopped_at': package.get('stopped_at')
        }

    def update_all_statuses(self):
        """Update status of all running processes (called by monitor)."""
        db = get_db()
        running = db.execute(
            '''SELECT package_id, pid FROM processes WHERE status = 'running' AND pid IS NOT NULL'''
        ).fetchall()

        for row in running:
            package_id, pid = row['package_id'], row['pid']
            if not psutil.pid_exists(pid):
                # Process died
                db.execute(
                    '''UPDATE processes
                       SET status = 'crashed', stopped_at = ?
                       WHERE package_id = ? AND pid = ?''',
                    (datetime.now(), package_id, pid)
                )

                # Check for auto-restart
                package = db.execute(
                    'SELECT auto_restart FROM packages WHERE id = ?',
                    (package_id,)
                ).fetchone()

                if package and package['auto_restart']:
                    db.commit()
                    self.start_process(package_id)

        db.commit()
