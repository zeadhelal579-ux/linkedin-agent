"""Serve only the compiled demo on loopback with HTML history fallback."""
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from functools import partial
import sys

class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if 'text/html' in self.headers.get('Accept','') and not Path(self.translate_path(self.path)).exists():
            self.path = '/index.html'
        super().do_GET()

if __name__ == '__main__':
    root = Path(sys.argv[2]).resolve()
    if not (root/'index.html').is_file():
        sys.exit('Build the demo first')
    with ThreadingHTTPServer(('127.0.0.1',int(sys.argv[1])),partial(Handler,directory=str(root))) as server:
        print(f'http://127.0.0.1:{server.server_port}/',flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
