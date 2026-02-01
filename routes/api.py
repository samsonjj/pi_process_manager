from flask import Blueprint, request, jsonify, current_app, render_template
from flask_login import login_required

from package_manager import PackageManager

api_bp = Blueprint('api', __name__, url_prefix='/api')


def get_manager() -> PackageManager:
    """Get the package manager instance."""
    return PackageManager(
        current_app.config['SCRIPTS_DIR'],
        current_app.config.get('LOGS_DIR')
    )


@api_bp.route('/packages', methods=['GET'])
@login_required
def list_packages():
    """List all registered packages with their process status."""
    manager = get_manager()
    packages = manager.list_packages()
    return jsonify(packages)


@api_bp.route('/packages', methods=['POST'])
@login_required
def register_package():
    """Register a new package by uploading a .sh file."""
    if 'script' not in request.files:
        return jsonify({'error': 'No script file provided'}), 400

    script_file = request.files['script']
    name = request.form.get('name', '').strip()
    description = request.form.get('description', '').strip()
    auto_restart = request.form.get('auto_restart', 'false').lower() == 'true'

    if not name:
        return jsonify({'error': 'Package name is required'}), 400

    if not script_file.filename:
        return jsonify({'error': 'No file selected'}), 400

    manager = get_manager()
    try:
        package = manager.register(
            name=name,
            script_file=script_file,
            description=description or None,
            auto_restart=auto_restart
        )

        # Check if HTMX request
        if request.headers.get('HX-Request'):
            packages = manager.list_packages()
            return render_template('partials/package_list.html', packages=packages)

        return jsonify(package), 201
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return jsonify({'error': f'Failed to register package: {e}'}), 500


@api_bp.route('/packages/<int:package_id>', methods=['DELETE'])
@login_required
def unregister_package(package_id: int):
    """Unregister a package."""
    manager = get_manager()

    if not manager.get_package(package_id):
        return jsonify({'error': 'Package not found'}), 404

    success = manager.unregister(package_id)

    # Check if HTMX request
    if request.headers.get('HX-Request'):
        packages = manager.list_packages()
        return render_template('partials/package_list.html', packages=packages)

    if success:
        return jsonify({'message': 'Package unregistered'}), 200
    return jsonify({'error': 'Failed to unregister package'}), 500


@api_bp.route('/packages/<int:package_id>/start', methods=['POST'])
@login_required
def start_process(package_id: int):
    """Start a process for the given package."""
    manager = get_manager()

    package = manager.get_package(package_id)
    if not package:
        return jsonify({'error': 'Package not found'}), 404

    try:
        success = manager.start_process(package_id)

        # Check if HTMX request
        if request.headers.get('HX-Request'):
            package = manager.get_package(package_id)
            return render_template('partials/package_row.html', package=package)

        if success:
            status = manager.get_process_status(package_id)
            return jsonify({'message': 'Process started', 'status': status}), 200
        return jsonify({'error': 'Failed to start process'}), 500
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@api_bp.route('/packages/<int:package_id>/stop', methods=['POST'])
@login_required
def stop_process(package_id: int):
    """Stop the running process for the given package."""
    manager = get_manager()

    package = manager.get_package(package_id)
    if not package:
        return jsonify({'error': 'Package not found'}), 404

    success = manager.stop_process(package_id)

    # Check if HTMX request
    if request.headers.get('HX-Request'):
        package = manager.get_package(package_id)
        return render_template('partials/package_row.html', package=package)

    if success:
        status = manager.get_process_status(package_id)
        return jsonify({'message': 'Process stopped', 'status': status}), 200
    return jsonify({'error': 'Failed to stop process'}), 500


@api_bp.route('/packages/<int:package_id>/restart', methods=['POST'])
@login_required
def restart_process(package_id: int):
    """Restart the process for the given package."""
    manager = get_manager()

    package = manager.get_package(package_id)
    if not package:
        return jsonify({'error': 'Package not found'}), 404

    try:
        success = manager.restart_process(package_id)

        # Check if HTMX request
        if request.headers.get('HX-Request'):
            package = manager.get_package(package_id)
            return render_template('partials/package_row.html', package=package)

        if success:
            status = manager.get_process_status(package_id)
            return jsonify({'message': 'Process restarted', 'status': status}), 200
        return jsonify({'error': 'Failed to restart process'}), 500
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@api_bp.route('/packages/<int:package_id>/status', methods=['GET'])
@login_required
def get_status(package_id: int):
    """Get the current status of a package's process."""
    manager = get_manager()

    package = manager.get_package(package_id)
    if not package:
        return jsonify({'error': 'Package not found'}), 404

    status = manager.get_process_status(package_id)
    return jsonify(status)


@api_bp.route('/packages/<int:package_id>/logs', methods=['GET'])
@login_required
def get_logs(package_id: int):
    """Get the logs for a package's process.

    Query params:
        lines: Number of lines for initial load (default 100)
        after_line: If provided, return only lines after this line number
    """
    manager = get_manager()

    package = manager.get_package(package_id)
    if not package:
        return jsonify({'error': 'Package not found'}), 404

    lines = request.args.get('lines', 100, type=int)
    after_line = request.args.get('after_line', None, type=int)

    logs = manager.get_logs(package_id, lines=lines, after_line=after_line)

    return jsonify(logs)


@api_bp.route('/packages/<int:package_id>/logs', methods=['DELETE'])
@login_required
def clear_logs(package_id: int):
    """Clear the logs for a package."""
    manager = get_manager()

    package = manager.get_package(package_id)
    if not package:
        return jsonify({'error': 'Package not found'}), 404

    success = manager.clear_logs(package_id)

    if success:
        return jsonify({'message': 'Logs cleared'}), 200
    return jsonify({'error': 'Failed to clear logs'}), 500
