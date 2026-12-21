from flask import Blueprint, current_app, request, jsonify
from flask import session
from database import supabase
import random, string
from datetime import date

tickets_bp = Blueprint("tickets", __name__)

def gen_ref():
    return "TKT-" + "".join(random.choices(string.ascii_uppercase + string.digits, k=8))

# ===== GET ALL COMPANIES =====
@tickets_bp.route("/companies", methods=["GET"])
def get_companies():
    try:
        result = supabase.table("transport_companies").select("*").eq("is_verified", True).execute()
        return jsonify({"success": True, "companies": result.data})
    except Exception:
        current_app.logger.exception("Could not load transport companies")
        return jsonify({"success": False, "error": "Could not load transport companies"}), 500

# ===== REGISTER COMPANY =====
@tickets_bp.route("/companies/register", methods=["POST"])
def register_company():
    try:
        data    = request.get_json() or {}
        owner_id = str(data.get("owner_id") or "")
        if not owner_id or owner_id != str(session.get("user_id") or ""):
            return jsonify({"success": False, "error": "A signed-in account is required to register a company"}), 403
        if not data.get("name"):
            return jsonify({"success": False, "error": "Company name is required"}), 400
        company = {
            "name":          data.get("name"),
            "type":          data.get("type", "bus"),
            "contact_email": data.get("email"),
            "contact_phone": data.get("phone"),
            "cities":        data.get("cities"),
            "description":   data.get("description"),
            "owner_id":      owner_id,
            "is_registered": True,
            "is_verified":   False,
            "commission_rate": 5.0,
        }
        result = supabase.table("transport_companies").insert(company).execute()
        return jsonify({"success": True, "company": result.data[0]}), 201
    except Exception:
        current_app.logger.exception("Could not register transport company")
        return jsonify({"success": False, "error": "Could not register transport company"}), 500

# ===== SEARCH ROUTES =====
@tickets_bp.route("/search", methods=["GET"])
def search_routes():
    try:
        from_city    = request.args.get("from", "").strip()
        to_city      = request.args.get("to", "").strip()
        try:
            seats = int(request.args.get("seats", 1))
        except (TypeError, ValueError):
            return jsonify({"success": False, "error": "Seat count must be a whole number"}), 400
        if seats < 1:
            return jsonify({"success": False, "error": "Seat count must be at least one"}), 400
        transport_type = request.args.get("type", "")

        result = supabase.table("transport_routes").select("*, transport_companies(*)").eq("is_active", True).execute()
        routes = [
            route for route in (result.data or [])
            if (route.get("transport_companies") or {}).get("is_verified") is True
        ]

        # Filter
        if from_city:
            routes = [r for r in routes if from_city.lower() in r["from_city"].lower()]
        if to_city:
            routes = [r for r in routes if to_city.lower() in r["to_city"].lower()]
        if transport_type:
            routes = [r for r in routes if r.get("transport_companies", {}).get("type") == transport_type]
        if seats:
            routes = [r for r in routes if r["available_seats"] >= seats]

        # Add fee info
        for r in routes:
            price           = float(r["price"])
            fee             = round(price * 0.05, 2)
            r["RaahiBazar_fee"]       = fee
            r["customer_pays"]     = price  # Customer pays same price
            r["company_receives"]  = round(price - fee, 2)

        # Sort by price
        routes.sort(key=lambda r: r["price"])

        return jsonify({"success": True, "routes": routes, "count": len(routes)})
    except Exception:
        current_app.logger.exception("Could not search transport routes")
        return jsonify({"success": False, "error": "Could not search routes"}), 500

# ===== GET ROUTES FOR A COMPANY =====
@tickets_bp.route("/companies/<company_id>/routes", methods=["GET"])
def get_company_routes(company_id):
    try:
        company = supabase.table("transport_companies").select("is_verified").eq("id", company_id).execute()
        if not company.data or not company.data[0].get("is_verified"):
            return jsonify({"success": False, "error": "Company not found"}), 404
        result = (
            supabase.table("transport_routes")
            .select("*")
            .eq("company_id", company_id)
            .eq("is_active", True)
            .execute()
        )
        return jsonify({"success": True, "routes": result.data})
    except Exception:
        current_app.logger.exception("Could not load company routes")
        return jsonify({"success": False, "error": "Could not load company routes"}), 500

# ===== ADD ROUTE (company dashboard) =====
@tickets_bp.route("/companies/<company_id>/routes", methods=["POST"])
def add_route(company_id):
    try:
        company = supabase.table("transport_companies").select("owner_id").eq("id", company_id).execute()
        if not company.data:
            return jsonify({"success": False, "error": "Company not found"}), 404
        if str(company.data[0].get("owner_id") or "") != str(session.get("user_id") or ""):
            return jsonify({"success": False, "error": "Only the company owner can add routes"}), 403
        data  = request.get_json() or {}
        try:
            price = float(data.get("price", 0))
            total_seats = int(data.get("total_seats", 40))
        except (TypeError, ValueError):
            return jsonify({"success": False, "error": "Price and seat count must be valid numbers"}), 400
        if price <= 0 or total_seats < 1 or total_seats > 1000:
            return jsonify({"success": False, "error": "Price or seat count is invalid"}), 400
        route = {
            "company_id":      company_id,
            "from_city":       data.get("from_city"),
            "to_city":         data.get("to_city"),
            "departure_time":  data.get("departure_time"),
            "arrival_time":    data.get("arrival_time"),
            "duration":        data.get("duration"),
            "price":           price,
            "currency":        "PKR",
            "seat_class":      data.get("seat_class", "economy"),
            "total_seats":     total_seats,
            "available_seats": total_seats,
            "bus_type":        data.get("bus_type", "Standard"),
            "amenities":       data.get("amenities", ""),
            "is_active":       True,
        }
        result = supabase.table("transport_routes").insert(route).execute()
        return jsonify({"success": True, "route": result.data[0]}), 201
    except Exception:
        current_app.logger.exception("Could not add transport route")
        return jsonify({"success": False, "error": "Could not add route"}), 500

# ===== BOOK TICKET =====
@tickets_bp.route("/book", methods=["POST"])
def book_ticket():
    try:
        data  = request.get_json() or {}
        route_id = data.get("route_id")

        # Get route details
        route_res = supabase.table("transport_routes").select("*").eq("id", route_id).execute()
        if not route_res.data:
            return jsonify({"success": False, "error": "Route not found"}), 404
        route = route_res.data[0]
        company = (
            supabase.table("transport_companies")
            .select("is_verified")
            .eq("id", route.get("company_id"))
            .execute()
        )
        if not company.data or not company.data[0].get("is_verified"):
            return jsonify({"success": False, "error": "Route is not available"}), 404

        try:
            seats = int(data.get("seats", 1))
        except (TypeError, ValueError):
            return jsonify({"success": False, "error": "Seat count must be a whole number"}), 400
        available_seats = int(route.get("available_seats") or 0)
        if not route.get("is_active") or seats < 1 or seats > available_seats:
            return jsonify({"success": False, "error": "Requested seats are not available"}), 400
        try:
            travel_date = date.fromisoformat(str(data.get("travel_date") or ""))
        except ValueError:
            return jsonify({"success": False, "error": "A valid travel date is required"}), 400
        if travel_date < date.today():
            return jsonify({"success": False, "error": "Travel date cannot be in the past"}), 400
        price       = float(route["price"])
        total       = price * seats
        fee         = round(total * 0.05, 2)
        co_receives = round(total - fee, 2)

        booking = {
            "route_id":         route_id,
            "company_id":       route["company_id"],
            "customer_id":      session.get("user_id"),
            "customer_name":    data.get("customer_name"),
            "customer_phone":   data.get("customer_phone"),
            "customer_email":   data.get("customer_email"),
            "travel_date":      data.get("travel_date"),
            "seats_booked":     seats,
            "price_per_seat":   price,
            "total_price":      total,
            "RaahiBazar_fee":      fee,
            "company_receives": co_receives,
            "status":           "confirmed",
            "booking_ref":      gen_ref(),
            "payment_method":   data.get("payment_method", "cash"),
        }
        result = supabase.table("ticket_bookings").insert(booking).execute()

        # Reduce available seats
        supabase.table("transport_routes").update({
            "available_seats": available_seats - seats
        }).eq("id", route_id).execute()

        return jsonify({"success": True, "booking": result.data[0], "booking_ref": booking["booking_ref"]}), 201
    except Exception:
        current_app.logger.exception("Could not book ticket")
        return jsonify({"success": False, "error": "Could not book ticket"}), 500

# ===== GET POPULAR CITIES =====
@tickets_bp.route("/cities", methods=["GET"])
def get_cities():
    cities = [
        "Karachi","Lahore","Islamabad","Rawalpindi","Peshawar",
        "Quetta","Multan","Faisalabad","Sialkot","Gujranwala",
        "Hunza","Gilgit","Skardu","Murree","Swat","Abbottabad",
        "Bahawalpur","Sukkur","Hyderabad","Larkana","Gwadar","Mingora",
        "Muzaffarabad","Mirpur","Chitral","Turbat","Dera Ghazi Khan"
    ]
    return jsonify({"success": True, "cities": cities})
