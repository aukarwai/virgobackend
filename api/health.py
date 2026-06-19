"""
GET /health — Quick health check
"""
from api._shared import load_models, send_json
from http.server import BaseHTTPRequestHandler

class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            m = load_models()
            send_json(self, {
                "status": "ok",
                "version": "7.5",
                "models_loaded": True,
                "features_trend": len(m["trend_cols"]),
                "features_mr": len(m["mr_cols"]),
            })
        except Exception as e:
            send_json(self, {"status": "error", "error": str(e)}, 500)

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.end_headers()
