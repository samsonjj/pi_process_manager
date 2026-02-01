# Pi Process Manager - Justfile
# Run `just` to see available commands

# Default recipe: show help
default:
    @just --list

# Set up virtual environment and install dependencies
setup:
    python3 -m venv venv
    ./venv/bin/pip install --upgrade pip
    ./venv/bin/pip install -r requirements.txt

# Install production dependencies (includes gunicorn)
setup-prod:
    python3 -m venv venv
    ./venv/bin/pip install --upgrade pip
    ./venv/bin/pip install -r requirements.txt
    ./venv/bin/pip install gunicorn

# Run the app in development mode
dev:
    ./venv/bin/python app.py

# Run the app in production mode with gunicorn
prod:
    ./venv/bin/gunicorn -w 4 -b 0.0.0.0:5001 'app:create_app("production")'

# Run the app in production mode (single worker, for Raspberry Pi)
prod-pi:
    ./venv/bin/gunicorn -w 2 -b 0.0.0.0:5001 'app:create_app("production")'

# Run all tests
test:
    ./venv/bin/pytest tests/ -v

# Run tests with coverage
test-cov:
    ./venv/bin/pip install pytest-cov --quiet
    ./venv/bin/pytest tests/ -v --cov=package_manager --cov=routes --cov-report=term-missing

# Run a specific test file
test-file file:
    ./venv/bin/pytest tests/{{file}} -v

# Run tests matching a pattern
test-match pattern:
    ./venv/bin/pytest tests/ -v -k "{{pattern}}"

# Initialize/reset the database
init-db:
    ./venv/bin/python -c "from app import create_app; from package_manager import init_db; app = create_app(); init_db(app); print('Database initialized')"

# Clean up generated files
clean:
    rm -rf __pycache__ */__pycache__ */*/__pycache__
    rm -rf .pytest_cache tests/.pytest_cache
    rm -rf *.pyc */*.pyc */*/*.pyc
    rm -rf .coverage htmlcov

# Clean everything including venv and database
clean-all: clean
    rm -rf venv
    rm -f data/packages.db

# Generate a password hash for production
gen-password password:
    @./venv/bin/python -c "import bcrypt; print(bcrypt.hashpw(b'{{password}}', bcrypt.gensalt()).decode())"

# Show current configuration
show-config:
    @./venv/bin/python -c "from config import DevelopmentConfig as c; print(f'Database: {c.DATABASE_PATH}'); print(f'Scripts: {c.SCRIPTS_DIR}'); print(f'Admin: {c.ADMIN_USERNAME}')"

# Lint code with flake8 (install if needed)
lint:
    ./venv/bin/pip install flake8 --quiet
    ./venv/bin/flake8 app.py config.py package_manager/ routes/ --max-line-length=100

# Format code with black (install if needed)
format:
    ./venv/bin/pip install black --quiet
    ./venv/bin/black app.py config.py package_manager/ routes/ tests/

# Check formatting without making changes
format-check:
    ./venv/bin/pip install black --quiet
    ./venv/bin/black --check app.py config.py package_manager/ routes/ tests/

# Watch for changes and run tests (requires pytest-watch)
test-watch:
    ./venv/bin/pip install pytest-watch --quiet
    ./venv/bin/ptw tests/

# Create systemd service file (for Raspberry Pi deployment)
gen-systemd user="pi" workdir="/home/pi/pi_process_manager":
    @echo "[Unit]"
    @echo "Description=Pi Process Manager"
    @echo "After=network.target"
    @echo ""
    @echo "[Service]"
    @echo "User={{user}}"
    @echo "WorkingDirectory={{workdir}}"
    @echo "Environment=\"PATH={{workdir}}/venv/bin\""
    @echo "ExecStart={{workdir}}/venv/bin/gunicorn -w 2 -b 0.0.0.0:5001 'app:create_app(\"production\")'"
    @echo "Restart=always"
    @echo ""
    @echo "[Install]"
    @echo "WantedBy=multi-user.target"
