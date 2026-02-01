import os
import bcrypt

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'dev-secret-key-change-in-production'

    # Database
    DATABASE_PATH = os.path.join(BASE_DIR, 'data', 'packages.db')

    # Scripts directory
    SCRIPTS_DIR = os.path.join(BASE_DIR, 'scripts')

    # Logs directory
    LOGS_DIR = os.path.join(BASE_DIR, 'logs')

    # Admin credentials (change these in production!)
    ADMIN_USERNAME = os.environ.get('ADMIN_USERNAME') or 'admin'
    # Default password: 'admin' - change in production!
    ADMIN_PASSWORD_HASH = os.environ.get('ADMIN_PASSWORD_HASH') or bcrypt.hashpw(
        b'admin', bcrypt.gensalt()
    ).decode('utf-8')

    # Session settings
    SESSION_TIMEOUT_MINUTES = 60

    # Monitor settings
    MONITOR_INTERVAL_SECONDS = 5


class DevelopmentConfig(Config):
    DEBUG = True


class ProductionConfig(Config):
    DEBUG = False

    # In production, ADMIN_PASSWORD_HASH must be set via environment variable
    # Validation happens in app.create_app() to avoid import-time errors
    ADMIN_PASSWORD_HASH = os.environ.get('ADMIN_PASSWORD_HASH')


class TestingConfig(Config):
    TESTING = True
    DATABASE_PATH = ':memory:'
    SCRIPTS_DIR = '/tmp/test_scripts'
