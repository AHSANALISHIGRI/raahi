-- Run this in Supabase → SQL Editor (fixes PGRST204 missing columns)
-- https://supabase.com/dashboard → your project → SQL → New query

alter table bookings add column if not exists provider_id uuid;
alter table bookings add column if not exists amount decimal(10,2);
alter table bookings add column if not exists escrow_amount decimal(10,2);
alter table bookings add column if not exists booking_date date;
alter table bookings add column if not exists original_date date;
alter table bookings add column if not exists reschedule_count integer default 0;
alter table bookings add column if not exists payment_reference text;
alter table bookings add column if not exists safepay_tracker text;
alter table bookings add column if not exists cancellation_reason text;
alter table bookings add column if not exists cancelled_by text;
alter table bookings add column if not exists cancelled_at timestamptz;
alter table bookings add column if not exists refund_amount decimal(10,2);
alter table bookings add column if not exists refund_status text;
alter table bookings add column if not exists customer_name text;
alter table bookings add column if not exists customer_phone text;
alter table bookings add column if not exists start_code text;
alter table bookings add column if not exists start_code_generated_at timestamptz;
alter table bookings add column if not exists service_duration_minutes integer;
alter table bookings add column if not exists service_started_at timestamptz;
alter table bookings add column if not exists service_ends_at timestamptz;
alter table bookings add column if not exists service_ended_at timestamptz;
alter table bookings add column if not exists auto_release_at timestamptz;

-- Optional: refresh PostgREST schema cache (usually auto-updates within ~1 min)
notify pgrst, 'reload schema';
