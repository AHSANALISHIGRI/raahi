# ============================================
#   RaahiBazar - Auth Routes
#   POST /api/auth/login
#   POST /api/auth/register
#   POST /api/auth/logout
#   GET  /api/auth/me/:id
# ============================================

from flask import Blueprint, request, jsonify, session
from database import supabase
import re
import logging
from werkzeug.security import generate_password_hash, check_password_hash

from services.emailer import is_configured as email_configured, send_email
from routes.pakistan_locations import validate_pakistan_location

auth_bp = Blueprint('auth', __name__)
logger = logging.getLogger(__name__)


def is_valid_email(email):
    return re.match(r'^[^@]+@[^@]+\.[^@]+$', email)


def _public_user(user):
    if not user:
        return {}
    cleaned = dict(user)
    cleaned.pop('password', None)
    cleaned.pop('password_hash', None)
    return cleaned


# ---- REGISTER ----
@auth_bp.route('/register', methods=['POST'])
def register():
    try:
        data = request.get_json() or {}
        if not data:
            return jsonify({'success': False, 'error': 'No data provided'}), 400

        # Validate required fields
        name      = data.get('name', '').strip()
        email     = data.get('email', '').strip().lower()
        user_type = data.get('user_type', 'customer')
        phone     = data.get('phone', '').strip()
        country   = data.get('country', '').strip()
        province  = data.get('province', '').strip()
        city      = data.get('city', '').strip()
        area      = data.get('area', '').strip()
        password  = data.get('password', '')

        if not name:
            return jsonify({'success': False, 'error': 'Name is required'}), 400
        if not email:
            return jsonify({'success': False, 'error': 'Email is required'}), 400
        if not is_valid_email(email):
            return jsonify({'success': False, 'error': 'Please enter a valid email address'}), 400
        if user_type not in ['customer', 'provider']:
            return jsonify({'success': False, 'error': 'user_type must be customer or provider'}), 400
        if country and country != 'Pakistan':
            return jsonify({'success': False, 'error': 'RaahiBazar currently serves Pakistan only'}), 400
        location_error = validate_pakistan_location(data)
        if location_error:
            return jsonify({'success': False, 'error': location_error}), 400
        if not password or len(password) < 6:
            return jsonify({'success': False, 'error': 'Password must be at least 6 characters'}), 400

        # Check email not already registered
        existing = supabase.table('users').select('id,email').eq('email', email).execute()
        if existing.data:
            return jsonify({'success': False, 'error': 'This email is already registered. Please login instead.'}), 409

        # Create user
        user = {
            'name':        name,
            'email':       email,
            'phone':       phone,
            'user_type':   user_type,
            'country':     'Pakistan',
            'province':    province,
            'city':        city,
            'area':        area,
            'password_hash': generate_password_hash(password),
            'is_verified': False,
        }

        result = supabase.table('users').insert(user).execute()
        if not result.data:
            return jsonify({'success': False, 'error': 'Could not create account'}), 500
        account = result.data[0]
        session.clear()
        session.permanent = True
        session['user_id'] = str(account['id'])
        session['user_type'] = account.get('user_type', 'customer')
        new_user = _public_user(account)

        return jsonify({
            'success': True,
            'user':    new_user,
            'message': f'Welcome to RaahiBazar, {name}! Your account has been created.'
        }), 201

    except Exception as e:
        logger.exception('Register failed')
        return jsonify({'success': False, 'error': 'Registration failed'}), 500


# ---- LOGIN ----
@auth_bp.route('/login', methods=['POST'])
def login():
    try:
        data  = request.get_json() or {}
        email = data.get('email', '').strip().lower()
        password = data.get('password', '')

        if not email:
            return jsonify({'success': False, 'error': 'Email is required'}), 400
        if not password:
            return jsonify({'success': False, 'error': 'Password is required'}), 400

        # Find user by email
        result = supabase.table('users').select('*').eq('email', email).execute()

        if not result.data:
            return jsonify({
                'success': False,
                'error':   'No account found with this email. Please register first.'
            }), 404

        user = result.data[0]
        if user.get('is_blocked'):
            return jsonify({'success': False, 'error': 'This account is blocked. Contact support.'}), 403
        pw_hash = user.get('password_hash')
        if not pw_hash:
            # Legacy account without password hash
            return jsonify({
                'success': False,
                'error': 'Account password is not set. Please register again or contact support.'
            }), 403

        if not check_password_hash(pw_hash, password):
            return jsonify({'success': False, 'error': 'Invalid email or password'}), 401

        session.clear()
        session.permanent = True
        session['user_id'] = str(user['id'])
        session['user_type'] = user.get('user_type', 'customer')

        # Best-effort login notification email
        try:
            if email_configured():
                send_email(
                    to_email=user.get("email"),
                    subject="New login to your RaahiBazar account",
                    text=(
                        f"Hi {user.get('name','')},\n\n"
                        "Your RaahiBazar account was just logged in.\n"
                        "If this was you, no action is needed.\n"
                        "If you don't recognize this, please change your password.\n"
                    ),
                )
        except Exception as e:
            logger.warning("Login email failed: %s", e)

        return jsonify({
            'success': True,
            'user':    _public_user(user),
            'message': f'Welcome back, {user["name"]}!'
        })

    except Exception as e:
        logger.exception('Login failed')
        return jsonify({'success': False, 'error': 'Login failed'}), 500


# ---- GET CURRENT USER ----
@auth_bp.route('/me/<user_id>', methods=['GET'])
def get_me(user_id):
    try:
        result = supabase.table('users').select('*').eq('id', user_id).execute()
        if not result.data:
            return jsonify({'success': False, 'error': 'User not found'}), 404
        return jsonify({'success': True, 'user': _public_user(result.data[0])})
    except Exception as e:
        logger.exception('Get me failed')
        return jsonify({'success': False, 'error': 'Failed to fetch user profile'}), 500


@auth_bp.route('/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({'success': True, 'message': 'Logged out'})


# ---- CHECK EMAIL EXISTS ----
@auth_bp.route('/check-email', methods=['POST'])
def check_email():
    try:
        data  = request.get_json() or {}
        email = data.get('email', '').strip().lower()
        result = supabase.table('users').select('id').eq('email', email).execute()
        return jsonify({'exists': bool(result.data)})
    except Exception as e:
        logger.exception('Email check failed')
        return jsonify({'success': False, 'error': 'Email check failed'}), 500
