"""A tiny HTTP API + search page, using only the standard library.

    GET /                      -> minimal HTML search form
    GET /search?q=python       -> JSON: [{title, url, score, snippet}, ...]
    GET /search?q=python&limit=5
    GET /health                -> JSON: {status, documents, terms}

Built on ``http.server.ThreadingHTTPServer`` so the project has zero
third-party dependencies. It is a demo server, not a production one
(no TLS, no auth, no rate limiting).
"""

import json
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .index import InvertedIndex

_HOME_PAGE = """<!doctype html>
<html><head><title>MiniSearch</title></head><body>
<h1>MiniSearch</h1>
<form action="/search" method="get">
  <input name="q" placeholder="Search the indexed documents" size="40">
  <button type="submit">Search</button>
</form>
<p>API: <code>GET /search?q=your+query</code> returns JSON.</p>
</body></html>"""


def make_handler(index: InvertedIndex):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 - name fixed by http.server
            parsed = urllib.parse.urlparse(self.path)
            params = urllib.parse.parse_qs(parsed.query)

            if parsed.path == "/":
                self._send(200, _HOME_PAGE, "text/html; charset=utf-8")
            elif parsed.path == "/health":
                self._send_json(200, {
                    "status": "ok",
                    "documents": index.num_docs,
                    "terms": len(index.postings),
                })
            elif parsed.path == "/search":
                query = params.get("q", [""])[0]
                try:
                    limit = max(1, min(50, int(params.get("limit", ["10"])[0])))
                except ValueError:
                    limit = 10
                results = index.search(query, limit=limit)
                self._send_json(200, {
                    "query": query,
                    "results": [
                        {
                            "title": r.document.title,
                            "url": r.document.url,
                            "score": round(r.score, 4),
                            "snippet": r.snippet,
                        }
                        for r in results
                    ],
                })
            else:
                self._send_json(404, {"error": "not found"})

        def _send(self, status: int, body: str, content_type: str):
            data = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _send_json(self, status: int, payload: dict):
            self._send(status, json.dumps(payload), "application/json")

        def log_message(self, format, *args):  # keep the console quiet
            pass

    return Handler


def serve(index: InvertedIndex, host: str = "127.0.0.1", port: int = 8000):
    server = ThreadingHTTPServer((host, port), make_handler(index))
    print(f"MiniSearch serving {index.num_docs} documents "
          f"at http://{host}:{port}/  (Ctrl-C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
