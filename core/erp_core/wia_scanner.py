from __future__ import annotations

import sys
import tempfile
import uuid
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from PIL import Image


_WIA_FORMAT_BMP = "{B96B3CAB-0728-11D3-9D7B-0000F81EF32E}"
_WIA_FORMAT_JPEG = "{B96B3CAE-0728-11D3-9D7B-0000F81EF32E}"
_WIA_FORMAT_PNG = "{B96B3CAF-0728-11D3-9D7B-0000F81EF32E}"
_WIA_FORMAT_TIFF = "{B96B3CB1-0728-11D3-9D7B-0000F81EF32E}"

_WIA_IPS_CUR_INTENT = 6146
_WIA_IPS_XRES = 6147
_WIA_IPS_YRES = 6148
_MAX_SCAN_BYTES = 50 * 1024 * 1024


class ScannerError(RuntimeError):
    pass


class ScannerUnavailable(ScannerError):
    pass


class ScannerNotFound(ScannerError):
    pass


@dataclass(frozen=True)
class ScannerDevice:
    device_id: str
    name: str


@dataclass(frozen=True)
class ScannedImage:
    content: bytes
    filename: str
    media_type: str
    page_count: int


def _wia_modules():
    if sys.platform != "win32":
        raise ScannerUnavailable("Direct scanning is available only on Windows.")
    try:
        import pythoncom
        import win32com.client
    except ImportError as exc:
        raise ScannerUnavailable(
            f"Could not load pywin32 scanner support: {exc}. Restart the app after installing dependencies."
        ) from exc
    return pythoncom, win32com.client


def list_scanners() -> list[ScannerDevice]:
    pythoncom, client = _wia_modules()
    initialized = False
    try:
        pythoncom.CoInitialize()
        initialized = True
        manager = client.Dispatch("WIA.DeviceManager")
        devices = []
        for info in manager.DeviceInfos:
            if info.Type != 1:
                continue
            devices.append(
                ScannerDevice(
                    device_id=str(info.DeviceID),
                    name=str(info.Properties("Name").Value),
                )
            )
        return devices
    except ScannerError:
        raise
    except Exception as exc:
        raise ScannerError(f"Could not list Windows scanners: {exc}") from exc
    finally:
        if initialized:
            pythoncom.CoUninitialize()


def _set_property(item, property_id: int, value: int) -> None:
    try:
        item.Properties(property_id).Value = value
    except Exception:
        pass


def _extension_for_format(format_id: str) -> str:
    fmt = (format_id or "").upper()
    if "B96B3CAE" in fmt:
        return ".jpg"
    if "B96B3CAF" in fmt:
        return ".png"
    if "B96B3CB1" in fmt:
        return ".tif"
    return ".bmp"


def _image_to_pdf(content: bytes) -> bytes:
    try:
        with Image.open(BytesIO(content)) as image:
            image.load()
            output = BytesIO()
            image.convert("RGB").save(output, format="PDF", resolution=200.0)
            return output.getvalue()
    except Exception as exc:
        raise ScannerError(f"Could not convert the scanner image to PDF: {exc}") from exc


def _transfer_image(item, dialog):
    errors = []
    for image_format in (
        _WIA_FORMAT_JPEG,
        _WIA_FORMAT_BMP,
        _WIA_FORMAT_PNG,
        _WIA_FORMAT_TIFF,
        None,
    ):
        try:
            if dialog is not None and image_format is not None:
                return dialog.ShowTransfer(item, image_format, False)
            if image_format is not None:
                return item.Transfer(image_format)
            return item.Transfer()
        except Exception as exc:
            errors.append(str(exc))
    detail = "; ".join(errors[:3]) or "unknown error"
    raise ScannerError(f"Scanner transfer failed ({detail})")


def scan_image(device_id: str) -> ScannedImage:
    pythoncom, client = _wia_modules()
    initialized = False
    try:
        pythoncom.CoInitialize()
        initialized = True

        manager = client.Dispatch("WIA.DeviceManager")
        device_info = next(
            (
                info
                for info in manager.DeviceInfos
                if info.Type == 1 and str(info.DeviceID) == device_id
            ),
            None,
        )
        if device_info is None:
            raise ScannerNotFound("Selected scanner was not found. Select it again.")

        device = device_info.Connect()
        if device.Items.Count < 1:
            raise ScannerError("The selected scanner has no scan source.")

        item = device.Items[1]
        _set_property(item, _WIA_IPS_CUR_INTENT, 1)
        _set_property(item, _WIA_IPS_XRES, 200)
        _set_property(item, _WIA_IPS_YRES, 200)

        try:
            dialog = client.Dispatch("WIA.CommonDialog")
        except Exception:
            dialog = None

        image = _transfer_image(item, dialog)
        if image is None:
            raise ScannerError("Scan was cancelled or returned no image.")

        try:
            format_id = str(image.FormatID)
        except Exception:
            format_id = ""
        extension = _extension_for_format(format_id)
        image_filename = f"scan_{uuid.uuid4().hex}{extension}"

        with tempfile.TemporaryDirectory(prefix="hms_scan_") as temp_dir:
            output = Path(temp_dir) / image_filename
            image.SaveFile(str(output))
            if not output.is_file() or output.stat().st_size <= 0:
                raise ScannerError("Scanner returned an empty image.")
            image_content = output.read_bytes()
            if len(image_content) > _MAX_SCAN_BYTES:
                raise ScannerError("Scanner image exceeds 50 MB. Reduce the scan resolution.")
            content = _image_to_pdf(image_content)
        if len(content) > _MAX_SCAN_BYTES:
            raise ScannerError("Scanned PDF exceeds 50 MB. Reduce the scan resolution.")

        return ScannedImage(
            content=content,
            filename=f"{Path(image_filename).stem}.pdf",
            media_type="application/pdf",
            page_count=1,
        )
    except ScannerError:
        raise
    except Exception as exc:
        raise ScannerError(f"Scan failed: {exc}") from exc
    finally:
        if initialized:
            pythoncom.CoUninitialize()
