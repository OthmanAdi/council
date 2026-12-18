"""Run one measured request through a loopback-only Ollama endpoint.

The two clients have different generation defaults. Preserve messages, pin the
same sampling settings, and record the request the server actually received.
"""
import contextlib
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.request import build_opener, ProxyHandler, Request


@contextlib.contextmanager
def meter(port, model, seed):
    calls = []
    opener = build_opener(ProxyHandler({}))

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            if self.path not in ("/api/show", "/v1/chat/completions"):
                return self.send_error(404)
            length = int(self.headers["Content-Length"])
            if not 0 < length < 256_000:
                return self.send_error(413)
            body = json.loads(self.rfile.read(length))
            if body.get("model", body.get("name")) != model:
                return self.send_error(400)
            chat = self.path == "/v1/chat/completions"
            if chat:
                body.update(temperature=0.7, max_tokens=1024, seed=seed, stream=False)
            req = Request(f"http://127.0.0.1:{port}" + self.path, json.dumps(body).encode(),
                          {"Content-Type": "application/json"})
            start = time.monotonic()
            with opener.open(req, timeout=220) as response:
                data = response.read()
            if chat:
                result = json.loads(data)
                calls.append({"payload": body, "usage": result["usage"],
                              "seconds": round(time.monotonic() - start, 3),
                              "finish": result["choices"][0]["finish_reason"]})
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        handler = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        handler.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", calls
        finally:
            server.shutdown()
            handler.join()
