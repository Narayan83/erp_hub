"""Shared company / print header helpers for Lodge."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from erp_core.models.masters import CompanyProfile


async def get_company(session: AsyncSession) -> CompanyProfile | None:
    return (
        await session.execute(select(CompanyProfile).where(CompanyProfile.code == "MAIN"))
    ).scalar_one_or_none()


def company_address_lines(company: CompanyProfile | None) -> list[str]:
    if not company:
        return []
    lines = [
        company.address_line1,
        company.address_line2,
        company.address_line3,
        company.address_line4,
    ]
    city_bits = " ".join(filter(None, [company.city, company.state, company.pin_code]))
    if city_bits:
        lines.append(city_bits)
    return [x.strip() for x in lines if x and str(x).strip()]


def company_header_html(company: CompanyProfile | None) -> str:
    name = (company.name if company else None) or "Lodge Soft"
    lines = company_address_lines(company)
    phone = company.phone if company else None
    mobile = company.mobile if company else None
    email = company.email if company else None
    website = company.website if company else None
    gstin = company.gstin if company else None
    contact_bits = []
    if phone:
        contact_bits.append(f"Tel: {phone}")
    if mobile:
        contact_bits.append(f"Mobile: {mobile}")
    if email:
        contact_bits.append(f"Email: {email}")
    if website:
        contact_bits.append(website)
    addr_html = "".join(f'<div class="ch-line">{_esc(l)}</div>' for l in lines)
    contact_html = f'<div class="ch-line">{_esc(" | ".join(contact_bits))}</div>' if contact_bits else ""
    gst_html = f'<div class="ch-line"><b>GSTIN:</b> {_esc(gstin)}</div>' if gstin else ""
    return f"""<div class="company-header">
  <div class="ch-name">{_esc(name)}</div>
  {addr_html}
  {contact_html}
  {gst_html}
</div>"""


def company_header_css() -> str:
    return """
.company-header{margin-bottom:14px;padding-bottom:10px;border-bottom:2px solid #111}
.ch-name{font-size:20px;font-weight:800;margin:0 0 4px}
.ch-line{font-size:12px;color:#333;line-height:1.35}
"""


def _esc(s: str | None) -> str:
    if not s:
        return ""
    return (
        str(s)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def company_to_dict(company: CompanyProfile | None) -> dict:
    if not company:
        return {
            "name": "Lodge Soft",
            "address_lines": [],
            "phone": None,
            "mobile": None,
            "email": None,
            "website": None,
            "gstin": None,
            "state": None,
        }
    return {
        "name": company.name,
        "address_line1": company.address_line1,
        "address_line2": company.address_line2,
        "address_line3": company.address_line3,
        "address_line4": company.address_line4,
        "city": company.city,
        "state": company.state,
        "pin_code": company.pin_code,
        "phone": company.phone,
        "mobile": company.mobile,
        "email": company.email,
        "website": company.website,
        "gstin": company.gstin,
        "address_lines": company_address_lines(company),
    }