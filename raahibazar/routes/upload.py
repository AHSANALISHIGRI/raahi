from flask import Blueprint, request, jsonify
from database import supabase
import base64
import uuid

from config import SUPABASE_URL

upload_bp = Blueprint("upload", __name__)

MAX_IMAGE_BYTES = 5 * 1024 * 1024
IMAGE_TYPES = (
    ("image/jpeg", ".jpg"),
    ("image/png", ".png"),
    ("image/webp", ".webp"),
)


def _decode_image(data):
    image_b64 = data.get("image")
    if not isinstance(image_b64, str) or not image_b64:
        raise ValueError("No image provided")
    if len(image_b64) > (MAX_IMAGE_BYTES * 4 // 3) + 2048:
        raise ValueError("Image must be 5 MB or smaller")
    if "," in image_b64:
        image_b64 = image_b64.split(",", 1)[1]
    try:
        image_bytes = base64.b64decode(image_b64, validate=True)
    except (ValueError, base64.binascii.Error) as exc:
        raise ValueError("Image data is not valid base64") from exc
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise ValueError("Image must be 5 MB or smaller")

    for content_type, extension in IMAGE_TYPES:
        if content_type == "image/jpeg" and image_bytes.startswith(b"\xff\xd8\xff"):
            return image_bytes, content_type, extension
        if content_type == "image/png" and image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
            return image_bytes, content_type, extension
        if content_type == "image/webp" and image_bytes.startswith(b"RIFF") and image_bytes[8:12] == b"WEBP":
            return image_bytes, content_type, extension
    raise ValueError("Only JPEG, PNG, and WebP images are supported")

@upload_bp.route("/image", methods=["POST"])
def upload_image():
    try:
        data      = request.get_json() or {}
        folder    = data.get("folder", "gigs")
        if folder not in {"gigs", "avatars"}:
            return jsonify({"success": False, "error": "Unsupported image folder"}), 400
        image_bytes, content_type, extension = _decode_image(data)
        path = f"{folder}/{uuid.uuid4()}{extension}"
        supabase.storage.from_("RaahiBazar-images").upload(
            path, image_bytes,
            {"content-type": content_type, "upsert": "false"}
        )
        url = f"{SUPABASE_URL}/storage/v1/object/public/RaahiBazar-images/{path}"
        return jsonify({"success": True, "url": url, "path": path})
    except ValueError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400
    except Exception as e:
        return jsonify({"success": False, "error": "Image upload failed"}), 500

@upload_bp.route("/avatar", methods=["POST"])
def upload_avatar():
    try:
        data      = request.get_json() or {}
        user_id   = data.get("user_id")
        if not user_id:
            return jsonify({"success": False, "error": "Missing data"}), 400
        image_bytes, content_type, extension = _decode_image(data)
        path = f"avatars/{uuid.uuid4()}{extension}"
        supabase.storage.from_("RaahiBazar-images").upload(
            path, image_bytes,
            {"content-type": content_type, "upsert": "false"}
        )
        url = f"{SUPABASE_URL}/storage/v1/object/public/RaahiBazar-images/{path}"
        supabase.table("users").update({"avatar_url": url}).eq("id", user_id).execute()
        return jsonify({"success": True, "url": url})
    except ValueError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400
    except Exception as e:
        return jsonify({"success": False, "error": "Avatar upload failed"}), 500
