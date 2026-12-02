"""Sends SMS / WhatsApp alerts. Choose the provider in backend/.env:
   SMS_PROVIDER = fast2sms_quick | fast2sms_dlt | twilio      (left empty: picked automatically from the keys you filled in)
   WhatsApp works through Twilio only (the free sandbox is fine for testing).
   With no keys at all, messages are only SIMULATED (printed in the terminal, not sent)."""
import os, re
import requests
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
except ImportError:
    pass

def _reload_env():
    try:
        from dotenv import load_dotenv
        load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"), override=True)
    except Exception:
        pass

def norm(phone, cc=None):
    """Returns the number as +<country><digits>, or '' when it is not a valid mobile number."""
    d = re.sub(r"\D", "", str(phone or "")); cc = (cc or os.getenv("DEFAULT_COUNTRY_CODE", "+91")).lstrip("+")
    if len(d) == 10: d = cc + d
    elif len(d) == 11 and d.startswith("0"): d = cc + d[1:]
    return "+" + d if len(d) >= 11 else ""

def provider(channel="sms"):
    _reload_env()
    tw = bool(os.getenv("TWILIO_SID") and os.getenv("TWILIO_TOKEN"))
    tb = bool(os.getenv("TEXTBEE_API_KEY"))
    if channel == "whatsapp": return "twilio" if tw else "wa.me"
    p = os.getenv("SMS_PROVIDER", "").strip().lower()
    if p == "textbee":
        return "textbee" if tb else "simulate"
    if p in ("fast2sms_quick", "fast2sms_dlt"):
        return p if os.getenv("FAST2SMS_API_KEY") else "simulate"
    if p == "twilio":
        return "twilio" if tw else "simulate"
    return "textbee" if tb else "fast2sms_quick" if os.getenv("FAST2SMS_API_KEY") else "twilio" if tw else "simulate"

def deliver(phone, text, channel="sms", vars=None):
    """Returns {status: sent|failed|simulated, provider, ref, error}. 'sent' means the gateway accepted it."""
    _reload_env()
    to = norm(phone)
    if not to: return dict(status="failed", provider="-", ref="", error="Invalid phone number")
    p = provider(channel)
    try:
        if p == "simulate":
            print(f"[SIMULATED {channel.upper()} to {to}] {text}"); return dict(status="simulated", provider=p, ref="", error="No provider keys in .env")
        if p == "wa.me":
            clean_phone = re.sub(r"\D", "", to)
            return dict(status="sent", provider="wa.me", ref=f"wa:{clean_phone}", error="")
        if p == "textbee":
            payload = {"recipients": [to], "message": text}
            dev_id = os.getenv("TEXTBEE_DEVICE_ID", "").strip()
            if dev_id: payload["deviceId"] = dev_id
            sim_slot = os.getenv("TEXTBEE_SIM_SLOT", "").strip()
            if sim_slot != "":
                try: payload["simSlotIndex"] = int(sim_slot)
                except ValueError: pass
            r = requests.post("https://api.textbee.dev/api/v1/gateway/send-sms",
                              headers={"x-api-key": os.getenv("TEXTBEE_API_KEY", "").strip(), "Content-Type": "application/json"},
                              json=payload, timeout=25)
            j = r.json()
            ok = r.status_code in (200, 201) and ("data" in j or j.get("success", False))
            ref_id = str(j.get("data", {}).get("smsBatchId", j.get("data", ""))) if isinstance(j.get("data"), dict) else str(j.get("data", ""))
            err_msg = "" if ok else str(j.get("message", j.get("error", j)))[:200]
            return dict(status="sent" if ok else "failed", provider=p, ref=ref_id, error=err_msg)
        if p.startswith("fast2sms"):
            data = ({"route": "dlt", "sender_id": os.getenv("FAST2SMS_SENDER_ID", ""), "message": os.getenv("FAST2SMS_TEMPLATE_ID", ""), "variables_values": "|".join(vars or []), "numbers": to[-10:]}
                    if p == "fast2sms_dlt" else {"route": "q", "message": text, "numbers": to[-10:], "flash": "0"})
            j = requests.post("https://www.fast2sms.com/dev/bulkV2", headers={"authorization": os.getenv("FAST2SMS_API_KEY", "")}, data=data, timeout=20).json()
            ok = bool(j.get("return"))
            return dict(status="sent" if ok else "failed", provider=p, ref=str(j.get("request_id", "")), error="" if ok else str(j.get("message", j))[:200])
        from twilio.rest import Client
        cl = Client(os.getenv("TWILIO_SID"), os.getenv("TWILIO_TOKEN"))
        if channel == "whatsapp": m = cl.messages.create(from_="whatsapp:" + os.getenv("TWILIO_WHATSAPP_FROM", ""), to="whatsapp:" + to, body=text)
        elif os.getenv("TWILIO_MESSAGING_SERVICE_SID"): m = cl.messages.create(messaging_service_sid=os.getenv("TWILIO_MESSAGING_SERVICE_SID"), to=to, body=text)
        else: m = cl.messages.create(from_=os.getenv("TWILIO_SMS_FROM", ""), to=to, body=text)
        return dict(status="sent", provider=p, ref=m.sid, error="")
    except Exception as e:
        return dict(status="failed", provider=p, ref="", error=str(e)[:200])

def send(phone, text, channel="sms"):   # used by the dashboard's "Alert parents" button
    r = deliver(phone, text, channel); return r["status"] if r["status"] != "failed" else "failed: " + r["error"][:100]
