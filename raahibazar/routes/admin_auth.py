import hmac
import os

from flask import Blueprint, request, jsonify, session
from werkzeug.security import check_password_hash

admin_auth_bp = Blueprint('admin_auth', __name__)

@admin_auth_bp.route('/login', methods=['POST'])
def admin_login():
    data = request.get_json() or {}
    username = data.get('username', '').strip()
    password = data.get('password', '')
    configured_username = os.getenv('ADMIN_USERNAME', '')
    password_hash = os.getenv('ADMIN_PASSWORD_HASH', '')
    if not configured_username or not password_hash:
        return jsonify({'success': False, 'error': 'Admin credentials are not configured on the server'}), 503
    if hmac.compare_digest(username, configured_username):
        try:
            valid_password = check_password_hash(password_hash, password)
        except (ValueError, TypeError):
            valid_password = False
        if valid_password:
            session.clear()
            session.permanent = True
            session['admin_authenticated'] = True
            return jsonify({'success': True})
    return jsonify({'success': False, 'error': 'Invalid credentials'}), 401

@admin_auth_bp.route('/verify', methods=['POST'])
def verify_token():
    if session.get('admin_authenticated') is True:
        return jsonify({'success': True})
    return jsonify({'success': False}), 401


@admin_auth_bp.route('/logout', methods=['POST'])
def admin_logout():
    if session.get('admin_authenticated') is True:
        session.clear()
    return jsonify({'success': True})
