import http.client
import json
import threading

import pytest

from apps.web_scanner_agent import main as agent
from erp_core import wia_scanner


def request(server, method, path, origin, payload=None, extra_headers=None):
    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
    headers = {"Origin": origin}
    headers.update(extra_headers or {})
    body = None
    if payload is not None:
        body = json.dumps(payload)
        headers["Content-Type"] = "application/json"
    connection.request(method, path, body=body, headers=headers)
    response = connection.getresponse()
    result = response.status, response.headers, response.read()
    connection.close()
    return result


def test_first_run_saves_validated_allowed_origins(monkeypatch, tmp_path):
    monkeypatch.setattr("builtins.input", lambda _prompt: "http://erp.example:8030, http://localhost:5173")
    config_path = tmp_path / "scanner-agent.json"

    origins = agent.load_allowed_origins(config_path)

    assert origins == frozenset({"http://erp.example:8030", "http://localhost:5173"})
    assert json.loads(config_path.read_text(encoding="utf-8")) == {
        "allowed_origins": ["http://erp.example:8030", "http://localhost:5173"]
    }


def test_first_run_rejects_non_origin_url(monkeypatch, tmp_path):
    monkeypatch.setattr("builtins.input", lambda _prompt: "http://erp.example:8030/scanning_patient_documents")

    with pytest.raises(ValueError, match="origin only"):
        agent.load_allowed_origins(tmp_path / "scanner-agent.json")

def test_first_run_rejects_invalid_port(monkeypatch, tmp_path):
    monkeypatch.setattr("builtins.input", lambda _prompt: "http://erp.example:70000")

    with pytest.raises(ValueError, match="invalid port"):
        agent.load_allowed_origins(tmp_path / "scanner-agent.json")


def test_existing_config_accepts_utf8_bom(tmp_path):
    config_path = tmp_path / "scanner-agent.json"
    config_path.write_text(
        "\ufeff" + json.dumps({"allowed_origins": ["http://erp.example:8030"]}),
        encoding="utf-8",
    )

    assert agent.load_allowed_origins(config_path) == frozenset({"http://erp.example:8030"})


def test_agent_scanner_routes_enforce_origin_and_return_pdf(monkeypatch):
    origin = "http://erp.example:8030"
    monkeypatch.setattr(
        agent,
        "list_scanners",
        lambda: [wia_scanner.ScannerDevice("scanner-1", "Test Scanner")],
    )
    monkeypatch.setattr(
        agent,
        "scan_image",
        lambda _device_id: wia_scanner.ScannedImage(
            content=b"%PDF-test",
            filename="scan-test.pdf",
            media_type="application/pdf",
            page_count=1,
        ),
    )
    server = agent.create_server(frozenset({origin}), port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status, headers, body = request(server, "GET", "/scanners", origin)
        assert status == 200
        assert headers["Access-Control-Allow-Origin"] == origin
        assert json.loads(body) == {
            "items": [{"device_id": "scanner-1", "name": "Test Scanner"}]
        }

        status, headers, _ = request(
            server,
            "OPTIONS",
            "/scan",
            origin,
            extra_headers={
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
                "Access-Control-Request-Private-Network": "true",
            },
        )
        assert status == 204
        assert headers["Access-Control-Allow-Private-Network"] == "true"

        status, headers, body = request(
            server,
            "POST",
            "/scan",
            origin,
            {"scanner_id": "scanner-1"},
        )
        assert status == 200
        assert headers["Content-Type"] == "application/pdf"
        assert headers["X-Scanned-File-Name"] == "scan-test.pdf"
        assert body == b"%PDF-test"

        status, headers, _ = request(server, "GET", "/scanners", "http://untrusted.example")
        assert status == 403
        assert "Access-Control-Allow-Origin" not in headers
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
