from flask import Blueprint, current_app, request, jsonify, session
from database import supabase
from routes.booking_financials import PLATFORM_FEE
from datetime import datetime, timedelta
import secrets, string, re
from services.emailer import is_configured as email_configured, send_email

trust_bp = Blueprint("trust", __name__)

# ===== REFUND CALCULATION =====
def calc_refund(booking_date_str, price, provider_override=False, provider_fee=5):
    try:
        booking_dt  = datetime.strptime(booking_date_str, "%Y-%m-%d")
        now         = datetime.utcnow()
        hours_until = (booking_dt - now).total_seconds() / 3600
        if provider_override:
            fee     = price * (provider_fee / 100)
            refund  = price - fee
            return {"refund_pct": 100 - provider_fee, "refund_amount": round(refund, 2), "fee": round(fee, 2), "reason": "Provider approved — only platform fee charged"}
        if hours_until <= 0:
            return {"refund_pct": 0, "refund_amount": 0, "fee": price, "reason": "No refund — service date has already arrived or passed"}
        elif hours_until >= 48:
            return {"refund_pct": 100, "refund_amount": price, "fee": 0, "reason": "Full refund — cancelled 48+ hours before"}
        elif hours_until >= 24:
            refund = price * 0.80
            return {"refund_pct": 80, "refund_amount": round(refund, 2), "fee": round(price * 0.20, 2), "reason": "80% refund — cancelled 24-48 hours before"}
        else:
            refund = price * 0.50
            return {"refund_pct": 50, "refund_amount": round(refund, 2), "fee": round(price * 0.50, 2), "reason": "50% refund — cancelled less than 24 hours before"}
    except (TypeError, ValueError):
        raise ValueError("Invalid booking date or amount")

# ===== UPDATE TRUST SCORE =====
def update_trust(user_id, event_type, booking_id=None):
    points_map = {
        "booking_completed": +10,
        "booking_cancelled": -5,
        "no_show":           -10,
        "review_given":      +5,
        "verified_phone":    +15,
        "verified_email":    +10,
        "verified_cnic":     +20,
    }
    points = points_map.get(event_type, 0)
    try:
        # Log event
        supabase.table("trust_events").insert({
            "user_id":    user_id,
            "event_type": event_type,
            "points":     points,
            "booking_id": booking_id,
        }).execute()
        # Update user trust score
        user = supabase.table("users").select("trust_score,strike_count,is_blocked").eq("id", user_id).execute()
        if user.data:
            u           = user.data[0]
            new_score   = max(0, min(1000, (u.get("trust_score") or 100) + points))
            new_strikes = u.get("strike_count") or 0
            is_blocked  = bool(u.get("is_blocked", False))
            # Strikes are reserved for severe violations like verified no-shows, not normal cancellations
            if event_type == "no_show" and points < 0:
                new_strikes += 1
                if new_strikes >= 5:
                    is_blocked = True
            supabase.table("users").update({
                "trust_score":  new_score,
                "strike_count": new_strikes,
                "is_blocked":   is_blocked,
            }).eq("id", user_id).execute()
    except Exception:
        current_app.logger.exception("Trust score update failed")

# ===== OTP GENERATION =====
def gen_otp():
    return "".join(secrets.choice(string.digits) for _ in range(6))

# ===== TOKEN GENERATION (Email link) =====
def gen_token(length: int = 48) -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


# ===== SEND OTP (Phone) =====
@trust_bp.route("/otp/send", methods=["POST"])
def send_otp():
    try:
        data  = request.get_json() or {}
        uid = session.get("user_id")
        if not data.get("email"):
            return jsonify({
                "success": False,
                "error": "Phone verification is unavailable until SMS delivery is configured",
            }), 503
        user_result = supabase.table("users").select("email").eq("id", uid).execute()
        if not user_result.data or not user_result.data[0].get("email"):
            return jsonify({"success": False, "error": "Account email is unavailable"}), 400
        email = user_result.data[0]["email"]
        if not email_configured():
            return jsonify({"success": False, "error": "Email delivery is not configured"}), 503

        otp   = gen_otp()
        exp   = datetime.utcnow() + timedelta(minutes=10)
        send_email(
            to_email=email,
            subject="RaahiBazar verification code",
            text=f"Your RaahiBazar verification code is: {otp}\n\nThis code expires in 10 minutes.",
        )
        supabase.table("otps").insert({
            "user_id": uid,
            "email": email,
            "otp": otp,
            "type": "email",
            "expires_at": exp.isoformat(),
            "used": False,
        }).execute()
        return jsonify({"success": True, "message": "OTP sent to your account email"})
    except Exception:
        current_app.logger.exception("Could not send verification OTP")
        return jsonify({"success": False, "error": "Could not send verification code"}), 500

# ===== VERIFY OTP =====
@trust_bp.route("/otp/verify", methods=["POST"])
def verify_otp():
    try:
        data    = request.get_json() or {}
        uid     = data.get("user_id")
        otp     = data.get("otp")
        otp_type= data.get("type", "phone")
        if otp_type not in ("phone", "email"):
            return jsonify({"success": False, "error": "Unsupported verification type"}), 400
        result = supabase.table("otps").select("*").eq("user_id", uid).eq("otp", otp).eq("type", otp_type).eq("used", False).execute()
        if not result.data:
            return jsonify({"success": False, "error": "Invalid OTP"}), 400
        otp_record = result.data[0]
        if datetime.fromisoformat(otp_record["expires_at"]) < datetime.utcnow():
            return jsonify({"success": False, "error": "OTP expired"}), 400
        # Mark OTP as used
        supabase.table("otps").update({"used": True}).eq("id", otp_record["id"]).execute()
        # Update user verification
        update = {"phone_verified": True} if otp_type == "phone" else {"email_verified": True}
        supabase.table("users").update(update).eq("id", uid).execute()
        update_trust(uid, "verified_phone" if otp_type == "phone" else "verified_email")
        return jsonify({"success": True, "message": "Verified successfully!"})
    except Exception:
        current_app.logger.exception("Could not verify OTP")
        return jsonify({"success": False, "error": "Could not verify code"}), 500


# ===== SEND EMAIL VERIFICATION LINK =====
@trust_bp.route("/email/link/send", methods=["POST"])
def send_email_link():
    try:
        data = request.get_json() or {}
        uid = data.get("user_id")
        uid = session.get("user_id")
        if not uid:
            return jsonify({"success": False, "error": "Authentication required"}), 401
        user_result = supabase.table("users").select("email").eq("id", uid).execute()
        if not user_result.data or not user_result.data[0].get("email"):
            return jsonify({"success": False, "error": "Account email is unavailable"}), 400
        email = user_result.data[0]["email"]
        if not email_configured():
            return jsonify({"success": False, "error": "Email delivery is not configured"}), 503

        token = gen_token()
        exp = datetime.utcnow() + timedelta(hours=2)

        from config import FRONTEND_URL
        link = f"{FRONTEND_URL}/verify-email.html?token={token}&user_id={uid}"
        send_email(
            to_email=email,
            subject="Verify your RaahiBazar email",
            text=f"Click to verify your email:\n\n{link}\n\nThis link expires in 2 hours.",
        )
        supabase.table("otps").insert({
            "user_id": uid,
            "email": email,
            "otp": token,
            "type": "email_link",
            "expires_at": exp.isoformat(),
            "used": False,
        }).execute()
        return jsonify({"success": True, "message": "Verification link sent to email"})
    except Exception:
        current_app.logger.exception("Could not send email verification link")
        return jsonify({"success": False, "error": "Could not send verification email"}), 500


# ===== CONFIRM EMAIL VERIFICATION LINK =====
@trust_bp.route("/email/link/confirm", methods=["POST"])
def confirm_email_link():
    try:
        data = request.get_json() or {}
        uid = data.get("user_id")
        token = data.get("token")
        if not uid or not token:
            return jsonify({"success": False, "error": "user_id and token are required"}), 400

        result = (
            supabase.table("otps")
            .select("*")
            .eq("user_id", uid)
            .eq("otp", token)
            .eq("type", "email_link")
            .eq("used", False)
            .execute()
        )
        if not result.data:
            return jsonify({"success": False, "error": "Invalid or used link"}), 400

        rec = result.data[0]
        if datetime.fromisoformat(rec["expires_at"]) < datetime.utcnow():
            return jsonify({"success": False, "error": "Link expired"}), 400

        supabase.table("otps").update({"used": True}).eq("id", rec["id"]).execute()
        supabase.table("users").update({"email_verified": True}).eq("id", uid).execute()
        update_trust(uid, "verified_email")
        return jsonify({"success": True, "message": "Email verified successfully!"})
    except Exception:
        current_app.logger.exception("Could not confirm email verification link")
        return jsonify({"success": False, "error": "Could not verify email link"}), 500

# ===== CREATE BOOKING WITH ESCROW =====
@trust_bp.route("/booking/create", methods=["POST"])
def create_booking():
    return jsonify({
        "success": False,
        "error": "This legacy booking endpoint is disabled. Use /api/bookings so the provider can approve the request.",
    }), 410

# ===== CONFIRM PAYMENT (escrow held) =====
@trust_bp.route("/booking/<booking_id>/payment", methods=["POST"])
def confirm_payment(booking_id):
    return jsonify({
        "success": False,
        "error": "Manual payment confirmation is disabled. Verify the Safepay transaction instead.",
    }), 410

# ===== CANCEL BOOKING =====
@trust_bp.route("/booking/<booking_id>/cancel", methods=["POST"])
def cancel_booking(booking_id):
    try:
        data         = request.get_json() or {}
        reason = data.get("reason", "")
        if not isinstance(reason, str) or len(reason) > 500:
            return jsonify({"success": False, "error": "Cancellation reason must be 500 characters or fewer"}), 400

        # Get booking
        booking = supabase.table("bookings").select("*").eq("id", booking_id).execute()
        if not booking.data:
            return jsonify({"success": False, "error": "Booking not found"}), 404
        b      = booking.data[0]
        current_user_id = str(session.get("user_id") or "")
        is_customer = str(b.get("customer_id") or "") == current_user_id
        is_provider = str(b.get("provider_id") or "") == current_user_id
        if not (is_customer or is_provider):
            return jsonify({"success": False, "error": "You are not a participant in this booking"}), 403
        if (b.get("status") or "").lower() in ("cancelled", "completed", "disputed"):
            return jsonify({"success": False, "error": "This booking cannot be cancelled"}), 400
        amount = float(
            b.get("total_price") or b.get("escrow_amount") or b.get("amount") or 0
        )

        # Calculate refund
        try:
            refund_info = calc_refund(
                b.get("check_in") or b.get("booking_date", ""),
                amount,
                provider_override=is_provider,
                provider_fee=PLATFORM_FEE,
            )
        except ValueError:
            return jsonify({"success": False, "error": "Booking date or amount is invalid"}), 400

        # Update booking
        supabase.table("bookings").update({
            "status":              "cancelled",
            "cancellation_reason": reason,
            "cancelled_by":        "provider" if is_provider else "customer",
            "cancelled_at":        datetime.utcnow().isoformat(),
            "refund_amount":       refund_info["refund_amount"],
            "refund_status":       "processing",
        }).eq("id", booking_id).execute()

        # Update escrow
        supabase.table("escrow").update({
            "status":        "refunding",
            "refund_amount": refund_info["refund_amount"],
            "refunded_at":   datetime.utcnow().isoformat(),
        }).eq("booking_id", booking_id).execute()

        # Update trust score
        update_trust(b.get("customer_id"), "booking_cancelled", booking_id)

        # Reduce active bookings
        supabase.table("users").update({
            "active_bookings": max(0, (b.get("active_bookings") or 1) - 1)
        }).eq("id", b.get("customer_id")).execute()

        return jsonify({"success": True, "refund": refund_info})
    except Exception:
        current_app.logger.exception("Could not cancel booking")
        return jsonify({"success": False, "error": "Could not cancel booking"}), 500

# ===== RESCHEDULE BOOKING =====
@trust_bp.route("/booking/<booking_id>/reschedule", methods=["POST"])
def reschedule_booking(booking_id):
    try:
        data     = request.get_json() or {}
        new_date = data.get("new_date")
        reason   = data.get("reason", "")
        current_user_id = str(session.get("user_id") or "")
        if not new_date:
            return jsonify({"success": False, "error": "new_date is required (YYYY-MM-DD)"}), 400
        try:
            new_dt = datetime.strptime(str(new_date)[:10], "%Y-%m-%d").date()
        except ValueError:
            return jsonify({"success": False, "error": "Invalid new_date format. Use YYYY-MM-DD."}), 400
        if new_dt < datetime.now().date():
            return jsonify({"success": False, "error": "New date cannot be in the past."}), 400

        booking = supabase.table("bookings").select("*").eq("id", booking_id).execute()
        if not booking.data:
            return jsonify({"success": False, "error": "Booking not found"}), 404
        b = booking.data[0]

        status = (b.get("status") or "").lower()
        if status in ("in_progress", "awaiting_confirmation", "completed", "cancelled", "disputed"):
            return jsonify({"success": False, "error": f"Cannot reschedule a booking with status: {status}"}), 400

        is_provider = str(b.get("provider_id") or "") == current_user_id
        is_customer = str(b.get("customer_id") or "") == current_user_id
        if not (is_provider or is_customer):
            return jsonify({"success": False, "error": "You are not a participant in this booking"}), 403

        # Check reschedule limit (max 2)
        if (b.get("reschedule_count") or 0) >= 2:
            return jsonify({"success": False, "error": "Maximum 2 reschedules allowed per booking"}), 400

        # Check 24h rule for customer-initiated reschedules (provider no-show reschedule is allowed on service day)
        old_date_str = str(b.get("booking_date") or b.get("check_in") or "")[:10]
        if not is_provider and old_date_str:
            try:
                booking_dt  = datetime.strptime(old_date_str, "%Y-%m-%d")
                hours_until = (booking_dt - datetime.utcnow()).total_seconds() / 3600
                if hours_until < 24:
                    return jsonify({"success": False, "error": "Cannot reschedule within 24 hours of booking (ask your provider to reschedule if missed)"}), 400
            except ValueError:
                pass

        # Log reschedule
        try:
            supabase.table("reschedules").insert({
                "booking_id":   booking_id,
                "requested_by": current_user_id,
                "old_date":     old_date_str or None,
                "new_date":     str(new_date)[:10],
                "reason":       reason,
                "status":       "approved",
            }).execute()
        except Exception:
            pass

        # Update booking (keep check_in synced & preserve escrow + start_code)
        upd = supabase.table("bookings").update({
            "status":           "rescheduled",
            "booking_date":     str(new_date)[:10],
            "check_in":         str(new_date)[:10],
            "original_date":    b.get("original_date") or old_date_str or None,
            "reschedule_count": (b.get("reschedule_count") or 0) + 1,
            "rescheduled_at":   datetime.utcnow().isoformat(),
        }).eq("id", booking_id).execute()

        return jsonify({
            "success": True,
            "booking": upd.data[0] if upd.data else b,
            "message": "Booking rescheduled to " + str(new_date)[:10]
        })
    except Exception:
        current_app.logger.exception("Could not reschedule booking")
        return jsonify({"success": False, "error": "Could not reschedule booking"}), 500

# ===== MARK NO-SHOW =====
@trust_bp.route("/booking/<booking_id>/no-show", methods=["POST"])
def mark_no_show(booking_id):
    try:
        data        = request.get_json() or {}
        provider_id = data.get("provider_id")

        booking = supabase.table("bookings").select("*").eq("id", booking_id).execute()
        if not booking.data:
            return jsonify({"success": False, "error": "Booking not found"}), 404
        b = booking.data[0]

        # Verify provider owns the booking or gig
        owns = bool(provider_id and str(b.get("provider_id") or "") == str(provider_id))
        if not owns and provider_id and b.get("gig_id"):
            gres = supabase.table("gigs").select("provider_id").eq("id", b["gig_id"]).execute()
            owns = bool(gres.data and str(gres.data[0].get("provider_id") or "") == str(provider_id))
        if not owns:
            return jsonify({"success": False, "error": "Unauthorized"}), 403

        status = (b.get("status") or "").lower()
        if status not in ("confirmed", "rescheduled"):
            return jsonify({"success": False, "error": f"Cannot mark customer no-show from status: {status}"}), 400

        service_date_str = str(b.get("booking_date") or b.get("check_in") or "")[:10]
        if service_date_str:
            try:
                service_day = datetime.strptime(service_date_str, "%Y-%m-%d").date()
                if service_day > datetime.now().date():
                    return jsonify({"success": False, "error": f"Cannot mark no-show before service date ({service_day.isoformat()})."}), 400
            except ValueError:
                pass

        now_iso = datetime.utcnow().isoformat()
        # Mark no-show (0% customer refund on/after service date; escrow released to provider)
        upd_fields = {
            "status":          "cancelled",
            "payment_status":  "released",
            "cancel_reason":   "Customer did not appear at scheduled time (No-Show)",
            "cancellation_reason": "Customer No-Show",
            "cancelled_by":    "customer_no_show",
            "cancelled_at":    now_iso,
            "refund_amount":   0,
            "no_show_marked":  True,
            "no_show_at":      now_iso,
        }
        try:
            supabase.table("bookings").update({**upd_fields, "start_code": None}).eq("id", booking_id).execute()
        except Exception as db_err:
            if "PGRST204" in str(db_err) or "column" in str(db_err).lower():
                supabase.table("bookings").update(upd_fields).eq("id", booking_id).execute()
            else:
                raise

        # Release escrow to provider
        escrow = supabase.table("escrow").select("*").eq("booking_id", booking_id).execute()
        if escrow.data:
            supabase.table("escrow").update({
                "status":          "released",
                "released_at":     now_iso,
                "escrow_released": True,
            }).eq("booking_id", booking_id).execute()

        # Penalize customer
        update_trust(b.get("customer_id"), "no_show", booking_id)

        return jsonify({"success": True, "message": "Customer no-show cancelled. Payment released to provider and customer penalized."})
    except Exception:
        current_app.logger.exception("Could not mark booking as no-show")
        return jsonify({"success": False, "error": "Could not update booking"}), 500

# ===== MARK COMPLETED =====
@trust_bp.route("/booking/<booking_id>/complete", methods=["POST"])
def complete_booking(booking_id):
    try:
        booking = supabase.table("bookings").select("*").eq("id", booking_id).execute()
        if not booking.data:
            return jsonify({"success": False, "error": "Booking not found"}), 404
        b = booking.data[0]
        if str(b.get("customer_id") or "") != str(session.get("user_id") or ""):
            return jsonify({"success": False, "error": "Only the booking customer can confirm completion"}), 403
        if (b.get("payment_status") or "").lower() not in ("held_in_escrow", "paid"):
            return jsonify({"success": False, "error": "Payment must be held in escrow before completion"}), 400
        if (b.get("status") or "").lower() not in ("in_progress", "awaiting_confirmation", "confirmed"):
            return jsonify({"success": False, "error": "This booking is not ready to be completed"}), 400

        # Mark completed
        supabase.table("bookings").update({
            "status":       "completed",
            "completed_at": datetime.utcnow().isoformat(),
        }).eq("id", booking_id).execute()

        # Release escrow to provider
        supabase.table("escrow").update({
            "status":        "released",
            "released_at":   datetime.utcnow().isoformat(),
            "escrow_released": True,
        }).eq("booking_id", booking_id).execute()

        # Reward trust score
        update_trust(b.get("customer_id"), "booking_completed", booking_id)

        # Reduce active bookings
        supabase.table("users").update({
            "active_bookings": max(0, (b.get("active_bookings") or 1) - 1)
        }).eq("id", b.get("customer_id")).execute()

        return jsonify({"success": True, "message": "Booking completed. Payment released to provider."})
    except Exception:
        current_app.logger.exception("Could not complete booking")
        return jsonify({"success": False, "error": "Could not complete booking"}), 500

# ===== GET USER TRUST PROFILE =====
@trust_bp.route("/user/<user_id>/trust", methods=["GET"])
def get_trust(user_id):
    try:
        user   = supabase.table("users").select("trust_score,strike_count,is_blocked,phone_verified,email_verified,cnic_verified,active_bookings").eq("id", user_id).execute()
        if not user.data:
            return jsonify({"success": False, "error": "User not found"}), 404
        u = user.data[0]
        score = u.get("trust_score", 100)
        response = {
            "success":      True,
            "trust_score": score,
            "trust_level": "Trusted" if score >= 150 else "Good" if score >= 100 else "Fair" if score >= 50 else "Poor",
        }
        is_owner = str(session.get("user_id") or "") == str(user_id)
        if is_owner or session.get("admin_authenticated") is True:
            response.update({
                "strike_count": u.get("strike_count", 0),
                "is_blocked": u.get("is_blocked", False),
                "verified": {
                    "phone": u.get("phone_verified", False),
                    "email": u.get("email_verified", False),
                    "cnic": u.get("cnic_verified", False),
                },
                "active_bookings": u.get("active_bookings", 0),
            })
            events = (
                supabase.table("trust_events")
                .select("*")
                .eq("user_id", user_id)
                .order("created_at", desc=True)
                .limit(10)
                .execute()
            )
            response["recent_events"] = events.data or []
        return jsonify(response)
    except Exception:
        current_app.logger.exception("Could not load trust profile")
        return jsonify({"success": False, "error": "Could not load trust profile"}), 500

# ===== FRAUD DETECTION IN CHAT =====
@trust_bp.route("/chat/check", methods=["POST"])
def check_fraud():
    try:
        data    = request.get_json() or {}
        message = data.get("message", "")
        user_id = data.get("user_id")

        fraud_patterns = [
            (r"(\+92|03\d{2}[-\s]?\d{7})", "phone_number"),
            (r"(whatsapp|wa\.me|chat\.whatsapp)", "whatsapp_link"),
            (r"(jazzcash|easypaisa|bank transfer|account number)", "payment_outside"),
            (r"(\d{16,19})", "card_number"),
            (r"(paypay|paypal|send money|money transfer)", "external_payment"),
        ]

        flags    = []
        is_fraud = False
        for pattern, flag_type in fraud_patterns:
            if re.search(pattern, message.lower()):
                flags.append(flag_type)
                is_fraud = True
                supabase.table("fraud_flags").insert({
                    "message_id": data.get("message_id"),
                    "user_id":    user_id,
                    "flag_type":  flag_type,
                    "content":    message[:200],
                }).execute()

        warning = None
        if "phone_number" in flags:
            warning = "⚠️ Sharing phone numbers is not allowed. Please keep communication on RaahiBazar to stay protected."
        elif "whatsapp_link" in flags:
            warning = "⚠️ WhatsApp links are not allowed. All bookings must be made through RaahiBazar."
        elif "payment_outside" in flags:
            warning = "⚠️ External payments are not allowed. Pay safely through RaahiBazar escrow to be protected."
        elif "card_number" in flags:
            warning = "⚠️ Never share card numbers in chat. RaahiBazar will never ask for card details."

        return jsonify({
            "success":  True,
            "is_fraud": is_fraud,
            "flags":    flags,
            "warning":  warning,
            "allow_send": not is_fraud
        })
    except Exception:
        current_app.logger.exception("Could not check chat message")
        return jsonify({"success": False, "error": "Could not check message"}), 500
