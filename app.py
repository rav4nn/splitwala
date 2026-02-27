import os
import requests
from flask import Flask, request, jsonify
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)

PHONE_NUMBER_ID = os.getenv("PHONE_NUMBER_ID")
ACCESS_TOKEN = os.getenv("ACCESS_TOKEN")
WEBHOOK_VERIFY_TOKEN = os.getenv("WEBHOOK_VERIFY_TOKEN")


# --- In-memory data store ---
members = set()        # phone numbers of all users
balances = {}          # balances[debtor][creditor] = amount owed


def add_member(phone):
    members.add(phone)
    if phone not in balances:
        balances[phone] = {}


# ----------------------------


@app.route("/")
def index():
    return "SplitWala bot is running!", 200


@app.route("/webhook", methods=["GET"])
def webhook_verify():
    mode = request.args.get("hub.mode")
    token = request.args.get("hub.verify_token")
    challenge = request.args.get("hub.challenge")

    if mode == "subscribe" and token == WEBHOOK_VERIFY_TOKEN:
        print("Webhook verified!")
        return challenge, 200
    else:
        return "Forbidden", 403


def send_message(to, body):
    url = f"https://graph.facebook.com/v19.0/{PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {ACCESS_TOKEN}",
        "Content-Type": "application/json"
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "text",
        "text": {"body": body}
    }
    response = requests.post(url, headers=headers, json=payload)
    print(f"Sent to {to}: {response.status_code}")


def handle_command(sender, text):
    lower = text.lower()

    if lower.startswith("/split"):
        parts = text.split()
        if len(parts) != 2 or not parts[1].replace(".", "", 1).isdigit():
            send_message(sender, "Usage: /split <amount>\nExample: /split 500")
            return
        if len(members) < 2:
            send_message(sender, "Not enough members yet. Others need to message the bot first.")
            return
        amount = float(parts[1])
        share = round(amount / len(members), 2)
        for member in members:
            if member == sender:
                continue
            balances[member][sender] = round(balances[member].get(sender, 0) + share, 2)
        send_message(sender, f"₹{amount:.2f} split among {len(members)} people.\nEach owes: ₹{share:.2f}")

    elif lower.startswith("/balances"):
        lines = []
        # What sender owes others
        for creditor, amount in balances[sender].items():
            if amount > 0:
                lines.append(f"You owe +{creditor[-4:]}: ₹{amount:.2f}")
        # What others owe sender
        for debtor in members:
            if debtor == sender:
                continue
            amount = balances[debtor].get(sender, 0)
            if amount > 0:
                lines.append(f"+{debtor[-4:]} owes you: ₹{amount:.2f}")
        if lines:
            send_message(sender, "💰 Balances:\n" + "\n".join(lines))
        else:
            send_message(sender, "All settled up! No pending balances.")

    elif lower.startswith("/settle"):
        owed_to = {}
        for creditor, amount in balances[sender].items():
            if amount > 0:
                owed_to[creditor] = amount
        if not owed_to:
            send_message(sender, "You have nothing to settle.")
            return
        for creditor in owed_to:
            balances[sender][creditor] = 0
        total = sum(owed_to.values())
        send_message(sender, f"✅ Settled! Cleared ₹{total:.2f} in debts.")

    else:
        send_message(sender, "Unknown command.\nAvailable commands:\n/split <amount>\n/balances\n/settle")


@app.route("/webhook", methods=["POST"])
def webhook_receive():
    data = request.get_json()

    try:
        messages = data["entry"][0]["changes"][0]["value"].get("messages")
        if messages:
            msg = messages[0]
            sender = msg["from"]
            text = msg["text"]["body"].strip()
            print(f"Message from {sender}: {text}")
            add_member(sender)
            handle_command(sender, text)
    except (KeyError, IndexError, TypeError):
        pass

    return jsonify({"status": "ok"}), 200


if __name__ == "__main__":
    print("Starting SplitWala...")
    print(f"PHONE_NUMBER_ID loaded: {'yes' if PHONE_NUMBER_ID else 'NO - check .env'}")
    print(f"ACCESS_TOKEN loaded:    {'yes' if ACCESS_TOKEN else 'NO - check .env'}")
    app.run(port=5000, debug=True)
