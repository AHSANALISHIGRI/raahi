-- ============================================
--   RaahiBazar — Complete Database Tables
--   Paste this in Supabase SQL Editor and RUN
-- ============================================

-- ===== 1. USERS TABLE =====
create table if not exists users (
  id          uuid default gen_random_uuid() primary key,
  name        text not null,
  email       text unique not null,
  phone       text,
  user_type   text default 'customer',  -- customer | provider
  country     text,
  province    text,
  city        text,
  area        text,
  bio         text,
  avatar      text,
  password_hash text,
  is_verified boolean default false,
  -- Trust / verification / anti-abuse
  phone_verified boolean default false,
  email_verified boolean default false,
  cnic_verified  boolean default false,
  trust_score    integer default 100,
  strike_count   integer default 0,
  is_blocked     boolean default false,
  active_bookings integer default 0,
  -- Optional identity fields (store safely; keep minimal in MVP)
  cnic_number text,
  cnic_selfie_url text,
  created_at  timestamp with time zone default now()
);

-- ===== 2. GIGS TABLE =====
create table if not exists gigs (
  id           uuid default gen_random_uuid() primary key,
  provider_id  uuid references users(id) on delete set null,
  title        text not null,
  description  text,
  category     text not null,
  country      text not null,
  province     text,
  city         text not null,
  area         text,
  address      text,
  lat          decimal(10,7),
  lng          decimal(10,7),
  price        decimal(10,2) not null,
  price_unit   text default 'per day',
  website_url  text,
  is_active    boolean default true,
  is_verified  boolean default false,
  rating       decimal(3,1) default 0,
  review_count integer default 0,
  accept_discount_requests boolean not null default false,
  created_at   timestamp with time zone default now()
);
alter table gigs add column if not exists accept_discount_requests boolean not null default false;

-- ===== 3. BOOKINGS TABLE =====
create table if not exists bookings (
  id               uuid default gen_random_uuid() primary key,
  gig_id           uuid references gigs(id) on delete set null,
  customer_id      uuid references users(id) on delete set null,
  provider_id      uuid references users(id) on delete set null,
  check_in         date,
  check_out        date,
  guests           integer default 1,
  total_price      decimal(10,2),
  platform_fee     decimal(10,2),
  provider_amount  decimal(10,2),
  discount_requested_price decimal(10,2),
  discount_status  text,
  -- Trust system uses these fields (keep backwards compatibility with existing UI)
  amount           decimal(10,2),              -- base amount (subtotal)
  escrow_amount    decimal(10,2),              -- total held in escrow (subtotal+fee or chosen amount)
  booking_date     date,                       -- service start date for cancellation window
  original_date    date,
  reschedule_count integer default 0,
  status           text default 'pending_payment', -- pending_payment|confirmed|in_progress|completed|cancelled|rescheduled
  payment_status   text default 'pending',      -- pending|held_in_escrow|released|refunding|refunded
  payment_method   text default 'pending',      -- jazzcash|easypaisa|card|cash
  payment_reference text,
  safepay_tracker   text,
  special_requests text,
  cancel_reason    text,
  cancellation_reason text,
  cancelled_by     text,
  cancelled_at     timestamp with time zone,
  refund_amount    decimal(10,2),
  refund_status    text,                       -- processing|completed|failed
  rescheduled_at   timestamp with time zone,
  completed_at     timestamp with time zone,
  no_show_marked   boolean default false,
  no_show_at       timestamp with time zone,
  start_code       text,
  start_code_generated_at timestamp with time zone,
  service_duration_minutes integer,
  service_started_at timestamp with time zone,
  service_ends_at  timestamp with time zone,
  service_ended_at timestamp with time zone,
  auto_release_at  timestamp with time zone,
  -- Optional denormalized convenience fields used by existing frontend
  customer_name    text,
  customer_phone   text,
  created_at       timestamp with time zone default now()
);
alter table bookings add column if not exists discount_requested_price decimal(10,2);
alter table bookings add column if not exists discount_status text;

-- Group trips and organizer-reviewed join requests.
create table if not exists group_trips (
  id uuid default gen_random_uuid() primary key,
  organizer_id uuid references users(id) on delete cascade not null,
  organizer_name text,
  organizer_city text,
  name text not null,
  destination text not null,
  country text not null default 'Pakistan',
  start_date date not null,
  end_date date not null,
  capacity integer not null check (capacity >= 2),
  per_person_price decimal(10,2) not null check (per_person_price > 0),
  description text,
  services jsonb not null default '[]'::jsonb,
  includes jsonb not null default '[]'::jsonb,
  itinerary jsonb not null default '{}'::jsonb,
  chat jsonb not null default '[]'::jsonb,
  lat decimal(10,7),
  lng decimal(10,7),
  created_at timestamp with time zone default now(),
  check (end_date >= start_date)
);

create table if not exists group_join_requests (
  id uuid default gen_random_uuid() primary key,
  group_id uuid references group_trips(id) on delete cascade not null,
  customer_id uuid references users(id) on delete cascade not null,
  customer_name text,
  customer_city text,
  status text not null default 'pending'
    check (status in ('pending', 'accepted', 'rejected')),
  created_at timestamp with time zone default now(),
  unique (group_id, customer_id)
);
alter table group_trips disable row level security;
alter table group_join_requests disable row level security;

-- ===== 4. REVIEWS TABLE =====
create table if not exists reviews (
  id          uuid default gen_random_uuid() primary key,
  gig_id      uuid references gigs(id) on delete cascade,
  customer_id uuid references users(id) on delete set null,
  booking_id  uuid references bookings(id) on delete set null,
  rating      integer not null check (rating >= 1 and rating <= 5),
  comment     text,
  created_at  timestamp with time zone default now(),
  unique(booking_id)   -- one review per booking
);

-- ===== 5. DISABLE ROW LEVEL SECURITY (for development) =====
alter table users    disable row level security;
alter table gigs     disable row level security;
alter table bookings disable row level security;
alter table reviews  disable row level security;

-- ===== 6. ADD MISSING COLUMNS (run if tables already exist) =====
alter table gigs add column if not exists website_url text;
alter table gigs add column if not exists lat decimal(10,7);
alter table gigs add column if not exists lng decimal(10,7);
alter table gigs add column if not exists address text;
alter table gigs add column if not exists currency text;
alter table gigs add column if not exists province text;
alter table gigs add column if not exists area text;
alter table bookings add column if not exists special_requests text;
alter table bookings add column if not exists cancel_reason text;
alter table users add column if not exists city text;
alter table users add column if not exists province text;
alter table users add column if not exists area text;
alter table users add column if not exists bio text;

-- Trust / verification columns
alter table users add column if not exists phone_verified boolean default false;
alter table users add column if not exists email_verified boolean default false;
alter table users add column if not exists cnic_verified boolean default false;
alter table users add column if not exists trust_score integer default 100;
alter table users add column if not exists strike_count integer default 0;
alter table users add column if not exists is_blocked boolean default false;
alter table users add column if not exists active_bookings integer default 0;
alter table users add column if not exists cnic_number text;
alter table users add column if not exists cnic_selfie_url text;
alter table users add column if not exists avatar_url text;
alter table users add column if not exists password_hash text;

-- Gig image and extra columns
alter table gigs add column if not exists image_url text;
alter table gigs add column if not exists gallery_urls text[];
alter table gigs add column if not exists keywords text;
alter table gigs add column if not exists includes text;
alter table gigs add column if not exists excludes text;
alter table gigs add column if not exists cancel_policy text;
alter table gigs add column if not exists min_booking text;
alter table gigs add column if not exists max_guests integer;
alter table gigs add column if not exists subcategory text;
alter table gigs add column if not exists experience text;
alter table gigs add column if not exists languages text;

-- Booking lifecycle / escrow columns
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
alter table bookings add column if not exists cancelled_at timestamp with time zone;
alter table bookings add column if not exists refund_amount decimal(10,2);
alter table bookings add column if not exists refund_status text;
alter table bookings add column if not exists rescheduled_at timestamp with time zone;
alter table bookings add column if not exists completed_at timestamp with time zone;
alter table bookings add column if not exists no_show_marked boolean default false;
alter table bookings add column if not exists no_show_at timestamp with time zone;
alter table bookings add column if not exists customer_name text;
alter table bookings add column if not exists customer_phone text;
alter table bookings add column if not exists start_code text;
alter table bookings add column if not exists start_code_generated_at timestamp with time zone;
alter table bookings add column if not exists service_duration_minutes integer;
alter table bookings add column if not exists service_started_at timestamp with time zone;
alter table bookings add column if not exists service_ends_at timestamp with time zone;
alter table bookings add column if not exists service_ended_at timestamp with time zone;
alter table bookings add column if not exists auto_release_at timestamp with time zone;

-- ===== 7. TRUST / OTP / ESCROW / CHAT TABLES =====
create table if not exists otps (
  id         uuid default gen_random_uuid() primary key,
  user_id    uuid references users(id) on delete cascade,
  phone      text,
  email      text,
  otp        text not null,
  type       text not null, -- phone|email
  expires_at timestamp with time zone not null,
  used       boolean default false,
  created_at timestamp with time zone default now()
);

create table if not exists trust_events (
  id         uuid default gen_random_uuid() primary key,
  user_id    uuid references users(id) on delete cascade,
  event_type text not null,
  points     integer default 0,
  booking_id uuid,
  created_at timestamp with time zone default now()
);

create table if not exists escrow (
  id                uuid default gen_random_uuid() primary key,
  booking_id        uuid references bookings(id) on delete cascade,
  customer_id       uuid references users(id) on delete set null,
  provider_id       uuid references users(id) on delete set null,
  amount            decimal(10,2) not null,
  RaahiBazar_fee       decimal(10,2) default 0,
  provider_receives decimal(10,2) default 0,
  status            text default 'pending', -- pending|held|released|refunding|refunded
  payment_method    text,
  held_at           timestamp with time zone,
  released_at       timestamp with time zone,
  refunded_at       timestamp with time zone,
  refund_amount     decimal(10,2),
  created_at        timestamp with time zone default now()
);

create or replace function approve_booking_request(
  p_booking_id uuid,
  p_provider_id uuid,
  p_accept_discount boolean default false
)
returns setof bookings
language plpgsql
as $$
declare
  current_booking bookings%rowtype;
  final_total numeric(10,2);
  final_fee numeric(10,2);
  final_provider_amount numeric(10,2);
  updated_escrows integer;
begin
  select b.* into current_booking
  from bookings b
  where b.id = p_booking_id
    and (
      b.provider_id = p_provider_id
      or (
        b.provider_id is null
        and exists (
          select 1 from gigs g
          where g.id = b.gig_id and g.provider_id = p_provider_id
        )
      )
    )
  for update of b;

  if not found then
    raise exception 'Booking not found for this provider';
  end if;
  if lower(coalesce(current_booking.status, '')) not in ('pending_approval', 'pending') then
    raise exception 'Booking is not pending approval';
  end if;

  if current_booking.discount_requested_price is not null
     and current_booking.discount_status = 'pending'
     and coalesce(p_accept_discount, false) then
    final_total := current_booking.discount_requested_price;
    final_fee := round(final_total * 0.05, 2);
    final_provider_amount := round(final_total - final_fee, 2);

    update bookings
    set status = 'pending_payment',
        total_price = final_total,
        platform_fee = final_fee,
        provider_amount = final_provider_amount,
        discount_status = 'accepted'
    where id = p_booking_id;

    update escrow
    set amount = final_total,
        raahibazar_fee = final_fee,
        provider_receives = final_provider_amount
    where booking_id = p_booking_id;
    get diagnostics updated_escrows = row_count;
    if updated_escrows = 0 then
      raise exception 'Escrow record missing for booking';
    end if;
  else
    update bookings
    set status = 'pending_payment',
        discount_status = case
          when discount_status = 'pending' then 'declined'
          else discount_status
        end
    where id = p_booking_id;
  end if;

  return query select * from bookings where id = p_booking_id;
end;
$$;

create table if not exists reschedules (
  id           uuid default gen_random_uuid() primary key,
  booking_id   uuid references bookings(id) on delete cascade,
  requested_by uuid references users(id) on delete set null,
  old_date     date,
  new_date     date not null,
  reason       text,
  status       text default 'approved',
  created_at   timestamp with time zone default now()
);

create table if not exists messages (
  id          uuid default gen_random_uuid() primary key,
  sender_id   uuid references users(id) on delete set null,
  receiver_id uuid references users(id) on delete set null,
  message     text,
  msg_type    text default 'text',
  booking_id  uuid references bookings(id) on delete set null,
  gig_id      uuid references gigs(id) on delete set null,
  offer_price decimal(10,2),
  offer_desc  text,
  is_read     boolean default false,
  created_at  timestamp with time zone default now()
);

create table if not exists fraud_flags (
  id         uuid default gen_random_uuid() primary key,
  message_id uuid references messages(id) on delete set null,
  user_id    uuid references users(id) on delete set null,
  flag_type  text not null,
  content    text,
  created_at timestamp with time zone default now()
);

alter table otps        disable row level security;
alter table trust_events disable row level security;
alter table escrow      disable row level security;
alter table reschedules disable row level security;
alter table messages    disable row level security;
alter table fraud_flags disable row level security;

-- Convert legacy Pakistan-market USD prices once at the agreed Rs 280/USD rate.
-- The currency guard makes this safe to run again after the first conversion.
update bookings b
set total_price = round(b.total_price * 280, 2),
    platform_fee = round(b.platform_fee * 280, 2),
    provider_amount = round(b.provider_amount * 280, 2),
    amount = round(b.amount * 280, 2),
    escrow_amount = round(b.escrow_amount * 280, 2),
    refund_amount = round(b.refund_amount * 280, 2)
from gigs g
where b.gig_id = g.id
  and g.country = 'Pakistan'
  and upper(coalesce(nullif(trim(g.currency), ''), 'USD')) = 'USD';

update escrow e
set amount = round(e.amount * 280, 2),
    RaahiBazar_fee = round(e.RaahiBazar_fee * 280, 2),
    provider_receives = round(e.provider_receives * 280, 2),
    refund_amount = round(e.refund_amount * 280, 2)
from bookings b
join gigs g on g.id = b.gig_id
where e.booking_id = b.id
  and g.country = 'Pakistan'
  and upper(coalesce(nullif(trim(g.currency), ''), 'USD')) = 'USD';

update messages m
set offer_price = round(m.offer_price * 280, 2)
from gigs g
where m.gig_id = g.id
  and m.offer_price is not null
  and g.country = 'Pakistan'
  and upper(coalesce(nullif(trim(g.currency), ''), 'USD')) = 'USD';

update gigs
set price = round(price * 280, 2),
    currency = 'PKR'
where country = 'Pakistan'
  and upper(coalesce(nullif(trim(currency), ''), 'USD')) = 'USD';

update gigs set currency = 'PKR' where country = 'Pakistan' and currency is null;
alter table gigs alter column currency set default 'PKR';

-- Supabase Realtime: `messages` must be in publication `supabase_realtime` (Dashboard → Database → Publications).
-- If you run:  alter publication supabase_realtime add table messages;
-- and get: ERROR 42710 "already member of publication" — that is OK; the table was already added.

-- ===== 8. SAMPLE DATA =====
insert into gigs (title, description, category, country, province, city, area, price, currency, price_unit, is_verified, rating, review_count, lat, lng) values
('K2 Base Camp Trek — 7 Days', 'Expert mountain guide with 15 years experience. All gear and meals included.', 'guide', 'Pakistan', 'Gilgit-Baltistan', 'Skardu', 'Skardu City', 7000, 'PKR', 'per day', true, 4.9, 512, 35.3, 75.55),
('Hassan Ali — Certified Electrician', 'Certified electrician for homes and offices. Same day service available.', 'worker', 'Pakistan', 'Islamabad Capital Territory', 'Islamabad', 'F-7', 1800, 'PKR', 'per hour', true, 4.8, 324, 33.7294, 73.0931),
('Hunza Valley Home Stay', 'Stay with a local family. Home cooked food. Stunning mountain views.', 'homestay', 'Pakistan', 'Gilgit-Baltistan', 'Hunza', 'Karimabad', 5000, 'PKR', 'per night', true, 4.8, 203, 36.3167, 74.65),
('Lahore Heritage Walking Tour', 'Explore Lahore Fort, Badshahi Mosque and the historic Walled City with a local guide.', 'guide', 'Pakistan', 'Punjab', 'Lahore', 'Walled City', 3500, 'PKR', 'per person', true, 4.8, 156, 31.5497, 74.3436),
('Karachi City Transport', 'Reliable local transport for city trips and airport transfers.', 'transport', 'Pakistan', 'Sindh', 'Karachi', 'Clifton', 4500, 'PKR', 'per trip', true, 4.7, 145, 24.8607, 67.0011),
('Fairy Meadows Camping — 3 Days', 'Camp at the base of Nanga Parbat. Stunning views, full camping gear provided.', 'guide', 'Pakistan', 'Gilgit-Baltistan', 'Diamer', 'Fairy Meadows', 6000, 'PKR', 'per day', false, 0, 0, 35.5, 74.0)
on conflict do nothing;

-- Refresh PostgREST so newly created tables are available through the Supabase API.
notify pgrst, 'reload schema';

-- Done! ✅
-- Restart the Flask app after the schema is initialized.
