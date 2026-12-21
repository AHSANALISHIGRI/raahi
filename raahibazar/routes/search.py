# ============================================
#   RaahiBazar  Search API Route
#
#   GET /api/search?q=X&country=Y&category=Z
#   Searches across gigs, returns ranked results
# ============================================

from flask import Blueprint, request, jsonify
from database import supabase
from routes.gig_search import relevance_score, tokenize_query

search_bp = Blueprint('search', __name__)


@search_bp.route('/', methods=['GET'])
def search():
    try:
        q          = request.args.get('q',          '').strip()
        country    = request.args.get('country',    '')
        category   = request.args.get('category',   '')
        min_price  = request.args.get('min_price',  type=float)
        max_price  = request.args.get('max_price',  type=float)
        min_rating = request.args.get('min_rating', type=float)
        verified   = request.args.get('verified')
        sort       = request.args.get('sort', 'rating')
        limit      = int(request.args.get('limit', 20))

        query = supabase.table('gigs').select('*').eq('is_active', True)

        if country and country != 'Pakistan':
            return jsonify({
                'success': True,
                'query': q,
                'filters': {'country': country, 'category': category, 'min_price': min_price, 'max_price': max_price, 'min_rating': min_rating, 'verified': verified},
                'count': 0,
                'results': [],
            })
        query = query.eq('country', 'Pakistan')
        if category:   query = query.eq('category', category)
        if min_price:  query = query.gte('price', min_price)
        if max_price:  query = query.lte('price', max_price)
        if min_rating: query = query.gte('rating', min_rating)
        if verified == 'true': query = query.eq('is_verified', True)

        if not q:
            if sort == 'price_asc':   query = query.order('price', desc=False)
            elif sort == 'price_desc':query = query.order('price', desc=True)
            elif sort == 'reviews':   query = query.order('review_count', desc=True)
            elif sort == 'newest':    query = query.order('created_at', desc=True)
            else:                     query = query.order('rating', desc=True)
            query = query.limit(limit)

        result = query.execute()
        results = result.data or []
        query_tokens = tokenize_query(q)
        if query_tokens:
            ranked_results = []
            for gig in results:
                score = relevance_score(gig, query_tokens)
                if score:
                    gig['search_score'] = score
                    ranked_results.append(gig)
            results = ranked_results
            if sort == 'price_asc':
                results.sort(key=lambda gig: (gig.get('price') or 0, -gig['search_score']))
            elif sort == 'price_desc':
                results.sort(key=lambda gig: (-(gig.get('price') or 0), -gig['search_score']))
            elif sort == 'reviews':
                results.sort(key=lambda gig: (
                    -(gig.get('review_count') or 0), -gig['search_score']
                ))
            elif sort == 'newest':
                results.sort(key=lambda gig: (
                    gig.get('created_at') or '', -gig['search_score']
                ), reverse=True)
            else:
                results.sort(key=lambda gig: (
                    gig['search_score'],
                    gig.get('rating') or 0,
                    gig.get('review_count') or 0
                ), reverse=True)
        results = results[:limit]

        return jsonify({
            'success': True,
            'query':   q,
            'filters': {'country':country,'category':category,'min_price':min_price,'max_price':max_price,'min_rating':min_rating,'verified':verified},
            'count':   len(results),
            'results': results
        })

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500
