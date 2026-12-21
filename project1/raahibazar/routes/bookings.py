# ============================================
#   RaahiBazar — Bookings API (Complete)
#
#   POST /api/bookings                — create booking request (pending_approval)
#   GET  /api/bookings                — all bookings
#   GET  /api/bookings/:id            — single booking
#   GET  /api/bookings/customer/:id   — customer bookings
#   GET  /api/bookings/gig/:id        — gig bookings
#   POST /api/bookings/:id/approve    — provider approves request → pending_payment
#   POST /api/bookings/:id/confirm    — confirm (after payment)
#   POST /api/bookings/:id/start-code — customer generates 6-digit code & duration
#   POST /api/bookings/:id/start      — provider enters 6-digit code → starts timer
#   POST /api/bookings/:id/cancel     — cancel
#   POST /api/bookings/:id/complete   — customer confirms completion & releases escrow
#   POST /api/bookings/:id/dispute    — customer reports issue & locks escrow
#   POST /api/bookings/:id/pay        — mark paid → confirmed
# ============================================

from flask import Blueprint, request, jsonify, session
from database import supabase
from datetime import datetime, timedelta, timezone
import hmac
import secrets

from routes.trust import calc_refund, update_trust
from routes.booking_financials import calculate_booking_financials

bookings_bp = Blueprint('bookings', __name__)

AUTO_RELEASE_HOURS = 48

ACTIVE_STATUSES = ["pending_approval", "pending_payment", "confirmed", "in_progress", "awaiting_confirmation", "rescheduled"]
CANCELLABLE_STATUSES = ["pending_approval", "pending_payment", "pending", "confirmed", "in_progress", "rescheduled"]


def _parse_dt(val):
    if not val:
        return None
    if isinstance(val, datetime):
        return val if val.tzinfo else val.replace(tzinfo=timezone.utc)
    try:
        s = str(val).strip()
        if s.endswith('Z'):
            s = s[:-1] + '+00:00'
        dt = datetime.fromisoformat(s)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _release_escrow_for_booking(b, completed_at_iso=None):
    """Mark booking completed, release escrow to provider, and reward trust."""
    booking_id = b['id']
    now_iso = completed_at_iso or datetime.now(timezone.utc).isoformat()
    result = supabase.table('bookings').update({
        'status': 'completed',
        'payment_status': 'released',
        'completed_at': now_iso,
    }).eq('id', booking_id).execute()

    try:
        supabase.table('escrow').update({
            'status': 'released',
            'released_at': now_iso,
            'escrow_released': True,
        }).eq('booking_id', booking_id).execute()
    except Exception:
        pass

    cust_id = b.get('customer_id')
    if cust_id:
        try:
            update_trust(cust_id, 'booking_completed', booking_id)
        except Exception:
            pass

    return result.data[0] if result.data else b


def _sync_single_booking(b, now=None):
    """Advance in_progress -> awaiting_confirmation when timer ends,
    and awaiting_confirmation -> completed (auto-payout) after 48 hours."""
    if not b:
        return b
    now = now or datetime.now(timezone.utc)
    status = (b.get('status') or '').lower()

    if status == 'in_progress':
        ends_at = _parse_dt(b.get('service_ends_at'))
        if ends_at and now >= ends_at:
            auto_rel = ends_at + timedelta(hours=AUTO_RELEASE_HOURS)
            patch = {
                'status': 'awaiting_confirmation',
                'service_ended_at': ends_at.isoformat(),
                'auto_release_at': auto_rel.isoformat(),
            }
            try:
                res = supabase.table('bookings').update(patch).eq('id', b['id']).execute()
                if res.data:
                    b = res.data[0]
                else:
                    b = {**b, **patch}
            except Exception:
                b = {**b, **patch}
            status = 'awaiting_confirmation'

    if status == 'awaiting_confirmation':
        auto_rel = _parse_dt(b.get('auto_release_at'))
        pay_status = (b.get('payment_status') or '').lower()
        if auto_rel and now >= auto_rel and pay_status in ('held_in_escrow', 'paid'):
            try:
                b = _release_escrow_for_booking(b, completed_at_iso=auto_rel.isoformat())
            except Exception:
                pass

    return b


def _sync_booking_list(bookings):
    if not bookings:
        return bookings
    now = datetime.now(timezone.utc)
    return [_sync_single_booking(b, now=now) for b in bookings]


def sync_due_bookings():
    """Background helper to end expired service timers and auto-release 48h escrows."""
    try:
        res = (
            supabase.table('bookings')
            .select('*')
            .in_('status', ['in_progress', 'awaiting_confirmation'])
            .execute()
        )
        if res.data:
            _sync_booking_list(res.data)
    except Exception:
        pass


def _format_for_viewer(b, hide_start_code=False):
    if not b:
        return b
    out = dict(b)
    out['has_start_code'] = bool(out.get('start_code'))
    if hide_start_code:
        out.pop('start_code', None)
    return out


def ensure_booking_start_code(booking_id: str, existing_booking: dict | None = None, duration_minutes: int | None = None):
    """Return existing start_code if already generated, otherwise generate a fresh 6-digit OTP."""
    b = existing_booking
    if b is None:
        res = supabase.table('bookings').select('*').eq('id', booking_id).execute()
        b = res.data[0] if res.data else {}
    code = str(b.get('start_code') or '').strip()
    dur = b.get('service_duration_minutes') or duration_minutes or 180
    if code and len(code) == 6 and code.isdigit():
        return code, int(dur)
    code = f"{secrets.randbelow(1000000):06d}"
    return code, int(dur)


def _provider_owns_booking(booking_id: str, provider_id: str):
    if not provider_id:
        return False, None
    current = supabase.table('bookings').select('*').eq('id', booking_id).execute()
    if not current.data:
        return None, None
    booking = current.data[0]
    b_prov = str(booking.get('provider_id') or '')
    if b_prov and b_prov == str(provider_id):
        return True, booking
    # fallback to gig provider_id if booking provider_id wasn't saved
    gig_id = booking.get('gig_id')
    if gig_id:
        gres = supabase.table('gigs').select('provider_id').eq('id', gig_id).execute()
        if gres.data and str(gres.data[0].get('provider_id') or '') == str(provider_id):
            return True, booking
    return False, booking


# ---- GET ALL BOOKINGS ----
@bookings_bp.route('/', methods=['GET'])
def get_all_bookings():
    try:
        provider_id = request.args.get('provider_id')
        customer_id = request.args.get('customer_id')

        if not session.get('admin_authenticated') and not provider_id and not customer_id:
            return jsonify({'success': False, 'error': 'Filter by your provider or customer account'}), 403
        query = supabase.table('bookings').select('*')

        if provider_id:
            query = query.eq('provider_id', provider_id)
        elif customer_id:
            query = query.eq('customer_id', customer_id)

        result = query.order('created_at', desc=True).execute()
        bookings = _sync_booking_list(result.data)
        hide_code = bool(provider_id and not customer_id)
        bookings = [_format_for_viewer(b, hide_start_code=hide_code) for b in bookings]
        return jsonify({'success': True, 'count': len(bookings), 'bookings': bookings})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ---- GET SINGLE BOOKING ----
@bookings_bp.route('/<booking_id>', methods=['GET'])
def get_booking(booking_id):
    try:
        result = supabase.table('bookings').select('*').eq('id', booking_id).execute()
        if not result.data:
            return jsonify({'success': False, 'error': 'Booking not found'}), 404
        b = _sync_single_booking(result.data[0])
        current_user_id = str(session.get('user_id') or '')
        is_customer = str(b.get('customer_id') or '') == current_user_id
        is_provider = str(b.get('provider_id') or '') == current_user_id
        if not (is_customer or is_provider or session.get('admin_authenticated')):
            return jsonify({'success': False, 'error': 'Booking not found'}), 404
        hide_code = not (is_customer or session.get('admin_authenticated'))
        return jsonify({'success': True, 'booking': _format_for_viewer(b, hide_start_code=hide_code)})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ---- GET CUSTOMER BOOKINGS ----
@bookings_bp.route('/customer/<customer_id>', methods=['GET'])
def get_customer_bookings(customer_id):
    try:
        status = request.args.get('status')
        query  = supabase.table('bookings').select('*').eq('customer_id', customer_id)
        if status and status != 'all':
            query = query.eq('status', status)
        result = query.order('created_at', desc=True).execute()
        bookings = [_format_for_viewer(b, hide_start_code=False) for b in _sync_booking_list(result.data)]
        return jsonify({'success': True, 'count': len(bookings), 'bookings': bookings})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ---- GET GIG BOOKINGS ----
@bookings_bp.route('/gig/<gig_id>', methods=['GET'])
def get_gig_bookings(gig_id):
    try:
        if not session.get('admin_authenticated'):
            gig_res = supabase.table('gigs').select('provider_id').eq('id', gig_id).execute()
            if not gig_res.data or str(gig_res.data[0].get('provider_id') or '') != str(session.get('user_id') or ''):
                return jsonify({'success': False, 'error': 'Only the gig provider can view its bookings'}), 403
        result = supabase.table('bookings').select('*').eq('gig_id', gig_id).order('created_at', desc=True).execute()
        bookings = [_format_for_viewer(b, hide_start_code=True) for b in _sync_booking_list(result.data)]
        return jsonify({'success': True, 'count': len(bookings), 'bookings': bookings})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ---- CREATE BOOKING ----
@bookings_bp.route('/', methods=['POST'])
def create_booking():
    try:
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'error': 'No data provided'}), 400

        # Required fields
        required = ['gig_id', 'customer_id']
        for field in required:
            if not data.get(field):
                return jsonify({'success': False, 'error': f'{field} is required'}), 400

        customer_id = data["customer_id"]

        # Blocked / verification / booking-limit checks
        user_res = (
            supabase.table("users")
            .select("is_blocked,phone_verified,email_verified")
            .eq("id", customer_id)
            .execute()
        )
        if user_res.data:
            u = user_res.data[0]
            if u.get("is_blocked"):
                return jsonify({"success": False, "error": "Your account is blocked due to violations. Contact support."}), 403
            if not u.get("phone_verified") and not u.get("email_verified"):
                return jsonify({"success": False, "error": "Please verify your phone or email before booking."}), 403

        # Resolve provider from gig
        gig_res = supabase.table("gigs").select(
            "id,provider_id,price,country,accept_discount_requests"
        ).eq("id", data["gig_id"]).execute()
        if not gig_res.data or gig_res.data[0].get("country") != "Pakistan":
            return jsonify({"success": False, "error": "Gig not found"}), 404
        gig = gig_res.data[0]
        provider_id = gig.get("provider_id")
        try:
            duration = int(data.get("duration") or data.get("nights") or 1)
            unit_price = float(gig.get("price") or 0)
            requested_price = data.get("discount_requested_price")
            requested_price = float(requested_price) if requested_price not in (None, "") else None
        except (TypeError, ValueError):
            return jsonify({"success": False, "error": "Price and duration must be valid numbers"}), 400
        if duration < 1 or duration > 365 or unit_price <= 0:
            return jsonify({"success": False, "error": "Price or duration is invalid"}), 400

        total_price = round(unit_price * duration, 2)
        if requested_price is not None:
            if not gig.get("accept_discount_requests"):
                return jsonify({"success": False, "error": "This provider is not accepting discount requests"}), 400
            if requested_price <= 0 or requested_price >= total_price:
                return jsonify({"success": False, "error": "Your proposed total must be below the listed price and greater than zero"}), 400

        financials = calculate_booking_financials(total_price)
        platform_fee = financials["platform_fee"]
        provider_amt = financials["provider_amount"]

        booking = {
            'gig_id':           data['gig_id'],
            'customer_id':      data['customer_id'],
            'provider_id':      provider_id,
            'check_in':         data.get('check_in'),
            'check_out':        data.get('check_out'),
            'guests':           int(data.get('guests', 1)),
            'total_price':      financials["total_price"],
            'platform_fee':     platform_fee,
            'provider_amount':  provider_amt,
            'discount_requested_price': requested_price,
            'discount_status':  'pending' if requested_price is not None else None,
            'status':           'pending_approval',   # ← customer request awaits provider approval
            'payment_status':   'pending',
            'payment_method':   data.get('payment_method', 'pending'),
            'special_requests': data.get('special_requests', ''),
            'customer_name':    data.get('customer_name', ''),
            'customer_phone':   data.get('customer_phone', ''),
        }
        booking_date = data.get("check_in") or data.get("booking_date")
        if booking_date:
            booking['booking_date'] = booking_date

        result = supabase.table('bookings').insert(booking).execute()
        new_booking = result.data[0]

        # Create escrow row (pending until /pay)
        try:
            supabase.table("escrow").insert({
                "booking_id":        new_booking["id"],
                "customer_id":       customer_id,
                "provider_id":       provider_id,
                "amount":            total_price,
                "RaahiBazar_fee":       platform_fee,
                "provider_receives": provider_amt,
                "status":            "pending",
            }).execute()
        except Exception:
            pass

        # Best-effort update of cached count
        try:
            cur = supabase.table("users").select("active_bookings").eq("id", customer_id).execute()
            current_active = (cur.data[0].get("active_bookings") if cur.data else 0) or 0
            supabase.table("users").update({
                "active_bookings": current_active + 1
            }).eq("id", customer_id).execute()
        except Exception:
            pass

        # Generate reference number
        ref = 'RHK-' + new_booking['id'][:8].upper()

        return jsonify({
            'success':   True,
            'booking':   new_booking,
            'reference': ref,
            'message':   f'Booking request sent! Awaiting provider approval. Reference: {ref}'
        }), 201

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ---- APPROVE BOOKING REQUEST (provider) ----
@bookings_bp.route('/<booking_id>/approve', methods=['POST'])
def approve_booking(booking_id):
    """Provider accepts the customer's booking request.
    Moves status from pending_approval → pending_payment so the
    customer can then proceed to complete the payment.
    """
    try:
        data        = request.get_json(silent=True) or {}
        provider_id = data.get('provider_id')
        is_admin = session.get('admin_authenticated') is True
        if is_admin and not provider_id:
            result = supabase.table('bookings').select('provider_id').eq('id', booking_id).execute()
            provider_id = result.data[0].get('provider_id') if result.data else None

        is_owner, booking = _provider_owns_booking(booking_id, provider_id)
        if is_owner is None:
            return jsonify({'success': False, 'error': 'Booking not found'}), 404
        if not is_owner and not is_admin:
            return jsonify({'success': False, 'error': 'Unauthorized: you can only approve your own bookings'}), 403

        current_status = (booking.get('status') or '').lower()
        if current_status not in ('pending_approval', 'pending'):
            return jsonify({
                'success': False,
                'error': f'Booking is not pending approval (current status: {current_status})'
            }), 400

        result = supabase.rpc('approve_booking_request', {
            'p_booking_id': booking_id,
            'p_provider_id': provider_id,
            'p_accept_discount': bool(data.get('accept_discount')),
        }).execute()

        if not result.data:
            return jsonify({'success': False, 'error': 'Could not update booking'}), 500

        return jsonify({
            'success': True,
            'booking': result.data[0],
            'message': 'Booking request approved! Customer can now complete the payment.'
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ---- CONFIRM BOOKING ----
@bookings_bp.route('/<booking_id>/confirm', methods=['POST'])
def confirm_booking(booking_id):
    try:
        data = request.get_json(silent=True) or {}
        provider_id = data.get('provider_id')
        is_admin = session.get('admin_authenticated') is True
        if is_admin and not provider_id:
            result = supabase.table('bookings').select('provider_id').eq('id', booking_id).execute()
            provider_id = result.data[0].get('provider_id') if result.data else None
        is_owner, _ = _provider_owns_booking(booking_id, provider_id)
        if is_owner is None:
            return jsonify({'success': False, 'error': 'Booking not found'}), 404
        if not is_owner and not is_admin:
            return jsonify({'success': False, 'error': 'Unauthorized: you can only confirm your own bookings'}), 403

        result = supabase.table('bookings').update({
            'status': 'confirmed'
        }).eq('id', booking_id).execute()
        if not result.data:
            return jsonify({'success': False, 'error': 'Booking not found'}), 404
        return jsonify({'success': True, 'booking': result.data[0], 'message': 'Booking confirmed!'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ---- CANCEL BOOKING (customer or provider) ----
@bookings_bp.route('/<booking_id>/cancel', methods=['POST'])
def cancel_booking(booking_id):
    try:
        data = request.get_json() or {}
        reason = data.get('reason', 'Cancelled by user')
        current_user_id = str(session.get('user_id') or '')
        cancelled_by = data.get('cancelled_by', 'customer')
        provider_override = data.get('provider_override', False)
        provider_fee = data.get('provider_fee', 5)

        booking_res = supabase.table('bookings').select('*').eq('id', booking_id).execute()
        if not booking_res.data:
            return jsonify({'success': False, 'error': 'Booking not found'}), 404

        booking = booking_res.data[0]
        status = (booking.get('status') or '').lower()

        if status in ('cancelled', 'completed'):
            return jsonify({'success': False, 'error': f'Cannot cancel a {status} booking'}), 400
        if status not in CANCELLABLE_STATUSES:
            return jsonify({'success': False, 'error': 'This booking cannot be cancelled'}), 400

        is_customer = str(booking.get('customer_id') or '') == current_user_id
        is_provider = str(booking.get('provider_id') or '') == current_user_id
        is_admin = session.get('admin_authenticated') is True
        is_no_show = bool(data.get('no_show') or cancelled_by == 'customer_no_show')
        if not is_customer and not is_provider and not is_admin:
            return jsonify({
                'success': False,
                'error': 'You are not a participant in this booking.',
            }), 403

        if is_no_show:
            if not is_provider and not is_admin:
                return jsonify({'success': False, 'error': 'Only the provider or admin can mark customer no-show.'}), 403
            if status not in ('confirmed', 'rescheduled'):
                return jsonify({'success': False, 'error': f'Cannot mark no-show for status: {status}'}), 400
            service_date_str = booking.get('booking_date') or booking.get('check_in')
            if service_date_str:
                try:
                    service_day = datetime.strptime(str(service_date_str)[:10], '%Y-%m-%d').date()
                    if service_day > datetime.now().date():
                        return jsonify({
                            'success': False,
                            'error': f'Cannot mark customer no-show before service date ({service_day.isoformat()}). Use reschedule or normal cancel instead.'
                        }), 400
                except ValueError:
                    pass
            cancelled_by = 'customer_no_show'
        elif is_admin:
            cancelled_by = 'admin'
        elif is_provider:
            cancelled_by = 'provider'
        elif is_customer:
            cancelled_by = cancelled_by or 'customer'

        amount = float(
            booking.get('total_price') or booking.get('escrow_amount') or booking.get('amount') or 0
        )
        booking_date = booking.get('booking_date') or booking.get('check_in') or ''
        paid = (booking.get('payment_status') or '') in (
            'held_in_escrow', 'paid', 'released'
        )

        if paid and amount > 0:
            if is_no_show:
                # Customer did not appear at service time: standard cancellation refund rules apply (0% on/after service day)
                refund_info = calc_refund(str(booking_date), amount)
            elif is_provider or is_admin:
                # If provider or admin cancels, customer ALWAYS gets 100% full refund with 0 fees!
                refund_info = {
                    'refund_pct': 100,
                    'refund_amount': amount,
                    'fee': 0,
                    'reason': f'100% Full refund — cancelled by {cancelled_by}',
                }
            else:
                refund_info = calc_refund(
                    str(booking_date),
                    amount,
                    provider_override=bool(is_provider and provider_override),
                    provider_fee=provider_fee,
                )
        else:
            refund_info = {
                'refund_pct': 100,
                'refund_amount': 0,
                'fee': 0,
                'reason': 'No payment taken — booking cancelled',
            }

        refund_amt = float(refund_info.get('refund_amount') or 0)
        if not paid:
            payment_status = booking.get('payment_status') or 'pending'
        elif is_no_show and refund_amt == 0:
            payment_status = 'released'
        else:
            payment_status = 'refunded'

        update = {
            'status': 'cancelled',
            'payment_status': payment_status,
            'cancel_reason': reason,
            'cancellation_reason': reason,
            'cancelled_by': cancelled_by,
            'cancelled_at': datetime.now(timezone.utc).isoformat(),
            'refund_amount': refund_amt,
            'refund_status': 'processing' if (paid and refund_amt > 0) else None,
        }
        if is_no_show:
            update['no_show_marked'] = True
            update['no_show_at'] = datetime.now(timezone.utc).isoformat()
            update['start_code'] = None
        result = supabase.table('bookings').update(update).eq('id', booking_id).execute()
        if not result.data:
            return jsonify({'success': False, 'error': 'Could not update booking'}), 500

        try:
            if is_no_show and paid and refund_amt == 0:
                supabase.table('escrow').update({
                    'status': 'released',
                    'released_at': datetime.now(timezone.utc).isoformat(),
                    'escrow_released': True,
                }).eq('booking_id', booking_id).execute()
            else:
                supabase.table('escrow').update({
                    'status': 'refunding' if (paid and refund_amt > 0) else 'cancelled',
                    'refund_amount': refund_amt,
                    'refunded_at': datetime.now(timezone.utc).isoformat() if (paid and refund_amt > 0) else None,
                }).eq('booking_id', booking_id).execute()
        except Exception:
            pass

        cust_id = booking.get('customer_id')
        if cust_id:
            try:
                cur = supabase.table('users').select('active_bookings').eq('id', cust_id).execute()
                active = (cur.data[0].get('active_bookings') if cur.data else 0) or 0
                supabase.table('users').update({
                    'active_bookings': max(0, active - 1),
                }).eq('id', cust_id).execute()
            except Exception:
                pass
            if is_no_show:
                update_trust(cust_id, 'no_show', booking_id)
            elif is_customer and paid:
                update_trust(cust_id, 'booking_cancelled', booking_id)
            elif is_provider and paid:
                prov_id = booking.get('provider_id')
                if prov_id:
                    try:
                        update_trust(prov_id, 'booking_cancelled', booking_id)
                    except Exception:
                        pass

        if is_no_show:
            msg = f"Booking cancelled (Customer No-Show). {refund_info.get('reason', '')}"
            if paid and refund_amt == 0:
                msg += " Escrow released to provider."
        else:
            msg = 'Booking cancelled.'
            if paid and refund_amt > 0:
                msg += f" Refund of {refund_amt} will be processed in 3-5 days."

        return jsonify({
            'success': True,
            'booking': result.data[0],
            'refund': refund_info,
            'message': msg,
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ---- CUSTOMER GENERATES 6-DIGIT START CODE + CHOOSES DURATION ----
@bookings_bp.route('/<booking_id>/start-code', methods=['POST'])
def generate_start_code(booking_id):
    try:
        data = request.get_json(silent=True) or {}
        customer_id = data.get('customer_id') or session.get('user_id')
        if not customer_id:
            return jsonify({'success': False, 'error': 'customer_id is required'}), 400

        res = supabase.table('bookings').select('*').eq('id', booking_id).execute()
        if not res.data:
            return jsonify({'success': False, 'error': 'Booking not found'}), 404
        b = _sync_single_booking(res.data[0])

        if str(b.get('customer_id') or '') != str(customer_id):
            return jsonify({'success': False, 'error': 'Unauthorized: only the customer can generate the start code'}), 403

        status = (b.get('status') or '').lower()
        pay_status = (b.get('payment_status') or '').lower()
        if status not in ('confirmed', 'rescheduled'):
            return jsonify({'success': False, 'error': f'OTP is only available for confirmed bookings (current status: {status})'}), 400
        if pay_status not in ('held_in_escrow', 'paid'):
            return jsonify({'success': False, 'error': 'Payment must be held in escrow before generating an OTP'}), 400

        # Parse duration (minutes or hours)
        duration_minutes = data.get('duration_minutes')
        duration_hours = data.get('duration_hours')
        try:
            if duration_minutes is not None:
                duration_minutes = int(duration_minutes)
            elif duration_hours is not None:
                duration_minutes = int(round(float(duration_hours) * 60))
            else:
                duration_minutes = 180
        except (TypeError, ValueError):
            return jsonify({'success': False, 'error': 'Invalid duration value'}), 400

        if duration_minutes < 15 or duration_minutes > 10080:
            return jsonify({'success': False, 'error': 'Duration must be between 15 minutes and 7 days (168 hours)'}), 400

        code = f"{secrets.randbelow(1000000):06d}"
        now_iso = datetime.now(timezone.utc).isoformat()

        try:
            upd = supabase.table('bookings').update({
                'start_code': code,
                'start_code_generated_at': now_iso,
                'service_duration_minutes': duration_minutes,
            }).eq('id', booking_id).execute()
        except Exception as db_err:
            err_str = str(db_err)
            if 'PGRST204' in err_str or 'column' in err_str.lower():
                return jsonify({
                    'success': False,
                    'error': 'Database columns missing. Run raahibazar/supabase_fix_bookings.sql in Supabase SQL Editor.'
                }), 500
            raise

        updated = upd.data[0] if upd.data else {
            **b,
            'start_code': code,
            'start_code_generated_at': now_iso,
            'service_duration_minutes': duration_minutes,
        }
        return jsonify({
            'success': True,
            'start_code': code,
            'service_duration_minutes': duration_minutes,
            'booking': _format_for_viewer(updated, hide_start_code=False),
            'message': '6-digit start code generated! Read it out to your provider when they arrive.'
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ---- PROVIDER ENTERS 6-DIGIT START CODE → SERVICE STARTS, TIMER BEGINS ----
@bookings_bp.route('/<booking_id>/start', methods=['POST'])
def start_service(booking_id):
    try:
        data = request.get_json(silent=True) or {}
        provider_id = data.get('provider_id')
        code = str(data.get('code') or '').strip()

        if not code or len(code) != 6 or not code.isdigit():
            return jsonify({'success': False, 'error': 'Please enter a valid 6-digit start code'}), 400

        is_owner, booking = _provider_owns_booking(booking_id, provider_id)
        if is_owner is None:
            return jsonify({'success': False, 'error': 'Booking not found'}), 404
        if not is_owner:
            return jsonify({'success': False, 'error': 'Unauthorized: only the assigned provider can start this service'}), 403

        booking = _sync_single_booking(booking)
        status = (booking.get('status') or '').lower()
        pay_status = (booking.get('payment_status') or '').lower()

        if status not in ('confirmed', 'rescheduled'):
            return jsonify({'success': False, 'error': f'Service cannot be started from status: {status}'}), 400
        if pay_status not in ('held_in_escrow', 'paid'):
            return jsonify({'success': False, 'error': 'Payment is not held in escrow yet'}), 400

        expected_code = str(booking.get('start_code') or '').strip()
        if not expected_code:
            return jsonify({'success': False, 'error': 'Customer has not generated a start code yet. Ask the customer to tap "Get Start Code".'}), 400

        if not hmac.compare_digest(code, expected_code):
            return jsonify({'success': False, 'error': 'Incorrect 6-digit code. Please check with the customer and try again.'}), 400

        duration_minutes = int(booking.get('service_duration_minutes') or 180)
        now = datetime.now(timezone.utc)
        ends_at = now + timedelta(minutes=duration_minutes)

        upd = supabase.table('bookings').update({
            'status': 'in_progress',
            'service_started_at': now.isoformat(),
            'service_ends_at': ends_at.isoformat(),
            'start_code': None,
        }).eq('id', booking_id).execute()

        updated = upd.data[0] if upd.data else {
            **booking,
            'status': 'in_progress',
            'service_started_at': now.isoformat(),
            'service_ends_at': ends_at.isoformat(),
            'start_code': None,
        }
        return jsonify({
            'success': True,
            'booking': _format_for_viewer(updated, hide_start_code=True),
            'service_started_at': now.isoformat(),
            'service_ends_at': ends_at.isoformat(),
            'service_duration_minutes': duration_minutes,
            'message': 'Code verified! Service started and countdown timer is running.'
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ---- COMPLETE BOOKING ----
@bookings_bp.route('/<booking_id>/complete', methods=['POST'])
def complete_booking(booking_id):
    try:
        data = request.get_json(silent=True) or {}
        provider_id = data.get('provider_id')
        customer_id = data.get('customer_id')

        booking_res = supabase.table('bookings').select('*').eq('id', booking_id).execute()
        if not booking_res.data:
            return jsonify({'success': False, 'error': 'Booking not found'}), 404
        b = _sync_single_booking(booking_res.data[0])

        status = (b.get('status') or '').lower()
        if status == 'completed':
            return jsonify({
                'success': True,
                'booking': b,
                'message': 'Booking is already completed and paid out.'
            })
        if status == 'disputed':
            return jsonify({'success': False, 'error': 'This booking is under dispute. Escrow funds are locked.'}), 400
        if status == 'cancelled':
            return jsonify({'success': False, 'error': 'Cancelled bookings cannot be completed.'}), 400

        is_admin = session.get('admin_authenticated') is True
        is_customer = str(b.get('customer_id') or '') == str(customer_id or '')

        if not is_customer and not is_admin:
            if provider_id:
                return jsonify({
                    'success': False,
                    'error': 'Only the customer can confirm completion, or payment will auto-release 48 hours after the service ends.'
                }), 403
            return jsonify({'success': False, 'error': 'Unauthorized: customer_id is required to confirm completion.'}), 403

        if status not in ('awaiting_confirmation', 'in_progress', 'confirmed'):
            return jsonify({'success': False, 'error': f'Cannot confirm completion from status: {status}'}), 400

        completed_booking = _release_escrow_for_booking(b)

        return jsonify({
            'success': True,
            'booking': completed_booking,
            'message': 'Booking completed! Escrow payment released to provider.'
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ---- DISPUTE / REPORT PROVIDER NO-SHOW (customer) ----
@bookings_bp.route('/<booking_id>/dispute', methods=['POST'])
def dispute_booking(booking_id):
    try:
        data = request.get_json(silent=True) or {}
        reason = data.get('reason', 'Provider failed to deliver service')
        customer_id = data.get('customer_id') or session.get('user_id')

        booking_res = supabase.table('bookings').select('*').eq('id', booking_id).execute()
        if not booking_res.data:
            return jsonify({'success': False, 'error': 'Booking not found'}), 404
        booking = _sync_single_booking(booking_res.data[0])

        if str(booking.get('customer_id') or '') != str(customer_id or ''):
            return jsonify({'success': False, 'error': 'Unauthorized'}), 403

        status = (booking.get('status') or '').lower()
        if status == 'completed':
            return jsonify({'success': False, 'error': 'This booking was already marked completed and paid out'}), 400
        if status == 'cancelled':
            return jsonify({'success': False, 'error': 'Cancelled bookings cannot be disputed'}), 400

        # Freeze booking in disputed state so provider cannot claim funds and 48h auto-release cannot fire
        supabase.table('bookings').update({
            'status': 'disputed',
            'cancel_reason': f'Dispute: {reason}',
        }).eq('id', booking_id).execute()

        try:
            supabase.table('escrow').update({
                'status': 'disputed',
            }).eq('booking_id', booking_id).execute()
        except Exception:
            pass

        return jsonify({
            'success': True,
            'message': 'Dispute opened. Escrow funds are locked. Support will verify with provider and process your resolution.'
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ---- MARK AS PAID ----
@bookings_bp.route('/<booking_id>/pay', methods=['POST'])
def pay_booking(booking_id):
    try:
        data   = request.get_json() or {}
        method = data.get('payment_method', 'jazzcash')

        current = supabase.table('bookings').select('*').eq('id', booking_id).execute()
        if not current.data:
            return jsonify({'success': False, 'error': 'Booking not found'}), 404
        cur_b = current.data[0]
        if str(cur_b.get('customer_id') or '') != str(session.get('user_id') or ''):
            return jsonify({'success': False, 'error': 'Only the booking customer can pay'}), 403
        if method != 'safepay':
            return jsonify({'success': False, 'error': 'This payment method is not integrated. Use Safepay checkout.'}), 400
        if cur_b.get('payment_status') == 'held_in_escrow':
            return jsonify({
                'success': True,
                'booking': _format_for_viewer(cur_b, hide_start_code=False),
                'message': 'Payment is already verified and held in escrow.',
            })

        booking_status = (cur_b.get('status') or '').lower()
        if booking_status == 'pending_approval':
            return jsonify({
                'success': False,
                'error': 'Payment not yet allowed. Waiting for provider to approve your request first.'
            }), 400
        if booking_status not in ('pending_payment', 'pending'):
            return jsonify({
                'success': False,
                'error': f'Cannot pay for a booking with status: {booking_status}'
            }), 400
        return jsonify({
            'success': False,
            'error': 'Start and verify payment through Safepay checkout.',
        }), 400
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500
