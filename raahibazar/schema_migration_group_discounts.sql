-- Add group-trip approval and discount-booking support without reseeding data.
-- Requires the existing public.users, public.gigs, public.bookings, and public.escrow tables.

begin;

do $$
begin
  if to_regclass('public.users') is null
     or to_regclass('public.gigs') is null
     or to_regclass('public.bookings') is null
     or to_regclass('public.escrow') is null then
    raise exception 'Base tables users, gigs, bookings, and escrow must exist before this migration';
  end if;
end;
$$;

alter table public.gigs
  add column if not exists accept_discount_requests boolean not null default false;

alter table public.bookings
  add column if not exists total_price numeric(10,2),
  add column if not exists platform_fee numeric(10,2),
  add column if not exists provider_amount numeric(10,2),
  add column if not exists discount_requested_price numeric(10,2),
  add column if not exists discount_status text;

alter table public.escrow
  add column if not exists booking_id uuid references public.bookings(id) on delete cascade,
  add column if not exists amount numeric(10,2),
  add column if not exists raahibazar_fee numeric(10,2) default 0,
  add column if not exists provider_receives numeric(10,2) default 0;

create table if not exists public.group_trips (
  id uuid default gen_random_uuid() primary key,
  organizer_id uuid references public.users(id) on delete cascade not null,
  organizer_name text,
  organizer_city text,
  name text not null,
  destination text not null,
  country text not null default 'Pakistan',
  start_date date not null,
  end_date date not null,
  capacity integer not null check (capacity >= 2),
  per_person_price numeric(10,2) not null check (per_person_price > 0),
  description text,
  services jsonb not null default '[]'::jsonb,
  includes jsonb not null default '[]'::jsonb,
  itinerary jsonb not null default '{}'::jsonb,
  chat jsonb not null default '[]'::jsonb,
  lat numeric(10,7),
  lng numeric(10,7),
  created_at timestamptz default now(),
  check (end_date >= start_date)
);

create table if not exists public.group_join_requests (
  id uuid default gen_random_uuid() primary key,
  group_id uuid references public.group_trips(id) on delete cascade not null,
  customer_id uuid references public.users(id) on delete cascade not null,
  customer_name text,
  customer_city text,
  status text not null default 'pending'
    check (status in ('pending', 'accepted', 'rejected')),
  created_at timestamptz default now(),
  unique (group_id, customer_id)
);

alter table public.group_trips enable row level security;
alter table public.group_join_requests enable row level security;
grant all on public.group_trips, public.group_join_requests to service_role;

create or replace function public.approve_booking_request(
  p_booking_id uuid,
  p_provider_id uuid,
  p_accept_discount boolean default false
)
returns setof public.bookings
language plpgsql
as $$
declare
  current_booking public.bookings%rowtype;
  final_total numeric(10,2);
  final_fee numeric(10,2);
  final_provider_amount numeric(10,2);
  updated_escrows integer;
begin
  select b.* into current_booking
  from public.bookings b
  where b.id = p_booking_id
    and (
      b.provider_id = p_provider_id
      or (
        b.provider_id is null
        and exists (
          select 1 from public.gigs g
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

    update public.bookings
    set status = 'pending_payment',
        total_price = final_total,
        platform_fee = final_fee,
        provider_amount = final_provider_amount,
        discount_status = 'accepted'
    where id = p_booking_id;

    update public.escrow
    set amount = final_total,
        raahibazar_fee = final_fee,
        provider_receives = final_provider_amount
    where booking_id = p_booking_id;
    get diagnostics updated_escrows = row_count;
    if updated_escrows = 0 then
      raise exception 'Escrow record missing for booking';
    end if;
  else
    update public.bookings
    set status = 'pending_payment',
        discount_status = case
          when discount_status = 'pending' then 'declined'
          else discount_status
        end
    where id = p_booking_id;
  end if;

  return query select b.* from public.bookings b where b.id = p_booking_id;
end;
$$;

revoke all on function public.approve_booking_request(uuid, uuid, boolean)
  from public, anon, authenticated;
grant execute on function public.approve_booking_request(uuid, uuid, boolean)
  to service_role;

notify pgrst, 'reload schema';
commit;
