from datetime import timedelta
import secrets

from flask import Flask, jsonify, request, send_from_directory, session
from flask_cors import CORS
import os
from routes.gigs       import gigs_bp
from routes.users      import users_bp
from routes.bookings   import bookings_bp, sync_due_bookings
from routes.reviews    import reviews_bp
from routes.tickets    import tickets_bp
from routes.search     import search_bp
from routes.auth       import auth_bp
from routes.admin_auth import admin_auth_bp
from routes.upload import upload_bp
from routes.trust import trust_bp
from routes.chat import chat_bp
from routes.ranking import ranking_bp
from routes.payments import payments_bp
from routes.group_trips import group_trips_bp
from config import FRONTEND_URL, SUPABASE_ANON_KEY, SUPABASE_URL

app = Flask(__name__)
session_secret = os.getenv('FLASK_SECRET_KEY')
is_production = os.getenv('FLASK_ENV', '').lower() == 'production'
if not session_secret:
    if is_production:
        raise RuntimeError('FLASK_SECRET_KEY must be configured in production')
    session_secret = secrets.token_urlsafe(32)
    app.logger.warning('FLASK_SECRET_KEY is unset; sessions will expire when the app restarts')

app.config.update(
    SECRET_KEY=session_secret,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    SESSION_COOKIE_SECURE=is_production,
    PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
    MAX_CONTENT_LENGTH=8 * 1024 * 1024,
)

configured_origins = [
    origin.strip()
    for origin in os.getenv('CORS_ALLOWED_ORIGINS', '').split(',')
    if origin.strip()
]
if not configured_origins:
    configured_origins = [FRONTEND_URL] if is_production else list({
        FRONTEND_URL,
        'http://localhost:5000',
        'http://127.0.0.1:5000',
        'http://localhost:5500',
        'http://127.0.0.1:5500',
        'http://localhost:5501',
        'http://127.0.0.1:5501',
    })
CORS(app, origins=configured_origins, supports_credentials=True)

# Accept both trailing-slash and non-trailing-slash API URLs.
# This prevents redirect issues like /api/bookings -> /api/bookings/
# that can break some frontend fetch/preflight requests.
app.url_map.strict_slashes = False

PUBLIC_GET_PATHS = {
    '/api/gigs',
    '/api/search',
    '/api/ranking/search',
    '/api/tickets/companies',
    '/api/tickets/search',
    '/api/tickets/cities',
    '/api/payments/config',
    '/api/config/supabase',
    '/api/group-trips',
}


def _is_public_api_request():
    path = request.path.rstrip('/') or '/'
    if request.method in ('GET', 'HEAD'):
        return (
            path in PUBLIC_GET_PATHS
            or path == '/api/payments/return'
            or path.startswith('/api/payments/return/')
            or path.startswith('/api/gigs/')
            or path.startswith('/api/reviews/gig/')
            or path.startswith('/api/reviews/user/')
            or (path.startswith('/api/trust/user/') and path.endswith('/trust'))
            or (path.startswith('/api/tickets/companies/') and path.endswith('/routes'))
            or path.startswith('/api/users/profile/')
        )
    if request.method == 'POST':
        return path in {
            '/api/auth/login',
            '/api/auth/register',
            '/api/auth/check-email',
            '/api/admin/login',
            '/api/trust/email/link/confirm',
            '/api/payments/webhook',
            '/api/payments/return',
        } or path.startswith('/api/payments/return/')
    return False


def _is_admin_only_api_request():
    path = request.path.rstrip('/')
    if path.startswith('/api/admin/'):
        return True
    if path == '/api/users' and request.method == 'GET':
        return True
    if request.method in ('POST', 'DELETE') and (
        path.endswith('/block')
        or path.endswith('/unblock')
        or (path.startswith('/api/users/') and request.method == 'DELETE')
    ):
        return True
    if path.startswith('/api/reviews/') and request.method in ('PUT', 'DELETE'):
        return True
    return False


@app.before_request
def enforce_api_authentication():
    if not request.path.startswith('/api/'):
        return None
    if request.method == 'OPTIONS' or _is_public_api_request():
        return None

    user_id = session.get('user_id')
    is_admin = session.get('admin_authenticated') is True
    if _is_admin_only_api_request() and not is_admin:
        return jsonify({'success': False, 'error': 'Administrator access is required'}), 403
    if not user_id and not is_admin:
        return jsonify({'success': False, 'error': 'Authentication required'}), 401
    if is_admin:
        return None

    origin = request.headers.get('Origin')
    if origin and origin not in configured_origins:
        return jsonify({'success': False, 'error': 'Request origin is not allowed'}), 403

    identity_fields = {
        'user_id', 'customer_id', 'provider_id', 'organizer_id', 'sender_id', 'owner_id'
    }
    data = request.get_json(silent=True)
    sources = [request.args, data if isinstance(data, dict) else {}, request.view_args or {}]
    for source in sources:
        for field in identity_fields:
            supplied = source.get(field)
            if supplied not in (None, '') and str(supplied) != str(user_id):
                return jsonify({'success': False, 'error': 'You may only access your own account data'}), 403

    if request.path.startswith('/api/chat/messages/'):
        participants = request.view_args or {}
        if str(user_id) not in {
            str(participants.get('user1') or ''),
            str(participants.get('user2') or ''),
        }:
            return jsonify({'success': False, 'error': 'You may only access your own conversations'}), 403
    return None


@app.after_request
def add_cors(response):
    # Security headers
    response.headers['Content-Security-Policy'] = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' https:; "
        "style-src 'self' 'unsafe-inline' https:; "
        "img-src 'self' https: http: data: blob:; "
        "connect-src 'self' https: http: ws: wss:; "
        "font-src 'self' https: data:; "
        "media-src 'self' https: data:; "
        "object-src 'none'; frame-ancestors 'self'; base-uri 'self'"
    )
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'SAMEORIGIN'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    # Performance: cache static assets for fast response
    if request.path.endswith(('.html', '.css', '.js', '.png', '.jpg', '.jpeg', '.webp', '.ico', '.svg', '.woff', '.woff2')):
        response.headers['Cache-Control'] = 'public, max-age=300'
    return response

@app.before_request
def handle_options():
    if request.method == 'OPTIONS':
        response = jsonify({'ok': True})
        return response, 200

app.register_blueprint(gigs_bp,       url_prefix='/api/gigs')
app.register_blueprint(users_bp,      url_prefix='/api/users')
app.register_blueprint(bookings_bp,   url_prefix='/api/bookings')
app.register_blueprint(reviews_bp,    url_prefix='/api/reviews')
app.register_blueprint(tickets_bp,    url_prefix='/api/tickets')
app.register_blueprint(search_bp,     url_prefix='/api/search')
app.register_blueprint(auth_bp,       url_prefix='/api/auth')
app.register_blueprint(admin_auth_bp, url_prefix='/api/admin')
app.register_blueprint(upload_bp, url_prefix='/api/upload')
app.register_blueprint(trust_bp, url_prefix='/api/trust')
app.register_blueprint(chat_bp, url_prefix='/api/chat')
app.register_blueprint(ranking_bp,     url_prefix='/api/ranking')
app.register_blueprint(payments_bp,    url_prefix='/api/payments')
app.register_blueprint(group_trips_bp,  url_prefix='/api/group-trips')

# ---- SERVE STATIC FILES ----
FRONTEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'raahibazar-connect'))

@app.route('/static/<path:path>')
def serve_static(path):
    return send_from_directory('static', path)

@app.route('/raahibazar-connect/<path:filename>')
def serve_raahibazar_connect(filename):
    return send_from_directory(FRONTEND_DIR, filename)

@app.route('/raahibazar-connect/')
@app.route('/raahibazar-connect/index.html')
def serve_raahibazar_connect_index():
    return send_from_directory(FRONTEND_DIR, 'index.html')

@app.route('/<path:filename>')
def serve_frontend_file(filename):
    if filename.startswith('api/') or filename.startswith('static/'):
        return jsonify({'error': 'Route not found'}), 404
    target = os.path.join(FRONTEND_DIR, filename)
    if os.path.isfile(target):
        return send_from_directory(FRONTEND_DIR, filename)
    return jsonify({'error': 'Route not found'}), 404

@app.route('/api/config/supabase', methods=['GET'])
def supabase_public_config():
    """Expose only the browser-safe anon key, never the server database key."""
    return jsonify({'url': SUPABASE_URL, 'anonKey': SUPABASE_ANON_KEY})


@app.route('/')
def home():
    accept = request.headers.get('Accept', '')
    if 'text/html' in accept:
        index_file = os.path.join(FRONTEND_DIR, 'index.html')
        if os.path.isfile(index_file):
            return send_from_directory(FRONTEND_DIR, 'index.html')
    return jsonify({
        'project': 'RaahiBazar Pakistan Services Marketplace',
        'status':  'API is LIVE',
        'version': '2.0',
        'routes':  39,
        'payments': 'Safepay integrated at /api/payments'
    })

@app.errorhandler(404)
def not_found(e):
    return jsonify({'error': 'Route not found'}), 404

@app.errorhandler(500)
def server_error(e):
    app.logger.exception('Unhandled server error')
    return jsonify({'error': 'Server error'}), 500


@app.errorhandler(413)
def request_too_large(e):
    return jsonify({'success': False, 'error': 'Request is too large'}), 413


import os as _os
from flask import send_from_directory as _sfd

@app.route('/static/avatars/<path:filename>')
def serve_avatars(filename):
    folder = _os.path.join(_os.path.dirname(__file__), 'static', 'avatars')
    return _sfd(folder, filename)

@app.route('/static/gigs/<path:filename>')
def serve_gigs(filename):
    folder = _os.path.join(_os.path.dirname(__file__), 'static', 'gigs')
    return _sfd(folder, filename)

if __name__ == '__main__':
    import threading
    import time

    def _booking_timer_worker():
        while True:
            try:
                sync_due_bookings()
            except Exception:
                pass
            time.sleep(60)

    threading.Thread(target=_booking_timer_worker, daemon=True).start()
    print('RaahiBazar Backend starting on http://localhost:5000')
    print('All routes: gigs, users, bookings, reviews, tickets, search, auth, admin')
    import socket
    host = '0.0.0.0'
    if hasattr(socket, 'has_dualstack_ipv6') and socket.has_dualstack_ipv6():
        try:
            test_s = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
            test_s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            test_s.bind(('::', 5000))
            test_s.close()
            host = '::'
        except Exception:
            host = '0.0.0.0'
    app.run(debug=False, port=5000, host=host, threaded=True)
