"""
GET /signal — Plain text signal for iOS Shortcuts
"""
from api._shared import get_signal, send_json
from http.server import BaseHTTPRequestHandler

class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            signals, price, raw = get_signal()

            if not signals:
                send_json(self, {
                    "text": f"STANDBY — No signal\nPrice: {price:.8f}\nT3 L:{raw['t3_l']} S:{raw['t3_s']}",
                    "signal": None,
                    "price": price,
                    "engine": "STANDBY"
                })
                return

            s = signals[0]
            tp = s["price"] + (s["target"] / 10_000_000) if s["side"] == "LONG" else s["price"] - (s["target"] / 10_000_000)
            sl = s["price"] - (s["sl"] / 10_000_000) if s["side"] == "LONG" else s["price"] + (s["sl"] / 10_000_000)

            text = (
                f"{s['engine']} {s['side']} {s['target']}PT\n"
                f"Conf: {s['confidence']:.0%}\n"
                f"Entry: {s['price']:.8f}\n"
                f"TP: {tp:.8f}\n"
                f"SL: {sl:.8f}"
            )

            send_json(self, {
                "text": text,
                "signal": s,
                "price": price,
                "engine": s["engine"],
                "raw": raw,
            })
        except Exception as e:
            send_json(self, {"error": str(e), "text": f"ERROR: {str(e)}"}, 500)

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.end_headers()
