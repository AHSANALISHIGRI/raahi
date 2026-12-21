# RaahiBazar database connection

from supabase import create_client

from config import SUPABASE_KEY, SUPABASE_URL

if not SUPABASE_URL or not SUPABASE_KEY:
    raise RuntimeError(
        "SUPABASE_URL and SUPABASE_KEY are required. Copy .env.example to .env "
        "and set both values before starting the backend."
    )

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
