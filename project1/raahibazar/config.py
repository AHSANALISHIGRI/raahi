import os
from dotenv import load_dotenv

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "")
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY", "")

SAFEPAY_PUBLIC_KEY = os.getenv("SAFEPAY_PUBLIC_KEY", "")
SAFEPAY_SECRET_KEY = os.getenv("SAFEPAY_SECRET_KEY", "")
SAFEPAY_ENV = os.getenv("SAFEPAY_ENV", "sandbox").strip().lower()
SAFEPAY_INTENT = os.getenv("SAFEPAY_INTENT", "CYBERSOURCE")

FRONTEND_URL = os.getenv("FRONTEND_URL", "http://127.0.0.1:5500").rstrip("/")

# SMTP (Gmail) for email OTP / links
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASS = os.getenv("SMTP_PASS", "")  # use Gmail App Password
SMTP_FROM = os.getenv("SMTP_FROM", SMTP_USER or "no-reply@raahibazar.local")

# Backend public URL (used to generate verification links)
BACKEND_PUBLIC_URL = os.getenv("BACKEND_PUBLIC_URL", "http://localhost:5000").rstrip("/")

SAFEPAY_API_HOST = (
    "https://api.getsafepay.com"
    if SAFEPAY_ENV == "production"
    else "https://sandbox.api.getsafepay.com"
)

# Hosted checkout: /order/payments/v3/ + /embedded/?tracker=&tbt= (see services/safepay_client.py)
