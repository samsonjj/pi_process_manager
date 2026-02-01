from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required
import bcrypt

auth_bp = Blueprint('auth', __name__)
login_manager = LoginManager()


class User(UserMixin):
    """Simple user class for Flask-Login."""

    def __init__(self, user_id):
        self.id = user_id


@login_manager.user_loader
def load_user(user_id):
    """Load user by ID."""
    if user_id == current_app.config['ADMIN_USERNAME']:
        return User(user_id)
    return None


@login_manager.unauthorized_handler
def unauthorized():
    """Handle unauthorized access."""
    return redirect(url_for('auth.login'))


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    """Login page and handler."""
    if request.method == 'POST':
        username = request.form.get('username', '')
        password = request.form.get('password', '')

        # Check credentials
        if username == current_app.config['ADMIN_USERNAME']:
            stored_hash = current_app.config['ADMIN_PASSWORD_HASH']
            if bcrypt.checkpw(password.encode('utf-8'), stored_hash.encode('utf-8')):
                user = User(username)
                login_user(user)
                next_page = request.args.get('next')
                return redirect(next_page or url_for('views.index'))

        flash('Invalid username or password', 'error')

    return render_template('login.html')


@auth_bp.route('/logout')
@login_required
def logout():
    """Logout the current user."""
    logout_user()
    return redirect(url_for('auth.login'))
