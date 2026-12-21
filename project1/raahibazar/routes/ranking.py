from flask import Blueprint, request, jsonify
from database import supabase
import math

ranking_bp = Blueprint('ranking', __name__)

def calculate_rank_score(gig):
    score = 0

    # Rating (0-5) — weight 30%
    rating = float(gig.get('rating') or 0)
    score += (rating / 5) * 30

    # Review count — weight 20%
    reviews = int(gig.get('review_count') or 0)
    review_score = min(reviews / 50, 1) * 20
    score += review_score

    # Completion rate — weight 20%
    completion = float(gig.get('completion_rate') or 100)
    score += (completion / 100) * 20

    # Response time — weight 15% (lower is better)
    response = int(gig.get('response_time') or 24)
    response_score = max(0, (24 - response) / 24) * 15
    score += response_score

    # Total orders — weight 10%
    orders = int(gig.get('total_orders') or 0)
    order_score = min(orders / 100, 1) * 10
    score += order_score

    # Repeat buyers — weight 5%
    repeat = int(gig.get('repeat_buyers') or 0)
    repeat_score = min(repeat / 20, 1) * 5
    score += repeat_score

    return round(score, 2)

@ranking_bp.route('/update', methods=['POST'])
def update_rankings():
    try:
        result = supabase.table('gigs').select('*').eq('country', 'Pakistan').execute()
        gigs   = result.data or []
        for gig in gigs:
            score = calculate_rank_score(gig)
            supabase.table('gigs').update({'rank_score': score}).eq('id', gig['id']).execute()
        return jsonify({'success': True, 'updated': len(gigs)})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@ranking_bp.route('/search', methods=['GET'])
def ranked_search():
    try:
        keyword  = request.args.get('q', '').lower().strip()
        category = request.args.get('category', '')
        country  = request.args.get('country', '')
        min_price= request.args.get('min_price', 0)
        max_price= request.args.get('max_price', 99999)
        sort     = request.args.get('sort', 'rank')

        result = supabase.table('gigs').select('*').eq('country', 'Pakistan').execute()
        gigs   = result.data or []

        # Filter by keyword — checks title, description, keywords field
        if keyword:
            filtered = []
            for g in gigs:
                text = ' '.join([
                    g.get('title') or '',
                    g.get('description') or '',
                    g.get('keywords') or '',
                    g.get('category') or '',
                    g.get('city') or '',
                    g.get('country') or ''
                ]).lower()
                if keyword in text:
                    # Keyword relevance score
                    relevance = 0
                    if keyword in (g.get('title','') or '').lower():      relevance += 10
                    if keyword in (g.get('keywords','') or '').lower():   relevance += 8
                    if keyword in (g.get('category','') or '').lower():   relevance += 6
                    if keyword in (g.get('description','') or '').lower():relevance += 4
                    g['relevance'] = relevance
                    filtered.append(g)
            gigs = filtered
        else:
            for g in gigs:
                g['relevance'] = 0

        # Filter by category
        if category:
            gigs = [g for g in gigs if g.get('category') == category]

        # Filter by country
        if country and country != 'Pakistan':
            gigs = []
        elif country:
            gigs = [g for g in gigs if g.get('country') == country]

        # Filter by price
        gigs = [g for g in gigs if float(g.get('price') or 0) >= float(min_price) and float(g.get('price') or 0) <= float(max_price)]

        # Sort
        if sort == 'rank':
            gigs.sort(key=lambda g: (g.get('relevance',0)*2 + g.get('rank_score',0)), reverse=True)
        elif sort == 'rating':
            gigs.sort(key=lambda g: float(g.get('rating') or 0), reverse=True)
        elif sort == 'price_asc':
            gigs.sort(key=lambda g: float(g.get('price') or 0))
        elif sort == 'price_desc':
            gigs.sort(key=lambda g: float(g.get('price') or 0), reverse=True)
        elif sort == 'orders':
            gigs.sort(key=lambda g: int(g.get('total_orders') or 0), reverse=True)
        elif sort == 'newest':
            gigs.sort(key=lambda g: g.get('created_at',''), reverse=True)

        # Update impressions for top gigs
        for g in gigs[:10]:
            try:
                supabase.table('gigs').update({
                    'impressions': int(g.get('impressions') or 0) + 1
                }).eq('id', g['id']).execute()
            except:
                pass

        return jsonify({
            'success':  True,
            'count':    len(gigs),
            'keyword':  keyword,
            'gigs':     gigs
        })

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500
