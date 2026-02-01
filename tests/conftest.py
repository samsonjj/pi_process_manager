import os
import shutil
import tempfile

import pytest

from app import create_app
from package_manager import init_db


@pytest.fixture
def app():
    """Create application for testing."""
    # Create temp directories
    temp_dir = tempfile.mkdtemp()
    db_path = os.path.join(temp_dir, 'test.db')
    scripts_dir = os.path.join(temp_dir, 'scripts')
    os.makedirs(scripts_dir, exist_ok=True)

    # Set config before creating app
    import config
    original_db_path = config.TestingConfig.DATABASE_PATH
    original_scripts_dir = config.TestingConfig.SCRIPTS_DIR
    config.TestingConfig.DATABASE_PATH = db_path
    config.TestingConfig.SCRIPTS_DIR = scripts_dir

    app = create_app('testing')

    # Initialize database
    init_db(app)

    yield app

    # Restore original config
    config.TestingConfig.DATABASE_PATH = original_db_path
    config.TestingConfig.SCRIPTS_DIR = original_scripts_dir

    # Cleanup
    shutil.rmtree(temp_dir, ignore_errors=True)


@pytest.fixture
def client(app):
    """Create test client."""
    return app.test_client()


@pytest.fixture
def authenticated_client(app, client):
    """Create authenticated test client."""
    with client.session_transaction() as sess:
        sess['_user_id'] = app.config['ADMIN_USERNAME']
    return client


@pytest.fixture
def sample_script(app):
    """Create a sample shell script file."""
    script_content = '#!/bin/bash\necho "Hello World"\nsleep 10\n'
    script_path = os.path.join(app.config['SCRIPTS_DIR'], 'test_script.sh')
    with open(script_path, 'w') as f:
        f.write(script_content)
    os.chmod(script_path, 0o755)
    return script_path
