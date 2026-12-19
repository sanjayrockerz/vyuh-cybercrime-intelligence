import json, itertools
from http.server import BaseHTTPRequestHandler, HTTPServer
n = itertools.count(100)
class H(BaseHTTPRequestHandler):
    def _r(self):
        ln = int(self.headers.get("content-length", 0)); body = self.rfile.read(ln).decode() if ln else ""
        print("FAKE-TG", self.command, self.path.split("/")[-1], body[:200], flush=True)
        self.send_response(200); self.send_header("content-type", "application/json"); self.end_headers()
        self.wfile.write(json.dumps({"ok": True, "result": {"message_id": next(n), "username": "vyuh_demo_bot"}}).encode())
    do_GET = do_POST = _r
    def log_message(self, *a): pass
HTTPServer(("127.0.0.1", 8099), H).serve_forever()
