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

    def __init__(self, scripts_dir: str, logs_dir: str = None):
        self.scripts_dir = scripts_dir
        self.logs_dir = logs_dir or os.path.join(os.path.dirname(scripts_dir), 'logs')
        self._running_processes: dict[int, subprocess.Popen] = {}
        os.makedirs(scripts_dir, exist_ok=True)
        os.makedirs(self.logs_dir, exist_ok=True)

    def _get_log_path(self, package_name: str) -> str:
        """Get the log file path for a package."""
        safe_name = secure_filename(package_name)
        return os.path.join(self.logs_dir, f"{safe_name}.log")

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

        # Normalize line endings to the host OS format
        with open(script_path, 'rb') as f:
            content = f.read()
        if os.linesep == '\n':
            content = content.replace(b'\r\n', b'\n').replace(b'\r', b'\n')
        elif os.linesep == '\r\n':
            content = content.replace(b'\r\n', b'\n').replace(b'\r', b'\n')
            content = content.replace(b'\n', b'\r\n')
        with open(script_path, 'wb') as f:
            f.write(content)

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
            # Open log file for output
            log_path = self._get_log_path(package['name'])
            log_file = open(log_path, 'a')
            log_file.write(f"\n{'='*60}\n")
            log_file.write(f"Process started at {datetime.now().isoformat()}\n")
            log_file.write(f"{'='*60}\n")
            log_file.flush()

            # Start process in background with output redirected to log
            process = subprocess.Popen(
                ['/bin/bash', script_path],
                stdout=log_file,
                stderr=subprocess.STDOUT,
                start_new_session=True
            )

            # Track the process and log file
            self._running_processes[package_id] = {'process': process, 'log_file': log_file}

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

        # Remove from tracked processes and close log file
        proc_info = self._running_processes.pop(package_id, None)
        if proc_info and isinstance(proc_info, dict) and 'log_file' in proc_info:
            try:
                proc_info['log_file'].write(f"\nProcess stopped at {datetime.now().isoformat()}\n")
                proc_info['log_file'].close()
            except Exception:
                pass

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

    def get_logs(self, package_id: int, lines: int = 100, after_line: int = None) -> dict:
        """Get logs for a package.

        Args:
            package_id: The package ID
            lines: Number of lines to return (used for initial load)
            after_line: If provided, return only lines after this line number (0-indexed)

        Returns:
            dict with logs content, line range, and total line count
        """
        package = self.get_package(package_id)
        if not package:
            return {'error': 'Package not found', 'logs': '', 'start_line': 0, 'end_line': 0}

        log_path = self._get_log_path(package['name'])

        if not os.path.exists(log_path):
            return {
                'log_path': log_path,
                'logs': '',
                'total_lines': 0,
                'start_line': 0,
                'end_line': 0,
                'is_empty': True
            }

        try:
            with open(log_path, 'r') as f:
                all_lines = f.readlines()
                total_lines = len(all_lines)

                if after_line is not None:
                    # Return only new lines after the specified line
                    if after_line >= total_lines:
                        # No new lines
                        return {
                            'log_path': log_path,
                            'logs': '',
                            'total_lines': total_lines,
                            'start_line': after_line,
                            'end_line': after_line,
                            'has_new': False
                        }
                    # Get lines after the specified line
                    new_lines = all_lines[after_line:]
                    return {
                        'log_path': log_path,
                        'logs': ''.join(new_lines),
                        'total_lines': total_lines,
                        'start_line': after_line,
                        'end_line': total_lines,
                        'has_new': True
                    }
                else:
                    # Initial load: get last N lines
                    start_line = max(0, total_lines - lines)
                    selected_lines = all_lines[start_line:]
                    return {
                        'log_path': log_path,
                        'logs': ''.join(selected_lines),
                        'total_lines': total_lines,
                        'start_line': start_line,
                        'end_line': total_lines,
                        'has_new': True
                    }
        except Exception as e:
            return {'error': str(e), 'logs': '', 'start_line': 0, 'end_line': 0}

    def clear_logs(self, package_id: int) -> bool:
        """Clear the log file for a package."""
        package = self.get_package(package_id)
        if not package:
            return False

        log_path = self._get_log_path(package['name'])

        if os.path.exists(log_path):
            try:
                with open(log_path, 'w') as f:
                    f.write(f"Logs cleared at {datetime.now().isoformat()}\n")
                return True
            except Exception:
                return False
        return True
