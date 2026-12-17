"""Windows WIA flatbed / MFP scanner support (Canon MF, HP, Brother, etc.).

Browsers cannot see WIA/TWAIN devices — only webcams. Scanning is done on the
server PC via Windows Image Acquisition, then the image is returned to the UI.
"""
from __future__ import annotations

import base64
import io
import logging
import sys
import tempfile
from pathlib import Path

from PIL import Image


logger = logging.getLogger(__name__)

# WIA formats
_WIA_BMP = "{B96B3CAB-0728-11D3-9D7B-0000F81EF32E}"
_WIA_JPEG = "{B96B3CAE-0728-11D3-9D7B-0000F81EF32E}"
_WIA_PNG = "{B96B3CAF-0728-11D3-9D7B-0000F81EF32E}"

# WIA device type: Scanner
_WIA_SCANNER = 1

# Intent: color + maximize quality (matches Canon "Color Scan" defaults)
_WIA_INTENT_COLOR = 0x00000001
_WIA_INTENT_MAX_QUALITY = 0x00020000
_WIA_INTENT = _WIA_INTENT_COLOR | _WIA_INTENT_MAX_QUALITY

# Properties
_WIA_DPS_DOCUMENT_HANDLING_SELECT = 3088
_WIA_DPS_DOCUMENT_HANDLING_CAPABILITIES = 3086
_WIA_FLATBED = 0x02
_WIA_FEEDER = 0x01
_WIA_IPS_CUR_INTENT = 6146
_WIA_IPS_XRES = 6147
_WIA_IPS_YRES = 6148
_WIA_IPA_DATATYPE = 4103
_WIA_DATA_COLOR = 3


def wia_available() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import win32com.client  # noqa: F401

        return True
    except ImportError:
        return False


def _dispatch(prog_id: str):
    import win32com.client

    return win32com.client.Dispatch(prog_id)


def list_scanners() -> list[dict]:
    """Return WIA scanners / MFPs installed on this Windows PC."""
    if not wia_available():
        return []
    try:
        mgr = _dispatch("WIA.DeviceManager")
    except Exception as exc:
        logger.warning("WIA DeviceManager failed: %s", exc)
        return []

    rows: list[dict] = []
    try:
        count = int(mgr.DeviceInfos.Count)
    except Exception:
        return []

    for i in range(1, count + 1):
        try:
            info = mgr.DeviceInfos(i)
            try:
                dtype = int(info.Type)
            except Exception:
                dtype = 0
            try:
                device_id = str(info.DeviceID)
            except Exception:
                device_id = f"wia-{i}"
            name = f"Scanner {i}"
            try:
                name = str(info.Properties("Name").Value)
            except Exception:
                pass
            name_l = name.lower()
            is_scanner = dtype == _WIA_SCANNER or any(
                k in name_l
                for k in (
                    "scan",
                    "mf",
                    "canon",
                    "hp ",
                    "epson",
                    "brother",
                    "fuji",
                    "imageclass",
                    "pixma",
                    "laserjet",
                )
            )
            if not is_scanner:
                continue
            rows.append(
                {
                    "id": device_id,
                    "name": name,
                    "type": dtype,
                    "source": "wia",
                }
            )
        except Exception as exc:
            logger.debug("Skip WIA device %s: %s", i, exc)

    seen: set[str] = set()
    uniq: list[dict] = []
    for r in rows:
        if r["id"] in seen:
            continue
        seen.add(r["id"])
        uniq.append(r)

    if not uniq:
        uniq.append(
            {
                "id": "",
                "name": "Windows Scan dialog - choose Canon MF / scanner",
                "type": _WIA_SCANNER,
                "source": "wia-dialog",
            }
        )
    return uniq


def _set_prop(obj, prop_id: int, value) -> None:
    try:
        obj.Properties(prop_id).Value = value
    except Exception:
        try:
            # Some drivers want string name access
            obj.Properties.Item(prop_id).Value = value
        except Exception:
            pass


def _configure_platen_color_300dpi(device, item) -> None:
    """Match Canon Color Scan defaults: Platen Glass, Color, 300 dpi."""
    # Prefer flatbed / platen over ADF feeder
    try:
        caps = int(device.Properties(_WIA_DPS_DOCUMENT_HANDLING_CAPABILITIES).Value)
    except Exception:
        caps = _WIA_FLATBED
    if caps & _WIA_FLATBED:
        _set_prop(device, _WIA_DPS_DOCUMENT_HANDLING_SELECT, _WIA_FLATBED)

    _set_prop(item, _WIA_IPS_CUR_INTENT, _WIA_INTENT_COLOR)
    _set_prop(item, _WIA_IPS_XRES, 300)
    _set_prop(item, _WIA_IPS_YRES, 300)
    _set_prop(item, _WIA_IPA_DATATYPE, _WIA_DATA_COLOR)


def _to_jpeg_bytes(raw: bytes) -> bytes:
    try:
        from PIL import Image
    except ImportError:
        return raw
    try:
        img = Image.open(io.BytesIO(raw))
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        out = io.BytesIO()
        img.save(out, format="JPEG", quality=90)
        return out.getvalue()
    except Exception:
        return raw


def _is_mostly_blank(raw: bytes) -> bool:
    """Detect empty-glass / white scans so we can ask the user to rescan."""
    try:
        from PIL import Image
        import statistics
    except ImportError:
        return len(raw) < 2500

    try:
        img = Image.open(io.BytesIO(raw)).convert("L")
        img.thumbnail((200, 200))
        pixels = list(img.getdata())
        if not pixels:
            return True
        # Real ID cards have some darker ink / photo even on white platen
        dark = sum(1 for p in pixels if p < 210)
        if dark / len(pixels) >= 0.015:
            return False
        mean = sum(pixels) / len(pixels)
        try:
            var = statistics.pvariance(pixels)
        except Exception:
            var = 0
        return mean >= 248 and var < 50
    except Exception:
        return len(raw) < 2500


def pictures_folder(configured: str | None = None) -> Path:
    raw = (configured or "").strip()
    if raw:
        p = Path(raw)
        try:
            p.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        return p
    return Path.home() / "Pictures"


def import_latest_scan(
    *,
    minutes: float = 30.0,
    min_bytes: int = 8_000,
    pictures_path: str | None = None,
) -> tuple[bytes, str]:
    """
    Import the newest JPEG/PNG from the lodge scan folder (and dated subfolders).
    Used when Canon Color Scan saves the real file there instead of via WIA.
    """
    import time

    roots = _scan_watch_roots(pictures_path)
    cutoff = time.time() - minutes * 60
    best: Path | None = None
    best_mtime = 0.0
    exts = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}
    for root in roots:
        try:
            for p in root.rglob("*"):
                if p.suffix.lower() not in exts or not p.is_file():
                    continue
                try:
                    st = p.stat()
                except OSError:
                    continue
                if st.st_size < min_bytes or st.st_mtime < cutoff:
                    continue
                if st.st_mtime >= best_mtime:
                    best = p
                    best_mtime = st.st_mtime
        except OSError:
            continue
    if best is None:
        folder = pictures_folder(pictures_path)
        raise RuntimeError(
            f"No recent scan found under {folder} (last {int(minutes)} min). "
            "Scan with Color Scan / MF Toolbox to that folder as JPEG, then click Import again. "
            "Set the folder in Lodge Settings → Scan / Pictures folder path."
        )
    raw = best.read_bytes()
    jpeg = _to_jpeg_bytes(raw)
    if _is_mostly_blank(jpeg):
        raise RuntimeError(
            f"Latest file looks blank: {best.name}. Scan again with ID on the glass, then Import."
        )
    return jpeg, str(best)


def open_pictures_folder(configured: str | None = None) -> str:
    folder = pictures_folder(configured)
    folder.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        try:
            import os

            os.startfile(str(folder))  # type: ignore[attr-defined]
        except Exception:
            pass
    return str(folder)


def _save_wia_image(image) -> bytes:
    """Persist WIA ImageFile to JPEG bytes.

    WIA SaveFile requires the destination path to NOT already exist
    (error: 'The file exists'). Never pre-create the temp file.
    """
    import gc
    import time
    import uuid as _uuid

    # BinaryData is often incomplete/blank for Canon — only trust larger payloads
    try:
        candidate = bytes(image.FileData.BinaryData)
        if len(candidate) >= 20_000 and not _is_mostly_blank(candidate):
            return _to_jpeg_bytes(candidate)
    except Exception:
        pass

    folder = Path(tempfile.gettempdir())
    path = folder / f"lodge_scan_{_uuid.uuid4().hex}.bmp"
    raw = b""

    try:
        try:
            image.SaveFile(str(path))
        except Exception as first_err:
            path.unlink(missing_ok=True)
            path = folder / f"lodge_scan_{_uuid.uuid4().hex}.jpg"
            try:
                image.SaveFile(str(path))
            except Exception as second_err:
                raise RuntimeError(
                    f"Could not save scan ({second_err or first_err}). Try Scan ID again."
                ) from second_err

        try:
            del image
        except Exception:
            pass
        gc.collect()
        time.sleep(0.08)

        last_err: Exception | None = None
        for _ in range(30):
            try:
                if path.is_file():
                    raw = path.read_bytes()
                    if raw:
                        break
            except OSError as exc:
                last_err = exc
                time.sleep(0.1)
        else:
            if last_err:
                raise RuntimeError(f"Could not read scan file: {last_err}") from last_err
            raise RuntimeError("Scan produced an empty image")

        jpeg = _to_jpeg_bytes(raw)
        if _is_mostly_blank(jpeg):
            raise RuntimeError(
                "Scan looks blank (white page). In Color Scan: set Source = Platen Glass, "
                "place the ID on the glass, then click Start — wait until scanning finishes."
            )
        return jpeg
    finally:
        for _ in range(25):
            try:
                path.unlink(missing_ok=True)
                break
            except OSError:
                time.sleep(0.08)


def _flatbed_item(device):
    """Prefer Platen Glass / Flatbed item (Canon MF often has feeder + flatbed)."""
    try:
        count = int(device.Items.Count)
    except Exception:
        return device.Items[1]
    for i in range(1, count + 1):
        item = device.Items[i]
        name = ""
        for key in ("Item Name", "Name", 4098, 4102):
            try:
                name = str(item.Properties(key).Value)
                if name:
                    break
            except Exception:
                continue
        nl = name.lower()
        if any(k in nl for k in ("flat", "platen", "glass", "bed")):
            logger.info("Using WIA item %s (%s)", i, name)
            return item
    return device.Items[1]


def _scan_watch_roots(pictures_path: str | None = None) -> list[Path]:
    primary = pictures_folder(pictures_path)
    home = Path.home()
    candidates = [
        primary,
        home / "Pictures",
        home / "Documents" / "Scanned Documents",
        home / "Documents",
        home / "Desktop",
    ]
    seen: set[str] = set()
    out: list[Path] = []
    for p in candidates:
        try:
            key = str(p.resolve()) if p.exists() else str(p)
        except OSError:
            key = str(p)
        if key in seen:
            continue
        if p.is_dir() or p == primary:
            seen.add(key)
            out.append(p)
    return out


def _snapshot_images(roots: list[Path]) -> dict[str, float]:
    out: dict[str, float] = {}
    exts = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}
    for root in roots:
        try:
            for p in root.rglob("*"):
                if p.suffix.lower() not in exts or not p.is_file():
                    continue
                try:
                    out[str(p.resolve())] = p.stat().st_mtime
                except OSError:
                    continue
        except OSError:
            continue
    return out


def _find_new_scan_file(
    snapshot: dict[str, float],
    roots: list[Path],
    *,
    started_at: float,
) -> Path | None:
    """Canon Color Scan often writes the real JPEG into Pictures while WIA returns blank."""
    exts = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}
    best: Path | None = None
    best_mtime = 0.0
    for root in roots:
        try:
            for p in root.rglob("*"):
                if p.suffix.lower() not in exts or not p.is_file():
                    continue
                try:
                    st = p.stat()
                except OSError:
                    continue
                if st.st_size < 8_000:
                    continue
                if st.st_mtime < started_at - 2:
                    continue
                key = str(p.resolve())
                prev = snapshot.get(key)
                if prev is not None and st.st_mtime <= prev + 0.05:
                    continue
                if st.st_mtime >= best_mtime:
                    best = p
                    best_mtime = st.st_mtime
        except OSError:
            continue
    return best


def _wait_for_canon_saved_image(
    snapshot: dict[str, float],
    roots: list[Path],
    *,
    started_at: float,
    seconds: float = 18.0,
) -> bytes | None:
    import time

    deadline = time.time() + seconds
    while time.time() < deadline:
        found = _find_new_scan_file(snapshot, roots, started_at=started_at)
        if found is not None:
            try:
                raw = found.read_bytes()
                jpeg = _to_jpeg_bytes(raw)
                if jpeg and not _is_mostly_blank(jpeg):
                    logger.info("Using Canon-saved scan file: %s", found)
                    return jpeg
            except OSError:
                pass
        time.sleep(0.35)
    return None


def _connect_device(device_id: str | None):
    mgr = _dispatch("WIA.DeviceManager")
    if device_id:
        for i in range(1, int(mgr.DeviceInfos.Count) + 1):
            info = mgr.DeviceInfos(i)
            try:
                if str(info.DeviceID) == device_id:
                    return info.Connect()
            except Exception:
                continue
    return None


def acquire_scan(
    device_id: str | None = None,
    *,
    use_ui: bool = True,
    pictures_path: str | None = None,
) -> bytes:
    """
    Acquire one page from a WIA scanner using the vendor UI (Canon Color Scan).

    Canon MF often returns a blank WIA image while saving the real scan under
    the lodge Pictures folder — we detect that file as a fallback.
    """
    import time

    if not wia_available():
        raise RuntimeError(
            "Windows scanner support requires pywin32. "
            "Install with: pip install pywin32"
        )
    if sys.platform != "win32":
        raise RuntimeError("WIA scanning is only available on Windows")

    device_id = (device_id or "").strip() or None
    dialog = _dispatch("WIA.CommonDialog")
    device = _connect_device(device_id)

    roots = _scan_watch_roots(pictures_path)
    snapshot = _snapshot_images(roots)
    started_at = time.time()

    if device is None:
        try:
            device = dialog.ShowSelectDevice(_WIA_SCANNER, True, False)
        except Exception as exc:
            logger.info("ShowSelectDevice skipped: %s", exc)
            device = None

    image = None

    if device is not None:
        try:
            item = _flatbed_item(device)
        except Exception as exc:
            raise RuntimeError(f"Scanner has no scan source: {exc}") from exc

        _configure_platen_color_300dpi(device, item)

        try:
            image = dialog.ShowTransfer(item, _WIA_BMP, True)
        except Exception as exc:
            logger.info("BMP ShowTransfer failed (%s); trying JPEG", exc)
            try:
                image = dialog.ShowTransfer(item, _WIA_JPEG, True)
            except Exception as exc2:
                logger.info("JPEG ShowTransfer failed (%s)", exc2)
                image = None

    if image is None:
        try:
            image = dialog.ShowAcquireImage(
                _WIA_SCANNER,
                _WIA_INTENT,
                0,
                _WIA_BMP,
                device is None,
                True,
                True,
            )
        except Exception:
            try:
                image = dialog.ShowAcquireImage(
                    _WIA_SCANNER,
                    _WIA_INTENT,
                    0,
                    _WIA_JPEG,
                    True,
                    True,
                    True,
                )
            except Exception as exc:
                saved = _wait_for_canon_saved_image(snapshot, roots, started_at=started_at, seconds=8)
                if saved:
                    return saved
                raise RuntimeError(
                    "Could not open Canon / Windows scan dialog. "
                    "In Color Scan use Platen Glass, Color, 300 dpi, then Start. "
                    f"Or use Upload scanned ID. ({exc})"
                ) from exc

    jpeg: bytes | None = None
    if image is not None:
        try:
            jpeg = _save_wia_image(image)
        except RuntimeError as exc:
            logger.info("WIA image not usable (%s); checking Pictures folder", exc)
            jpeg = None

    # Canon MF Color Scan typically writes the real JPEG under Pictures —
    # prefer that over a blank/weak WIA buffer.
    saved = _wait_for_canon_saved_image(snapshot, roots, started_at=started_at, seconds=25)
    if saved:
        return saved

    if jpeg and not _is_mostly_blank(jpeg):
        return jpeg

    try:
        latest, path = import_latest_scan(minutes=5, pictures_path=pictures_path)
        logger.info("Falling back to latest Pictures scan: %s", path)
        return latest
    except RuntimeError:
        pass

    pics = str(pictures_folder(pictures_path))
    raise RuntimeError(
        "Could not get a usable scan from the Canon driver. "
        f"1) In Color Scan use Platen Glass and Start until 100%. "
        f"2) Confirm it saved a JPEG under {pics}. "
        f"3) Click “Import from Pictures”, or Upload scanned ID. "
        f"Set folder in Lodge Settings if needed."
    )


def acquire_scan_data_url(
    device_id: str | None = None,
    *,
    pictures_path: str | None = None,
) -> str:
    raw = acquire_scan(device_id, pictures_path=pictures_path)
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"