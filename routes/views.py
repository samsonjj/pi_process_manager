from flask import Blueprint, render_template, current_app
from flask_login import login_required

from package_manager import PackageManager

views_bp = Blueprint('views', __name__)


def get_manager() -> PackageManager:
    """Get the package manager instance."""
    return PackageManager(current_app.config['SCRIPTS_DIR'])


@views_bp.route('/')
@login_required
def index():
    """Main dashboard page."""
    manager = get_manager()
    packages = manager.list_packages()
    return render_template('index.html', packages=packages)


@views_bp.route('/register')
@login_required
def register():
    """Package registration page."""
    return render_template('register.html')
