"""Web UI Module for EverHome Experts platform.

Provides Jinja2-rendered HTML pages, HTMX interaction endpoints, and FastAPI routes
reusing the underlying OwnerDashboard service layer.
"""

from pathlib import Path
from typing import Any

import jinja2
from fastapi import APIRouter, Form, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.business_config import BusinessInfoProxy, get_business_config
from app.i18n import get_i18n, jinja_current_lang, jinja_supported_languages, jinja_t
from app.owner_dashboard import OwnerDashboard
from app.tools import get_invoice

BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATE_DIR = BASE_DIR / "templates"
templates = Jinja2Templates(directory=str(TEMPLATE_DIR))
templates.env.globals["business_info"] = BusinessInfoProxy()
templates.env.globals["t"] = jinja_t
templates.env.globals["current_lang"] = jinja_current_lang
templates.env.globals["supported_languages"] = jinja_supported_languages

router = APIRouter()
dashboard_service = OwnerDashboard()


def is_authenticated(request: Request) -> bool:
    """Checks if the user has an active owner session cookie."""
    return request.cookies.get("owner_session") == "authenticated"


# --- 1. Owner Login & Logout ---
@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request) -> HTMLResponse:
    """Renders the owner login page."""
    if is_authenticated(request):
        return RedirectResponse(url="/dashboard", status_code=303)
    return templates.TemplateResponse(request=request, name="login.html", context={"error": None})


@router.post("/login")
def handle_login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
) -> Response:
    """Handles login form submission."""
    # Simple owner credentials check
    if username.strip() == "owner" and password.strip() == "password":
        response = RedirectResponse(url="/dashboard", status_code=303)
        response.set_cookie(key="owner_session", value="authenticated", httponly=True)
        return response

    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={"error": "Invalid username or password. Please try again."},
        status_code=400,
    )


@router.get("/logout")
def logout() -> Response:
    """Logs out the owner and clears session cookie."""
    response = RedirectResponse(url="/login", status_code=303)
    response.delete_cookie(key="owner_session")
    return response


# --- 2. Dashboard Overview ---
@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_overview(request: Request) -> Response:
    """Renders executive owner dashboard overview."""
    if not is_authenticated(request):
        return RedirectResponse(url="/login", status_code=303)

    overview = dashboard_service.get_overview()
    bookings_res = dashboard_service.list_bookings()
    bookings = bookings_res.get("bookings", []) if bookings_res.get("status") == "success" else []

    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "active_page": "dashboard",
            "overview": overview,
            "bookings": bookings,
        },
    )


# --- 3. Bookings List & Search ---
@router.get("/bookings", response_class=HTMLResponse)
def bookings_list(
    request: Request,
    q: str = "",
    status: str = "",
) -> Response:
    """Renders customer bookings table with search and filtering."""
    if not is_authenticated(request):
        return RedirectResponse(url="/login", status_code=303)

    all_res = dashboard_service.list_bookings()
    bookings = all_res.get("bookings", []) if all_res.get("status") == "success" else []

    q_clean = q.strip().lower() if q else ""
    status_clean = status.strip().lower() if status else ""

    filtered_bookings = []
    for b in bookings:
        # Check search term match (customer_name, phone_number, email, service_type, id)
        matches_q = True
        if q_clean:
            cust_name = str(b.get("customer_name") or "").lower()
            phone = str(b.get("phone_number") or "").lower()
            email = str(b.get("email") or "").lower()
            service = str(b.get("service_type") or "").lower()
            b_id = str(b.get("id") or "").lower()

            matches_q = (
                q_clean in cust_name
                or q_clean in phone
                or q_clean in email
                or q_clean in service
                or q_clean == b_id
                or q_clean in f"#{b_id}"
            )

        # Check status filter match
        matches_status = True
        if status_clean:
            b_status = str(b.get("status") or "").strip().lower()
            matches_status = (b_status == status_clean)

        if matches_q and matches_status:
            filtered_bookings.append(b)

    return templates.TemplateResponse(
        request=request,
        name="bookings.html",
        context={
            "active_page": "bookings",
            "bookings": filtered_bookings,
            "search_query": q,
            "status_filter": status,
        },
    )


# --- 4. Booking Details & Actions ---
@router.get("/bookings/{booking_id}", response_class=HTMLResponse)
def booking_details_page(request: Request, booking_id: int) -> Response:
    """Renders detailed management page for a specific booking."""
    if not is_authenticated(request):
        return RedirectResponse(url="/login", status_code=303)

    b_res = dashboard_service.get_booking_details(booking_id)
    if b_res.get("status") != "success":
        raise HTTPException(status_code=404, detail="Booking not found")

    booking = b_res["booking"]
    quote_res = dashboard_service.generate_quotation(booking_id)

    # Check if invoice is generated for this booking
    invoice = None
    invs_res = dashboard_service.view_invoices()
    if invs_res.get("status") == "success":
        for inv in invs_res.get("invoices", []):
            if inv.get("booking_id") == booking_id:
                full_inv = get_invoice(inv.get("invoice_number", ""))
                if full_inv.get("status") == "success":
                    invoice = full_inv["invoice"]
                break

    return templates.TemplateResponse(
        request=request,
        name="booking_details.html",
        context={
            "active_page": "bookings",
            "booking": booking,
            "quotation": quote_res.get("quotation", {}),
            "invoice": invoice,
        },
    )


@router.post("/bookings/{booking_id}/assign_workers")
def handle_assign_workers(
    request: Request, booking_id: int, workers: str = Form(...)
) -> Response:
    """Action: Assign workers to booking."""
    dashboard_service.assign_workers(booking_id, workers)
    return RedirectResponse(url=f"/bookings/{booking_id}", status_code=303)


@router.post("/bookings/{booking_id}/assign_vehicle")
def handle_assign_vehicle(
    request: Request, booking_id: int, vehicle: str = Form(...)
) -> Response:
    """Action: Assign vehicle to booking."""
    dashboard_service.assign_vehicle(booking_id, vehicle)
    return RedirectResponse(url=f"/bookings/{booking_id}", status_code=303)


@router.post("/bookings/{booking_id}/update_status")
def handle_update_status(
    request: Request, booking_id: int, status: str = Form(...)
) -> Response:
    """Action: Update booking lifecycle status."""
    dashboard_service.update_job_status(booking_id, status)
    return RedirectResponse(url=f"/bookings/{booking_id}", status_code=303)


@router.post("/bookings/{booking_id}/mark_paid")
def handle_mark_booking_paid(
    request: Request, booking_id: int
) -> Response:
    """Action: Mark booking payment status as Paid."""
    dashboard_service.mark_booking_paid(booking_id)
    return RedirectResponse(url=f"/bookings/{booking_id}", status_code=303)


@router.post("/bookings/{booking_id}/generate_invoice")
def handle_generate_invoice(
    request: Request, booking_id: int, discount_type: str = Form("None")
) -> Response:
    """Action: Generate invoice for booking."""
    dashboard_service.generate_invoice(booking_id, discount_type=discount_type)
    return RedirectResponse(url=f"/bookings/{booking_id}", status_code=303)


@router.post("/invoices/{invoice_number}/mark_paid")
def handle_mark_paid(invoice_number: str) -> Response:
    """Action: Mark invoice as paid."""
    inv_res = get_invoice(invoice_number)
    dashboard_service.mark_invoice_paid(invoice_number)
    booking_id = inv_res.get("invoice", {}).get("booking_id")
    redirect_url = f"/bookings/{booking_id}" if booking_id else "/bookings"
    return RedirectResponse(url=redirect_url, status_code=303)


@router.post("/bookings/{booking_id}/pdf/quotation")
def handle_generate_quotation_pdf(booking_id: int) -> Response:
    """Action: Generate and serve Quotation PDF."""
    pdf_res = dashboard_service.generate_quotation_pdf(booking_id)
    if pdf_res.get("status") == "success":
        return FileResponse(
            path=pdf_res["file_path"],
            filename=f"Quotation_B{booking_id}.pdf",
            media_type="application/pdf",
        )
    raise HTTPException(status_code=400, detail="Failed to generate Quotation PDF")


@router.post("/bookings/{booking_id}/pdf/invoice")
def handle_generate_invoice_pdf(booking_id: int) -> Response:
    """Action: Generate and serve Invoice PDF."""
    invs_res = dashboard_service.view_invoices()
    inv_num = None
    if invs_res.get("status") == "success":
        for inv in invs_res.get("invoices", []):
            if inv.get("booking_id") == booking_id:
                inv_num = inv.get("invoice_number")
                break

    if not inv_num:
        raise HTTPException(status_code=404, detail="No invoice generated for this booking yet")

    pdf_res = dashboard_service.generate_invoice_pdf(inv_num)
    if pdf_res.get("status") == "success":
        return FileResponse(
            path=pdf_res["file_path"],
            filename=f"Invoice_{inv_num}.pdf",
            media_type="application/pdf",
        )
    raise HTTPException(status_code=400, detail="Failed to generate Invoice PDF")


# --- 5. Analytics ---
@router.get("/analytics", response_class=HTMLResponse)
def analytics_page(request: Request) -> Response:
    """Renders business intelligence and analytics dashboard."""
    if not is_authenticated(request):
        return RedirectResponse(url="/login", status_code=303)

    kpis = dashboard_service.get_business_kpis()
    revenue_analytics = dashboard_service.get_revenue_analytics()
    service_analytics = dashboard_service.get_service_analytics()
    monthly_trends = dashboard_service.get_monthly_trends()

    return templates.TemplateResponse(
        request=request,
        name="analytics.html",
        context={
            "active_page": "analytics",
            "kpis": kpis,
            "revenue_analytics": revenue_analytics,
            "service_analytics": service_analytics,
            "monthly_trends": monthly_trends,
        },
    )


# --- 6. Generated Documents & Downloads ---
@router.get("/documents", response_class=HTMLResponse)
def documents_page(request: Request) -> Response:
    """Renders generated documents list."""
    if not is_authenticated(request):
        return RedirectResponse(url="/login", status_code=303)

    docs_res = dashboard_service.list_generated_documents()

    return templates.TemplateResponse(
        request=request,
        name="documents.html",
        context={
            "active_page": "documents",
            "documents": docs_res,
        },
    )


@router.get("/documents/download/{filename}")
def download_document(filename: str) -> FileResponse:
    """Serves a generated PDF file for download."""
    doc_path = Path("generated_documents") / filename
    if not doc_path.exists():
        raise HTTPException(status_code=404, detail="Document file not found")

    return FileResponse(
        path=str(doc_path.resolve()),
        filename=filename,
        media_type="application/pdf",
    )
