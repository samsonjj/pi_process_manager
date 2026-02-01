import os
from io import BytesIO

import pytest


class TestAPI:
    """Tests for API endpoints."""

    def test_login_required(self, client):
        """Test that API endpoints require authentication."""
        response = client.get('/api/packages')
        assert response.status_code == 302  # Redirect to login

    def test_login_success(self, client, app):
        """Test successful login."""
        response = client.post('/login', data={
            'username': app.config['ADMIN_USERNAME'],
            'password': 'admin'
        }, follow_redirects=True)
        assert response.status_code == 200

    def test_login_failure(self, client):
        """Test failed login with wrong credentials."""
        response = client.post('/login', data={
            'username': 'admin',
            'password': 'wrongpassword'
        })
        assert b'Invalid' in response.data

    def test_list_packages_empty(self, authenticated_client):
        """Test listing packages when none exist."""
        response = authenticated_client.get('/api/packages')
        assert response.status_code == 200
        assert response.json == []

    def test_register_package_via_api(self, authenticated_client, app):
        """Test registering a package through the API."""
        script_content = b'#!/bin/bash\necho "hello"\n'

        response = authenticated_client.post('/api/packages', data={
            'name': 'api-test',
            'description': 'Test via API',
            'auto_restart': 'false',
            'script': (BytesIO(script_content), 'test.sh')
        }, content_type='multipart/form-data')

        assert response.status_code == 201
        data = response.json
        assert data['name'] == 'api-test'
        assert data['description'] == 'Test via API'

    def test_register_package_missing_name(self, authenticated_client):
        """Test that registering without a name fails."""
        script_content = b'#!/bin/bash\necho "hello"\n'

        response = authenticated_client.post('/api/packages', data={
            'script': (BytesIO(script_content), 'test.sh')
        }, content_type='multipart/form-data')

        assert response.status_code == 400
        assert 'name' in response.json['error'].lower()

    def test_register_package_missing_file(self, authenticated_client):
        """Test that registering without a file fails."""
        response = authenticated_client.post('/api/packages', data={
            'name': 'no-file-test'
        }, content_type='multipart/form-data')

        assert response.status_code == 400

    def test_start_process_via_api(self, authenticated_client, app):
        """Test starting a process through the API."""
        # First register a package
        script_content = b'#!/bin/bash\nwhile true; do sleep 1; done\n'
        response = authenticated_client.post('/api/packages', data={
            'name': 'start-test',
            'script': (BytesIO(script_content), 'test.sh')
        }, content_type='multipart/form-data')

        package_id = response.json['id']

        # Start the process
        response = authenticated_client.post(f'/api/packages/{package_id}/start')
        assert response.status_code == 200
        assert response.json['status']['status'] == 'running'

        # Stop it for cleanup
        authenticated_client.post(f'/api/packages/{package_id}/stop')

    def test_stop_process_via_api(self, authenticated_client, app):
        """Test stopping a process through the API."""
        # Register and start a package
        script_content = b'#!/bin/bash\nwhile true; do sleep 1; done\n'
        response = authenticated_client.post('/api/packages', data={
            'name': 'stop-test',
            'script': (BytesIO(script_content), 'test.sh')
        }, content_type='multipart/form-data')

        package_id = response.json['id']
        authenticated_client.post(f'/api/packages/{package_id}/start')

        # Stop the process
        response = authenticated_client.post(f'/api/packages/{package_id}/stop')
        assert response.status_code == 200
        assert response.json['status']['status'] == 'stopped'

    def test_delete_package_via_api(self, authenticated_client, app):
        """Test deleting a package through the API."""
        # Register a package
        script_content = b'#!/bin/bash\necho "delete me"\n'
        response = authenticated_client.post('/api/packages', data={
            'name': 'delete-test',
            'script': (BytesIO(script_content), 'test.sh')
        }, content_type='multipart/form-data')

        package_id = response.json['id']

        # Delete it
        response = authenticated_client.delete(f'/api/packages/{package_id}')
        assert response.status_code == 200

        # Verify it's gone
        response = authenticated_client.get('/api/packages')
        assert len(response.json) == 0

    def test_get_status_via_api(self, authenticated_client, app):
        """Test getting process status through the API."""
        # Register a package
        script_content = b'#!/bin/bash\necho "status test"\n'
        response = authenticated_client.post('/api/packages', data={
            'name': 'status-test',
            'script': (BytesIO(script_content), 'test.sh')
        }, content_type='multipart/form-data')

        package_id = response.json['id']

        # Get status
        response = authenticated_client.get(f'/api/packages/{package_id}/status')
        assert response.status_code == 200
        assert response.json['status'] == 'stopped'

    def test_package_not_found(self, authenticated_client):
        """Test that non-existent package returns 404."""
        response = authenticated_client.post('/api/packages/9999/start')
        assert response.status_code == 404

        response = authenticated_client.delete('/api/packages/9999')
        assert response.status_code == 404


class TestViews:
    """Tests for HTML views."""

    def test_index_requires_login(self, client):
        """Test that index redirects to login."""
        response = client.get('/')
        assert response.status_code == 302
        assert '/login' in response.location

    def test_index_authenticated(self, authenticated_client):
        """Test that authenticated user can access index."""
        response = authenticated_client.get('/')
        assert response.status_code == 200
        assert b'Registered Packages' in response.data

    def test_register_page(self, authenticated_client):
        """Test that register page loads."""
        response = authenticated_client.get('/register')
        assert response.status_code == 200
        assert b'Register New Package' in response.data

    def test_logout(self, authenticated_client):
        """Test logout functionality."""
        response = authenticated_client.get('/logout', follow_redirects=True)
        assert response.status_code == 200
        assert b'Login' in response.data
