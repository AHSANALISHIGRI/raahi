from datetime import date

from flask import Blueprint, current_app, jsonify, request

from database import supabase

group_trips_bp = Blueprint("group_trips", __name__)


def _group_members(group_id, organizer_name, organizer_city):
    result = (
        supabase.table("group_join_requests")
        .select("customer_id,customer_name,customer_city")
        .eq("group_id", group_id)
        .eq("status", "accepted")
        .execute()
    )
    members = [{
        "name": organizer_name or "Organizer",
        "from": organizer_city or "",
        "role": "organizer",
    }]
    members.extend({
        "name": row.get("customer_name") or "Customer",
        "from": row.get("customer_city") or "",
        "role": "member",
    } for row in (result.data or []))
    return members


def _serialize_group(group):
    members = _group_members(
        group["id"], group.get("organizer_name"), group.get("organizer_city")
    )
    capacity = int(group.get("capacity") or 2)
    starts = date.fromisoformat(str(group.get("start_date") or date.today())[:10])
    ends = date.fromisoformat(str(group.get("end_date") or starts)[:10])
    serialized = {
        **{key: value for key, value in group.items() if key != "chat"},
        "persistent": True,
        "name": group.get("name") or "",
        "dest": group.get("destination") or "",
        "start": str(starts),
        "end": str(ends),
        "days": max((ends - starts).days + 1, 1),
        "size": capacity,
        "joined": len(members),
        "budget": float(group.get("per_person_price") or 0),
        "organizer": group.get("organizer_name") or "Organizer",
        "lat": float(group.get("lat") or 30),
        "lng": float(group.get("lng") or 70),
        "members": members,
        "services": group.get("services") or [],
        "includes": group.get("includes") or [],
        "itinerary": group.get("itinerary") or {"1": []},
        "status": "full" if len(members) >= capacity else "open",
    }
    return serialized


def _get_user(user_id):
    result = (
        supabase.table("users")
        .select("id,name,city,user_type")
        .eq("id", user_id)
        .execute()
    )
    return result.data[0] if result.data else None


@group_trips_bp.route("/", methods=["GET"])
def list_group_trips():
    try:
        result = (
            supabase.table("group_trips")
            .select("*")
            .eq("country", "Pakistan")
            .order("created_at", desc=True)
            .execute()
        )
        groups = [_serialize_group(group) for group in (result.data or [])]
        return jsonify({"success": True, "groups": groups})
    except Exception:
        current_app.logger.exception("Could not list group trips")
        return jsonify({"success": False, "error": "Could not load group trips"}), 500


@group_trips_bp.route("/", methods=["POST"])
def create_group_trip():
    try:
        data = request.get_json(silent=True) or {}
        required = ("organizer_id", "name", "destination", "start_date", "end_date", "capacity")
        missing = [field for field in required if not data.get(field)]
        if missing:
            return jsonify({"success": False, "error": f"{missing[0]} is required"}), 400
        if "pakistan" not in str(data["destination"]).lower():
            return jsonify({"success": False, "error": "Group trips must be in Pakistan"}), 400

        try:
            starts = date.fromisoformat(str(data["start_date"]))
            ends = date.fromisoformat(str(data["end_date"]))
            capacity = int(data["capacity"])
            price = float(data.get("per_person_price") or 0)
        except (TypeError, ValueError):
            return jsonify({"success": False, "error": "Dates, capacity, and price must be valid"}), 400
        if ends < starts or capacity < 2 or capacity > 100 or price <= 0:
            return jsonify({"success": False, "error": "Dates, group size, or per-person price is invalid"}), 400

        organizer = _get_user(data["organizer_id"])
        if not organizer:
            return jsonify({"success": False, "error": "Organizer account not found"}), 404

        group = {
            "organizer_id": organizer["id"],
            "organizer_name": organizer.get("name") or "",
            "organizer_city": organizer.get("city") or "",
            "name": str(data["name"]).strip(),
            "destination": str(data["destination"]).strip(),
            "country": "Pakistan",
            "start_date": str(starts),
            "end_date": str(ends),
            "capacity": capacity,
            "per_person_price": round(price, 2),
            "description": str(data.get("description") or "").strip(),
            "services": data.get("services") or [],
            "includes": data.get("includes") or [],
            "itinerary": data.get("itinerary") or {"1": []},
            "chat": [],
            "lat": data.get("lat"),
            "lng": data.get("lng"),
        }
        result = supabase.table("group_trips").insert(group).execute()
        if not result.data:
            return jsonify({"success": False, "error": "Could not create group"}), 500
        return jsonify({
            "success": True,
            "group": _serialize_group(result.data[0]),
        }), 201
    except Exception:
        current_app.logger.exception("Could not create group trip")
        return jsonify({"success": False, "error": "Could not create group"}), 500


@group_trips_bp.route("/<group_id>/join-requests", methods=["POST"])
def request_group_membership(group_id):
    try:
        data = request.get_json(silent=True) or {}
        customer_id = data.get("customer_id")
        if not customer_id:
            return jsonify({"success": False, "error": "customer_id is required"}), 400

        group_result = (
            supabase.table("group_trips")
            .select("*")
            .eq("id", group_id)
            .eq("country", "Pakistan")
            .execute()
        )
        if not group_result.data:
            return jsonify({"success": False, "error": "Group not found"}), 404
        group = group_result.data[0]
        if str(group.get("organizer_id")) == str(customer_id):
            return jsonify({"success": False, "error": "Organizers cannot request to join their own group"}), 400
        customer = _get_user(customer_id)
        if not customer:
            return jsonify({"success": False, "error": "Customer account not found"}), 404
        if customer.get("user_type") != "customer":
            return jsonify({"success": False, "error": "Only customer accounts can request to join a group"}), 403

        member_count = len(_group_members(
            group_id, group.get("organizer_name"), group.get("organizer_city")
        ))
        if member_count >= int(group.get("capacity") or 0):
            return jsonify({"success": False, "error": "This group is full"}), 409

        current = (
            supabase.table("group_join_requests")
            .select("*")
            .eq("group_id", group_id)
            .eq("customer_id", customer_id)
            .execute()
        )
        if current.data:
            status = current.data[0].get("status")
            if status in ("pending", "accepted"):
                return jsonify({"success": False, "error": f"Your request is already {status}"}), 409
            result = (
                supabase.table("group_join_requests")
                .update({"status": "pending"})
                .eq("id", current.data[0]["id"])
                .execute()
            )
        else:
            result = supabase.table("group_join_requests").insert({
                "group_id": group_id,
                "customer_id": customer_id,
                "customer_name": customer.get("name") or "",
                "customer_city": customer.get("city") or "",
                "status": "pending",
            }).execute()
        if not result.data:
            return jsonify({"success": False, "error": "Could not submit join request"}), 500
        return jsonify({"success": True, "request": result.data[0], "message": "Join request sent to the organizer"}), 201
    except Exception:
        current_app.logger.exception("Could not submit group join request")
        return jsonify({"success": False, "error": "Could not submit join request"}), 500


@group_trips_bp.route("/<group_id>/join-requests", methods=["GET"])
def list_group_join_requests(group_id):
    try:
        organizer_id = request.args.get("organizer_id")
        group_result = (
            supabase.table("group_trips")
            .select("organizer_id")
            .eq("id", group_id)
            .eq("country", "Pakistan")
            .execute()
        )
        if not group_result.data:
            return jsonify({"success": False, "error": "Group not found"}), 404
        if str(group_result.data[0].get("organizer_id")) != str(organizer_id):
            return jsonify({"success": False, "error": "Only the organizer can view join requests"}), 403
        result = (
            supabase.table("group_join_requests")
            .select("*")
            .eq("group_id", group_id)
            .eq("status", "pending")
            .order("created_at")
            .execute()
        )
        return jsonify({"success": True, "requests": result.data or []})
    except Exception:
        current_app.logger.exception("Could not load group join requests")
        return jsonify({"success": False, "error": "Could not load join requests"}), 500


@group_trips_bp.route("/<group_id>/join-requests/<request_id>/decision", methods=["POST"])
def decide_group_join_request(group_id, request_id):
    try:
        data = request.get_json(silent=True) or {}
        organizer_id = data.get("organizer_id")
        decision = data.get("decision")
        if decision not in ("accept", "reject"):
            return jsonify({"success": False, "error": "decision must be accept or reject"}), 400

        group_result = (
            supabase.table("group_trips")
            .select("*")
            .eq("id", group_id)
            .eq("country", "Pakistan")
            .execute()
        )
        if not group_result.data:
            return jsonify({"success": False, "error": "Group not found"}), 404
        group = group_result.data[0]
        if str(group.get("organizer_id")) != str(organizer_id):
            return jsonify({"success": False, "error": "Only the organizer can decide join requests"}), 403

        request_result = (
            supabase.table("group_join_requests")
            .select("*")
            .eq("id", request_id)
            .eq("group_id", group_id)
            .execute()
        )
        if not request_result.data or request_result.data[0].get("status") != "pending":
            return jsonify({"success": False, "error": "Pending join request not found"}), 404

        if decision == "accept":
            members = _group_members(group_id, group.get("organizer_name"), group.get("organizer_city"))
            if len(members) >= int(group.get("capacity") or 0):
                return jsonify({"success": False, "error": "This group is full"}), 409
        result = (
            supabase.table("group_join_requests")
            .update({"status": "accepted" if decision == "accept" else "rejected"})
            .eq("id", request_id)
            .execute()
        )
        return jsonify({"success": True, "request": result.data[0] if result.data else None})
    except Exception:
        current_app.logger.exception("Could not update group join request")
        return jsonify({"success": False, "error": "Could not update join request"}), 500


@group_trips_bp.route("/my/<user_id>", methods=["GET"])
def get_my_group_trips(user_id):
    try:
        owned_result = (
            supabase.table("group_trips")
            .select("*")
            .eq("organizer_id", user_id)
            .eq("country", "Pakistan")
            .order("created_at", desc=True)
            .execute()
        )
        owned_groups = []
        for group in (owned_result.data or []):
            serialized = _serialize_group(group)
            requests_result = (
                supabase.table("group_join_requests")
                .select("*")
                .eq("group_id", group["id"])
                .eq("status", "pending")
                .order("created_at")
                .execute()
            )
            serialized["pending_requests"] = requests_result.data or []
            owned_groups.append(serialized)

        requests_result = (
            supabase.table("group_join_requests")
            .select("*")
            .eq("customer_id", user_id)
            .order("created_at", desc=True)
            .execute()
        )
        my_requests = []
        for join_request in (requests_result.data or []):
            group_result = (
                supabase.table("group_trips")
                .select("*")
                .eq("id", join_request["group_id"])
                .eq("country", "Pakistan")
                .execute()
            )
            if group_result.data:
                my_requests.append({
                    **join_request,
                    "group": _serialize_group(group_result.data[0]),
                })
        return jsonify({
            "success": True,
            "groups": owned_groups,
            "join_requests": my_requests,
        })
    except Exception:
        current_app.logger.exception("Could not load user's group trips")
        return jsonify({"success": False, "error": "Could not load your group trips"}), 500
