from flask import Blueprint, request, jsonify, session
from database import supabase
from datetime import datetime
import re

chat_bp = Blueprint('chat', __name__)

def _detect_fraud(message: str):
    """
    Returns (is_fraud, flags, warning).
    Server-side enforcement to prevent off-platform deals.
    """
    text = (message or "").lower()
    fraud_patterns = [
        (r"(\+92|03\d{2}[-\s]?\d{7})", "phone_number"),
        (r"(whatsapp|wa\.me|chat\.whatsapp)", "whatsapp_link"),
        (r"(jazzcash|easypaisa|bank transfer|account number|iban)", "payment_outside"),
        (r"(\d{16,19})", "card_number"),
        (r"(paypal|pay pal|send money|money transfer)", "external_payment"),
    ]

    flags = []
    for pattern, flag_type in fraud_patterns:
        if re.search(pattern, text):
            flags.append(flag_type)

    if not flags:
        return False, [], None

    warning = "⚠️ Please keep all communication and payments on RaahiBazar for your protection."
    if "phone_number" in flags:
        warning = "⚠️ Sharing phone numbers is not allowed. Please keep communication on RaahiBazar."
    elif "whatsapp_link" in flags:
        warning = "⚠️ WhatsApp links are not allowed. Please keep communication on RaahiBazar."
    elif "payment_outside" in flags or "external_payment" in flags:
        warning = "⚠️ External payments are not allowed. Pay safely through RaahiBazar escrow."
    elif "card_number" in flags:
        warning = "⚠️ Never share card numbers in chat. RaahiBazar will never ask for card details."

    return True, flags, warning

# ---- GET ALL CONVERSATIONS FOR A USER ----
@chat_bp.route('/conversations/<user_id>', methods=['GET'])
def get_conversations(user_id):
    try:
        result = supabase.table('messages')\
            .select('*')\
            .or_(f'sender_id.eq.{user_id},receiver_id.eq.{user_id}')\
            .order('created_at', desc=True)\
            .execute()
        messages = result.data or []
        # Group by conversation partner (messages are newest-first)
        convs = {}
        for msg in messages:
            partner_id = msg['receiver_id'] if msg['sender_id'] == user_id else msg['sender_id']
            if not partner_id:
                continue
            if partner_id not in convs:
                convs[partner_id] = {
                    'partner_id': partner_id,
                    'last_message': msg.get('message', ''),
                    'last_time': msg.get('created_at', ''),
                    'unread': 0,
                    'gig_id': msg.get('gig_id'),
                }
            if msg['receiver_id'] == user_id and not msg.get('is_read'):
                convs[partner_id]['unread'] += 1
        conv_list = list(convs.values())
        conv_list.sort(key=lambda x: x.get('last_time') or '', reverse=True)
        partner_ids = [c['partner_id'] for c in conv_list]
        if partner_ids:
            users_res = supabase.table('users').select('id,name,user_type').in_('id', partner_ids).execute()
            umap = {u['id']: u for u in (users_res.data or [])}
            for c in conv_list:
                u = umap.get(c['partner_id'])
                if u:
                    c['partner_name'] = u.get('name')
                    c['partner_type'] = u.get('user_type')
        return jsonify({'success': True, 'conversations': conv_list})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

# ---- GET MESSAGES BETWEEN TWO USERS ----
@chat_bp.route('/messages/<user1>/<user2>', methods=['GET'])
def get_messages(user1, user2):
    try:
        viewer_id = str(session.get('user_id') or '')
        partner_id = str(user2 if viewer_id == str(user1) else user1)
        result = supabase.table('messages')\
            .select('*')\
            .or_(f'and(sender_id.eq.{user1},receiver_id.eq.{user2}),and(sender_id.eq.{user2},receiver_id.eq.{user1})')\
            .order('created_at', desc=False)\
            .execute()
        # Mark as read
        supabase.table('messages')\
            .update({'is_read': True})\
            .eq('receiver_id', viewer_id)\
            .eq('sender_id', partner_id)\
            .execute()
        return jsonify({'success': True, 'messages': result.data or []})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

# ---- SEND MESSAGE ----
@chat_bp.route('/send', methods=['POST'])
def send_message():
    try:
        data = request.get_json() or {}
        required = ['sender_id', 'receiver_id', 'message']
        for field in required:
            if not data.get(field):
                return jsonify({'success': False, 'error': f'{field} is required'}), 400

        # Server-side fraud enforcement (do not allow sending)
        is_fraud, flags, warning = _detect_fraud(data.get("message", ""))
        if is_fraud:
            try:
                for flag_type in flags:
                    supabase.table("fraud_flags").insert({
                        "message_id": None,
                        "user_id": data.get("sender_id"),
                        "flag_type": flag_type,
                        "content": (data.get("message") or "")[:200],
                    }).execute()
            except Exception:
                pass
            return jsonify({
                "success": False,
                "error": warning,
                "is_fraud": True,
                "flags": flags,
                "allow_send": False
            }), 400

        msg = {
            'sender_id':   data['sender_id'],
            'receiver_id': data['receiver_id'],
            'message':     data['message'],
            'msg_type':    data.get('msg_type', 'text'),
            'booking_id':  data.get('booking_id'),
            'gig_id':      data.get('gig_id'),
            'offer_price': data.get('offer_price'),
            'offer_desc':  data.get('offer_desc'),
            'is_read':     False,
        }
        result = supabase.table('messages').insert(msg).execute()
        return jsonify({'success': True, 'message': result.data[0]}), 201
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

# ---- MARK AS READ ----
@chat_bp.route('/read/<user_id>/<partner_id>', methods=['POST'])
def mark_read(user_id, partner_id):
    try:
        supabase.table('messages')\
            .update({'is_read': True})\
            .eq('receiver_id', user_id)\
            .eq('sender_id', partner_id)\
            .execute()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

# ---- UNREAD COUNT ----
@chat_bp.route('/unread/<user_id>', methods=['GET'])
def unread_count(user_id):
    try:
        result = supabase.table('messages')\
            .select('id')\
            .eq('receiver_id', user_id)\
            .eq('is_read', False)\
            .execute()
        return jsonify({'success': True, 'unread': len(result.data or [])})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

# ---- DELETE MESSAGE ----
@chat_bp.route('/<message_id>', methods=['DELETE'])
def delete_message(message_id):
    try:
        message = supabase.table('messages').select('sender_id').eq('id', message_id).execute()
        if not message.data:
            return jsonify({'success': False, 'error': 'Message not found'}), 404
        if str(message.data[0].get('sender_id') or '') != str(session.get('user_id') or ''):
            return jsonify({'success': False, 'error': 'Only the sender can delete this message'}), 403
        supabase.table('messages').delete().eq('id', message_id).execute()
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500
