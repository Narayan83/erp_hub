from __future__ import annotations

import json
import logging
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

if not getattr(sys, "frozen", False):
    _ROOT = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(_ROOT / "core"))

from erp_core.wia_scanner import (
    ScannerError,
    ScannerNotFound,
    ScannerUnavailable,
    list_scanners,
    scan_image,
)

AGENT_HOST = "127.0.0.1"
AGENT_PORT = 8765
MAX_REQUEST_BYTES = 4096
LOGGER = logging.getLogger("hospital-scanner-agent")


def _config_path() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    root = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    return root / "HospitalScannerAgent" / "config.json"


def _normalize_origin(value: str) -> str:
    parsed = urlsplit(value.strip())
    try:
        parsed.port
    except ValueError as exc:
        raise ValueError(f"ERP origin has an invalid port: {value}") from exc
    if (
        parsed.scheme.lower() not in {"http", "https"}
        or not parsed.netloc
        or parsed.username
        or parsed.password
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError(f"Enter an origin only, such as http://hospital-server:8030: {value}")
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"


def _save_origins(path: Path, origins: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"allowed_origins": origins}, indent=2) + "\n",
        encoding="utf-8",
    )


def load_allowed_origins(path: Path | None = None) -> frozenset[str]:
    config_path = path or _config_path()
    if not config_path.exists():
        print("First-time setup: enter the ERP address shown in the browser.")
        print("Example: http://192.168.1.50:8030")
        raw_origins = input("Allowed ERP origin(s), comma separated: ")
        origins = [
            _normalize_origin(value)
            for value in raw_origins.split(",")
            if value.strip()
        ]
        if not origins:
            raise RuntimeError("At least one ERP origin is required.")
        origins = list(dict.fromkeys(origins))
        _save_origins(config_path, origins)
        print(f"Saved scanner-agent settings to {config_path}")
    else:
        try:
            configuration = json.loads(config_path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Could not read scanner-agent settings at {config_path}: {exc}") from exc
        values = configuration.get("allowed_origins") if isinstance(configuration, dict) else None
        if not isinstance(values, list) or not values:
            raise RuntimeError(
                f"Add one or more exact ERP URLs to allowed_origins in {config_path}."
            )
        try:
            origins = [_normalize_origin(value) for value in values if isinstance(value, str)]
        except ValueError as exc:
            raise RuntimeError(f"Invalid origin in {config_path}: {exc}") from exc
        if not origins:
            raise RuntimeError(f"No valid ERP origins were found in {config_path}.")
    return frozenset(origins)


class ScannerAgentHandler(BaseHTTPRequestHandler):
    allowed_origins: frozenset[str] = frozenset()

    def _origin(self) -> str | None:
        origin = self.headers.get("Origin", "")
        host = self.headers.get("Host", "").lower()
        port = self.server.server_port
        if host not in {f"{AGENT_HOST}:{port}", f"localhost:{port}"}:
            return None
        if origin not in self.allowed_origins:
            return None
        return origin

    def _cors_headers(self, origin: str) -> None:
        self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Access-Control-Expose-Headers", "X-Scanned-File-Name, X-Scanned-Page-Count")
        self.send_header("Access-Control-Max-Age", "300")
        self.send_header("Vary", "Origin")

    def _send_json(self, status_code: int, payload: dict, origin: str | None) -> None:
        content = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        if origin:
            self._cors_headers(origin)
        self.end_headers()
        self.wfile.write(content)

    def _send_error(self, status_code: int, message: str, origin: str | None) -> None:
        self._send_json(status_code, {"detail": message}, origin)

    def _allowed_origin_or_reject(self) -> str | None:
        origin = self._origin()
        if origin:
            return origin
        self._send_error(403, "Request origin is not allowed by the local scanner agent.", None)
        return None

    def do_OPTIONS(self) -> None:
        origin = self._allowed_origin_or_reject()
        if not origin:
            return
        self.send_response(204)
        self._cors_headers(origin)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:
        origin = self._allowed_origin_or_reject()
        if not origin:
            return
        route = urlsplit(self.path).path
        if route == "/health":
            self._send_json(200, {"status": "ok"}, origin)
            return
        if route != "/scanners":
            self._send_error(404, "Route not found.", origin)
            return
        try:
            devices = [
                {"device_id": device.device_id, "name": device.name}
                for device in list_scanners()
            ]
            self._send_json(200, {"items": devices}, origin)
        except ScannerUnavailable as exc:
            self._send_error(503, str(exc), origin)
        except ScannerError as exc:
            self._send_error(503, str(exc), origin)
        except Exception:
            LOGGER.exception("Unexpected error while listing scanners")
            self._send_error(500, "Could not list scanners.", origin)

    def do_POST(self) -> None:
        origin = self._allowed_origin_or_reject()
        if not origin:
            return
        if urlsplit(self.path).path != "/scan":
            self._send_error(404, "Route not found.", origin)
            return
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_error(400, "Invalid Content-Length.", origin)
            return
        if content_length <= 0 or content_length > MAX_REQUEST_BYTES:
            self._send_error(413, "Invalid scanner request size.", origin)
            return
        try:
            request = json.loads(self.rfile.read(content_length))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_error(400, "Request must contain valid JSON.", origin)
            return
        scanner_id = request.get("scanner_id") if isinstance(request, dict) else None
        if not isinstance(scanner_id, str) or not scanner_id.strip():
            self._send_error(422, "A scanner_id is required.", origin)
            return
        try:
            scanned = scan_image(scanner_id)
        except ScannerNotFound as exc:
            self._send_error(404, str(exc), origin)
            return
        except ScannerUnavailable as exc:
            self._send_error(503, str(exc), origin)
            return
        except ScannerError as exc:
            self._send_error(502, str(exc), origin)
            return
        except Exception:
            LOGGER.exception("Unexpected error while scanning")
            self._send_error(500, "Scanner capture failed.", origin)
            return

        self.send_response(200)
        self.send_header("Content-Type", scanned.media_type)
        self.send_header("Content-Length", str(len(scanned.content)))
        self.send_header("X-Scanned-File-Name", scanned.filename)
        self.send_header("X-Scanned-Page-Count", str(scanned.page_count))
        self.send_header("Cache-Control", "no-store")
        self._cors_headers(origin)
        self.end_headers()
        self.wfile.write(scanned.content)

    def log_message(self, format_string: str, *args) -> None:
        LOGGER.info("%s - %s", self.address_string(), format_string % args)


def create_server(allowed_origins: frozenset[str], port: int = AGENT_PORT) -> ThreadingHTTPServer:
    handler = type(
        "ConfiguredScannerAgentHandler",
        (ScannerAgentHandler,),
        {"allowed_origins": allowed_origins},
    )
    server = ThreadingHTTPServer((AGENT_HOST, port), handler)
    server.daemon_threads = True
    return server


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    try:
        allowed_origins = load_allowed_origins()
        server = create_server(allowed_origins)
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"Scanner agent could not start: {exc}")
        return 1

    print(f"Hospital Scanner Agent listening at http://{AGENT_HOST}:{server.server_port}")
    print(f"Allowed ERP origins: {', '.join(sorted(allowed_origins))}")
    print("Keep this window running while scanning. Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Hospital Scanner Agent.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
