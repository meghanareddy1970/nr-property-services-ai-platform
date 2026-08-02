"""Owner Dashboard module for NR Property Services platform.

Provides a unified, modular entry point for business owners to manage
Overview, Bookings, Quotations, Operations, Billing, Analytics, and PDF Generation.
"""

import datetime
from pathlib import Path
from typing import Any

from app.pdf_generator import PDFGenerator
from app.tools import (
    archive_booking,
    assign_vehicle,
    assign_workers,
    calculate_invoice,
    delete_booking_permanently,
    generate_invoice,
    get_all_bookings,
    get_booking,
    get_business_kpis,
    get_business_summary,
    get_invoice,
    get_invoices,
    get_monthly_trends,
    get_operations_analytics,
    get_payment_analytics,
    get_revenue_analytics,
    get_service_analytics,
    mark_booking_paid,
    mark_invoice_paid,
    restore_booking,
    send_quotation,
    update_booking_status,
)


class OwnerDashboard:
    """Unified manager and entry point for business owners."""

    # --- 1. Overview ---
    def get_overview(self) -> dict[str, Any]:
        """Aggregates overview metrics: Business Summary, Revenue, Active Jobs, Unpaid Invoices, and Business Health."""
        summary = get_business_summary()
        revenue = get_revenue_analytics()
        operations = get_operations_analytics()
        payments = get_payment_analytics()
        kpis = get_business_kpis()

        if summary.get("status") != "success":
            return summary

        unpaid_cnt = payments.get("pending_invoices_count", 0)
        outstanding_amt = payments.get("outstanding_revenue_amount", 0.0)
        cancellation_rate = kpis.get("cancellation_rate_percentage", 0.0)
        completion_rate = kpis.get("completion_rate_percentage", 0.0)
        collection_rate = kpis.get("payment_collection_rate_percentage", 0.0)
        total_invoices = summary.get("total_invoices", 0)

        # Effective collection rate: 100% if no invoices generated yet and 0 unpaid
        if total_invoices == 0 and unpaid_cnt == 0:
            effective_collection_rate = 100.0
        else:
            effective_collection_rate = collection_rate

        # 🔴 Critical condition: >3 unpaid, collection rate <70%, or high outstanding balance >1000€
        if unpaid_cnt > 3 or (total_invoices > 0 and effective_collection_rate < 70.0) or outstanding_amt > 1000.0 or cancellation_rate > 20.0:
            health = "Critical"
            health_badge = "Critical"
            if unpaid_cnt > 3:
                reason = f"{unpaid_cnt} unpaid invoices outstanding"
            elif total_invoices > 0 and effective_collection_rate < 70.0:
                reason = f"Collection Rate: {effective_collection_rate:.0f}%"
            elif outstanding_amt > 1000.0:
                reason = f"High outstanding balance (€{outstanding_amt:.2f})"
            else:
                reason = f"High cancellation rate ({cancellation_rate:.0f}%)"
        # 🟢 Healthy condition: All invoices paid, 0 unpaid, 0€ outstanding, collection rate >= 90%
        elif unpaid_cnt == 0 and outstanding_amt == 0.0 and effective_collection_rate >= 90.0:
            health = "Healthy"
            health_badge = "Healthy"
            reason = "✓ All invoices paid"
        # 🟡 Attention condition: 1-3 unpaid invoices, collection rate 70%-90%, or non-critical balance
        else:
            health = "Attention"
            health_badge = "Attention"
            if unpaid_cnt > 0:
                reason = f"{unpaid_cnt} unpaid invoice{'s' if unpaid_cnt > 1 else ''} require follow-up"
            elif effective_collection_rate < 90.0:
                reason = f"Collection Rate: {effective_collection_rate:.0f}%"
            else:
                reason = f"Outstanding balance: €{outstanding_amt:.2f}"

        active_jobs = (
            operations.get("status_counts", {}).get("Confirmed", 0)
            + operations.get("status_counts", {}).get("In Progress", 0)
        )

        return {
            "status": "success",
            "business_summary": summary,
            "revenue": {
                "total_revenue": revenue.get("total_revenue", 0.0),
                "revenue_this_month": revenue.get("revenue_this_month", 0.0),
                "average_invoice_value": revenue.get("average_invoice_value", 0.0),
            },
            "active_jobs": active_jobs,
            "unpaid_invoices": {
                "count": payments.get("pending_invoices_count", 0),
                "outstanding_amount": payments.get("outstanding_revenue_amount", 0.0),
            },
            "business_health": {
                "status": health,
                "badge": health_badge,
                "reason": reason,
                "completion_rate_percentage": completion_rate,
                "cancellation_rate_percentage": cancellation_rate,
                "collection_rate_percentage": effective_collection_rate,
            },
        }

    # --- 2. Bookings ---
    def list_bookings(self) -> dict[str, Any]:
        """Lists all bookings in the system."""
        return get_all_bookings()

    def get_booking_details(self, booking_id: int) -> dict[str, Any]:
        """Retrieves details of a specific booking."""
        return get_booking(booking_id)

    def mark_booking_paid(self, booking_id: int) -> dict[str, Any]:
        """Marks a booking as paid in the system."""
        return mark_booking_paid(booking_id)

    def archive_booking(self, booking_id: int) -> dict[str, Any]:
        """Archives a booking without deleting data."""
        return archive_booking(booking_id)

    def restore_booking(self, booking_id: int) -> dict[str, Any]:
        """Restores an archived booking to active status."""
        return restore_booking(booking_id)

    def delete_booking_permanently(self, booking_id: int, confirm_text: str) -> dict[str, Any]:
        """Permanently deletes an archived booking after confirmation."""
        return delete_booking_permanently(booking_id, confirm_text)

    # --- 3. Quotations ---
    def generate_quotation(
        self, booking_id: int, discount_type: str = "None"
    ) -> dict[str, Any]:
        """Generates a quotation structure based on saved manual quotation pricing."""
        booking_res = get_booking(booking_id)
        if booking_res.get("status") != "success":
            return booking_res

        booking = booking_res["booking"]
        q_details = booking.get("quotation_details")

        if not q_details or not isinstance(q_details, dict):
            return {
                "status": "success",
                "quotation": {
                    "booking_id": booking_id,
                    "customer_name": booking.get("customer_name"),
                    "service_type": booking.get("service_type"),
                    "service_details": booking.get("service_details"),
                    "status": "Not Prepared",
                    "base_fee": None,
                    "estimated_crew": None,
                    "estimated_duration": None,
                    "labor_cost": None,
                    "travel_cost": None,
                    "materials_cost": None,
                    "discount": None,
                    "vat_percentage": None,
                    "subtotal": None,
                    "tax": None,
                    "total": None,
                    "pricing_breakdown": {},
                },
            }

        base_fee = q_details.get("base_fee")
        labor_cost = q_details.get("labor_cost")
        travel_cost = q_details.get("travel_cost")
        materials_cost = q_details.get("materials_cost")
        discount = q_details.get("discount")
        vat_percentage = q_details.get("vat_percentage")
        estimated_crew = q_details.get("estimated_crew")
        estimated_duration = q_details.get("estimated_duration")

        subtotal = (base_fee or 0.0) + (labor_cost or 0.0) + (travel_cost or 0.0) + (materials_cost or 0.0)
        discount_val = discount or 0.0
        discounted_subtotal = max(0.0, subtotal - discount_val)
        tax = discounted_subtotal * ((vat_percentage or 0.0) / 100.0) if vat_percentage is not None else 0.0
        total = discounted_subtotal + tax

        breakdown = {
            "base_fee": base_fee,
            "estimated_crew": estimated_crew,
            "estimated_duration_hours": estimated_duration,
            "labor_cost": labor_cost,
            "travel_cost": travel_cost,
            "materials_cost": materials_cost,
            "discount": discount_val,
            "vat_percentage": vat_percentage,
            "subtotal": subtotal,
            "tax": tax,
            "total": total,
        }

        return {
            "status": "success",
            "quotation": {
                "booking_id": booking_id,
                "customer_name": booking.get("customer_name"),
                "service_type": booking.get("service_type"),
                "service_details": booking.get("service_details"),
                "status": q_details.get("status", "Ready"),
                "base_fee": base_fee,
                "estimated_crew": estimated_crew,
                "estimated_duration": estimated_duration,
                "labor_cost": labor_cost,
                "travel_cost": travel_cost,
                "materials_cost": materials_cost,
                "discount": discount,
                "vat_percentage": vat_percentage,
                "subtotal": subtotal,
                "tax": tax,
                "total": total,
                "pricing_breakdown": breakdown,
            },
        }

    def view_quotation(
        self, booking_id: int, discount_type: str = "None"
    ) -> dict[str, Any]:
        """Views quotation breakdown for a booking."""
        return self.generate_quotation(booking_id, discount_type=discount_type)

    def send_quotation(
        self, booking_id: int, send_email: bool = False, send_whatsapp: bool = False
    ) -> dict[str, Any]:
        """Sends quotation via Email and/or WhatsApp."""
        return send_quotation(booking_id, send_email=send_email, send_whatsapp=send_whatsapp)

    # --- 4. Operations ---
    def assign_workers(self, booking_id: int, workers: str) -> dict[str, Any]:
        """Assigns workers to a booking."""
        return assign_workers(booking_id, workers)

    def assign_vehicle(self, booking_id: int, vehicle: str) -> dict[str, Any]:
        """Assigns a vehicle to a booking."""
        return assign_vehicle(booking_id, vehicle)

    def update_job_status(self, booking_id: int, status: str) -> dict[str, Any]:
        """Updates the status of a job."""
        return update_booking_status(booking_id, status)

    # --- 5. Billing ---
    def generate_invoice(
        self, booking_id: int, discount_type: str = "None"
    ) -> dict[str, Any]:
        """Generates and stores an official invoice for a booking."""
        return generate_invoice(booking_id, discount_type=discount_type)

    def view_invoices(self) -> dict[str, Any]:
        """Views all stored invoices."""
        return get_invoices()

    def mark_invoice_paid(self, invoice_number: str) -> dict[str, Any]:
        """Marks an invoice as paid."""
        return mark_invoice_paid(invoice_number)

    # --- 6. Analytics ---
    def get_business_kpis(self) -> dict[str, Any]:
        """Retrieves core business KPIs."""
        return get_business_kpis()

    def get_revenue_analytics(self) -> dict[str, Any]:
        """Retrieves revenue analytics."""
        return get_revenue_analytics()

    def get_service_analytics(self) -> dict[str, Any]:
        """Retrieves service popularity analytics."""
        return get_service_analytics()

    def get_monthly_trends(self) -> dict[str, Any]:
        """Retrieves monthly trend analytics."""
        return get_monthly_trends()

    # --- 7. PDF Documents ---
    def generate_quotation_pdf(
        self,
        booking_id: int,
        discount_type: str = "None",
        pdf_dir: Path | str = Path("generated_documents"),
    ) -> dict[str, Any]:
        """Generates a Quotation PDF document for a booking."""
        quote_res = self.generate_quotation(booking_id, discount_type=discount_type)
        if quote_res.get("status") != "success":
            return quote_res

        booking_res = get_booking(booking_id)
        if booking_res.get("status") != "success":
            return booking_res

        pdf_gen = PDFGenerator(output_dir=Path(pdf_dir))
        file_path = pdf_gen.generate_quotation_pdf(
            booking_id=booking_id,
            booking_data=booking_res["booking"],
            pricing_data=quote_res["quotation"],
        )

        return {
            "status": "success",
            "message": "Quotation PDF generated successfully.",
            "file_path": file_path,
            "booking_id": booking_id,
        }

    def generate_invoice_pdf(
        self,
        invoice_number: str,
        pdf_dir: Path | str = Path("generated_documents"),
    ) -> dict[str, Any]:
        """Generates or retrieves an existing Invoice PDF document."""
        out_dir = Path(pdf_dir)
        filename = f"Invoice_{invoice_number}.pdf"
        target_file = out_dir / filename

        if target_file.exists():
            return {
                "status": "success",
                "message": "Existing invoice PDF retrieved.",
                "file_path": str(target_file.resolve()),
                "invoice_number": invoice_number,
                "cached": True,
            }

        inv_res = get_invoice(invoice_number)
        if inv_res.get("status") != "success":
            return inv_res

        generator = PDFGenerator(output_dir=out_dir)
        file_path = generator.generate_invoice_pdf(
            invoice_data=inv_res["invoice"],
            filename=filename,
        )

        return {
            "status": "success",
            "message": "Invoice PDF generated successfully.",
            "file_path": file_path,
            "invoice_number": invoice_number,
            "cached": False,
        }

    def list_generated_documents(
        self, pdf_dir: Path | str = Path("generated_documents")
    ) -> dict[str, Any]:
        """Lists generated PDF documents with metadata, aggregating filesystem files and database records."""
        out_dir = Path(pdf_dir)
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass

        quotations = []
        invoices = []
        seen_quote_filenames = set()
        seen_inv_filenames = set()

        if out_dir.exists():
            for p in sorted(out_dir.glob("*.pdf")):
                stat = p.stat()
                created_dt = datetime.datetime.fromtimestamp(stat.st_mtime)
                created_date_str = created_dt.strftime("%Y-%m-%d %H:%M:%S")

                name = p.name
                if name.startswith("Quotation_B"):
                    b_id_str = name.replace("Quotation_B", "").replace(".pdf", "")
                    booking_id = int(b_id_str) if b_id_str.isdigit() else b_id_str
                    quotations.append(
                        {
                            "filename": name,
                            "file_path": str(p.resolve()),
                            "created_date": created_date_str,
                            "booking_id": booking_id,
                            "file_size_bytes": stat.st_size,
                        }
                    )
                    seen_quote_filenames.add(name)
                elif name.startswith("Invoice_"):
                    inv_num = name.replace("Invoice_", "").replace(".pdf", "")
                    invoices.append(
                        {
                            "filename": name,
                            "file_path": str(p.resolve()),
                            "created_date": created_date_str,
                            "invoice_number": inv_num,
                            "file_size_bytes": stat.st_size,
                        }
                    )
                    seen_inv_filenames.add(name)

        # Include invoices from database if not already found on disk
        invs_res = self.view_invoices()
        if invs_res.get("status") == "success":
            for inv in invs_res.get("invoices", []):
                inv_num = inv.get("invoice_number")
                if not inv_num:
                    continue
                filename = f"Invoice_{inv_num}.pdf"
                if filename not in seen_inv_filenames:
                    invoices.append(
                        {
                            "filename": filename,
                            "file_path": str((out_dir / filename).resolve()),
                            "created_date": inv.get("created_at") or "Stored Invoice",
                            "invoice_number": inv_num,
                            "file_size_bytes": 3500,  # Estimated size
                        }
                    )
                    seen_inv_filenames.add(filename)

        # Include quotations from database bookings if not already found on disk
        bookings_res = self.list_bookings()
        if bookings_res.get("status") == "success":
            for b in bookings_res.get("bookings", []):
                b_id = b.get("id")
                q_details = b.get("quotation_details")
                if not b_id or not q_details or not isinstance(q_details, dict):
                    continue
                has_pricing = any(
                    q_details.get(k) is not None
                    for k in ("base_fee", "labor_cost", "travel_cost", "materials_cost", "subtotal", "total")
                )
                if has_pricing or q_details.get("status") in ("Ready", "Quotation Sent"):
                    filename = f"Quotation_B{b_id}.pdf"
                    if filename not in seen_quote_filenames:
                        quotations.append(
                            {
                                "filename": filename,
                                "file_path": str((out_dir / filename).resolve()),
                                "created_date": q_details.get("quotation_sent_at") or b.get("created_at") or "Stored Quote",
                                "booking_id": b_id,
                                "file_size_bytes": 3200,  # Estimated size
                            }
                        )
                        seen_quote_filenames.add(filename)

        return {
            "status": "success",
            "quotation_pdfs": quotations,
            "invoice_pdfs": invoices,
            "total_documents": len(quotations) + len(invoices),
        }
