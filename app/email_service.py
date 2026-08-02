"""Email Notification Module for NR Property Services.

Handles sending booking email notifications to the operations team (bookings@example.com)
using the Resend API when new customer bookings are submitted.
"""

import json
import logging
import os
from pathlib import Path
from typing import Any

import resend

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

logger = logging.getLogger(__name__)

DEFAULT_RECIPIENT_EMAIL = "bookings@example.com"
DEFAULT_SENDER_EMAIL = "bookings@example.com"


def get_email_config() -> dict[str, str]:
    """Retrieves email configuration from environment variables."""
    return {
        "api_key": os.environ.get("RESEND_API_KEY", "").strip(),
        "recipient": os.environ.get("BOOKING_NOTIFICATION_EMAIL", DEFAULT_RECIPIENT_EMAIL).strip(),
        "sender": os.environ.get("SENDER_EMAIL", DEFAULT_SENDER_EMAIL).strip(),
    }


def send_booking_notification(booking_data: dict[str, Any]) -> bool:
    """Sends a booking notification email to the operations team.

    Args:
        booking_data: Dictionary containing booking details (id/booking_id, customer_name,
            phone_number, email, service_type, preferred_date, total_price, additional_notes,
            service_details).

    Returns:
        True if email was successfully sent, False otherwise. (Does not raise exceptions).
    """
    config = get_email_config()
    api_key = config["api_key"]
    recipient = config["recipient"]
    sender = config["sender"]

    booking_id = booking_data.get("booking_id") or booking_data.get("id") or "N/A"
    customer_name = booking_data.get("customer_name", "N/A")
    phone_number = booking_data.get("phone_number", "N/A")
    customer_email = booking_data.get("email") or "Not provided"
    service_type = booking_data.get("service_type", "N/A")
    preferred_date = booking_data.get("preferred_date", "N/A")
    notes = booking_data.get("additional_notes") or "None"

    total_val = booking_data.get("total_price") or booking_data.get("pricing_total")
    if total_val is not None:
        try:
            total_str = f"€{float(total_val):.2f}"
        except (ValueError, TypeError):
            total_str = str(total_val)
    else:
        total_str = "Quote generated on request"

    service_details = booking_data.get("service_details") or {}
    if isinstance(service_details, dict) and service_details:
        details_str = json.dumps(service_details, indent=2)
    elif service_details:
        details_str = str(service_details)
    else:
        details_str = "Standard service request"

    if not api_key:
        logger.warning(
            "RESEND_API_KEY environment variable is not set. Skipping booking notification email for Booking #%s.",
            booking_id,
        )
        return False

    resend.api_key = api_key
    subject = f"New Booking Request #{booking_id} - {service_type} ({customer_name})"

    text_body = f"""
NEW BOOKING REQUEST RECEIVED - NR PROPERTY SERVICES
===================================================

Booking ID: #{booking_id}
Customer Name: {customer_name}
Phone Number: {phone_number}
Customer Email: {customer_email}
Service Type: {service_type}
Preferred Date: {preferred_date}
Estimated Total: {total_str}

Additional Notes:
{notes}

Service Details:
{details_str}
"""

    html_body = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <style>
            body {{ font-family: Arial, sans-serif; color: #2d3748; line-height: 1.6; background-color: #f7fafc; padding: 20px; }}
            .container {{ max-width: 600px; margin: 0 auto; background: #ffffff; padding: 24px; border-radius: 8px; border: 1px solid #e2e8f0; }}
            .header {{ background-color: #1a365d; color: #ffffff; padding: 16px; border-radius: 6px; text-align: center; margin-bottom: 20px; }}
            .header h2 {{ margin: 0; font-size: 20px; }}
            .table {{ width: 100%; border-collapse: collapse; margin-bottom: 20px; }}
            .table th, .table td {{ padding: 10px; border-bottom: 1px solid #edf2f7; text-align: left; }}
            .table th {{ background-color: #f8fafc; font-weight: bold; color: #4a5568; width: 35%; }}
            .notes {{ background: #fffbeb; border-left: 4px solid #f59e0b; padding: 12px; margin-bottom: 20px; border-radius: 4px; }}
            .footer {{ text-align: center; font-size: 12px; color: #718096; margin-top: 20px; }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h2>NR Property Services — New Booking Request</h2>
            </div>
            
            <table class="table">
                <tr><th>Booking ID:</th><td><strong>#{booking_id}</strong></td></tr>
                <tr><th>Customer Name:</th><td>{customer_name}</td></tr>
                <tr><th>Phone Number:</th><td>{phone_number}</td></tr>
                <tr><th>Customer Email:</th><td>{customer_email}</td></tr>
                <tr><th>Service Type:</th><td>{service_type}</td></tr>
                <tr><th>Preferred Date:</th><td>{preferred_date}</td></tr>
                <tr><th>Estimated Total:</th><td><strong>{total_str}</strong></td></tr>
            </table>

            <h4>Additional Notes</h4>
            <div class="notes">
                {notes}
            </div>

            <h4>Service Details</h4>
            <pre style="background: #f8fafc; padding: 10px; border-radius: 4px; overflow-x: auto;">{details_str}</pre>

            <div class="footer">
                <p>NR Property Services Operations Platform &bull; Berlin, Germany</p>
            </div>
        </div>
    </body>
    </html>
    """

    try:
        resend.Emails.send(
            {
                "from": sender,
                "to": [recipient],
                "subject": subject,
                "text": text_body.strip(),
                "html": html_body.strip(),
            }
        )
        logger.info(
            "Booking notification email successfully sent for Booking #%s to %s.",
            booking_id,
            recipient,
        )
        return True
    except Exception as exc:
        logger.error(
            "Failed to send booking notification email for Booking #%s: %s",
            booking_id,
            exc,
            exc_info=True,
        )
        return False


def send_quotation_email(booking_data: dict[str, Any], pdf_path: str) -> bool:
    """Sends a quotation PDF email to the customer using Resend.

    Args:
        booking_data: Dictionary containing booking details (id/booking_id, customer_name, email).
        pdf_path: Path to the generated quotation PDF file.

    Returns:
        True if sent successfully, False otherwise.
    """
    config = get_email_config()
    api_key = config["api_key"]
    sender = config["sender"]

    booking_id = booking_data.get("booking_id") or booking_data.get("id") or "N/A"
    customer_name = booking_data.get("customer_name") or "Customer"
    customer_email = booking_data.get("email")

    if not customer_email or "@" not in customer_email:
        msg = f"Customer email is missing or invalid for Booking #{booking_id}."
        logger.warning(msg)
        return False, msg

    if not api_key:
        msg = f"RESEND_API_KEY environment variable is not set for Booking #{booking_id}."
        logger.warning(msg)
        return False, msg

    pdf_file = Path(pdf_path)
    if not pdf_file.exists():
        msg = f"Quotation PDF file not found at {pdf_path} for Booking #{booking_id}."
        logger.error(msg)
        return False, msg

    try:
        with open(pdf_file, "rb") as f:
            pdf_bytes = list(f.read())
    except Exception as e:
        msg = f"Failed to read quotation PDF file at {pdf_path}: {e}"
        logger.error(msg)
        return False, msg

    resend.api_key = api_key
    subject = "NR Property Services - Your Quotation"

    text_body = f"""Dear {customer_name},

Thank you for choosing NR Property Services.

Please find your quotation attached.

If you are happy to proceed, simply reply to this email or contact us.

Kind regards,

NR Property Services"""

    html_body = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <style>
        body {{ font-family: Arial, sans-serif; color: #2d3748; line-height: 1.6; padding: 20px; }}
        .container {{ max-width: 600px; margin: 0 auto; background: #ffffff; padding: 24px; border-radius: 8px; border: 1px solid #e2e8f0; }}
        .footer {{ margin-top: 24px; font-size: 13px; color: #718096; }}
    </style>
</head>
<body>
    <div class="container">
        <p>Dear {customer_name},</p>
        <p>Thank you for choosing <strong>NR Property Services</strong>.</p>
        <p>Please find your quotation attached.</p>
        <p>If you are happy to proceed, simply reply to this email or contact us.</p>
        <div class="footer">
            <p>Kind regards,<br><strong>NR Property Services</strong></p>
        </div>
    </div>
</body>
</html>"""

    attachments = [
        {
            "filename": f"Quotation_B{booking_id}.pdf",
            "content": pdf_bytes,
        }
    ]

    try:
        resend.Emails.send(
            {
                "from": sender,
                "to": [customer_email],
                "subject": subject,
                "text": text_body,
                "html": html_body,
                "attachments": attachments,
            }
        )
        logger.info(
            "Quotation PDF email successfully sent for Booking #%s to %s.",
            booking_id,
            customer_email,
        )
        return True, None
    except Exception as exc:
        err_msg = str(exc)
        logger.error(
            "Failed to send quotation email for Booking #%s to %s: %s",
            booking_id,
            customer_email,
            exc,
            exc_info=True,
        )
        return False, err_msg

