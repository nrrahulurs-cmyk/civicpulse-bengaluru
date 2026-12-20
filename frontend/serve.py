"""Serve the citizen and officer pages locally with browser security headers."""

from __future__ import annotations

import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

FRONTEND_DIR = Path(__file__).resolve().parent
PUBLIC_FOLDERS = ("css", "js", "pages", "vendor")


def security_headers(api_port: int) -> dict[str, str]:
    api = f"http://127.0.0.1:{api_port} http://localhost:{api_port}"
    return {
        "Content-Security-Policy": "; ".join(
            (
                "default-src 'none'",
                "script-src 'self'",
                # Pages still set layout with style attributes.
                "style-src 'self' 'unsafe-inline'",
                "font-src 'self'",
                f"img-src 'self' data: blob: {api}",
                f"media-src {api}",
                f"connect-src 'self' blob: {api} https://nominatim.openstreetmap.org",
                "base-uri 'none'",
                "form-action 'self'",
                "frame-ancestors 'none'",
            )
        ),
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "Permissions-Policy": "geolocation=(self), camera=(), microphone=()",
        "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
        "Pragma": "no-cache",
    }


class FrontendHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, headers_to_add: dict[str, str], **kwargs) -> None:
        self.headers_to_add = headers_to_add
        super().__init__(*args, directory=str(FRONTEND_DIR), **kwargs)

    def send_head(self):
        target = Path(self.translate_path(self.path)).resolve()
        allowed = target in (FRONTEND_DIR, FRONTEND_DIR / "index.html") or any(
            target.is_relative_to(FRONTEND_DIR / folder) for folder in PUBLIC_FOLDERS
        )
        if not allowed or (target.is_dir() and target != FRONTEND_DIR):
            self.send_error(404)
            return None
        return super().send_head()

    def end_headers(self) -> None:
        for name, value in self.headers_to_add.items():
            self.send_header(name, value)
        super().end_headers()


def build_server(host: str, port: int, api_port: int) -> ThreadingHTTPServer:
    handler = partial(FrontendHandler, headers_to_add=security_headers(api_port))
    return ThreadingHTTPServer((host, port), handler)


if __name__ == "__main__":
    build_server(sys.argv[1], int(sys.argv[2]), int(sys.argv[3])).serve_forever()
