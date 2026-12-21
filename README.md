# RaahiBazar

RaahiBazar is a Pakistan-focused marketplace for discovering local services and
travel experiences. Customers can find providers and make bookings; providers
can list services. The project also includes group trips, ticket search,
reviews, messaging, trust features, and a Safepay payment integration.

## What’s in the repository

- `project1/raahibazar/` — Python Flask API, Supabase integration, background
  booking tasks, static assets, and unit tests.
- `project1/raahibazar-connect/` — HTML, CSS, and JavaScript frontend served by
  the Flask app.
- `project1/raahibazar/database_tables.sql` — database schema and development
  sample data.

## Requirements

- Python and pip
- A Supabase project for database-backed features

## Run locally on Windows

The Flask app serves the frontend. Running both from the same origin avoids
most local CORS and cookie issues.

1. From the repository root, create the Python environment and install
   dependencies:

   ```powershell
   Set-Location project1\raahibazar
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

2. Create and configure your local environment file:

   ```powershell
   Copy-Item .env.example .env
   notepad .env
   ```

   Set `SUPABASE_URL` to your Supabase project URL, `SUPABASE_KEY` to the
   server-only service-role key, and `SUPABASE_ANON_KEY` to the browser-safe
   anon/publishable key. Set a long, random `FLASK_SECRET_KEY` as well. Never
   put the service-role key in frontend code or commit `.env`.

3. For a development database, review and run
   `database_tables.sql` in the Supabase SQL Editor. **This script is for
   development:** it inserts sample data and disables row-level security on
   several tables. Do not run it against a production database without first
   reviewing and adapting it.

4. Start the app:

   ```powershell
   .\.venv\Scripts\python.exe app.py
   ```

5. Open <http://127.0.0.1:5000>. The API is available under `/api`; for
   example, visit <http://127.0.0.1:5000/api/gigs> to check the gigs endpoint.
   Do not open the frontend files directly with `file://`.

## Configuration

The `.env.example` file lists supported settings. In addition to the Supabase
values above:

- `CORS_ALLOWED_ORIGINS` controls allowed browser origins when the frontend is
  served separately.
- `ADMIN_USERNAME` and `ADMIN_PASSWORD_HASH` configure admin login. Generate a
  password hash with:

  ```powershell
  python -c "from werkzeug.security import generate_password_hash; print(generate_password_hash('your-admin-password'))"
  ```

- `SAFEPAY_ENV`, `SAFEPAY_PUBLIC_KEY`, and `SAFEPAY_SECRET_KEY` configure
  Safepay. Keep `SAFEPAY_ENV=sandbox` until production credentials are ready.
- `SMTP_USER` and `SMTP_PASS` configure email verification. Phone OTP requires
  an SMS provider, which is not configured by default.

If you serve the frontend with a separate development server, add its exact
origin to `CORS_ALLOWED_ORIGINS` in `.env`, then restart Flask.

## Run tests

From `project1\raahibazar`:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Security

Keep `.env` and all real credentials private. The Supabase service-role key
must remain on the backend. The included database SQL disables row-level
security for development, so configure appropriate database permissions and
policies before any production use.
