"""Per-PC printer names stored in config/print.ini (this machine only).

Used by all products (hospital, GenERP, …). Printer choice is never shared via
the database — each workstation keeps its own print.ini.
"""

from __future__ import annotations

import configparser
import os
import re
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

_SECTION_PRINTERS = "printers"
_SECTION_FORMATS = "formats"
_SECTION_ORIENTATIONS = "orientations"
_SECTION_META = "meta"
_CHROME_LOCK = threading.Lock()

DEFAULT_BILL_FORMAT = "A4"


def normalize_bill_format(value: str | None) -> str:
    raw = (value or "").strip().upper()
    if not raw:
        return DEFAULT_BILL_FORMAT
    aliases = {
        "STANDARD": "A4",
        "NORMAL": "A4",
        "LETTER": "A4",
        "THERMAL": "THERMAL_80",
        "80MM": "THERMAL_80",
        "58MM": "THERMAL_58",
        "3INCH": "THERMAL_80",
        "4INCH": "THERMAL_80",
    }
    return aliases.get(raw, raw)


def _resolve_app_root() -> Path | None:
    for key in ("ERP_ROOT", "GENERP_ROOT"):
        explicit = os.environ.get(key, "").strip()
        if explicit:
            return Path(explicit)
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        if exe_dir.name.lower() == "backend":
            parent = exe_dir.parent
            if (parent / "config").is_dir() or (parent / "web").is_dir():
                return parent
        return exe_dir
    return None


class _IniParser(configparser.ConfigParser):
    def optionxform(self, optionstr: str) -> str:
        return optionstr


def _new_parser() -> _IniParser:
    return _IniParser()


def print_ini_path() -> Path:
    for key in ("ERP_PRINT_INI", "GENERP_PRINT_INI"):
        explicit = os.environ.get(key, "").strip()
        if explicit:
            return Path(explicit)
    root = _resolve_app_root()
    if root is not None:
        return root / "config" / "print.ini"
    # Dev: repo root / config / print.ini (erp_core/printing/local.py → parents[3])
    return Path(__file__).resolve().parents[3] / "config" / "print.ini"


def _default_ini_text() -> str:
    return "\n".join(
        [
            "; ERP — print settings for THIS PC only.",
            "; Printer names must match Windows Settings → Printers exactly.",
            "; Leave a printer blank to use the Windows default printer.",
            "; [formats] stores the bill layout for this PC (A4 / A5 / Thermal).",
            "; [orientations] stores Portrait / Landscape for this PC.",
            "",
            f"[{_SECTION_PRINTERS}]",
            "",
            f"[{_SECTION_FORMATS}]",
            "",
            f"[{_SECTION_ORIENTATIONS}]",
            "",
            f"[{_SECTION_META}]",
            "version = 1",
            "",
        ]
    )


def _write_ini(path: Path, parser: _IniParser) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        parser.write(handle)


def _read_or_create_parser(path: Path) -> _IniParser:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.is_file():
        path.write_text(_default_ini_text(), encoding="utf-8")
    parser = _new_parser()
    parser.read(path, encoding="utf-8")
    if _SECTION_PRINTERS not in parser:
        parser[_SECTION_PRINTERS] = {}
    if _SECTION_FORMATS not in parser:
        parser[_SECTION_FORMATS] = {}
    if _SECTION_ORIENTATIONS not in parser:
        parser[_SECTION_ORIENTATIONS] = {}
    if _SECTION_META not in parser:
        parser[_SECTION_META] = {"version": "1"}
    return parser


def sync_print_ini_codes(report_codes: list[str]) -> Path:
    path = print_ini_path()
    parser = _read_or_create_parser(path)
    section = parser[_SECTION_PRINTERS]
    existing_upper = {key.upper() for key in section}
    changed = False
    for raw in report_codes:
        code = (raw or "").strip().upper()
        if not code or code in existing_upper:
            continue
        section[code] = ""
        existing_upper.add(code)
        changed = True
    if changed:
        _write_ini(path, parser)
    return path


def _section_value(section: configparser.SectionProxy, code: str) -> str:
    if code in section:
        return str(section[code])
    upper = code.upper()
    for key, value in section.items():
        if key.upper() == upper:
            return str(value)
    return ""


def _has_section_key(section: configparser.SectionProxy, code: str) -> bool:
    upper = code.upper()
    return any(key.upper() == upper for key in section)


def get_report_printer(report_code: str) -> str | None:
    code = report_code.strip().upper()
    parser = _read_or_create_parser(print_ini_path())
    if _SECTION_PRINTERS not in parser:
        return None
    value = _section_value(parser[_SECTION_PRINTERS], code).strip()
    return value or None


BARCODE_LAYOUT_IDS = ("DOUBLE", "SINGLE", "MINI", "CUSTOM")


def get_barcode_layout_printers() -> dict[str, str | None]:
    """Per-sticker-size printers for this PC. Unset layouts fall back to BARCODE_LABEL."""
    fallback = get_report_printer("BARCODE_LABEL")
    parser = _read_or_create_parser(print_ini_path())
    section = parser[_SECTION_PRINTERS] if _SECTION_PRINTERS in parser else None
    out: dict[str, str | None] = {}
    for layout in BARCODE_LAYOUT_IDS:
        code = f"BARCODE_LABEL_{layout}"
        if section is not None and _has_section_key(section, code):
            value = _section_value(section, code).strip()
            out[layout] = value or None
        else:
            out[layout] = fallback
    return out


def _set_section_value(section: configparser.SectionProxy, code: str, value: str) -> None:
    target_key = code
    for key in list(section):
        if key.upper() == code:
            target_key = key
            break
    if target_key not in section and code not in section:
        section[code] = ""
        target_key = code
    section[target_key] = value


def get_report_format(report_code: str) -> str:
    code = report_code.strip().upper()
    parser = _read_or_create_parser(print_ini_path())
    if _SECTION_FORMATS not in parser:
        return DEFAULT_BILL_FORMAT
    value = _section_value(parser[_SECTION_FORMATS], code).strip()
    return normalize_bill_format(value) if value else DEFAULT_BILL_FORMAT


def set_report_format(report_code: str, bill_format: str | None) -> Path:
    code = report_code.strip().upper()
    path = print_ini_path()
    parser = _read_or_create_parser(path)
    if _SECTION_FORMATS not in parser:
        parser[_SECTION_FORMATS] = {}
    _set_section_value(parser[_SECTION_FORMATS], code, normalize_bill_format(bill_format))
    _write_ini(path, parser)
    return path


def set_report_printer(report_code: str, printer_name: str | None) -> Path:
    code = report_code.strip().upper()
    path = print_ini_path()
    parser = _read_or_create_parser(path)
    section = parser[_SECTION_PRINTERS]
    _set_section_value(section, code, (printer_name or "").strip())
    _write_ini(path, parser)
    return path


def _normalize_orientation(value: str | None) -> str:
    raw = (value or "").strip().upper()
    if raw in {"LANDSCAPE", "LANDSCAPE_LEFT", "LANDSCAPE_RIGHT"}:
        return "LANDSCAPE"
    return "PORTRAIT"


def get_report_orientation(report_code: str) -> str | None:
    code = report_code.strip().upper()
    parser = _read_or_create_parser(print_ini_path())
    if _SECTION_ORIENTATIONS not in parser:
        return None
    value = _section_value(parser[_SECTION_ORIENTATIONS], code).strip()
    return _normalize_orientation(value) if value else None


def set_report_orientation(report_code: str, orientation: str | None) -> Path:
    code = report_code.strip().upper()
    path = print_ini_path()
    parser = _read_or_create_parser(path)
    if _SECTION_ORIENTATIONS not in parser:
        parser[_SECTION_ORIENTATIONS] = {}
    _set_section_value(
        parser[_SECTION_ORIENTATIONS],
        code,
        _normalize_orientation(orientation) if orientation else "",
    )
    _write_ini(path, parser)
    return path


def migrate_db_printer(report_code: str, db_printer: str | None) -> None:
    if not db_printer:
        return
    if get_report_printer(report_code):
        return
    set_report_printer(report_code, db_printer)


def list_installed_printers() -> dict:
    """Windows printers on this machine. Empty list on other OS / if listing fails."""
    names: list[str] = []
    default_name: str | None = None
    if sys.platform == "win32":
        names, default_name = _windows_printers()
    printers = [{"name": n, "is_default": n == default_name} for n in names]
    return {"printers": printers, "default": default_name}


def _windows_printers() -> tuple[list[str], str | None]:
    try:
        import win32print  # type: ignore

        flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
        rows = win32print.EnumPrinters(flags)
        names = [row[2] for row in rows if row[2]]
        default = win32print.GetDefaultPrinter() or None
        return names, default
    except Exception:
        pass
    try:
        cmd = (
            "Get-CimInstance Win32_Printer | "
            "Select-Object Name, Default | ConvertTo-Json -Compress"
        )
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", cmd],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
        if result.returncode != 0 or not (result.stdout or "").strip():
            return [], None
        import json

        data = json.loads(result.stdout)
        if isinstance(data, dict):
            data = [data]
        names: list[str] = []
        default: str | None = None
        for row in data or []:
            name = str(row.get("Name") or "").strip()
            if not name:
                continue
            names.append(name)
            if row.get("Default") is True:
                default = name
        return names, default
    except Exception:
        return [], None


def _find_chromium() -> str | None:
    env = (
        os.environ.get("ERP_CHROME")
        or os.environ.get("ERP_EDGE")
        or os.environ.get("GENERP_CHROME")
        or os.environ.get("GENERP_EDGE")
    )
    if env and Path(env).is_file():
        return env
    roots = [
        os.environ.get("PROGRAMFILES", ""),
        os.environ.get("PROGRAMFILES(X86)", ""),
        os.environ.get("LOCALAPPDATA", ""),
    ]
    rels = [
        r"Microsoft\Edge\Application\msedge.exe",
        r"Google\Chrome\Application\chrome.exe",
    ]
    for root in roots:
        if not root:
            continue
        for rel in rels:
            candidate = Path(root) / rel
            if candidate.is_file():
                return str(candidate)
    return None


def _is_file_printer(name: str) -> bool:
    """Print to PDF / XPS: the app writes a slip-sized PDF instead of using A4."""
    n = (name or "").lower()
    return "print to pdf" in n or "xps document" in n or n.endswith(" to pdf")


def _resolve_printer_name(
    requested: str | None,
    names: list[str],
    default_name: str | None,
) -> str:
    """Use the selected printer. Never silently switch to the Windows default."""
    wanted = (requested or "").strip()
    if wanted:
        for name in names:
            if name == wanted:
                return name
        wanted_l = wanted.lower()
        for name in names:
            if name.lower() == wanted_l:
                return name
        if not names:
            return wanted
        raise RuntimeError(
            f'Printer not found: {wanted}. Pick a printer from the list and try again.'
        )
    printer = (default_name or "").strip()
    if not printer:
        for name in names:
            if name:
                printer = name
                break
    if not printer:
        raise RuntimeError("No printer is installed. Install a printer, then try again.")
    return printer


def _printer_uses_file_port(name: str) -> bool:
    """True when Windows would prompt for a filename (Print to PDF, XPS, FILE:)."""
    if sys.platform != "win32" or not (name or "").strip():
        return False
    try:
        import win32print  # type: ignore

        handle = win32print.OpenPrinter(name)
        try:
            info = win32print.GetPrinter(handle, 2)
        finally:
            win32print.ClosePrinter(handle)
        port = str(info.get("pPortName") or "").upper()
        return port in {"PORTPROMPT:", "FILE:", "XPS:"} or "PDF" in port
    except Exception:
        return False


def _should_save_pdf(name: str) -> bool:
    return _is_file_printer(name) or _printer_uses_file_port(name)


def _page_size_from_html(html: str) -> tuple[float | None, float | None]:
    text = html or ""
    attr_w = re.search(r"data-page-w=['\"]([\d.]+)['\"]", text, re.IGNORECASE)
    attr_h = re.search(r"data-page-h=['\"]([\d.]+)['\"]", text, re.IGNORECASE)
    match = re.search(
        r"@page\s*\{[^}]*size:\s*([\d.]+)\s*mm(?:\s+([\d.]+)\s*mm)?",
        text,
        re.IGNORECASE | re.DOTALL,
    )
    width = None
    height = None
    if attr_w:
        try:
            width = float(attr_w.group(1))
        except ValueError:
            width = None
    if attr_h:
        try:
            height = float(attr_h.group(1))
        except ValueError:
            height = None
    if match:
        if width is None:
            try:
                width = float(match.group(1))
            except ValueError:
                width = None
        if height is None and match.group(2):
            try:
                height = float(match.group(2))
            except ValueError:
                height = None
    return width, height


def _page_width_from_html(html: str) -> float | None:
    width, _height = _page_size_from_html(html)
    return width


def _is_barcode_html(html: str) -> bool:
    text = html or ""
    return 'data-generp-print="barcode"' in text or ('class="label"' in text and "@page" in text)


def _slip_width_mm(html: str, bill_format: str | None) -> float:
    page_w = _page_width_from_html(html or "")
    if page_w:
        return page_w
    raw = (bill_format or "").upper()
    if "58" in raw:
        return 58.0
    if "80" in raw or "THERMAL" in raw:
        return 80.0
    if "58mm" in (html or "") or "width: 58" in (html or ""):
        return 58.0
    if "thermal-slip" in (html or "") or "80mm" in (html or ""):
        return 80.0
    return 80.0 if "thermal-slip" in (html or "") else 210.0


def _screenshot_window_px(
    html: str, width_mm: float, height_mm: float | None = None
) -> tuple[int, int]:
    text = html or ""
    barcode = _is_barcode_html(text)
    page_w, page_h = _page_size_from_html(text)
    w_mm = page_w or width_mm
    h_mm = height_mm or page_h
    css_w = max(80 if barcode else 220, int(round(w_mm / 25.4 * 96)))
    if "thermal-slip" in text:
        return css_w, 1600
    if barcode and h_mm and h_mm > 0:
        css_h = max(1, int(round(h_mm / 25.4 * 96)))
        return css_w, css_h
    if 'class="label"' in text or 'class="row"' in text:
        rows = max(1, text.count('class="row"'))
        label_h = page_h or 25.4
        extra = 2 if barcode else 8
        total_h_mm = rows * label_h + extra
        css_h = max(120, min(12000, int(round(total_h_mm / 25.4 * 96)) + (8 if barcode else 80)))
        return css_w, css_h
    if h_mm and h_mm > 0:
        css_h = max(1, int(round(h_mm / 25.4 * 96)))
        return css_w, min(css_h, 4000)
    return css_w, 1600


def jpeg_slip_pdf(jpeg: bytes, width_px: int, height_px: int, width_mm: float) -> bytes:
    """Embed a JPEG on a page whose width is the slip (e.g. 80mm), height follows content."""
    w_px = max(1, int(width_px))
    h_px = max(1, int(height_px))
    w_pt = float(width_mm) / 25.4 * 72.0
    h_pt = (h_px / w_px) * w_pt
    content = f"q\n{w_pt:.2f} 0 0 {h_pt:.2f} 0 0 cm\n/Im0 Do\nQ\n".encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {w_pt:.2f} {h_pt:.2f}] "
            f"/Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>"
        ).encode("ascii"),
        (
            f"<< /Type /XObject /Subtype /Image /Width {w_px} /Height {h_px} "
            f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode "
            f"/Length {len(jpeg)} >>\nstream\n"
        ).encode("ascii")
        + jpeg
        + b"\nendstream",
        f"<< /Length {len(content)} >>\nstream\n".encode("ascii") + content + b"endstream",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{index} 0 obj\n".encode("ascii"))
        out.extend(body)
        out.extend(b"\nendobj\n")
    xref_at = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        out.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    out.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_at}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(out)


def _pdf_filename(html: str) -> str:
    match = re.search(r"<title>([^<]+)</title>", html or "", re.IGNORECASE)
    raw = (match.group(1) if match else "bill").strip() or "bill"
    safe = re.sub(r"[^\w.\-]+", "_", raw).strip("._")[:60] or "bill"
    return f"{safe}.pdf"


def _downloads_dir() -> Path:
    home = Path.home()
    for candidate in (home / "Downloads", Path(os.environ.get("USERPROFILE") or home) / "Downloads"):
        if candidate.is_dir():
            return candidate
    return Path(tempfile.gettempdir())


def _unique_path(folder: Path, name: str) -> Path:
    dest = folder / name
    if not dest.exists():
        return dest
    stem, suffix = dest.stem, dest.suffix
    for i in range(2, 50):
        alt = folder / f"{stem}_{i}{suffix}"
        if not alt.exists():
            return alt
    return folder / f"{stem}_{os.getpid()}{suffix}"


_CROP_PS = r"""
param($PngPath, $OutPng, $OutJpg, $DimsPath)
Add-Type -AssemblyName System.Drawing
$img = [System.Drawing.Bitmap]::FromFile($PngPath)
$rect = New-Object System.Drawing.Rectangle 0, 0, $img.Width, $img.Height
$data = $img.LockBits($rect, [System.Drawing.Imaging.ImageLockMode]::ReadOnly, [System.Drawing.Imaging.PixelFormat]::Format24bppRgb)
$stride = $data.Stride
$len = $stride * $img.Height
$bytes = New-Object byte[] $len
[System.Runtime.InteropServices.Marshal]::Copy($data.Scan0, $bytes, 0, $len)
$img.UnlockBits($data)
$minX = $img.Width; $maxX = 0; $minY = $img.Height; $maxY = 0
$found = $false
$w = $img.Width; $h = $img.Height
for ($y = 0; $y -lt $h; $y += 2) {
  $row = $y * $stride
  for ($x = 0; $x -lt $w; $x += 2) {
    $i = $row + $x * 3
    if ($bytes[$i] -lt 248 -or $bytes[$i+1] -lt 248 -or $bytes[$i+2] -lt 248) {
      $found = $true
      if ($x -lt $minX) { $minX = $x }
      if ($x -gt $maxX) { $maxX = $x }
      if ($y -lt $minY) { $minY = $y }
      if ($y -gt $maxY) { $maxY = $y }
    }
  }
}
if (-not $found) {
  $minX = 0; $minY = 0; $maxX = $w - 1; $maxY = $h - 1
}
$pad = 6
$x0 = [Math]::Max(0, $minX - $pad)
$y0 = [Math]::Max(0, $minY - $pad)
$x1 = [Math]::Min($w - 1, $maxX + $pad)
$y1 = [Math]::Min($h - 1, $maxY + $pad)
$cropRect = New-Object System.Drawing.Rectangle $x0, $y0, ($x1 - $x0 + 1), ($y1 - $y0 + 1)
$crop = $img.Clone($cropRect, $img.PixelFormat)
$img.Dispose()
$crop.Save($OutPng, [System.Drawing.Imaging.ImageFormat]::Png)
$rgb = New-Object System.Drawing.Bitmap $crop.Width, $crop.Height
$g = [System.Drawing.Graphics]::FromImage($rgb)
$g.Clear([System.Drawing.Color]::White)
$g.DrawImage($crop, 0, 0)
$g.Dispose()
$rgb.Save($OutJpg, [System.Drawing.Imaging.ImageFormat]::Jpeg)
"$($crop.Width) $($crop.Height)" | Set-Content -Path $DimsPath -Encoding ASCII
$rgb.Dispose()
$crop.Dispose()
"""


_NOCROP_PS = r"""
param($PngPath, $OutPng, $OutJpg, $DimsPath)
Add-Type -AssemblyName System.Drawing
$img = [System.Drawing.Bitmap]::FromFile($PngPath)
$img.Save($OutPng, [System.Drawing.Imaging.ImageFormat]::Png)
$rgb = New-Object System.Drawing.Bitmap $img.Width, $img.Height
$g = [System.Drawing.Graphics]::FromImage($rgb)
$g.Clear([System.Drawing.Color]::White)
$g.DrawImage($img, 0, 0)
$g.Dispose()
$rgb.Save($OutJpg, [System.Drawing.Imaging.ImageFormat]::Jpeg)
"$($img.Width) $($img.Height)" | Set-Content -Path $DimsPath -Encoding ASCII
$rgb.Dispose()
$img.Dispose()
"""


_PRINT_PS = r"""
param($PrinterFile, $PngPath, $WidthMm, $HeightMm, $Copies, $Landscape, $PaperW, $PaperH, $DrawTop)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$Printer = (Get-Content -LiteralPath $PrinterFile -Raw -Encoding UTF8).Trim()
if (-not $Printer) { throw "Printer name is required" }
$crop = [System.Drawing.Bitmap]::FromFile($PngPath)
$settings = New-Object System.Drawing.Printing.PrinterSettings
$settings.PrinterName = $Printer
if (-not $settings.IsValid) { throw "Printer is not valid: $Printer" }
$settings.Copies = [int16]$Copies
$doc = New-Object System.Drawing.Printing.PrintDocument
$doc.DocumentName = "ERP Bill"
$doc.PrinterSettings = $settings
$doc.DefaultPageSettings = $settings.DefaultPageSettings.Clone()
$doc.DefaultPageSettings.Margins = New-Object System.Drawing.Printing.Margins 0, 0, 0, 0
$doc.PrintController = New-Object System.Drawing.Printing.StandardPrintController
$w = [int][Math]::Round($WidthMm / 25.4 * 100)
$hMm = 0
try { $hMm = [double]$HeightMm } catch { $hMm = 0 }
if ($hMm -gt 0) {
  $h = [int][Math]::Round($hMm / 25.4 * 100)
} else {
  $h = [int][Math]::Max(80, ($crop.Height / [double]$crop.Width) * $w)
}
# The preview image is already the final page. $PaperW/$PaperH is the driver
# sheet chosen for it. Windows stores paper portrait (short side as width).
# A wide preview such as 210 x 148 uses that portrait sheet with Landscape on,
# so the printed page stays 210 mm wide and 148 mm tall.
function Find-PaperBySize($printerSettings, $wantW, $wantH) {
  foreach ($paper in $printerSettings.PaperSizes) {
    if ([Math]::Abs([int]$paper.Width - $wantW) -le 8 -and [Math]::Abs([int]$paper.Height - $wantH) -le 8) {
      return $paper
    }
  }
  return $null
}
function Register-PreviewForm($printerName, $widthMm, $heightMm) {
  if (-not ("ErpPreviewForm" -as [type])) {
    Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public class ErpPreviewForm {
  [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
  public class PrinterDefaults {
    public IntPtr pDatatype = IntPtr.Zero;
    public IntPtr pDevMode = IntPtr.Zero;
    public int DesiredAccess;
  }
  [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
  public struct FormInfo1 {
    public uint Flags;
    [MarshalAs(UnmanagedType.LPWStr)]
    public string Name;
    public int Width;
    public int Height;
    public int Left;
    public int Top;
    public int Right;
    public int Bottom;
  }
  [DllImport("winspool.drv", CharSet = CharSet.Unicode, SetLastError = true)]
  public static extern bool OpenPrinter(string name, out IntPtr handle, PrinterDefaults defaults);
  [DllImport("winspool.drv", SetLastError = true)]
  public static extern bool ClosePrinter(IntPtr handle);
  [DllImport("winspool.drv", CharSet = CharSet.Unicode, SetLastError = true)]
  public static extern bool AddForm(IntPtr handle, int level, ref FormInfo1 form);

  public static bool AddPreviewForm(string printer, string formName, int widthUm, int heightUm) {
    if (TryAdd(printer, formName, widthUm, heightUm, 4)) return true;
    return TryAdd(printer, formName, widthUm, heightUm, 8);
  }

  static bool TryAdd(string printer, string formName, int widthUm, int heightUm, int access) {
    PrinterDefaults defaults = new PrinterDefaults();
    defaults.DesiredAccess = access;
    IntPtr handle;
    if (!OpenPrinter(printer, out handle, defaults)) return false;
    try {
      FormInfo1 form = new FormInfo1();
      form.Flags = 2;
      form.Name = formName;
      form.Width = widthUm;
      form.Height = heightUm;
      form.Left = 0;
      form.Top = 0;
      form.Right = widthUm;
      form.Bottom = heightUm;
      return AddForm(handle, 1, ref form);
    } finally {
      ClosePrinter(handle);
    }
  }
}
"@
  }
  $formName = "ERP {0}x{1}" -f ([int][Math]::Round([double]$widthMm * 10)), ([int][Math]::Round([double]$heightMm * 10))
  $sizeW = [int][Math]::Round([double]$widthMm * 1000)
  $sizeH = [int][Math]::Round([double]$heightMm * 1000)
  [void][ErpPreviewForm]::AddPreviewForm($printerName, $formName, $sizeW, $sizeH)
}
$useLandscape = ($Landscape -eq '1' -or $Landscape -eq 'true')
$formWmm = [double]$WidthMm
$formHmm = $hMm
$wantPaperW = $w
$wantPaperH = $h
if ($useLandscape -and $hMm -gt 0) {
  $formWmm = $hMm
  $formHmm = [double]$WidthMm
  $wantPaperW = $h
  $wantPaperH = $w
}
$targetW = 0
$targetH = 0
try { $targetW = [int]$PaperW } catch { $targetW = 0 }
try { $targetH = [int]$PaperH } catch { $targetH = 0 }
$matchedPaper = $null
if ($targetW -gt 0 -and $targetH -gt 0) {
  $matchedPaper = Find-PaperBySize $settings $targetW $targetH
}
if ($null -eq $matchedPaper -and $hMm -gt 0) {
  try { Register-PreviewForm $Printer $formWmm $formHmm } catch { }
  $settings = New-Object System.Drawing.Printing.PrinterSettings
  $settings.PrinterName = $Printer
  if (-not $settings.IsValid) { throw "Printer is not valid: $Printer" }
  $settings.Copies = [int16]$Copies
  $doc.PrinterSettings = $settings
  $doc.DefaultPageSettings = $settings.DefaultPageSettings.Clone()
  $doc.DefaultPageSettings.Margins = New-Object System.Drawing.Printing.Margins 0, 0, 0, 0
  $matchedPaper = Find-PaperBySize $settings $wantPaperW $wantPaperH
}
$doc.DefaultPageSettings.Landscape = $false
if ($null -ne $matchedPaper) {
  $doc.DefaultPageSettings.PaperSize = $matchedPaper
} else {
  $doc.DefaultPageSettings.PaperSize = New-Object System.Drawing.Printing.PaperSize "ERP Preview", $wantPaperW, $wantPaperH
}
$doc.DefaultPageSettings.Landscape = $useLandscape
$script:pw = $w
$script:ph = $h
$script:drawTop = 0
if ($DrawTop -eq '1' -or $DrawTop -eq 'true') { $script:drawTop = 1 }
$active = [string]$doc.PrinterSettings.PrinterName
if ($active -ne $Printer) {
  throw "Windows would print to '$active' instead of '$Printer'"
}
$script:bmp = $crop
$doc.add_PrintPage({
  param($sender, $e)
  $page = $e.PageBounds
  $sameWidth = [Math]::Abs($page.Width - $script:pw) -le 24
  if ($script:drawTop -eq 1 -and $sameWidth) {
    $drawW = $page.Width
    $drawH = [int][Math]::Round($script:ph * $page.Width / [double]$script:pw)
    $rect = New-Object System.Drawing.Rectangle $page.X, $page.Y, $drawW, $drawH
    $e.Graphics.DrawImage($script:bmp, $rect)
  } else {
    $e.Graphics.DrawImage($script:bmp, $page)
  }
  $e.HasMorePages = $false
})
$doc.Print()
$crop.Dispose()
"""


def _png_size(path: Path) -> tuple[int, int]:
    with path.open("rb") as handle:
        if handle.read(8) != b"\x89PNG\r\n\x1a\n":
            raise RuntimeError("Invalid print image")
        handle.read(4)
        if handle.read(4) != b"IHDR":
            raise RuntimeError("Invalid print image")
        width = int.from_bytes(handle.read(4), "big")
        height = int.from_bytes(handle.read(4), "big")
        if width < 1 or height < 1:
            raise RuntimeError("Invalid print image")
        return width, height


def _subprocess_flags() -> int:
    if sys.platform == "win32" and hasattr(subprocess, "CREATE_NO_WINDOW"):
        return int(subprocess.CREATE_NO_WINDOW)
    return 0


def _chrome_profile_dir() -> Path:
    """Legacy shared profile path (kept for compatibility). Prefer a per-job profile."""
    folder = Path(tempfile.gettempdir()) / "erp-chrome-profile"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _chrome_path_arg(path: Path) -> str:
    """Chromium on Windows accepts forward-slash absolute paths most reliably."""
    return str(path.resolve()).replace("\\", "/")


def _read_log(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def _pdf_settled(path: Path) -> bool:
    """True when a PDF is present and Chromium has finished writing it."""
    import time

    try:
        if not path.is_file():
            return False
        size = path.stat().st_size
        if size < 200:
            return False
        with path.open("rb") as handle:
            if handle.read(5) != b"%PDF-":
                return False
    except OSError:
        return False
    time.sleep(0.25)
    try:
        return path.is_file() and path.stat().st_size == size
    except OSError:
        return False


def _stop_browser(proc: subprocess.Popen) -> None:
    try:
        if proc.poll() is None:
            proc.kill()
    except OSError:
        pass
    if sys.platform != "win32":
        return
    try:
        subprocess.run(
            ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=_subprocess_flags(),
            check=False,
            timeout=8,
        )
    except (OSError, subprocess.TimeoutExpired):
        pass


def _adopt_written_pdf(detail: str, pdf_path: Path) -> bool:
    """Use a PDF Edge wrote somewhere other than the path we asked for."""
    match = re.search(r"bytes written to file (.+)", detail or "", re.IGNORECASE)
    candidates = []
    if match:
        candidates.append(Path(match.group(1).strip().strip('"')))
    candidates.extend((pdf_path.parent / "output.pdf", Path.cwd() / "output.pdf"))
    for src in candidates:
        try:
            if not src.is_file() or src.resolve() == pdf_path.resolve():
                continue
        except OSError:
            continue
        if not _pdf_settled(src):
            continue
        try:
            pdf_path.write_bytes(src.read_bytes())
        except OSError:
            continue
        if _pdf_settled(pdf_path):
            return True
    return False


def _run_until_pdf(cmd: list[str], log_path: Path, pdf_path: Path, timeout: float = 45) -> tuple[int, str]:
    """Run Chromium. Some Edge builds exit 0 before the PDF hits disk; wait for the file."""
    import time

    log_path.parent.mkdir(parents=True, exist_ok=True)
    code = 1
    proc: subprocess.Popen | None = None
    try:
        with log_path.open("wb") as log_file:
            proc = subprocess.Popen(
                cmd,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                creationflags=_subprocess_flags(),
            )
            deadline = time.time() + timeout
            exited_at: float | None = None
            while time.time() < deadline:
                if _pdf_settled(pdf_path):
                    code = 0
                    try:
                        proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        pass
                    break
                state = proc.poll()
                if state is not None:
                    if exited_at is None:
                        exited_at = time.time()
                    if time.time() - exited_at > 2.5:
                        code = int(state)
                        break
                time.sleep(0.12)
            else:
                code = 1
    finally:
        if proc is not None:
            _stop_browser(proc)
    detail = _read_log(log_path)
    if not _pdf_settled(pdf_path) and _adopt_written_pdf(detail, pdf_path):
        code = 0
    if code == 1 and not detail:
        detail = "timed out"
    return code, detail


def _browser_flags(*, sandbox: bool) -> list[str]:
    flags = [
        "--disable-gpu",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-extensions",
        "--disable-background-networking",
        "--disable-sync",
        "--hide-scrollbars",
        "--disable-features=Translate,BackForwardCache",
    ]
    if not sandbox:
        flags.append("--no-sandbox")
    return flags


def _cli_print_cmd(
    browser: str,
    html_uri: str,
    pdf_path: Path,
    profile_dir: Path,
    *,
    headless: str,
    slash: bool,
    sandbox: bool,
) -> list[str]:
    profile_dir.mkdir(parents=True, exist_ok=True)
    pdf_arg = _chrome_path_arg(pdf_path) if slash else str(pdf_path.resolve())
    profile_arg = _chrome_path_arg(profile_dir) if slash else str(profile_dir.resolve())
    return [
        browser,
        headless,
        *_browser_flags(sandbox=sandbox),
        f"--user-data-dir={profile_arg}",
        f"--print-to-pdf={pdf_arg}",
        "--no-pdf-header-footer",
        html_uri,
    ]


def _cdp_print_pdf(
    browser: str,
    html_uri: str,
    pdf_path: Path,
    profile_dir: Path,
    *,
    headless: bool,
    sandbox: bool,
) -> None:
    """Print via the DevTools protocol when --print-to-pdf exits without a file."""
    import base64
    import json
    import os
    import socket
    import struct
    import time
    import urllib.parse
    import urllib.request

    profile_dir.mkdir(parents=True, exist_ok=True)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = int(probe.getsockname()[1])
    log_path = pdf_path.with_name(f"{pdf_path.stem}-cdp.log")
    cmd = [
        browser,
        "--headless=new" if headless else "--new-window",
        *_browser_flags(sandbox=sandbox),
        "--remote-allow-origins=*",
        f"--remote-debugging-port={port}",
        f"--user-data-dir={profile_dir.resolve()}",
    ]
    if not headless:
        cmd.extend(["--window-position=-3200,-3200", "--window-size=900,700"])
    cmd.append("about:blank")
    proc: subprocess.Popen | None = None
    sock: socket.socket | None = None
    try:
        with log_path.open("wb") as log_file:
            proc = subprocess.Popen(
                cmd,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                creationflags=_subprocess_flags(),
            )
        deadline = time.time() + 15
        ws_url = ""
        last_error = ""
        while time.time() < deadline:
            if proc.poll() is not None:
                raise RuntimeError(_read_log(log_path)[:180] or f"browser exited {proc.returncode}")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=0.4) as resp:
                    rows = json.loads(resp.read().decode("utf-8", errors="replace"))
                pages = [
                    row for row in rows if row.get("type") == "page" and row.get("webSocketDebuggerUrl")
                ]
                if pages:
                    ws_url = str(pages[0]["webSocketDebuggerUrl"])
                    break
            except Exception as exc:
                last_error = str(exc)
            time.sleep(0.12)
        if not ws_url:
            raise RuntimeError((last_error or "devtools port did not open")[:180])

        parsed = urllib.parse.urlparse(ws_url)
        sock = socket.create_connection((parsed.hostname, parsed.port), timeout=10)
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        host = f"{parsed.hostname}:{parsed.port}"
        request = (
            f"GET {parsed.path} HTTP/1.1\r\n"
            f"Host: {host}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n"
            f"Origin: http://127.0.0.1:{port}\r\n\r\n"
        )
        sock.sendall(request.encode("ascii"))
        handshake = b""
        while b"\r\n\r\n" not in handshake:
            chunk = sock.recv(4096)
            if not chunk:
                raise RuntimeError("browser closed the debugger connection")
            handshake += chunk
        header, _, pending = handshake.partition(b"\r\n\r\n")
        if b" 101 " not in header.split(b"\r\n", 1)[0]:
            raise RuntimeError("devtools rejected the connection")

        def send_frame(data: bytes, opcode: int = 1) -> None:
            frame = bytearray([0x80 | opcode])
            length = len(data)
            if length < 126:
                frame.append(0x80 | length)
            elif length < 65536:
                frame.append(0x80 | 126)
                frame.extend(struct.pack("!H", length))
            else:
                frame.append(0x80 | 127)
                frame.extend(struct.pack("!Q", length))
            mask = os.urandom(4)
            frame.extend(mask)
            frame.extend(bytes(byte ^ mask[index % 4] for index, byte in enumerate(data)))
            sock.sendall(frame)

        def recv_exact(count: int) -> bytes:
            nonlocal pending
            buf = b""
            while len(buf) < count:
                if pending:
                    take = pending[: count - len(buf)]
                    pending = pending[len(take) :]
                    buf += take
                    continue
                chunk = sock.recv(count - len(buf))
                if not chunk:
                    raise RuntimeError("browser closed the debugger connection")
                buf += chunk
            return buf

        def recv_text() -> str:
            parts: list[bytes] = []
            while True:
                header = recv_exact(2)
                opcode = header[0] & 0x0F
                masked = bool(header[1] & 0x80)
                length = header[1] & 0x7F
                if length == 126:
                    length = struct.unpack("!H", recv_exact(2))[0]
                elif length == 127:
                    length = struct.unpack("!Q", recv_exact(8))[0]
                if length > 64_000_000:
                    raise RuntimeError("devtools response was too large")
                mask = recv_exact(4) if masked else b""
                data = recv_exact(length)
                if masked:
                    data = bytes(byte ^ mask[index % 4] for index, byte in enumerate(data))
                if opcode == 9:
                    send_frame(data, 0xA)
                    continue
                if opcode == 8:
                    raise RuntimeError("browser closed the debugger connection")
                if opcode in (0, 1, 2):
                    parts.append(data)
                if header[0] & 0x80:
                    break
            return b"".join(parts).decode("utf-8", errors="replace")

        msg_id = 0

        def call(method: str, params: dict | None = None, wait_event: str | None = None, timeout: float = 20) -> dict:
            nonlocal msg_id
            msg_id += 1
            current = msg_id
            payload: dict = {"id": current, "method": method}
            if params:
                payload["params"] = params
            send_frame(json.dumps(payload).encode("utf-8"))
            end = time.time() + timeout
            response = None
            saw_event = wait_event is None
            while time.time() < end:
                sock.settimeout(max(0.1, end - time.time()))
                try:
                    message = json.loads(recv_text())
                except TimeoutError:
                    continue
                except socket.timeout:
                    continue
                if message.get("id") == current:
                    if message.get("error"):
                        err = message["error"]
                        text = err.get("message") if isinstance(err, dict) else str(err)
                        raise RuntimeError(text or f"{method} failed")
                    response = message
                    if saw_event:
                        return message
                elif wait_event and message.get("method") == wait_event:
                    saw_event = True
                    if response is not None:
                        return response
            if response is not None and wait_event:
                return response
            raise TimeoutError(f"{method} timed out")

        call("Page.enable")
        try:
            call("Page.navigate", {"url": html_uri}, wait_event="Page.loadEventFired", timeout=20)
        except TimeoutError:
            pass
        call("Emulation.setEmulatedMedia", {"media": "print"})
        result = call(
            "Page.printToPDF",
            {
                "printBackground": True,
                "preferCSSPageSize": True,
                "displayHeaderFooter": False,
                "marginTop": 0,
                "marginBottom": 0,
                "marginLeft": 0,
                "marginRight": 0,
            },
            timeout=40,
        )
        encoded = ((result.get("result") or {}).get("data")) or ""
        raw = base64.b64decode(encoded) if encoded else b""
        if not raw.startswith(b"%PDF") or len(raw) < 200:
            raise RuntimeError("devtools returned an empty PDF")
        pdf_path.write_bytes(raw)
    finally:
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
        if proc is not None:
            _stop_browser(proc)


def _chromium_write_pdf(
    browser: str,
    html_path: Path,
    pdf_path: Path,
    profile_dir: Path,
    *,
    failure_prefix: str,
) -> None:
    """Write pdf_path from a local HTML file. Raises RuntimeError when every attempt fails."""
    profile_dir.mkdir(parents=True, exist_ok=True)
    html_uri = html_path.resolve().as_uri()
    log_path = pdf_path.with_suffix(".log")
    errors: list[str] = []

    def attempt_cli(label: str, cmd: list[str]) -> bool:
        if pdf_path.exists():
            try:
                pdf_path.unlink()
            except OSError:
                pass
        try:
            code, detail = _run_until_pdf(cmd, log_path, pdf_path)
        except Exception as exc:
            errors.append(f"{label}: {exc}"[:180])
            return False
        if _pdf_settled(pdf_path):
            return True
        text = (detail or f"exit {code}").strip()
        if code == 21:
            text = "browser profile is locked (exit 21)"
        errors.append(f"{label}: {text[:180]}")
        return False

    def attempt_cdp(label: str, *, headless: bool, sandbox: bool) -> bool:
        if pdf_path.exists():
            try:
                pdf_path.unlink()
            except OSError:
                pass
        try:
            _cdp_print_pdf(
                browser,
                html_uri,
                pdf_path,
                profile_dir / label.replace("/", "-"),
                headless=headless,
                sandbox=sandbox,
            )
        except Exception as exc:
            errors.append(f"{label}: {exc}"[:180])
            return False
        if _pdf_settled(pdf_path):
            return True
        errors.append(f"{label}: no pdf")
        return False

    # Forward-slash --print-to-pdf works on current Edge. A second launch uses the
    # native path: some hospital PCs ignore C:/... and exit 0 without a file.
    if attempt_cli(
        "print-to-pdf/headless=new",
        _cli_print_cmd(
            browser, html_uri, pdf_path, profile_dir / "cli-slash", headless="--headless=new", slash=True, sandbox=True
        ),
    ):
        return
    silent = bool(errors) and errors[-1].endswith(": exit 0")
    timed_out = bool(errors) and "timed out" in errors[-1]
    if not silent and not timed_out and attempt_cli(
        "print-to-pdf/headless",
        _cli_print_cmd(
            browser, html_uri, pdf_path, profile_dir / "cli-old", headless="--headless", slash=True, sandbox=True
        ),
    ):
        return
    if not timed_out and attempt_cli(
        "print-to-pdf/native",
        _cli_print_cmd(
            browser, html_uri, pdf_path, profile_dir / "cli-native", headless="--headless=new", slash=False, sandbox=True
        ),
    ):
        return
    # --print-to-pdf can exit 0 and write nothing. DevTools print still works.
    if attempt_cdp("devtools/headless", headless=True, sandbox=True):
        return
    if attempt_cli(
        "print-to-pdf/no-sandbox",
        _cli_print_cmd(
            browser,
            html_uri,
            pdf_path,
            profile_dir / "cli-nosandbox",
            headless="--headless=new",
            slash=False,
            sandbox=False,
        ),
    ):
        return
    if attempt_cdp("devtools/no-sandbox", headless=True, sandbox=False):
        return
    if attempt_cdp("devtools/window", headless=False, sandbox=False):
        return
    raise RuntimeError(
        failure_prefix + " | ".join(errors) + ". Ensure Microsoft Edge or Chrome is installed."
    )


def _pdf_to_png(pdf_path: Path, png_path: Path, *, scale: float = 2.0) -> None:
    """Rasterize the first PDF page to PNG (used after Chromium --print-to-pdf)."""
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(str(pdf_path))
    try:
        if len(doc) < 1:
            raise RuntimeError("Chromium produced an empty PDF")
        page = doc[0]
        bitmap = page.render(scale=max(1.0, float(scale)))
        image = bitmap.to_pil()
        image.save(png_path, format="PNG")
    finally:
        doc.close()
    if not png_path.is_file() or png_path.stat().st_size < 80:
        raise RuntimeError("Could not rasterize bill PDF for print")


def _render_html_to_png(
    *,
    browser: str,
    html_path: Path,
    png_path: Path,
    profile_dir: Path,
    css_w: int,
    css_h: int,
    scale: int,
) -> None:
    """Render HTML to PNG via a Chromium PDF plus pypdfium2.

    Direct --screenshot is skipped: some Edge/Chrome builds exit 0 without writing a PNG.
    The same builds can exit 0 from --print-to-pdf without a file; DevTools print covers that.
    """
    _ = css_w, css_h  # kept for call-site compatibility
    # Keep the Chromium profile away from the output files (same-folder locks cause Access Denied).
    profile_dir.mkdir(parents=True, exist_ok=True)
    png_path.parent.mkdir(parents=True, exist_ok=True)
    pdf_path = png_path.with_name("bill.pdf")
    for stale in (png_path, pdf_path):
        if stale.exists():
            try:
                stale.unlink()
            except OSError:
                pass
    with _CHROME_LOCK:
        _chromium_write_pdf(
            browser,
            html_path,
            pdf_path,
            profile_dir,
            failure_prefix="Could not render bill for print. ",
        )
        try:
            _pdf_to_png(pdf_path, png_path, scale=max(2.0, float(scale)))
        except Exception as exc:
            raise RuntimeError(f"Could not render bill for print. pdf ok but rasterize failed — {exc}") from exc


def _prepare_print_html(html: str, width_mm: float, height_mm: float | None = None, landscape: bool = False) -> str:
    """Pin the slip to the designed page box so screenshot and printer match the template.

    ``landscape`` is ignored. Width and height already describe the printed page;
    swapping them again would print a portrait sheet of a landscape bill.
    """
    _ = landscape
    text = re.sub(
        r"<script>\s*window\.onload\s*=\s*function\s*\(\s*\)\s*\{\s*window\.print\s*\(\s*\)\s*;\s*\}\s*;?\s*</script>",
        "",
        html or "",
        flags=re.IGNORECASE,
    )
    width = f"{width_mm:.1f}".rstrip("0").rstrip(".")
    if height_mm and height_mm > 0:
        height = f"{height_mm:.1f}".rstrip("0").rstrip(".")
        size_css = f"{width}mm {height}mm"
        height_css = f"height:{height}mm!important;max-height:{height}mm!important;"
    else:
        size_css = f"{width}mm auto"
        height_css = ""
    pin = (
        f"<style id=\"erp-print-pin\">"
        f"html,body{{box-sizing:border-box!important;margin:0!important;padding:0!important;"
        f"width:{width}mm!important;max-width:{width}mm!important;overflow:hidden!important;"
        f"{height_css}background:#fff;}}"
        f"@page{{size:{size_css};margin:0;}}"
        f"</style>"
    )
    match = re.search(r"</head>", text, re.IGNORECASE)
    if not match:
        return pin + text
    return text[: match.start()] + pin + text[match.start() :]


def html_to_pdf_bytes(html: str) -> bytes:
    """PDF of the preview HTML at the designed page size.

    xhtml2pdf cannot paint the absolute millimetre sheet (it errors or drops
    borders and positions). Chromium prints the same HTML the preview shows.
    """
    browser = _find_chromium()
    if not browser:
        raise RuntimeError("Microsoft Edge or Chrome is required to create a PDF")
    page_w, page_h = _page_size_from_html(html or "")
    width = page_w or 210.0
    height = page_h or 297.0
    pinned = _prepare_print_html(html or "", width, height)

    import shutil
    import uuid

    folder = Path(tempfile.gettempdir()) / f"erp-pdf-{uuid.uuid4().hex}"
    folder.mkdir(parents=True, exist_ok=True)
    html_path = folder / "bill.html"
    pdf_path = folder / "bill.pdf"
    html_path.write_text(pinned, encoding="utf-8")
    profile_dir = folder / "profile"
    try:
        with _CHROME_LOCK:
            _chromium_write_pdf(
                browser,
                html_path,
                pdf_path,
                profile_dir,
                failure_prefix="Could not create the PDF. ",
            )
            data = pdf_path.read_bytes()
        if not data.startswith(b"%PDF"):
            raise RuntimeError("Could not create the PDF. Browser wrote a file that is not a PDF.")
        return data
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _printer_papers(printer: str) -> list[tuple[str, int, int]]:
    """Driver paper sizes as (name, width, height) in hundredths of an inch."""
    import uuid

    folder = Path(tempfile.gettempdir()) / f"erp-papers-{uuid.uuid4().hex}"
    folder.mkdir(parents=True, exist_ok=True)
    printer_file = folder / "printer.txt"
    script_path = folder / "papers.ps1"
    printer_file.write_text(printer, encoding="utf-8")
    script_path.write_text(
        "param($PrinterFile)\n"
        "$ErrorActionPreference = 'Stop'\n"
        "Add-Type -AssemblyName System.Drawing\n"
        "$Printer = (Get-Content -LiteralPath $PrinterFile -Raw -Encoding UTF8).Trim()\n"
        "$s = New-Object System.Drawing.Printing.PrinterSettings\n"
        "$s.PrinterName = $Printer\n"
        "if (-not $s.IsValid) { exit 2 }\n"
        "foreach ($p in $s.PaperSizes) {\n"
        "  $name = ([string]$p.PaperName) -replace '\\|','/'\n"
        "  Write-Output (\"{0}|{1}|{2}\" -f $p.Width, $p.Height, $name)\n"
        "}\n",
        encoding="utf-8",
    )
    try:
        done = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script_path),
                "-PrinterFile",
                str(printer_file),
            ],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
            creationflags=_subprocess_flags(),
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    finally:
        import shutil

        shutil.rmtree(folder, ignore_errors=True)
    if done.returncode != 0:
        return []
    papers: list[tuple[str, int, int]] = []
    for line in (done.stdout or "").splitlines():
        parts = line.strip().split("|", 2)
        if len(parts) != 3:
            continue
        try:
            papers.append((parts[2], int(parts[0]), int(parts[1])))
        except ValueError:
            continue
    return papers


def _hundredths_mm(mm: float) -> int:
    return int(round(float(mm) / 25.4 * 100.0))


def choose_preview_paper(
    width_mm: float,
    height_mm: float,
    papers: list[tuple[str, int, int]],
) -> dict[str, object]:
    """Choose the driver sheet that prints the preview at its real size.

    ``papers`` are ``(name, width, height)`` in hundredths of an inch, the way
    Windows lists them. Windows stores paper in portrait (width shorter than
    height). A page that is already taller than it is wide uses that sheet
    directly. A wide page such as 210 × 148 mm uses the matching portrait sheet
    (A5, 148 × 210) with Landscape on, so the printer feeds 210 mm across and
    148 mm down — the same sheet the preview shows.
    """
    want_w = _hundredths_mm(width_mm)
    want_h = _hundredths_mm(height_mm)
    tol = 8

    def close(left: int, right: int) -> bool:
        return abs(int(left) - int(right)) <= tol

    def best_match(match_w: int, match_h: int) -> tuple[int, int] | None:
        exact: list[tuple[int, int, int]] = []
        for _name, paper_w, paper_h in papers:
            if close(paper_w, match_w) and close(paper_h, match_h):
                exact.append((abs(paper_w - match_w) + abs(paper_h - match_h), paper_w, paper_h))
        if not exact:
            return None
        _, paper_w, paper_h = min(exact)
        return paper_w, paper_h

    wide = float(width_mm) > float(height_mm) + 1.0
    if wide:
        matched = best_match(want_h, want_w)
        if matched:
            paper_w, paper_h = matched
            return {
                "paper_w": paper_w,
                "paper_h": paper_h,
                "landscape": True,
                "draw_top": False,
                "custom": False,
            }
        return {
            "paper_w": want_h,
            "paper_h": want_w,
            "landscape": True,
            "draw_top": False,
            "custom": True,
        }

    matched = best_match(want_w, want_h)
    if matched:
        paper_w, paper_h = matched
        return {
            "paper_w": paper_w,
            "paper_h": paper_h,
            "landscape": False,
            "draw_top": False,
            "custom": False,
        }

    return {
        "paper_w": want_w,
        "paper_h": want_h,
        "landscape": False,
        "draw_top": False,
        "custom": True,
    }


def print_html_document(
    html: str,
    printer_name: str | None = None,
    copies: int = 1,
    bill_format: str | None = None,
    orientation: str | None = None,
) -> dict:
    """Print the preview page at the size and direction shown on screen.

    The designed sheet is already in the HTML. A 210 × 148 mm preview prints
    210 mm wide and 148 mm tall, matching the half-A4 sheet in the printer.
    """
    if sys.platform != "win32":
        raise RuntimeError("Direct print is only available on Windows")
    info = list_installed_printers()
    names = [p["name"] for p in info["printers"]]
    default_name = info.get("default")
    requested = (printer_name or "").strip()
    # Print to PDF must not fall through to the Windows default printer.
    if requested and _should_save_pdf(requested):
        printer = requested
    else:
        printer = _resolve_printer_name(requested, names, default_name)
    browser = _find_chromium()
    if not browser:
        raise RuntimeError("Microsoft Edge or Chrome is required for direct print")
    copies = max(1, min(10, int(copies or 1)))
    _ = orientation
    is_barcode = _is_barcode_html(html or "")
    is_thermal = "thermal-slip" in (html or "") or (bill_format or "").upper().startswith("THERMAL")
    width_mm = _slip_width_mm(html, bill_format)
    page_w, page_h = _page_size_from_html(html or "")
    print_w = page_w or width_mm
    print_h = None if is_thermal else page_h

    import shutil
    import time
    import uuid

    folder = Path(tempfile.gettempdir()) / f"erp-print-{uuid.uuid4().hex}"
    folder.mkdir(parents=True, exist_ok=True)
    html_path = folder / "bill.html"
    png_path = folder / "bill.png"
    crop_png = folder / "crop.png"
    crop_jpg = folder / "crop.jpg"
    dims_path = folder / "dims.txt"
    crop_ps = folder / "crop.ps1"
    print_ps = folder / "print.ps1"
    pinned = _prepare_print_html(html or "", print_w, print_h)
    html_path.write_text(pinned, encoding="utf-8")
    css_w, css_h = _screenshot_window_px(pinned, print_w, print_h)
    scale = 2
    flags = _subprocess_flags()
    # Profile must not live beside bill.png/pdf — Chromium can lock that folder.
    profile_dir = Path(tempfile.gettempdir()) / f"erp-chrome-profile-{uuid.uuid4().hex}"
    try:
        _render_html_to_png(
            browser=browser,
            html_path=html_path,
            png_path=png_path,
            profile_dir=profile_dir,
            css_w=css_w,
            css_h=css_h,
            scale=scale,
        )
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        shutil.rmtree(profile_dir, ignore_errors=True)
        raise

    skip_content_crop = not is_barcode and not is_thermal
    if skip_content_crop and not _should_save_pdf(printer):
        img_w, img_h = _png_size(png_path)
        print_png = png_path
    else:
        crop_ps.write_text(_NOCROP_PS if (is_barcode or skip_content_crop) else _CROP_PS, encoding="utf-8")
        crop = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(crop_ps),
                "-PngPath",
                str(png_path),
                "-OutPng",
                str(crop_png),
                "-OutJpg",
                str(crop_jpg),
                "-DimsPath",
                str(dims_path),
            ],
            capture_output=True,
            text=True,
            timeout=45,
            check=False,
            creationflags=flags,
        )
        if crop.returncode != 0 or not crop_jpg.is_file() or not dims_path.is_file():
            shutil.rmtree(folder, ignore_errors=True)
            detail = (crop.stderr or crop.stdout or "Could not crop bill for print").strip()
            raise RuntimeError(detail[:400] or "Could not crop bill for print")
        parts = dims_path.read_text(encoding="ascii").split()
        img_w, img_h = int(parts[0]), int(parts[1])
        print_png = crop_png

    def _cleanup() -> None:
        time.sleep(20)
        shutil.rmtree(folder, ignore_errors=True)
        shutil.rmtree(profile_dir, ignore_errors=True)

    if _should_save_pdf(printer):
        pdf = jpeg_slip_pdf(crop_jpg.read_bytes(), img_w, img_h, print_w)
        dest = _unique_path(_downloads_dir(), _pdf_filename(html or ""))
        dest.write_bytes(pdf)
        try:
            os.startfile(str(dest))  # type: ignore[attr-defined]
        except OSError:
            pass
        threading.Thread(target=_cleanup, daemon=True).start()
        return {
            "ok": True,
            "printer": printer,
            "copies": 1,
            "pdf_path": str(dest),
            "page_width_mm": print_w,
            "message": f"Saved {print_w:.0f}mm slip PDF to {dest}",
        }

    printer_file = folder / "printer.txt"
    printer_file.write_text(printer, encoding="utf-8")
    print_ps.write_text(_PRINT_PS, encoding="utf-8")
    if print_h:
        choice = choose_preview_paper(print_w, print_h, _printer_papers(printer))
        paper_w = int(choice["paper_w"])
        paper_h = int(choice["paper_h"])
        landscape_flag = "1" if choice["landscape"] else "0"
        draw_top = "1" if choice["draw_top"] else "0"
        if choice["custom"]:
            paper_w = 0
            paper_h = 0
    else:
        paper_w = 0
        paper_h = 0
        landscape_flag = "0"
        draw_top = "0"
    ps = subprocess.run(
        [
            "powershell",
            "-STA",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(print_ps),
            "-PrinterFile",
            str(printer_file),
            "-PngPath",
            str(print_png),
            "-WidthMm",
            str(print_w),
            "-HeightMm",
            str(print_h or 0),
            "-Copies",
            str(copies),
            "-Landscape",
            landscape_flag,
            "-PaperW",
            str(paper_w),
            "-PaperH",
            str(paper_h),
            "-DrawTop",
            draw_top,
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        creationflags=flags,
    )
    if ps.returncode != 0:
        shutil.rmtree(folder, ignore_errors=True)
        detail = (ps.stderr or ps.stdout or "Print failed").strip()
        raise RuntimeError(detail[:400] or "Print failed")

    threading.Thread(target=_cleanup, daemon=True).start()
    return {
        "ok": True,
        "printer": printer,
        "copies": copies,
        "message": f"Sent to {printer}",
    }

