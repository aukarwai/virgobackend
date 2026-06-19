"""
GET /json — Full JSON signal for dashboard integration
"""
from api._shared import get_signal, send_json
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler

class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            signals, price, raw = get_signal()
            send_json(self, {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "price": price,
                "signals": signals,
                "raw_probabilities": raw,
            })
        except Exception as e:
            send_json(self, {"error": str(e)}, 500)

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.end_headers()
