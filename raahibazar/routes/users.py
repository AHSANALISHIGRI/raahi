from flask import Blueprint, request, jsonify, send_from_directory, session
from database import supabase
import os
import uuid
import logging
from routes.pakistan_locations import validate_pakistan_location

users_bp = Blueprint('users', __name__)
logger = logging.getLogger(__name__)

def _public_user(user, include_private=False):
    if not user:
        return {}
    if not include_private:
        public_fields = (
            'id', 'name', 'user_type', 'country', 'province', 'city', 'area',
            'bio', 'avatar_url', 'created_at', 'trust_score',
        )
        return {key: user[key] for key in public_fields if key in user}
    cleaned = dict(user)
    cleaned.pop('password', None)
    cleaned.pop('password_hash', None)
    return cleaned

@users_bp.route('/', methods=['GET'])
def list_users():
    try:
        res = supabase.table('users').select('*').order('created_at', desc=True).execute()
        users = [_public_user(u, include_private=True) for u in (res.data or [])]
        return jsonify({'success': True, 'users': users})
    except Exception as e:
        logger.exception('List users failed')
        return jsonify({'success': False, 'error': 'Failed to list users'}), 500

@users_bp.route('/profile/<user_id>', methods=['GET'])
def get_profile(user_id):
    try:
        result = supabase.table('users').select('*').eq('id', user_id).execute()
        if not result.data:
            return jsonify({'success': False, 'error': 'User not found'}), 404
        include_private = (
            str(session.get('user_id') or '') == str(user_id)
            or session.get('admin_authenticated') is True
        )
        return jsonify({
            'success': True,
            'user': _public_user(result.data[0], include_private=include_private),
        })
    except Exception as e:
        logger.exception('Profile fetch failed')
        return jsonify({'success': False, 'error': 'Failed to fetch profile'}), 500

@users_bp.route('/profile/<user_id>', methods=['PUT'])
def update_profile(user_id):
    try:
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'error': 'No data provided'}), 400
        
        # Safe fields for update
        location_error = validate_pakistan_location(data)
        if location_error:
            return jsonify({'success': False, 'error': location_error}), 400
        if data.get('country') not in (None, '', 'Pakistan'):
            return jsonify({'success': False, 'error': 'RaahiBazar currently serves Pakistan only'}), 400

        allowed = ['name', 'phone', 'province', 'city', 'area', 'bio', 'avatar_url']
        update_data = {k: v for k, v in data.items() if k in allowed}
        if not update_data:
            return jsonify({'success': False, 'error': 'No editable fields provided'}), 400
        update_data['country'] = 'Pakistan'
        
        result = supabase.table('users').update(update_data).eq('id', user_id).execute()
        
        if result.data:
            return jsonify({'success': True, 'user': _public_user(result.data[0], include_private=True)})
        else:
            return jsonify({'success': False, 'error': 'User not found'}), 404
            
    except Exception as e:
        logger.exception('Profile update failed')
        return jsonify({'success': False, 'error': 'Update failed'}), 500

@users_bp.route('/<user_id>/unblock', methods=['POST'])
def unblock_user(user_id):
    try:
        res = supabase.table('users').update({
            'is_blocked': False,
            'strike_count': 0
        }).eq('id', user_id).execute()
        if res.data:
            return jsonify({'success': True, 'message': 'User unblocked successfully', 'user': _public_user(res.data[0], include_private=True)})
        return jsonify({'success': False, 'error': 'User not found'}), 404
    except Exception as e:
        logger.exception('Unblock user failed')
        return jsonify({'success': False, 'error': str(e)}), 500

@users_bp.route('/<user_id>/block', methods=['POST'])
def block_user(user_id):
    try:
        res = supabase.table('users').update({
            'is_blocked': True
        }).eq('id', user_id).execute()
        if res.data:
            return jsonify({'success': True, 'message': 'User blocked successfully', 'user': _public_user(res.data[0], include_private=True)})
        return jsonify({'success': False, 'error': 'User not found'}), 404
    except Exception as e:
        logger.exception('Block user failed')
        return jsonify({'success': False, 'error': str(e)}), 500

@users_bp.route('/<user_id>', methods=['DELETE'])
def delete_user(user_id):
    try:
        res = supabase.table('users').delete().eq('id', user_id).execute()
        return jsonify({'success': True, 'message': 'User deleted'})
    except Exception as e:
        logger.exception('Delete user failed')
        return jsonify({'success': False, 'error': str(e)}), 500

@users_bp.route('/avatar/<user_id>', methods=['POST'])
def upload_avatar(user_id):
    try:
        if 'avatar' not in request.files:
            return jsonify({'success': False, 'error': 'No file provided'}), 400
        
        file = request.files['avatar']
        if file.filename == '':
            return jsonify({'success': False, 'error': 'No file selected'}), 400
        
        if file:
            content_types = {
                'image/jpeg': ('.jpg', lambda value: value.startswith(b'\xff\xd8\xff')),
                'image/png': ('.png', lambda value: value.startswith(b'\x89PNG\r\n\x1a\n')),
                'image/webp': ('.webp', lambda value: value.startswith(b'RIFF') and value[8:12] == b'WEBP'),
            }
            file_info = content_types.get(file.mimetype)
            if not file_info:
                return jsonify({'success': False, 'error': 'Avatar must be a JPEG, PNG, or WebP image'}), 400
            image_bytes = file.read(5 * 1024 * 1024 + 1)
            if len(image_bytes) > 5 * 1024 * 1024:
                return jsonify({'success': False, 'error': 'Avatar must be 5 MB or smaller'}), 413
            ext, is_valid_image = file_info
            if not is_valid_image(image_bytes):
                return jsonify({'success': False, 'error': 'Uploaded file is not a valid image'}), 400

            unique_name = str(uuid.uuid4()) + ext
            avatar_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'static', 'avatars')
            os.makedirs(avatar_dir, exist_ok=True)
            filepath = os.path.join(avatar_dir, unique_name)
            with open(filepath, 'wb') as avatar_file:
                avatar_file.write(image_bytes)

            avatar_path = f'/static/avatars/{unique_name}'
            # Absolute URL prevents clients from treating "/static/..." as a relative file-path URL
            base = (request.host_url or '').rstrip('/')
            avatar_url = f'{base}{avatar_path}' if base else avatar_path
            
            # Update user in database
            # Store path in DB (stable across environments), return absolute URL to clients
            result = supabase.table('users').update({'avatar_url': avatar_path}).eq('id', user_id).execute()
            
            if result.data:
                return jsonify({'success': True, 'avatar_url': avatar_url, 'avatar_path': avatar_path})
            else:
                return jsonify({'success': False, 'error': 'User not found'}), 404
                
    except Exception as e:
        logger.exception('Avatar upload failed')
        return jsonify({'success': False, 'error': 'Upload failed'}), 500

# Serve avatar files
@users_bp.route('/static/avatars/<filename>')
def serve_avatar(filename):
    return send_from_directory('static/avatars', filename)
