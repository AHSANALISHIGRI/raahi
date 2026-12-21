# ============================================
#   RaahiBazar  Gigs API Routes (Complete)
#
#   GET  /api/gigs                   all gigs ranked by rating
#   GET  /api/gigs?country=X         filter by country
#   GET  /api/gigs?category=X        filter by category
#   GET  /api/gigs?q=X               search by keyword
#   GET  /api/gigs?min_price=X       filter min price
#   GET  /api/gigs?max_price=X       filter max price
#   GET  /api/gigs?min_rating=X      filter min rating
#   GET  /api/gigs?verified=true     verified only
#   GET  /api/gigs?sort=price_asc    sort options
#   GET  /api/gigs/:id               single gig
#   POST /api/gigs                   create gig
#   PUT  /api/gigs/:id               update gig
#   DELETE /api/gigs/:id             delete gig
#   PUT  /api/gigs/:id/pause         pause/unpause gig
# ============================================

from flask import Blueprint, request, jsonify, session
from database import supabase
from werkzeug.utils import secure_filename
import os
import uuid
from routes.gig_search import relevance_score, tokenize_query
from routes.pakistan_locations import validate_pakistan_location

gigs_bp = Blueprint('gigs', __name__)


def _is_owner(gig_id, provider_id):
    if not provider_id:
        return False
    current = supabase.table('gigs').select('provider_id').eq('id', gig_id).execute()
    if not current.data:
        return None
    return str(current.data[0].get('provider_id') or '') == str(provider_id)


def _as_bool(value):
    return value is True or str(value or '').strip().lower() in ('1', 'true', 'yes', 'on')


# ---- GET ALL GIGS ----
@gigs_bp.route('/', methods=['GET'])
def get_all_gigs():
    try:
        query = supabase.table('gigs').select('*').eq('is_active', True).eq('country', 'Pakistan')

        # Filters
        country    = request.args.get('country')
        category   = request.args.get('category')
        city       = request.args.get('city')
        province   = request.args.get('province')
        area       = request.args.get('area')
        verified   = request.args.get('verified')
        min_price  = request.args.get('min_price',  type=float)
        max_price  = request.args.get('max_price',  type=float)
        min_rating = request.args.get('min_rating', type=float)
        q          = request.args.get('q', '').strip()
        sort       = request.args.get('sort', 'rating')  # rating|price_asc|price_desc|newest

        provider_id = request.args.get('provider_id')
        if provider_id:
            if (
                str(session.get('user_id') or '') != str(provider_id)
                and session.get('admin_authenticated') is not True
            ):
                return jsonify({'success': False, 'error': 'You may only view your own gigs'}), 403
            result = supabase.table('gigs').select('*').eq('provider_id', provider_id).eq('country', 'Pakistan').order('created_at', desc=True).execute()
            return jsonify({'success': True, 'count': len(result.data), 'gigs': result.data})

        if country and country != 'Pakistan':
            return jsonify({'success': True, 'count': 0, 'gigs': []})
        if category:  query = query.eq('category', category)
        if city:      query = query.ilike('city', f'%{city}%')
        if province:  query = query.eq('province', province)
        if area:      query = query.ilike('area', f'%{area}%')
        if verified == 'true': query = query.eq('is_verified', True)
        if min_price: query = query.gte('price', min_price)
        if max_price: query = query.lte('price', max_price)
        if min_rating:query = query.gte('rating', min_rating)

        # Sorting
        if sort == 'price_asc':   query = query.order('price', desc=False)
        elif sort == 'price_desc':query = query.order('price', desc=True)
        elif sort == 'newest':    query = query.order('created_at', desc=True)
        elif sort == 'reviews':   query = query.order('review_count', desc=True)
        else:                     query = query.order('rating', desc=True)

        result = query.execute()
        gigs = result.data or []

        # Rank matching gigs by relevance before quality.
        q_tokens = tokenize_query(q)
        if q_tokens:
            ranked_gigs = []
            for gig in gigs:
                score = relevance_score(gig, q_tokens)
                if score:
                    gig['search_score'] = score
                    ranked_gigs.append(gig)
            gigs = ranked_gigs
            gigs.sort(key=lambda g: (
                g.get('search_score', 0),
                g.get('rating', 0),
                g.get('review_count', 0)
            ), reverse=True)

        return jsonify({
            'success': True,
            'count':   len(gigs),
            'gigs':    gigs
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ---- GET SINGLE GIG ----
@gigs_bp.route('/<gig_id>', methods=['GET'])
def get_gig(gig_id):
    try:
        result = supabase.table('gigs').select('*').eq('id', gig_id).execute()
        if not result.data or result.data[0].get('country') != 'Pakistan':
            return jsonify({'success': False, 'error': 'Gig not found'}), 404
        gig = result.data[0]
        is_owner = str(gig.get('provider_id') or '') == str(session.get('user_id') or '')
        if not gig.get('is_active') and not (is_owner or session.get('admin_authenticated') is True):
            return jsonify({'success': False, 'error': 'Gig not found'}), 404
        return jsonify({'success': True, 'gig': gig})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ---- CREATE NEW GIG ----
@gigs_bp.route('/', methods=['POST'])
def create_gig():
    try:
        # Handle both JSON and multipart
        image_urls = []
        if 'images' in request.files:
            os.makedirs('static/gigs', exist_ok=True)
            files = request.files.getlist('images')
            for file in files:
                if file.filename:
                    filename = secure_filename(file.filename)
                    unique_name = f"gig_{uuid.uuid4().hex[:8]}_{filename}"
                    filepath = os.path.join('static/gigs', unique_name)
                    file.save(filepath)
                    image_urls.append(f"/static/gigs/{unique_name}")
        
        data = request.form.to_dict() if request.form else request.get_json()
        if not data:
            return jsonify({'success': False, 'error': 'No data provided'}), 400

        # Required fields check
        required = ['title', 'category', 'country', 'city', 'price']
        for field in required:
            if not data.get(field):
                return jsonify({'success': False, 'error': f'{field} is required'}), 400
        location_error = validate_pakistan_location(data, require_province=True, require_city=True)
        if location_error:
            return jsonify({'success': False, 'error': location_error}), 400

        if data.get('country', '').strip() != 'Pakistan':
            return jsonify({'success': False, 'error': 'RaahiBazar currently serves Pakistan only'}), 400

        provider_id = data.get('provider_id')
        if not provider_id:
            return jsonify({
                'success': False,
                'error': 'provider_id is required (you must be logged in as a provider to post a gig)'
            }), 400
        if session.get('admin_authenticated') is not True:
            provider_id = session.get('user_id')

        # Ensure provider exists (prevents "chat provider missing" later)
        ures = supabase.table('users').select('id,user_type').eq('id', provider_id).execute()
        if not ures.data:
            return jsonify({'success': False, 'error': 'Provider user not found'}), 400
        if ures.data[0].get('user_type') != 'provider':
            return jsonify({'success': False, 'error': 'Only provider accounts can post gigs'}), 403

        # Content policy check
        blocked_keywords = ['sex', 'escort', 'adult', 'xxx', 'porn', 'drugs', 'weapon', 'gun', 'counterfeit', 'fake']
        text_to_check = f"{data.get('title','')} {data.get('description','')}".lower()
        for kw in blocked_keywords:
            if kw in text_to_check:
                return jsonify({'success': False, 'error': f'Content policy violation: "{kw}" not allowed. RaahiBazar only allows legal and ethical services.'}), 400

        gig = {
            'title':        data['title'].strip(),
            'description':  data.get('description', '').strip(),
            'category':     data['category'].lower().strip(),
            'country':      'Pakistan',
            'province':     data['province'].strip(),
            'city':         data['city'].strip(),
            'area':         data.get('area', '').strip(),
            'address':      data.get('address', '').strip(),
            'price':        float(data['price']),
            'price_unit':   data.get('price_unit', 'per day'),
            'currency':     'PKR',
            'accept_discount_requests': _as_bool(data.get('accept_discount_requests')),
            'provider_id':  provider_id,
            'website_url':  data.get('website_url'),
            'lat':          data.get('lat'),
            'lng':          data.get('lng'),
            'image_url':    image_urls[0] if image_urls else None,
            'gallery_urls': image_urls[1:] if len(image_urls) > 1 else [],
            'includes':     data.get('includes', '').strip(),
            'excludes':     data.get('excludes', '').strip(),
            'keywords':     data.get('keywords', '').strip(),
            'cancel_policy':data.get('cancel_policy', '').strip(),
            'min_booking':  data.get('min_booking', '').strip(),
            'max_guests':   int(data['max_guests']) if data.get('max_guests') else None,
            'subcategory':  data.get('subcategory', '').strip(),
            'experience':   data.get('experience', '').strip(),
            'languages':    data.get('languages', '').strip(),
            'is_active':    True,
            'is_verified':  False,     # Admin verifies manually
            'rating':       0,
            'review_count': 0,
        }

        result = supabase.table('gigs').insert(gig).execute()
        return jsonify({'success': True, 'gig': result.data[0]}), 201

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ---- UPDATE GIG ----
@gigs_bp.route('/<gig_id>', methods=['PUT'])
def update_gig(gig_id):
    try:
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'error': 'No data provided'}), 400

        is_admin = session.get('admin_authenticated') is True
        if not is_admin:
            owner_check = _is_owner(gig_id, session.get('user_id'))
            if owner_check is None:
                return jsonify({'success': False, 'error': 'Gig not found'}), 404
            if not owner_check:
                return jsonify({'success': False, 'error': 'Unauthorized: you can only edit your own gigs'}), 403

        # Only allow safe fields to be updated
        if 'country' in data and data.get('country') != 'Pakistan':
            return jsonify({'success': False, 'error': 'RaahiBazar currently serves Pakistan only'}), 400
        location_error = validate_pakistan_location(data)
        if location_error:
            return jsonify({'success': False, 'error': location_error}), 400

        allowed = [
            'title','description','category','province','city','area','address','price',
            'price_unit','website_url','lat','lng','is_active',
            'image_url', 'gallery_urls', 'includes', 'excludes', 'keywords', 'cancel_policy',
            'min_booking', 'max_guests', 'subcategory', 'experience', 'languages',
            'accept_discount_requests'
        ]
        if is_admin:
            allowed.extend(['is_verified', 'is_active'])
        update  = {k: v for k, v in data.items() if k in allowed}
        if not update:
            return jsonify({'success': False, 'error': 'No editable fields provided'}), 400
        if 'accept_discount_requests' in update:
            update['accept_discount_requests'] = _as_bool(update['accept_discount_requests'])
        update['country'] = 'Pakistan'
        update['currency'] = 'PKR'

        # Handle image updates if multipart
        if 'images' in request.files:
            os.makedirs('static/gigs', exist_ok=True)
            files = request.files.getlist('images')
            image_urls = []
            for file in files:
                if file.filename:
                    filename = secure_filename(file.filename)
                    unique_name = f"gig_{uuid.uuid4().hex[:8]}_{filename}"
                    filepath = os.path.join('static/gigs', unique_name)
                    file.save(filepath)
                    image_urls.append(f"/static/gigs/{unique_name}")
            
            if image_urls:
                update['image_url'] = image_urls[0]
                if len(image_urls) > 1:
                    update['gallery_urls'] = image_urls[1:]

        result  = supabase.table('gigs').update(update).eq('id', gig_id).execute()
        if not result.data:
            return jsonify({'success': False, 'error': 'Gig not found'}), 404

        return jsonify({'success': True, 'gig': result.data[0]})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ---- PAUSE / UNPAUSE GIG ----
@gigs_bp.route('/<gig_id>/pause', methods=['PUT'])
def pause_gig(gig_id):
    try:
        data = request.get_json() or {}
        if session.get('admin_authenticated') is not True:
            owner_check = _is_owner(gig_id, session.get('user_id'))
            if owner_check is None:
                return jsonify({'success': False, 'error': 'Gig not found'}), 404
            if not owner_check:
                return jsonify({'success': False, 'error': 'Unauthorized: you can only manage your own gigs'}), 403

        # Get current status
        current = supabase.table('gigs').select('is_active').eq('id', gig_id).execute()
        if not current.data:
            return jsonify({'success': False, 'error': 'Gig not found'}), 404

        new_status = not current.data[0]['is_active']
        result = supabase.table('gigs').update({'is_active': new_status}).eq('id', gig_id).execute()

        return jsonify({
            'success':    True,
            'is_active':  new_status,
            'message':    'Gig activated' if new_status else 'Gig paused'
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ---- DELETE GIG ----
@gigs_bp.route('/<gig_id>', methods=['DELETE'])
def delete_gig(gig_id):
    try:
        data = request.get_json(silent=True) or {}
        if session.get('admin_authenticated') is not True:
            owner_check = _is_owner(gig_id, session.get('user_id'))
            if owner_check is None:
                return jsonify({'success': False, 'error': 'Gig not found'}), 404
            if not owner_check:
                return jsonify({'success': False, 'error': 'Unauthorized: you can only delete your own gigs'}), 403

        result = supabase.table('gigs').delete().eq('id', gig_id).execute()
        return jsonify({'success': True, 'message': 'Gig deleted'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ---- GET GIGS BY PROVIDER ----
@gigs_bp.route('/provider/<provider_id>', methods=['GET'])
def get_provider_gigs(provider_id):
    try:
        if (
            str(session.get('user_id') or '') != str(provider_id)
            and session.get('admin_authenticated') is not True
        ):
            result = (
                supabase.table('gigs')
                .select('*')
                .eq('provider_id', provider_id)
                .eq('country', 'Pakistan')
                .eq('is_active', True)
                .order('created_at', desc=True)
                .execute()
            )
            return jsonify({'success': True, 'count': len(result.data), 'gigs': result.data})
        result = supabase.table('gigs').select('*').eq('provider_id', provider_id).eq('country', 'Pakistan').order('created_at', desc=True).execute()
        return jsonify({'success': True, 'count': len(result.data), 'gigs': result.data})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500
