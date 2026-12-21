# ============================================
#   RaahiBazar — Safepay Payments API
#
#   POST /api/payments/checkout     — start hosted checkout
#   GET  /api/payments/verify       — confirm after redirect
#   POST /api/payments/webhook      — async payment events
#   GET  /api/payments/config       — public key (browser)
# ============================================

from datetime import datetime, timezone

from urllib.parse import urlencode

from flask import Blueprint, redirect, request, jsonify, session

from config import BACKEND_PUBLIC_URL, FRONTEND_URL, SAFEPAY_ENV, SAFEPAY_PUBLIC_KEY
from database import supabase
from routes.bookings import ensure_booking_start_code
from services import safepay_client
from services.emailer import is_configured as email_configured, send_email

payments_bp = Blueprint("payments", __name__)


def _clean_id(val: str | None) -> str | None:
  if not val:
    return None
  val = str(val).strip()
  if "?" in val:
    val = val.split("?")[0]
  if "&" in val:
    val = val.split("&")[0]
  return val.strip() or None


def _payment_payload() -> dict:
  """Merge query string and form body (Safepay success redirect uses POST form)."""
  merged = dict(request.args)
  if request.method == "POST":
    merged.update(request.form.to_dict(flat=True))
  body = request.get_json(silent=True) or {}
  if isinstance(body, dict):
    merged.update(body)
  return merged


def _pick(merged: dict, *keys: str) -> str | None:
  for key in keys:
    val = merged.get(key)
    if val is not None and str(val).strip() != "":
      return str(val).strip()
  return None


def _confirm_booking_payment(booking_id: str, tracker: str, reference: str | None = None):
  cur_res = supabase.table("bookings").select("*").eq("id", booking_id).execute()
  if not cur_res.data:
    return None
  existing = cur_res.data[0]
  stored_tracker = existing.get("safepay_tracker")
  normalized_tracker = safepay_client.normalize_tracker(tracker)
  if not stored_tracker or safepay_client.normalize_tracker(str(stored_tracker)) != normalized_tracker:
    return None

  cur_status = (existing.get("status") or "").lower()
  payment_status = (existing.get("payment_status") or "").lower()
  if payment_status in ("held_in_escrow", "paid", "released"):
    return existing
  if cur_status in ("pending_approval", "cancelled", "disputed", "completed"):
    return None

  otp_code, dur_mins = ensure_booking_start_code(booking_id, existing_booking=existing)
  now_iso = datetime.now(timezone.utc).isoformat()

  update = {
    "payment_status": "held_in_escrow",
    "payment_method": "safepay",
    "payment_reference": reference or tracker,
    "safepay_tracker": normalized_tracker,
    "status": cur_status if cur_status in ("in_progress", "awaiting_confirmation", "completed", "rescheduled") else "confirmed",
  }
  try:
    result = supabase.table("bookings").update({
      **update,
      "start_code": otp_code,
      "start_code_generated_at": existing.get("start_code_generated_at") or now_iso,
      "service_duration_minutes": existing.get("service_duration_minutes") or dur_mins,
    }).eq("id", booking_id).eq("safepay_tracker", stored_tracker).execute()
  except Exception as db_err:
    if "PGRST204" in str(db_err) or "column" in str(db_err).lower():
      return None
    else:
      raise
  if not result.data:
    return None

  try:
    supabase.table("escrow").update({
      "status": "held",
      "payment_method": "safepay",
      "held_at": now_iso,
    }).eq("booking_id", booking_id).execute()
  except Exception:
    pass

  booking = result.data[0]

  # Best-effort email notification to customer
  try:
    if email_configured():
      customer_id = booking.get("customer_id")
      if customer_id:
        user_res = supabase.table("users").select("email,name").eq("id", customer_id).execute()
        if user_res.data:
          u = user_res.data[0]
          to_email = u.get("email")
          if to_email:
            send_email(
              to_email=to_email,
              subject="Your RaahiBazar payment is secured in escrow (Start OTP inside)",
              text=(
                f"Hi {u.get('name','')},\n\n"
                "Your payment for booking on RaahiBazar has been completed and is now held in escrow.\n"
                f"Your 6-digit Service Start OTP is: {otp_code}\n"
                "Read this OTP out in person when you meet your provider so they can start the service.\n\n"
                f"Booking reference: RHK-{booking_id[:8].upper()}\n"
              ),
            )
  except Exception:
    # Never break payment flow because of email issues
    pass

  return booking


@payments_bp.route("/config", methods=["GET"])
def payment_config():
  backend = BACKEND_PUBLIC_URL.rstrip("/")
  return jsonify({
    "success": True,
    "public_key": SAFEPAY_PUBLIC_KEY,
    "environment": SAFEPAY_ENV,
    "configured": safepay_client.is_configured(),
    "frontend_url": FRONTEND_URL,
    "webhook_url": f"{backend}/api/payments/webhook",
    "return_url": f"{backend}/api/payments/return",
  })


@payments_bp.route("/checkout", methods=["POST"])
def start_checkout():
  if not safepay_client.is_configured():
    return jsonify({
      "success": False,
      "error": "Safepay is not configured. Add SAFEPAY_PUBLIC_KEY and SAFEPAY_SECRET_KEY to .env",
    }), 503

  data = request.get_json() or {}
  booking_id = data.get("booking_id")
  if not booking_id:
    return jsonify({"success": False, "error": "booking_id is required"}), 400

  booking_res = supabase.table("bookings").select("*").eq("id", booking_id).execute()
  if not booking_res.data:
    return jsonify({"success": False, "error": "Booking not found"}), 404

  booking = booking_res.data[0]
  if str(booking.get("customer_id") or "") != str(session.get("user_id") or ""):
    return jsonify({"success": False, "error": "Only the booking customer can start payment"}), 403
  if booking.get("gig_id"):
    gig_res = supabase.table("gigs").select("country").eq("id", booking["gig_id"]).execute()
    if not gig_res.data or gig_res.data[0].get("country") != "Pakistan":
      return jsonify({"success": False, "error": "RaahiBazar currently serves Pakistan only"}), 400

  if (booking.get("status") or "").lower() not in ("pending_payment", "pending"):
    return jsonify({"success": False, "error": "This booking is not awaiting payment approval"}), 400

  if (booking.get("payment_status") or "") in ("held_in_escrow", "paid", "released"):
    return jsonify({"success": False, "error": "Booking is already paid"}), 400

  amount = float(booking.get("total_price") or booking.get("escrow_amount") or booking.get("amount") or 0)
  if amount <= 0:
    return jsonify({"success": False, "error": "Invalid booking amount"}), 400

  currency = "PKR"

  backend = BACKEND_PUBLIC_URL.rstrip("/")
  order_id = f"RHK-{booking_id[:8].upper()}"


  # Safepay redirects to Flask backend — both redirect and cancel go through Flask.
  redirect_url = f"{backend}/api/payments/return/{booking_id}"
  cancel_url   = f"{backend}/payment-cancel.html?booking_id={booking_id}"

  try:
    checkout_session = safepay_client.create_checkout(
      amount=amount,
      currency=currency,
      order_id=order_id,
      redirect_url=redirect_url,
      cancel_url=cancel_url,
      metadata={"booking_id": booking_id},
    )
  except safepay_client.SafepayError as exc:
    return jsonify({
      "success": False,
      "error": "Safepay checkout failed. Please try again.",
    }), 502
  except Exception:
    return jsonify({"success": False, "error": "Safepay checkout failed"}), 500

  tracker = checkout_session["tracker"]
  try:
    saved = supabase.table("bookings").update({
      "safepay_tracker": tracker,
      "payment_method": "safepay",
    }).eq("id", booking_id).eq("customer_id", session.get("user_id")).execute()
    if not saved.data:
      return jsonify({"success": False, "error": "Could not save payment tracker. Please contact support before paying."}), 500
  except Exception:
    return jsonify({
      "success": False,
      "error": "Payment tracking is not available. Apply the Safepay database migration before checkout.",
    }), 503

  return jsonify({
    "success": True,
    "checkout_url": checkout_session["checkout_url"],
    "tracker": tracker,
    "booking_id": booking_id,
    "order_id": order_id,
    "amount": amount,
    "currency": currency,
    "environment": checkout_session["environment"],
  })


@payments_bp.route("/return", methods=["GET", "POST"])
@payments_bp.route("/return/<booking_id_path>", methods=["GET", "POST"])
def payment_return(booking_id_path=None):
  """
  Safepay redirects here after payment (POST form: tracker, signature, reference).
  Forward to the frontend success page with query params for verification.
  """
  merged = _payment_payload()
  booking_id = _clean_id(booking_id_path or request.args.get("booking_id") or _pick(merged, "booking_id"))
  tracker = _pick(merged, "tracker", "Tracker", "beacon", "Beacon")
  signature = _pick(merged, "signature", "Signature")
  reference = _pick(merged, "reference", "Reference", "reference_code", "Reference Code")

  # Always redirect to Flask which serves the frontend files directly.
  # This avoids any dependency on Live Server port (5500/5501/etc.) being alive.
  # Flask serves payment-success.html at /payment-success.html
  backend_self = BACKEND_PUBLIC_URL.rstrip("/")
  frontend = backend_self

  params: dict[str, str] = {}
  if booking_id:
    params["booking_id"] = booking_id
  if tracker:
    params["tracker"] = safepay_client.normalize_tracker(tracker)
  if signature:
    params["signature"] = signature
  if reference:
    params["reference"] = reference

  if not params.get("booking_id"):
    return redirect(f"{frontend}/my-bookings.html", code=302)

  query = urlencode(params)
  return redirect(f"{frontend}/payment-success.html?{query}", code=302)


@payments_bp.route("/verify", methods=["GET", "POST"])
def verify_payment():
  merged = _payment_payload()
  booking_id = _clean_id(request.args.get("booking_id") or _pick(merged, "booking_id"))
  tracker = _pick(merged, "tracker", "beacon")
  signature = _pick(merged, "signature")
  reference = _pick(merged, "reference", "reference_code")

  if not booking_id:
    return jsonify({"success": False, "error": "booking_id is required"}), 400

  booking_res = supabase.table("bookings").select("*").eq("id", booking_id).execute()
  if not booking_res.data:
    return jsonify({"success": False, "error": "Booking not found"}), 404

  booking = booking_res.data[0]
  if str(booking.get("customer_id") or "") != str(session.get("user_id") or ""):
    return jsonify({"success": False, "error": "Only the booking customer can verify payment", "paid": False}), 403

  stored_tracker = booking.get("safepay_tracker")
  if not stored_tracker:
    return jsonify({
      "success": False,
      "error": "No payment tracker is recorded for this booking. Start checkout again.",
      "paid": False,
    }), 400

  stored_tracker = safepay_client.normalize_tracker(str(stored_tracker))
  if not tracker or safepay_client.normalize_tracker(tracker) != stored_tracker:
    return jsonify({"success": False, "error": "Payment tracker does not match this booking", "paid": False}), 403
  tracker = stored_tracker

  if signature and not safepay_client.verify_signature(tracker, signature):
    return jsonify({"success": False, "error": "Invalid payment signature"}), 400

  try:
    tracker_data = safepay_client.fetch_tracker_status(tracker)
    paid = safepay_client.is_payment_paid(tracker_data)
  except safepay_client.SafepayError as exc:
    return jsonify({"success": False, "error": "Safepay could not verify this payment", "paid": False}), 502

  if not paid:
    return jsonify({
      "success": False,
      "paid": False,
      "error": "Payment not completed yet",
      "tracker_state": (tracker_data.get("data") or {}).get("tracker", {}).get("state"),
    }), 402

  updated = _confirm_booking_payment(booking_id, tracker, reference)
  if not updated:
    return jsonify({"success": False, "error": "Could not update booking"}), 500

  ref = "RHK-" + booking_id[:8].upper()
  return jsonify({
    "success": True,
    "paid": True,
    "booking": updated,
    "start_code": updated.get("start_code"),
    "service_duration_minutes": updated.get("service_duration_minutes") or 180,
    "reference": ref,
    "message": "Payment verified and held in escrow.",
  })


@payments_bp.route("/webhook", methods=["POST"])
def payment_webhook():
  payload = request.get_json(silent=True) or {}
  notification = payload.get("notification") or {}
  tracker = notification.get("tracker") or payload.get("tracker")
  metadata = notification.get("metadata") or payload.get("metadata") or {}

  if not tracker:
    return jsonify({"success": False, "error": "Missing tracker"}), 400

  tracker = safepay_client.normalize_tracker(str(tracker))
  booking_id = metadata.get("booking_id")
  booking = None
  if booking_id:
    result = supabase.table("bookings").select("id,safepay_tracker").eq("id", booking_id).execute()
    if result.data:
      booking = result.data[0]
  else:
    variants = [tracker, tracker.replace("track_", "track-")]
    for candidate in variants:
      result = supabase.table("bookings").select("id,safepay_tracker").eq("safepay_tracker", candidate).execute()
      if result.data:
        booking = result.data[0]
        break

  if not booking or safepay_client.normalize_tracker(str(booking.get("safepay_tracker") or "")) != tracker:
    return jsonify({"success": True, "message": "No matching booking"}), 200

  try:
    tracker_data = safepay_client.fetch_tracker_status(tracker)
    if safepay_client.is_payment_paid(tracker_data):
      _confirm_booking_payment(
        booking["id"],
        tracker,
        notification.get("reference") or payload.get("reference"),
      )
  except safepay_client.SafepayError:
    return jsonify({"success": False, "error": "Could not verify Safepay tracker"}), 502

  return jsonify({"success": True})
