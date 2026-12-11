
import os
import time
import json
import urllib.request
import urllib.parse
import html

TOKEN = os.getenv("BOT_TOKEN")
CHANNEL = os.getenv("CHANNEL_ID")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))

if not TOKEN or not CHANNEL:
    raise RuntimeError("BOT_TOKEN or CHANNEL_ID is missing")

API = f"https://api.telegram.org/bot{TOKEN}/"

offset = 0
awaiting = set()
warnings = {}
blocked = set()
users = set()


def api(method, data=None):
    payload = urllib.parse.urlencode(data or {}).encode()
    req = urllib.request.Request(API + method, data=payload)
    with urllib.request.urlopen(req, timeout=60) as r:
        result = json.loads(r.read())
    if not result.get("ok"):
        raise RuntimeError(result.get("description", "Telegram API error"))
    return result["result"]


def send(chat, text):
    api("sendMessage", {"chat_id": chat, "text": text})


def user_info(user):
    name = html.escape(
        " ".join(filter(None, [
            user.get("first_name"),
            user.get("last_name")
        ])) or "Unknown"
    )
    username = user.get("username")
    tag = "@" + html.escape(username) if username else "No username"
    uid = user["id"]
    return (
        f"👤 Name: {name}\n"
        f"🔗 Username: {tag}\n"
        f"🆔 ID: <code>{uid}</code>"
    )


def violation(chat, uid):
    warnings[uid] = warnings.get(uid, 0) + 1

    if warnings[uid] == 1:
        send(chat,
             "⚠️ Warning 1/2!\n"
             "Please use /feedback before sending content.")
    else:
        blocked.add(uid)
        awaiting.discard(uid)
        send(chat, "🚫 You have been blocked from this bot.")


def publish(message):
    user = message["from"]
    uid = user["id"]
    chat = message["chat"]["id"]
    info = user_info(user)
    caption = message.get("caption", "")
    caption = html.escape(caption[:700])

    header = "⭐ FOV CUSTOMER FEEDBACK\n\n"
    footer = f"\n\n{info}\n\n✅ FOV FEEDBACK"

    if message.get("text"):
        content = html.escape(message["text"][:2500])
        send_channel_text = header + content + footer
        api("sendMessage", {
            "chat_id": CHANNEL,
            "text": send_channel_text,
            "parse_mode": "HTML"
        })

    elif message.get("photo"):
        api("sendPhoto", {
            "chat_id": CHANNEL,
            "photo": message["photo"][-1]["file_id"],
            "caption": header + caption + footer,
            "parse_mode": "HTML"
        })

    elif message.get("video"):
        api("sendVideo", {
            "chat_id": CHANNEL,
            "video": message["video"]["file_id"],
            "caption": header + caption + footer,
            "parse_mode": "HTML"
        })

    else:
        return False

    return True


def handle(message):
    user = message.get("from", {})
    if not user or user.get("is_bot"):
        return

    uid = user["id"]
    chat = message["chat"]["id"]
    text = message.get("text", "")

    if uid == ADMIN_ID and text.startswith("/unblock "):
        try:
            target = int(text.split()[1])
            blocked.discard(target)
            warnings.pop(target, None)
            send(chat, f"✅ User {target} unblocked.")
        except (ValueError, IndexError):
            send(chat, "Usage: /unblock USER_ID")
        return

    if uid == ADMIN_ID and text == "/stats":
        send(chat, f"👥 Users seen: {len(users)}\n🚫 Blocked: {len(blocked)}")
        return

    users.add(uid)

    if uid in blocked:
        return

    if text == "/start":
        awaiting.discard(uid)
        send(chat,
             "🔥 Welcome to FOV FEEDBACK BOT!\n\n"
             "Send /feedback to submit your FOV Panel feedback.\n"
             "You can send text, photo or video.")
        return

    if text == "/feedback":
        awaiting.add(uid)
        send(chat,
             "📝 Send your FOV Panel feedback now.\n"
             "You can send text, photo or video.\n\n"
             "Send /cancel to cancel.")
        return

    if text == "/cancel":
        awaiting.discard(uid)
        send(chat, "❎ Feedback cancelled.")
        return

    if uid not in awaiting:
        violation(chat, uid)
        return

    if publish(message):
        awaiting.discard(uid)
        send(chat, "✅ Your feedback was posted successfully. Thank you!")
    else:
        send(chat, "Please send text, a photo or a video.")


print("FOV FEEDBACK BOT starting...")

while True:
    try:
        updates = api("getUpdates", {
            "offset": offset,
            "timeout": 50,
            "allowed_updates": json.dumps(["message"])
        })

        for update in updates:
            offset = update["update_id"] + 1
            if "message" in update:
                try:
                    handle(update["message"])
                except Exception as e:
                    print("Message error:", str(e))

    except Exception as e:
        print("Connection error:", str(e))
        time.sleep(5)
