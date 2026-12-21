"""Safepay payment gateway client (Express / Hosted Checkout)."""

from __future__ import annotations

import hashlib
import hmac
from typing import Any
from urllib.parse import urlencode

import requests

from config import (
    SAFEPAY_API_HOST,
    SAFEPAY_ENV,
    SAFEPAY_INTENT,
    SAFEPAY_PUBLIC_KEY,
    SAFEPAY_SECRET_KEY,
)


class SafepayError(Exception):
  def __init__(self, message: str, status_code: int | None = None, payload: Any = None):
    super().__init__(message)
    self.status_code = status_code
    self.payload = payload


def is_configured() -> bool:
  return bool(SAFEPAY_PUBLIC_KEY and SAFEPAY_SECRET_KEY)


def _headers() -> dict[str, str]:
  return {
    "Content-Type": "application/json",
    "Accept": "application/json",
    "X-SFPY-MERCHANT-SECRET": SAFEPAY_SECRET_KEY,
  }


def _parse_json(resp: requests.Response) -> dict:
  content_type = (resp.headers.get("Content-Type") or "").lower()
  if "json" not in content_type:
    snippet = (resp.text or "").strip().replace("\n", " ")[:180]
    raise SafepayError(
      f"Safepay returned {content_type or 'non-JSON'} ({resp.status_code}): {snippet}",
      resp.status_code,
    )
  try:
    data = resp.json()
  except ValueError:
    raise SafepayError(f"Invalid JSON from Safepay ({resp.status_code})", resp.status_code)
  if not isinstance(data, dict):
    raise SafepayError("Unexpected Safepay response shape", resp.status_code, data)
  return data


def _post(path: str, body: dict) -> dict:
  url = f"{SAFEPAY_API_HOST}{path}"
  # Do not follow redirects — /order/payments/v3 (no slash) is the HTML website, not the API.
  resp = requests.post(url, json=body, headers=_headers(), timeout=45, allow_redirects=False)
  if resp.is_redirect or resp.status_code in (301, 302, 303, 307, 308):
    raise SafepayError(
      f"Safepay redirected {path} to {resp.headers.get('Location')}",
      resp.status_code,
    )

  data = _parse_json(resp)
  msg = _extract_error_message(data)
  if resp.status_code >= 400 or msg:
    raise SafepayError(msg or resp.text or f"HTTP {resp.status_code}", resp.status_code, data)

  return data


def _format_errors(errors: Any) -> str:
  if not errors:
    return ""
  if isinstance(errors, list):
    parts = []
    for item in errors:
      if isinstance(item, dict):
        parts.append(str(item.get("message") or item.get("error") or item))
      else:
        parts.append(str(item))
    return "; ".join(p for p in parts if p)
  return str(errors)


def _extract_error_message(data: Any) -> str:
  if not isinstance(data, dict):
    return str(data)
  status = data.get("status") or {}
  if isinstance(status, dict):
    errs = _format_errors(status.get("errors") or [])
    msg = status.get("message")
    if errs and msg and str(msg).lower() in ("fail", "error", "failed"):
      return errs
    if errs:
      return errs
    if msg and msg != "success":
      return str(msg)
  if data.get("message"):
    return str(data["message"])
  if data.get("error"):
    return str(data["error"])
  return ""


def _safe_metadata(order_id: str, metadata: dict | None) -> dict:
  """Safepay only allows a small set of metadata keys (order_id). Extra keys return message=fail."""
  allowed = {"order_id", "source"}
  meta: dict[str, Any] = {"order_id": order_id}
  if metadata:
    for key, value in metadata.items():
      if key in allowed and value is not None:
        meta[key] = value
  return meta


def _get(path: str) -> dict:
  url = f"{SAFEPAY_API_HOST}{path}"
  resp = requests.get(url, headers=_headers(), timeout=45, allow_redirects=False)
  data = _parse_json(resp)

  if resp.status_code >= 400:
    msg = data.get("status", {}).get("message") or data.get("message") or resp.text
    raise SafepayError(str(msg), resp.status_code, data)

  return data


def to_minor_units(amount: float, currency: str) -> int:
  """Convert major currency units to Safepay minor units (e.g. PKR paisa, USD cents)."""
  cur = (currency or "PKR").upper()
  if cur in ("PKR", "USD", "AED", "SAR", "EUR", "GBP", "MYR", "EGP", "TRY"):
    return max(1, int(round(float(amount) * 100)))
  return max(1, int(round(float(amount) * 100)))


def normalize_tracker(tracker: str) -> str:
  """Ensure tracker token format expected by Safepay checkout (track_xxx)."""
  t = (tracker or "").strip()
  if not t:
    return t
  if t.startswith("track_"):
    return t
  if t.startswith("track-"):
    return "track_" + t[6:]
  return f"track_{t}"


def verify_signature(tracker: str, signature: str) -> bool:
  if not tracker or not signature or not SAFEPAY_SECRET_KEY:
    return False
  tracker = normalize_tracker(tracker)
  expected = hmac.new(
    SAFEPAY_SECRET_KEY.encode("utf-8"),
    tracker.encode("utf-8"),
    hashlib.sha256,
  ).hexdigest()
  return hmac.compare_digest(expected, signature)


def create_passport_token() -> str:
  last_error = None
  data = None
  for path in ("/client/passport/v1/token",):
    try:
      data = _post(path, {})
      break
    except SafepayError as exc:
      last_error = exc
  if not data:
    raise last_error or SafepayError("Could not create passport token")
  token = data.get("data")
  if isinstance(token, dict):
    token = token.get("token") or token.get("value")
  if not token or not isinstance(token, str):
    raise SafepayError("Could not create Safepay authentication token", payload=data)
  return token


def create_payment_session(
  *,
  amount_minor: int,
  currency: str,
  order_id: str,
  customer_token: str | None = None,
  metadata: dict | None = None,
) -> dict:
  meta = _safe_metadata(order_id, metadata)
  body: dict[str, Any] = {
    "merchant_api_key": SAFEPAY_PUBLIC_KEY,
    "intent": SAFEPAY_INTENT,
    "mode": "payment",
    "entry_mode": "raw",
    "currency": currency.upper(),
    "amount": amount_minor,
    "metadata": meta,
    "include_fees": False,
  }
  if customer_token:
    body["user"] = customer_token

  intents = []
  for intent in (SAFEPAY_INTENT, "CYBERSOURCE", "MPGS"):
    if intent and intent not in intents:
      intents.append(intent)

  last_error = None
  for intent in intents:
    body["intent"] = intent
    # Trailing slash is required. Without it Safepay returns the HTML website (HTTP 200).
    for path in ("/order/payments/v3/",):
      try:
        return _post(path, body)
      except SafepayError as exc:
        last_error = exc
        continue
  if last_error:
    raise last_error
  raise SafepayError("Could not create Safepay payment session")


def create_tracker_v1(
  *,
  amount: float,
  currency: str,
  metadata: dict | None = None,
) -> str:
  """Create tracker via /order/v1/init (required for hosted checkout beacon)."""
  environment = "production" if SAFEPAY_ENV == "production" else "sandbox"
  intent = (SAFEPAY_INTENT or "CYBERSOURCE").strip().upper()
  body: dict[str, Any] = {
    "client": SAFEPAY_PUBLIC_KEY,
    "amount": float(amount),
    "currency": currency.upper(),
    "environment": environment,
    "intent": intent,
  }
  if metadata:
    safe = {k: v for k, v in metadata.items() if k in ("order_id", "source") and v is not None}
    if safe:
      body["metadata"] = safe
  data = _post("/order/v1/init", body)
  token = (data.get("data") or {}).get("token")
  if not token:
    raise SafepayError("Could not create Safepay tracker (v1)", payload=data)
  return normalize_tracker(str(token))


def extract_tracker_token(session_response: dict) -> str:
  data = session_response.get("data") or {}
  tracker = data.get("tracker") or {}
  token = tracker.get("token") if isinstance(tracker, dict) else None
  if token:
    return token
  if isinstance(data.get("token"), str):
    return data["token"]
  raise SafepayError("No tracker token in Safepay session response", payload=session_response)


def _embedded_checkout_base() -> str:
  """Customer payment form (Express Checkout). Not the merchant website."""
  if SAFEPAY_ENV == "production":
    return "https://getsafepay.com/embedded/"
  return "https://sandbox.api.getsafepay.com/embedded/"


def build_checkout_url(
  *,
  tracker: str,
  order_id: str,
  redirect_url: str,
  cancel_url: str,
  auth_token: str,
) -> str:
  """
  Hosted checkout URL for the shopper (card/wallet form).
  Requires tracker from /order/payments/v3/ plus passport tbt.
  """
  if not auth_token:
    raise SafepayError("Missing Safepay passport token (tbt). Cannot open checkout.")
  env = "production" if SAFEPAY_ENV == "production" else "sandbox"
  tracker = normalize_tracker(tracker)
  params = {
    "environment": env,
    "tracker": tracker,
    "tbt": auth_token,
    "source": "hosted",
    "order_id": order_id,
    "redirect_url": redirect_url,
    "cancel_url": cancel_url,
  }
  return f"{_embedded_checkout_base()}?{urlencode(params)}"


def create_checkout(
  *,
  amount: float,
  currency: str,
  order_id: str,
  redirect_url: str,
  cancel_url: str,
  metadata: dict | None = None,
) -> dict[str, str]:
  environment = "production" if SAFEPAY_ENV == "production" else "sandbox"
  amount_minor = to_minor_units(amount, currency)
  session = create_payment_session(
    amount_minor=amount_minor,
    currency=currency,
    order_id=order_id,
    metadata=metadata,
  )
  tracker = extract_tracker_token(session)
  auth_token = create_passport_token()
  checkout_url = build_checkout_url(
    tracker=tracker,
    order_id=order_id,
    redirect_url=redirect_url,
    cancel_url=cancel_url,
    auth_token=auth_token,
  )
  return {
    "tracker": tracker,
    "checkout_url": checkout_url,
    "environment": environment,
  }


def fetch_tracker_status(tracker: str) -> dict:
  tracker = normalize_tracker(tracker)
  last_error = None
  for path in (
    f"/api/v1/payments/{tracker}",
    f"/reporter/api/v1/payments/{tracker}",
    f"/order/v1/trackers/{tracker}",
  ):
    try:
      return _get(path)
    except SafepayError as exc:
      last_error = exc
  raise last_error or SafepayError(f"Could not fetch tracker status for {tracker}")


def is_payment_paid(tracker_response: dict) -> bool:
  data = tracker_response.get("data") or {}
  if not isinstance(data, dict):
    return False

  tracker = data.get("tracker") or data
  if isinstance(tracker, dict):
    state = (tracker.get("state") or "").upper()
    if state in ("TRACKER_ENDED", "PAID", "TRACKER_AUTHORIZED", "AUTHORIZED"):
      return True

  notification = data.get("notification") or {}
  if (notification.get("state") or "").upper() == "PAID":
    return True

  if (data.get("state") or "").upper() in ("TRACKER_ENDED", "PAID", "TRACKER_AUTHORIZED"):
    return True

  return False
