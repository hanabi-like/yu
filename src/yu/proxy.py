import argparse
import errno
import os
import select
import sys
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener


CODEX_BASE_URL = "https://chatgpt.com/backend-api/codex"
UPSTREAM_URL = f"{CODEX_BASE_URL}/responses"
HOP_HEADERS = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "proxy-connection", "te", "trailer", "transfer-encoding", "upgrade",
}


def forward_headers(headers):
    skip = HOP_HEADERS.copy()
    for value in headers.get_all("Connection", []):
        skip.update(token.strip().lower() for token in value.split(","))
    for name, value in headers.items():
        if name.lower() not in skip:
            yield name, value


class ReturnRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class ResponsesProxy(BaseHTTPRequestHandler):
    def do_GET(self):
        path, separator, query = self.path.partition("?")
        if path != "/v1/models":
            self.send_error(404)
            return
        self._forward(f"{CODEX_BASE_URL}/models" + separator + query)

    def do_POST(self):
        path, separator, query = self.path.partition("?")
        if path != "/v1/responses":
            self.send_error(404)
            return

        lengths = self.headers.get_all("Content-Length", [])
        if self.headers.get("Transfer-Encoding") or not lengths:
            self.send_error(411, "Send the request body with Content-Length")
            return
        if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdecimal():
            self.send_error(400, "Invalid Content-Length")
            return
        size = int(lengths[0])
        body = self.rfile.read(size)
        if len(body) != size:
            self.send_error(400, "Incomplete request body")
            return

        memory = getattr(self.server, "memory", None)
        if memory is not None:
            try:
                replacement = memory.prepare(body, self.headers.get("Content-Encoding", "").strip().lower())
            except (OSError, RuntimeError, ValueError, KeyError, TypeError) as error:
                self.log_error("Memory preparation failed: %s", error)
                self.send_error(502, "Memory preparation failed")
                return
            if replacement is not None:
                body = replacement
                del self.headers["Content-Encoding"]
                self.headers.replace_header("Content-Length", str(len(body)))

        self._forward(UPSTREAM_URL + separator + query, body)

    def _forward(self, url, body=None):
        headers = {k: v for k, v in forward_headers(self.headers) if k.lower() != "host"}
        if body is None:
            headers = {k: v for k, v in headers.items() if k.lower() != "content-length"}
        request = Request(url, data=body, headers=headers, method=self.command)
        try:
            upstream = build_opener(ReturnRedirect()).open(request, timeout=300)
        except HTTPError as error:
            upstream = error
        except (OSError, HTTPException):
            self.send_error(502, "Could not reach upstream")
            return

        with upstream:
            self.send_response_only(upstream.status)
            for name, value in forward_headers(upstream.headers):
                self.send_header(name, value)
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            try:
                while chunk := upstream.read1(65536):
                    self.wfile.write(chunk)
                    self.wfile.flush()
            except (OSError, HTTPException):
                return


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--session", action="store_true", help="Print the bound port and exit when stdin closes or receives a byte")
    args = parser.parse_args()
    try:
        server = ThreadingHTTPServer((args.bind, args.port), ResponsesProxy)
    except OSError as error:
        if not args.session or error.errno != errno.EADDRINUSE:
            raise
        server = ThreadingHTTPServer((args.bind, 0), ResponsesProxy)
    with server:
        if model_dir := os.getenv("YU_MODEL_DIR"):
            from .session_memory import SessionMemory

            state_home = Path(os.getenv("XDG_STATE_HOME") or Path.home() / ".local/state")
            server.memory = SessionMemory(model_dir, state_home / "yu")
        if args.session:
            print(server.server_port, flush=True)
            while True:
                ready, _, _ = select.select([sys.stdin, server], [], [])
                if sys.stdin in ready:
                    return
                server.handle_request()
        else:
            server.serve_forever()


if __name__ == "__main__":
    main()
