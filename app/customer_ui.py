"""Customer Website Router module for NR Property Services platform.

Provides Jinja2 HTML routes for Home, Services, About Us, Contact, Instant Quote,
HTMX Live Calculation, Google Maps Places Autocomplete integration, RoutingService integration,
WhatsApp redirection, and Booking Submission.
"""

import json
import os
from pathlib import Path
from typing import Any

import jinja2
from fastapi import APIRouter, Form, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.business_config import BusinessInfoProxy, get_business_config
from app.i18n import get_i18n, jinja_current_lang, jinja_supported_languages, jinja_t
from app.email_service import send_booking_notification
from app.pricing import calculate_pricing_breakdown
from app.routing_service import RoutingError, RoutingService
from app.tools import save_booking

BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATE_DIR = BASE_DIR / "templates"
templates = Jinja2Templates(directory=str(TEMPLATE_DIR))
templates.env.globals["business_info"] = BusinessInfoProxy()
templates.env.globals["t"] = jinja_t
templates.env.globals["current_lang"] = jinja_current_lang
templates.env.globals["supported_languages"] = jinja_supported_languages

router = APIRouter()


@router.api_route("/set-language", methods=["GET", "POST"])
async def set_language(request: Request, lang: str | None = None, next: str | None = None) -> Response:
    """Sets user language preference cookie and redirects back cleanly."""
    form_data = {}
    if request.method == "POST":
        try:
            form_data = await request.form()
        except Exception:
            form_data = {}

    selected_lang = lang or form_data.get("lang") or request.query_params.get("lang")
    target_url = next or form_data.get("next") or request.headers.get("referer") or "/"

    from urllib.parse import parse_qs, urlencode, urlparse, urlunparse
    parsed = urlparse(str(target_url))
    qs = parse_qs(parsed.query)
    qs.pop("lang", None)  # Prevent lang query parameter from sticking to target URL
    cleaned_query = urlencode(qs, doseq=True)
    redirect_url = urlunparse((
        parsed.scheme,
        parsed.netloc,
        parsed.path if parsed.path else "/",
        parsed.params,
        cleaned_query,
        parsed.fragment
    ))
    if "/set-language" in redirect_url:
        redirect_url = "/"

    i18n = get_i18n()
    resolved = i18n.resolve_language(selected_lang)
    response = RedirectResponse(url=redirect_url, status_code=303)
    response.set_cookie(
        key="lang",
        value=resolved,
        max_age=31536000,
        path="/",
        httponly=False,
        samesite="lax",
    )
    return response


def get_maps_api_key() -> str:
    """Helper to retrieve configured Google Maps API Key from environment variables."""
    return os.environ.get("GOOGLE_MAPS_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""


# --- 1. Home Page ---
@router.get("/", response_class=HTMLResponse)
def home_page(request: Request) -> HTMLResponse:
    """Renders the main customer landing page."""
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "active_page": "home",
            "google_maps_api_key": get_maps_api_key(),
        },
    )


# --- 2. Services Page ---
@router.get("/services", response_class=HTMLResponse)
def services_page(request: Request) -> HTMLResponse:
    """Renders the customer services catalog page."""
    return templates.TemplateResponse(
        request=request,
        name="customer_services.html",
        context={
            "active_page": "services",
            "google_maps_api_key": get_maps_api_key(),
        },
    )


# --- 3. About Us Page ---
@router.get("/about", response_class=HTMLResponse)
def about_page(request: Request) -> HTMLResponse:
    """Renders the About Us page."""
    return templates.TemplateResponse(
        request=request,
        name="about.html",
        context={
            "active_page": "about",
            "google_maps_api_key": get_maps_api_key(),
        },
    )


# --- 4. Contact Page ---
@router.get("/contact", response_class=HTMLResponse)
def contact_page(request: Request) -> HTMLResponse:
    """Renders the Contact Us page."""
    return templates.TemplateResponse(
        request=request,
        name="contact.html",
        context={
            "active_page": "contact",
            "google_maps_api_key": get_maps_api_key(),
        },
    )


# --- 5. Instant Quote Page ---
@router.get("/instant-quote", response_class=HTMLResponse)
def instant_quote_page(
    request: Request,
    service: str = "Moving",
    customer_name: str = "",
    phone_number: str = "",
    email: str = "",
) -> HTMLResponse:
    """Renders the detailed quotation request page."""
    return templates.TemplateResponse(
        request=request,
        name="instant_quote.html",
        context={
            "active_page": "quote",
            "selected_service": service,
            "customer_name": customer_name,
            "phone_number": phone_number,
            "email": email,
            "booking_success": False,
            "google_maps_api_key": get_maps_api_key(),
        },
    )


# --- 6. HTMX Live Pricing Calculation with Routing Service ---
@router.post("/instant-quote/calculate", response_class=HTMLResponse)
def calculate_instant_quote(
    request: Request,
    service_type: str = Form("Moving"),
    customer_name: str = Form("Jane Doe"),
    phone_number: str = Form("+49 151 12345678"),
    email: str = Form(""),
    preferred_date: str = Form("Tomorrow"),
    discount_type: str = Form("None"),
    additional_notes: str = Form(""),
    # Moving specific
    from_address: str = Form("Berlin"),
    to_address: str = Form("Munich"),
    moving_furniture_quantity: str = Form("2 bedrooms"),
    number_of_floors: int = Form(0),
    elevator_available: str = Form("Yes"),
    # Cleaning specific
    cleaning_property_address: str = Form("Berlin"),
    property_size: float = Form(80.0),
    cleaning_type: str = Form("Standard"),
    # Kitchen specific
    installation_address: str = Form("Berlin"),
    kitchen_brand: str = Form("IKEA"),
    kitchen_dimensions: str = Form("3 meters"),
    # Assembly specific
    assembly_address: str = Form("Berlin"),
    assembly_furniture_quantity: str = Form("2 items"),
    # Painting specific
    painting_property_address: str = Form("Berlin"),
    number_of_rooms: int = Form(2),
    # Handyman specific
    handyman_property_address: str = Form("Berlin"),
    problem_description: str = Form("Leaky tap"),
) -> HTMLResponse:
    """Calculates pricing estimate with Google Maps routing integration and renders quote_result.html snippet."""

    service_details: dict[str, Any] = {}
    route_info: dict[str, Any] | None = None
    routing_error: str | None = None

    routing_svc = None
    if service_type == "Moving":
        service_details = {
            "from_address": from_address,
            "to_address": to_address,
            "furniture_quantity": moving_furniture_quantity,
            "number_of_floors": number_of_floors,
            "elevator_available": elevator_available in ["Yes", "Y", True],
        }
        # Execute RoutingService to calculate driving distance & time automatically
        if from_address and to_address:
            try:
                routing_svc = RoutingService()
                route_info = routing_svc.get_route_details(from_address, to_address)
                service_details["distance"] = route_info["distance_km"]
                service_details["estimated_distance_km"] = route_info["distance_km"]
                service_details["estimated_duration_minutes"] = route_info["duration_minutes"]
            except RoutingError as e:
                routing_error = f"Route Calculation Warning: {e!s}"
            except Exception as e:
                routing_error = f"Unable to calculate route distance ({e!s}). Standard base rates applied."

    elif service_type == "Cleaning":
        service_details = {
            "property_address": cleaning_property_address,
            "property_size": property_size,
            "cleaning_type": cleaning_type,
        }
    elif service_type == "Kitchen Installation":
        service_details = {
            "installation_address": installation_address,
            "kitchen_brand": kitchen_brand,
            "kitchen_dimensions": kitchen_dimensions,
            "old_kitchen_removed": False,
        }
    elif service_type == "Furniture Assembly":
        service_details = {
            "assembly_address": assembly_address,
            "furniture_quantity": assembly_furniture_quantity,
        }
    elif service_type == "Painting":
        service_details = {
            "property_address": painting_property_address,
            "number_of_rooms": number_of_rooms,
        }
    elif service_type in ["Plumbing", "Electrical"]:
        service_details = {
            "property_address": handyman_property_address,
            "problem_description": problem_description,
            "emergency": False,
        }

    active_routing_svc = None if routing_error else routing_svc
    try:
        pricing_breakdown = calculate_pricing_breakdown(
            service_type=service_type,
            service_details=service_details,
            additional_notes=additional_notes,
            discount_type=discount_type,
            routing_service=active_routing_svc,
        )
    except RoutingError:
        pricing_breakdown = calculate_pricing_breakdown(
            service_type=service_type,
            service_details=service_details,
            additional_notes=additional_notes,
            discount_type=discount_type,
            routing_service=None,
        )

    pricing_dict = pricing_breakdown.to_dict()

    form_data = {
        "customer_name": customer_name,
        "phone_number": phone_number,
        "email": email,
        "preferred_date": preferred_date,
        "additional_notes": additional_notes,
    }

    whatsapp_text = (
        f"Hello NR Property Services! I would like to confirm my quotation:\n"
        f"Customer: {customer_name}\n"
        f"Service: {service_type}\n"
        f"Preferred Date: {preferred_date}\n"
        f"Estimated Total: €{pricing_breakdown.total:.2f}\n"
        f"Please contact me at {phone_number} to arrange scheduling."
    )

    return templates.TemplateResponse(
        request=request,
        name="quote_result.html",
        context={
            "service_type": service_type,
            "pricing": pricing_dict,
            "route_info": route_info,
            "routing_error": routing_error,
            "form_data": form_data,
            "details_json": json.dumps(service_details),
            "whatsapp_text": whatsapp_text,
            "google_maps_api_key": get_maps_api_key(),
        },
    )


@router.post("/instant-quote/book", response_class=HTMLResponse)
async def submit_booking_from_quote(request: Request) -> Response:
    """Submits a customer quotation request directly to SQLite database bookings.db."""
    form_data = await request.form()
    
    customer_name = str(form_data.get("customer_name") or form_data.get("name") or "Valued Customer")
    phone_number = str(form_data.get("phone_number") or form_data.get("customer_phone") or "")
    email = str(form_data.get("email") or form_data.get("customer_email") or "")
    service_type = str(form_data.get("service_type") or form_data.get("service_name") or "Moving")
    preferred_date = str(form_data.get("preferred_date") or "Flexible / As Soon As Possible")
    additional_notes = str(form_data.get("additional_notes") or form_data.get("notes") or "")
    details_json_str = str(form_data.get("details_json") or "{}")

    try:
        service_details = json.loads(details_json_str) if details_json_str and details_json_str != "{}" else {}
    except Exception:
        service_details = {}

    if not service_details:
        if service_type == "Moving":
            if form_data.get("from_address"): service_details["from_address"] = str(form_data.get("from_address"))
            if form_data.get("to_address"): service_details["to_address"] = str(form_data.get("to_address"))
            if form_data.get("moving_furniture_quantity"): service_details["furniture_quantity"] = str(form_data.get("moving_furniture_quantity"))
            
            from_fl = form_data.get("from_floors")
            to_fl = form_data.get("to_floors")
            if from_fl is not None or to_fl is not None:
                service_details["from_floors"] = int(from_fl or 0)
                service_details["to_floors"] = int(to_fl or 0)
                service_details["number_of_floors"] = max(int(from_fl or 0), int(to_fl or 0))
            elif form_data.get("number_of_floors"):
                service_details["number_of_floors"] = str(form_data.get("number_of_floors"))

            from_el = form_data.get("from_elevator")
            to_el = form_data.get("to_elevator")
            if from_el or to_el:
                service_details["from_elevator"] = str(from_el or "Yes")
                service_details["to_elevator"] = str(to_el or "Yes")
                service_details["elevator_available"] = "Yes" if (from_el == "Yes" or to_el == "Yes") else "No"
            elif form_data.get("elevator_available"):
                service_details["elevator_available"] = str(form_data.get("elevator_available"))
        elif service_type == "Cleaning":
            if form_data.get("cleaning_property_address"): service_details["property_address"] = str(form_data.get("cleaning_property_address"))
            if form_data.get("property_size"): service_details["property_size"] = str(form_data.get("property_size"))
            if form_data.get("cleaning_type"): service_details["cleaning_type"] = str(form_data.get("cleaning_type"))
        elif service_type == "Kitchen Installation":
            if form_data.get("installation_address"): service_details["installation_address"] = str(form_data.get("installation_address"))
            if form_data.get("kitchen_brand"): service_details["kitchen_brand"] = str(form_data.get("kitchen_brand"))
            if form_data.get("kitchen_dimensions"): service_details["kitchen_dimensions"] = str(form_data.get("kitchen_dimensions"))
        elif service_type == "Furniture Assembly":
            if form_data.get("assembly_address"): service_details["assembly_address"] = str(form_data.get("assembly_address"))
            if form_data.get("assembly_furniture_quantity"): service_details["furniture_quantity"] = str(form_data.get("assembly_furniture_quantity"))
        elif service_type == "Painting":
            if form_data.get("painting_property_address"): service_details["property_address"] = str(form_data.get("painting_property_address"))
            if form_data.get("number_of_rooms"): service_details["number_of_rooms"] = str(form_data.get("number_of_rooms"))
            if form_data.get("ceiling_painting"): service_details["ceiling_painting"] = str(form_data.get("ceiling_painting"))
        elif service_type in ["Plumbing", "Electrical"]:
            if form_data.get("handyman_property_address"): service_details["property_address"] = str(form_data.get("handyman_property_address"))
            if form_data.get("problem_description"): service_details["problem_description"] = str(form_data.get("problem_description"))

    res = save_booking(
        customer_name=customer_name,
        phone_number=phone_number,
        service_type=service_type,
        preferred_date=preferred_date,
        service_details=service_details,
        additional_notes=additional_notes,
        email=email if email.strip() else None,
    )

    booking_id = res.get("booking_id", res.get("booking", {}).get("id"))

    # Attempt email notification dispatch (non-blocking, errors logged inside send_booking_notification)
    try:
        pricing_breakdown = calculate_pricing_breakdown(
            service_type=service_type,
            details=service_details,
        )
        total_price = pricing_breakdown.total
    except Exception:
        total_price = None

    booking_payload = {
        "booking_id": booking_id,
        "customer_name": customer_name,
        "phone_number": phone_number,
        "email": email if email.strip() else None,
        "service_type": service_type,
        "preferred_date": preferred_date,
        "service_details": service_details,
        "additional_notes": additional_notes,
        "total_price": total_price,
    }
    send_booking_notification(booking_payload)

    return templates.TemplateResponse(
        request=request,
        name="instant_quote.html",
        context={
            "active_page": "quote",
            "selected_service": service_type,
            "booking_success": True,
            "booking_id": booking_id,
            "booking_customer": customer_name,
            "booking_phone": phone_number,
            "google_maps_api_key": get_maps_api_key(),
        },
    )
