import os
import time
from io import BytesIO

import pytest
import psutil

from package_manager import PackageManager, get_db


class TestPackageManager:
    """Tests for PackageManager class."""

    def test_register_package(self, app):
        """Test registering a new package."""
        with app.app_context():
            manager = PackageManager(app.config['SCRIPTS_DIR'])

            # Create a mock file upload
            script_content = b'#!/bin/bash\necho "test"\n'
            script_file = BytesIO(script_content)
            script_file.filename = 'test.sh'

            # Register package
            package = manager.register(
                name='test-package',
                script_file=script_file,
                description='A test package',
                auto_restart=False
            )

            assert package is not None
            assert package['name'] == 'test-package'
            assert package['description'] == 'A test package'
            assert package['status'] == 'stopped'
            assert os.path.exists(package['script_path'])

    def test_register_package_invalid_extension(self, app):
        """Test that non-.sh files are rejected."""
        with app.app_context():
            manager = PackageManager(app.config['SCRIPTS_DIR'])

            script_file = BytesIO(b'print("hello")')
            script_file.filename = 'test.py'

            with pytest.raises(ValueError, match="Only .sh files are allowed"):
                manager.register(name='bad-package', script_file=script_file)

    def test_register_package_no_shebang(self, app):
        """Test that scripts without shebang are rejected."""
        with app.app_context():
            manager = PackageManager(app.config['SCRIPTS_DIR'])

            script_file = BytesIO(b'echo "no shebang"')
            script_file.filename = 'test.sh'

            with pytest.raises(ValueError, match="shebang"):
                manager.register(name='no-shebang', script_file=script_file)

    def test_list_packages(self, app):
        """Test listing all packages."""
        with app.app_context():
            manager = PackageManager(app.config['SCRIPTS_DIR'])

            # Register two packages
            for i in range(2):
                script_file = BytesIO(f'#!/bin/bash\necho "test {i}"\n'.encode())
                script_file.filename = f'test{i}.sh'
                manager.register(name=f'package-{i}', script_file=script_file)

            packages = manager.list_packages()
            assert len(packages) == 2
            assert packages[0]['name'] == 'package-0'
            assert packages[1]['name'] == 'package-1'

    def test_unregister_package(self, app):
        """Test unregistering a package."""
        with app.app_context():
            manager = PackageManager(app.config['SCRIPTS_DIR'])

            # Register a package
            script_file = BytesIO(b'#!/bin/bash\necho "test"\n')
            script_file.filename = 'test.sh'
            package = manager.register(name='to-delete', script_file=script_file)

            script_path = package['script_path']
            assert os.path.exists(script_path)

            # Unregister
            result = manager.unregister(package['id'])
            assert result is True
            assert not os.path.exists(script_path)

            # Verify package is gone
            packages = manager.list_packages()
            assert len(packages) == 0

    def test_start_stop_process(self, app):
        """Test starting and stopping a process."""
        with app.app_context():
            manager = PackageManager(app.config['SCRIPTS_DIR'])

            # Register a long-running script
            script_content = b'#!/bin/bash\nwhile true; do sleep 1; done\n'
            script_file = BytesIO(script_content)
            script_file.filename = 'loop.sh'
            package = manager.register(name='loop-test', script_file=script_file)

            # Start process
            result = manager.start_process(package['id'])
            assert result is True

            # Check status
            status = manager.get_process_status(package['id'])
            assert status['status'] == 'running'
            assert status['pid'] is not None

            # Verify process is actually running
            pid = status['pid']
            assert psutil.pid_exists(pid)

            # Stop process
            result = manager.stop_process(package['id'])
            assert result is True

            # Give it a moment to stop
            time.sleep(0.5)

            # Verify process is stopped
            status = manager.get_process_status(package['id'])
            assert status['status'] == 'stopped'
            assert not psutil.pid_exists(pid)

    def test_restart_process(self, app):
        """Test restarting a process."""
        with app.app_context():
            manager = PackageManager(app.config['SCRIPTS_DIR'])

            # Register and start a script
            script_content = b'#!/bin/bash\nwhile true; do sleep 1; done\n'
            script_file = BytesIO(script_content)
            script_file.filename = 'restart.sh'
            package = manager.register(name='restart-test', script_file=script_file)

            manager.start_process(package['id'])
            old_status = manager.get_process_status(package['id'])
            old_pid = old_status['pid']

            # Restart
            result = manager.restart_process(package['id'])
            assert result is True

            # Give it a moment
            time.sleep(0.5)

            # Verify new process
            new_status = manager.get_process_status(package['id'])
            assert new_status['status'] == 'running'
            assert new_status['pid'] != old_pid

            # Cleanup
            manager.stop_process(package['id'])

    def test_get_package_not_found(self, app):
        """Test getting a non-existent package."""
        with app.app_context():
            manager = PackageManager(app.config['SCRIPTS_DIR'])
            package = manager.get_package(9999)
            assert package is None

    def test_unregister_nonexistent_package(self, app):
        """Test unregistering a non-existent package."""
        with app.app_context():
            manager = PackageManager(app.config['SCRIPTS_DIR'])
            result = manager.unregister(9999)
            assert result is False

    def test_get_logs_no_logs(self, app):
        """Test getting logs when none exist."""
        with app.app_context():
            manager = PackageManager(app.config['SCRIPTS_DIR'])

            script_file = BytesIO(b'#!/bin/bash\necho "test"\n')
            script_file.filename = 'test.sh'
            package = manager.register(name='log-test', script_file=script_file)

            logs = manager.get_logs(package['id'])
            assert 'logs' in logs
            assert logs['logs'] == ''
            assert logs['is_empty'] is True

    def test_get_logs_after_run(self, app):
        """Test getting logs after running a process."""
        with app.app_context():
            manager = PackageManager(app.config['SCRIPTS_DIR'])

            # Script that outputs something
            script_content = b'#!/bin/bash\necho "Hello from test"\n'
            script_file = BytesIO(script_content)
            script_file.filename = 'echo.sh'
            package = manager.register(name='echo-test', script_file=script_file)

            # Start and let it run
            manager.start_process(package['id'])
            time.sleep(0.5)

            # Get logs
            logs = manager.get_logs(package['id'])
            assert 'logs' in logs
            assert 'Hello from test' in logs['logs']

    def test_clear_logs(self, app):
        """Test clearing logs."""
        with app.app_context():
            manager = PackageManager(app.config['SCRIPTS_DIR'])

            script_content = b'#!/bin/bash\necho "test output"\n'
            script_file = BytesIO(script_content)
            script_file.filename = 'clear.sh'
            package = manager.register(name='clear-test', script_file=script_file)

            # Start to generate logs
            manager.start_process(package['id'])
            time.sleep(0.5)

            # Clear logs
            result = manager.clear_logs(package['id'])
            assert result is True

            # Verify logs are cleared
            logs = manager.get_logs(package['id'])
            assert 'Logs cleared' in logs['logs']
            assert 'test output' not in logs['logs']
