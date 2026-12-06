import sys
import types
from io import BytesIO

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from modules.hospital.hms.api.deps import get_current_user
from modules.hospital.hms.api.v1.endpoints import patient_documents
from erp_core import wia_scanner as scanner


class FakeProperty:
    def __init__(self, value=None):
        self.Value = value


class FakeItem:
    def __init__(self):
        self.properties = {}

    def Properties(self, property_id):
        return self.properties.setdefault(property_id, FakeProperty())


class FakeImage:
    FormatID = scanner._WIA_FORMAT_JPEG

    def __init__(self, content):
        self.content = content

    def SaveFile(self, path):
        with open(path, "wb") as file:
            file.write(self.content)


def install_fake_wia(monkeypatch, image):
    item = FakeItem()

    class FakeItems:
        Count = 1

        def __getitem__(self, index):
            return item

    device = types.SimpleNamespace(Items=FakeItems())
    info = types.SimpleNamespace(
        Type=1,
        DeviceID="scanner-1",
        Properties=lambda name: FakeProperty("Test Scanner"),
        Connect=lambda: device,
    )
    manager = types.SimpleNamespace(DeviceInfos=[info])
    client = types.ModuleType("win32com.client")
    client.Dispatch = lambda name: (
        manager if name == "WIA.DeviceManager" else types.SimpleNamespace(
            ShowTransfer=lambda *_args: image
        )
    )
    win32com = types.ModuleType("win32com")
    win32com.__path__ = []
    win32com.client = client
    pythoncom = types.ModuleType("pythoncom")
    pythoncom.CoInitialize = lambda: None
    pythoncom.CoUninitialize = lambda: None
    monkeypatch.setattr(scanner.sys, "platform", "win32")
    monkeypatch.setitem(sys.modules, "pythoncom", pythoncom)
    monkeypatch.setitem(sys.modules, "win32com", win32com)
    monkeypatch.setitem(sys.modules, "win32com.client", client)
    return item


def make_jpeg():
    output = BytesIO()
    Image.new("RGB", (4, 4), "white").save(output, format="JPEG")
    return output.getvalue()


def test_list_scanners_discovers_wia_scanner(monkeypatch):
    install_fake_wia(monkeypatch, FakeImage(make_jpeg()))

    devices = scanner.list_scanners()

    assert [(device.device_id, device.name) for device in devices] == [
        ("scanner-1", "Test Scanner")
    ]


def test_scan_image_returns_pdf_for_selected_scanner(monkeypatch):
    item = install_fake_wia(monkeypatch, FakeImage(make_jpeg()))

    result = scanner.scan_image("scanner-1")

    assert result.filename.endswith(".pdf")
    assert result.media_type == "application/pdf"
    assert result.page_count == 1
    assert result.content.startswith(b"%PDF")
    assert item.Properties(scanner._WIA_IPS_XRES).Value == 200


def test_scanning_rejects_unknown_device(monkeypatch):
    install_fake_wia(monkeypatch, FakeImage(make_jpeg()))

    with pytest.raises(scanner.ScannerNotFound, match="Select it again"):
        scanner.scan_image("unknown")


def test_scanner_support_reports_non_windows_platform(monkeypatch):
    monkeypatch.setattr(scanner.sys, "platform", "linux")

    with pytest.raises(scanner.ScannerUnavailable, match="only on Windows"):
        scanner.list_scanners()


def test_scanner_api_lists_available_devices(monkeypatch):
    monkeypatch.setattr(
        patient_documents,
        "list_scanners",
        lambda: [scanner.ScannerDevice("scanner-1", "Test Scanner")],
    )
    app = FastAPI()
    app.include_router(patient_documents.router, prefix="/patient-documents")
    app.dependency_overrides[get_current_user] = lambda: None

    with TestClient(app) as client:
        response = client.get("/patient-documents/scanners")

    assert response.status_code == 200
    assert response.json() == [{"device_id": "scanner-1", "name": "Test Scanner"}]


def test_scanner_api_returns_captured_pdf(monkeypatch):
    scanned = scanner.ScannedImage(
        content=b"%PDF-test",
        filename="scan-test.pdf",
        media_type="application/pdf",
        page_count=1,
    )
    monkeypatch.setattr(patient_documents, "scan_image", lambda _scanner_id: scanned)
    app = FastAPI()
    app.include_router(patient_documents.router, prefix="/patient-documents")
    app.dependency_overrides[get_current_user] = lambda: None

    with TestClient(app) as client:
        response = client.post(
            "/patient-documents/scan",
            json={"scanner_id": "scanner-1"},
        )

    assert response.status_code == 200
    assert response.content == b"%PDF-test"
    assert response.headers["x-scanned-file-name"] == "scan-test.pdf"
