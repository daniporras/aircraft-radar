#!/usr/bin/env python3
"""Let another machine read a receiver that only answers inside the house network.

Run it on a machine that sees both networks. It serves one thing, /aircraft.json,
and only for reading. Listen on a private address (a VPN), never on a public one.

    RELAY_SOURCE   where the receiver is, for example http://receiver.lan:8080/data/aircraft.json
    RELAY_BIND     private address to listen on (default 127.0.0.1)
    RELAY_PORT     port (default 7121)
"""
import os
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Relay(BaseHTTPRequestHandler):
    timeout = 10

    def do_GET(self):
        if self.path != "/aircraft.json":
            return self.send_error(404)
        try:
            with urllib.request.urlopen(os.environ["RELAY_SOURCE"], timeout=2) as answer:
                body = answer.read(2_000_000)
        except OSError:
            return self.send_error(502)
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer((os.environ.get("RELAY_BIND", "127.0.0.1"), int(os.environ.get("RELAY_PORT", "7121"))), Relay).serve_forever()
