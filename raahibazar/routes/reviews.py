# ============================================
#   RaahiBazar  Reviews API Routes (Complete)
#
#   GET  /api/reviews/gig/:gig_id      all reviews for a gig
#   GET  /api/reviews/user/:user_id    all reviews by a user
#   POST /api/reviews                  submit review (auto updates ranking)
#   PUT  /api/reviews/:id              edit review
#   DELETE /api/reviews/:id            delete review
# ============================================

from flask import Blueprint, request, jsonify, session
from database import supabase

reviews_bp = Blueprint('reviews', __name__)


# ---- GET REVIEWS FOR A GIG ----
@reviews_bp.route('/gig/<gig_id>', methods=['GET'])
def get_gig_reviews(gig_id):
    try:
        result = supabase.table('reviews').select('*').eq('gig_id', gig_id).order('created_at', desc=True).execute()
        reviews = result.data

        # Calculate summary stats
        if reviews:
            avg_rating   = round(sum(r['rating'] for r in reviews) / len(reviews), 1)
            rating_dist  = {1:0, 2:0, 3:0, 4:0, 5:0}
            for r in reviews:
                rating_dist[r['rating']] = rating_dist.get(r['rating'], 0) + 1
        else:
            avg_rating  = 0
            rating_dist = {1:0, 2:0, 3:0, 4:0, 5:0}

        return jsonify({
            'success':      True,
            'count':        len(reviews),
            'avg_rating':   avg_rating,
            'rating_dist':  rating_dist,
            'reviews':      reviews
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ---- GET REVIEWS BY USER ----
@reviews_bp.route('/user/<user_id>', methods=['GET'])
def get_user_reviews(user_id):
    try:
        result = supabase.table('reviews').select('*').eq('customer_id', user_id).order('created_at', desc=True).execute()
        return jsonify({'success': True, 'count': len(result.data), 'reviews': result.data})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ---- SUBMIT REVIEW ----
@reviews_bp.route('/', methods=['POST'])
def create_review():
    try:
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'error': 'No data provided'}), 400

        required = ['gig_id', 'customer_id', 'rating']
        for field in required:
            if not data.get(field):
                return jsonify({'success': False, 'error': f'{field} is required'}), 400

        try:
            rating = int(data['rating'])
        except (TypeError, ValueError):
            return jsonify({'success': False, 'error': 'Rating must be a whole number from 1 to 5'}), 400
        if rating < 1 or rating > 5:
            return jsonify({'success': False, 'error': 'Rating must be 1-5'}), 400

        # Prevent duplicate reviews per booking
        booking_id = data.get('booking_id')
        if not booking_id:
            return jsonify({'success': False, 'error': 'A completed booking is required to review a service'}), 400
        booking = (
            supabase.table('bookings')
            .select('id,status')
            .eq('id', booking_id)
            .eq('gig_id', data['gig_id'])
            .eq('customer_id', session.get('user_id'))
            .execute()
        )
        if not booking.data or (booking.data[0].get('status') or '').lower() != 'completed':
            return jsonify({'success': False, 'error': 'Only customers with a completed booking can submit a review'}), 403
        existing = supabase.table('reviews').select('id').eq('booking_id', booking_id).execute()
        if existing.data:
            return jsonify({'success': False, 'error': 'You already reviewed this booking'}), 409

        comment = data.get('comment', '')
        if not isinstance(comment, str) or len(comment) > 4000:
            return jsonify({'success': False, 'error': 'Review comment must be 4,000 characters or fewer'}), 400

        review = {
            'gig_id':      data['gig_id'],
            'customer_id': data['customer_id'],
            'booking_id':  booking_id,
            'rating':      rating,
            'comment':     comment.strip(),
        }

        result = supabase.table('reviews').insert(review).execute()

        # ---- AUTO UPDATE GIG RANKING ----
        new_rating = _recalculate_gig_rating(data['gig_id'])

        return jsonify({
            'success':    True,
            'review':     result.data[0],
            'new_rating': new_rating,
            'message':    'Review submitted! Thank you for helping other travelers.'
        }), 201

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ---- UPDATE REVIEW ----
@reviews_bp.route('/<review_id>', methods=['PUT'])
def update_review(review_id):
    try:
        data = request.get_json()
        update = {}
        if 'rating'  in data: update['rating']  = int(data['rating'])
        if 'comment' in data: update['comment'] = data['comment'].strip()
        if not update:
            return jsonify({'success': False, 'error': 'Nothing to update'}), 400

        result = supabase.table('reviews').update(update).eq('id', review_id).execute()
        if not result.data:
            return jsonify({'success': False, 'error': 'Review not found'}), 404

        # Recalculate gig rating
        gig_id = result.data[0]['gig_id']
        new_rating = _recalculate_gig_rating(gig_id)

        return jsonify({'success': True, 'review': result.data[0], 'new_rating': new_rating})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ---- DELETE REVIEW ----
@reviews_bp.route('/<review_id>', methods=['DELETE'])
def delete_review(review_id):
    try:
        # Get gig_id before deleting
        rev = supabase.table('reviews').select('gig_id').eq('id', review_id).execute()
        supabase.table('reviews').delete().eq('id', review_id).execute()

        if rev.data:
            _recalculate_gig_rating(rev.data[0]['gig_id'])

        return jsonify({'success': True, 'message': 'Review deleted'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ---- HELPER: RECALCULATE GIG RATING ----
def _recalculate_gig_rating(gig_id):
    """
    Fetches all reviews for a gig, calculates new average,
    and updates the gig's rating and review_count in Supabase.
    This is what drives the ranking system.
    """
    try:
        all_reviews = supabase.table('reviews').select('rating').eq('gig_id', gig_id).execute()
        if all_reviews.data:
            total      = sum(r['rating'] for r in all_reviews.data)
            count      = len(all_reviews.data)
            new_rating = round(total / count, 1)
        else:
            new_rating = 0
            count      = 0

        supabase.table('gigs').update({
            'rating':       new_rating,
            'review_count': count
        }).eq('id', gig_id).execute()

        return new_rating
    except Exception as e:
        print(f'Error recalculating rating: {e}')
        return 0
