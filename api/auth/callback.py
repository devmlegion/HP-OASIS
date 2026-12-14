"""OAuth callback endpoint for Vercel."""
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
import sys

root = str(Path(__file__).resolve().parents[2])
if root not in sys.path:
    sys.path.insert(0, root)

from discord_auth import (
    Config, AuthError, callback, cookie,
    SESSION_COOKIE, STATE_COOKIE,
)


class handler(BaseHTTPRequestHandler):
    def log_request(self, code="-", size="-"):
        self.log_message("OAuth callback HTTP %s", code)

    def do_GET(self):
        try:
            config = Config.load()
            params = {
                k: v[0] for k, v in
                parse_qs(urlsplit(self.path).query).items() if v
            }
            cookies = callback(
                config, params, self.headers.get("Cookie", "")
            )
            location = "/painel"
        except AuthError as error:
            location = "/?erro=" + (
                "indisponivel" if error.status == 503 else "acesso"
            )
            if error.retry_after is not None:
                location += "&aguarde=" + str(error.retry_after)
            cookies = (
                cookie(SESSION_COOKIE, "", 0),
                cookie(STATE_COOKIE, "", 0),
            )
        except Exception:
            location = "/?erro=indisponivel"
            cookies = (
                cookie(SESSION_COOKIE, "", 0),
                cookie(STATE_COOKIE, "", 0),
            )

        self.send_response(303)
        self.send_header("Location", location)
        self.send_header("Cache-Control", "no-store, private")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        for value in cookies:
            self.send_header("Set-Cookie", value)
        self.send_header("Content-Length", "0")
        self.end_headers()
