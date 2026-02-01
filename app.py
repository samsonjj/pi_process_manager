import os
from flask import Flask

from config import DevelopmentConfig, ProductionConfig, TestingConfig
from package_manager import init_db
from package_manager.models import close_db
from package_manager.monitor import ProcessMonitor
from routes import api_bp, views_bp, auth_bp
from routes.auth import login_manager


def create_app(config_name: str = None) -> Flask:
    """Application factory for creating Flask app."""
    app = Flask(__name__)

    # Load configuration
    if config_name == 'testing':
        app.config.from_object(TestingConfig)
    elif config_name == 'production':
        app.config.from_object(ProductionConfig)
        # Validate required production settings
        if not app.config.get('ADMIN_PASSWORD_HASH'):
            raise ValueError(
                "ADMIN_PASSWORD_HASH environment variable is required in production. "
                "Generate one with: just gen-password <your_password>"
            )
    else:
        app.config.from_object(DevelopmentConfig)

    # Ensure directories exist (skip for in-memory database)
    db_path = app.config['DATABASE_PATH']
    if db_path != ':memory:':
        db_dir = os.path.dirname(db_path)
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)
    os.makedirs(app.config['SCRIPTS_DIR'], exist_ok=True)

    # Initialize database
    init_db(app)

    # Register teardown
    app.teardown_appcontext(close_db)

    # Initialize Flask-Login
    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'

    # Register blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(views_bp)
    app.register_blueprint(api_bp)

    # Start background monitor (only in non-testing mode)
    if not app.config.get('TESTING'):
        monitor = ProcessMonitor(
            db_path=app.config['DATABASE_PATH'],
            scripts_dir=app.config['SCRIPTS_DIR'],
            interval=app.config.get('MONITOR_INTERVAL_SECONDS', 5)
        )
        monitor.start()
        app.monitor = monitor

    return app


if __name__ == '__main__':
    app = create_app()
    # Bind to 0.0.0.0 to allow access from other devices on the network
    # Using port 5001 since 5000 is often used by AirPlay on macOS
    app.run(host='0.0.0.0', port=5001, debug=True)
