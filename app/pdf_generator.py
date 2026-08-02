"""PDF Generator module for NR Property Services platform.

Generates official Quotation and Invoice PDF documents using ReportLab.
Saves documents in the `generated_documents/` directory.
"""

from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.business_config import get_business_config

DOCS_DIR = Path("generated_documents")


class PDFGenerator:
    """Reusable PDF document generation engine for NR Property Services."""

    def __init__(self, output_dir: Path | str = DOCS_DIR):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.styles = getSampleStyleSheet()
        self._setup_custom_styles()

    def _setup_custom_styles(self) -> None:
        self.title_style = ParagraphStyle(
            "DocTitle",
            parent=self.styles["Heading1"],
            fontSize=20,
            leading=24,
            textColor=colors.HexColor("#1A365D"),
            spaceAfter=4,
        )
        self.subtitle_style = ParagraphStyle(
            "DocSubtitle",
            parent=self.styles["Normal"],
            fontSize=9,
            leading=13,
            textColor=colors.HexColor("#4A5568"),
        )
        self.section_heading = ParagraphStyle(
            "SectionHeading",
            parent=self.styles["Heading2"],
            fontSize=11,
            leading=15,
            textColor=colors.HexColor("#2C5282"),
            spaceBefore=8,
            spaceAfter=4,
        )
        self.body_style = ParagraphStyle(
            "DocBody",
            parent=self.styles["Normal"],
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#2D3748"),
        )
        self.disclaimer_style = ParagraphStyle(
            "DocDisclaimer",
            parent=self.styles["Italic"],
            fontSize=8,
            leading=11,
            textColor=colors.HexColor("#718096"),
            spaceBefore=10,
        )

    def generate_quotation_pdf(
        self,
        booking_id: int,
        booking_data: dict[str, Any],
        pricing_data: dict[str, Any],
        filename: str | None = None,
    ) -> str:
        """Generates a quotation PDF document for a booking.

        Returns:
            Absolute path string of the generated PDF file.
        """
        if not filename:
            filename = f"Quotation_B{booking_id}.pdf"

        file_path = self.output_dir / filename
        file_path.parent.mkdir(parents=True, exist_ok=True)
        doc = SimpleDocTemplate(
            str(file_path),
            pagesize=letter,
            rightMargin=36,
            leftMargin=36,
            topMargin=36,
            bottomMargin=36,
        )

        elements = []

        # Header Block
        biz = get_business_config()
        elements.append(Paragraph(biz["business_name"], self.title_style))
        elements.append(
            Paragraph(
                "Professional Moving & Handyman Solutions | Berlin, Germany",
                self.subtitle_style,
            )
        )
        biz = get_business_config()
        elements.append(
            Paragraph(
                f"Contact: {biz['email']} | Phone: {biz['phone']}",
                self.subtitle_style,
            )
        )
        elements.append(Spacer(1, 8))
        elements.append(
            HRFlowable(
                width="100%",
                thickness=1.5,
                color=colors.HexColor("#2C5282"),
                spaceAfter=10,
            )
        )

        quote_num = f"QTE-2026-{booking_id:05d}"
        elements.append(
            Paragraph(f"<b>OFFICIAL QUOTATION #{quote_num}</b>", self.section_heading)
        )
        elements.append(Spacer(1, 4))

        # Metadata Table
        customer_name = booking_data.get("customer_name", "Valued Customer")
        phone = booking_data.get("phone_number", "N/A")
        email = booking_data.get("email", "N/A")
        service_type = booking_data.get("service_type", "N/A")
        pref_date = booking_data.get("preferred_date", "N/A")

        breakdown = pricing_data.get("pricing_breakdown", {})
        if not breakdown and "base_fee" in pricing_data:
            breakdown = pricing_data

        estimated_crew = breakdown.get("estimated_crew") or pricing_data.get("estimated_crew")
        estimated_duration = breakdown.get("estimated_duration_hours") or breakdown.get("estimated_duration") or pricing_data.get("estimated_duration")

        r3_right_title = "<b>Estimated Crew:</b>" if estimated_crew else ""
        r3_right_val = f"{estimated_crew} Workers" if estimated_crew else ""
        r4_right_title = "<b>Estimated Duration:</b>" if estimated_duration else ""
        r4_right_val = f"{estimated_duration} Hours" if estimated_duration else ""

        meta_data = [
            [
                Paragraph("<b>Quote Number:</b>", self.body_style),
                Paragraph(quote_num, self.body_style),
                Paragraph("<b>Service:</b>", self.body_style),
                Paragraph(service_type, self.body_style),
            ],
            [
                Paragraph("<b>Booking ID:</b>", self.body_style),
                Paragraph(str(booking_id), self.body_style),
                Paragraph("<b>Preferred Date:</b>", self.body_style),
                Paragraph(str(pref_date), self.body_style),
            ],
            [
                Paragraph("<b>Customer Name:</b>", self.body_style),
                Paragraph(customer_name, self.body_style),
                Paragraph(r3_right_title, self.body_style),
                Paragraph(r3_right_val, self.body_style),
            ],
            [
                Paragraph("<b>Phone / Email:</b>", self.body_style),
                Paragraph(f"{phone} / {email}", self.body_style),
                Paragraph(r4_right_title, self.body_style),
                Paragraph(r4_right_val, self.body_style),
            ],
        ]

        meta_table = Table(
            meta_data, colWidths=[1.3 * inch, 2.2 * inch, 1.4 * inch, 2.3 * inch]
        )
        meta_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F7FAFC")),
                    ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
                    ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#EDF2F7")),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        elements.append(meta_table)
        elements.append(Spacer(1, 10))

        # Line Items & Breakdown Table
        elements.append(
            Paragraph("<b>Cost Breakdown & Pricing</b>", self.section_heading)
        )

        table_rows = [["Line Item Description", "Amount (€)"]]

        base_fee = pricing_data.get("base_fee") or breakdown.get("base_fee")
        labor = pricing_data.get("labor_cost") or breakdown.get("labor_cost")
        travel = pricing_data.get("travel_cost") or breakdown.get("travel_cost")
        materials = pricing_data.get("materials_cost") or breakdown.get("materials_cost")
        discount = pricing_data.get("discount") or breakdown.get("discount")
        vat_pct = pricing_data.get("vat_percentage") or breakdown.get("vat_percentage")
        tax = pricing_data.get("tax") or breakdown.get("tax")
        total = pricing_data.get("total") or breakdown.get("total") or 0.0

        if base_fee is not None and float(base_fee) > 0:
            table_rows.append(["Base Fee", f"€{float(base_fee):.2f}"])
        if labor is not None and float(labor) > 0:
            table_rows.append(["Labour Cost", f"€{float(labor):.2f}"])
        if travel is not None and float(travel) > 0:
            table_rows.append(["Travel Cost", f"€{float(travel):.2f}"])
        if materials is not None and float(materials) > 0:
            table_rows.append(["Materials Cost", f"€{float(materials):.2f}"])
        if discount is not None and float(discount) > 0:
            table_rows.append(["Discount", f"-€{float(discount):.2f}"])
        if vat_pct is not None and float(vat_pct) > 0 and tax is not None and float(tax) > 0:
            table_rows.append([f"VAT ({float(vat_pct)}%)", f"€{float(tax):.2f}"])

        table_rows.append(["ESTIMATED TOTAL", f"€{float(total):.2f}"])

        pricing_table = Table(table_rows, colWidths=[5.2 * inch, 2.0 * inch])
        ts = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2C5282")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("ALIGN", (1, 0), (1, -1), "RIGHT"),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
            ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
            ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#EBF8FF")),
        ]
        pricing_table.setStyle(TableStyle(ts))
        elements.append(pricing_table)
        elements.append(Spacer(1, 10))

        # Disclaimer
        disclaimer_text = (
            "<b>Notice:</b> Estimated quotation. Final invoice may differ based on actual hours, "
            "distance, or additional on-site requirements. Thank you for choosing NR Property Services."
        )
        elements.append(Paragraph(disclaimer_text, self.disclaimer_style))

        doc.build(elements)
        return str(file_path.resolve())

    def generate_invoice_pdf(
        self,
        invoice_data: dict[str, Any],
        filename: str | None = None,
    ) -> str:
        """Generates an official invoice PDF document.

        Returns:
            Absolute path string of the generated PDF file.
        """
        inv = invoice_data.get("invoice", invoice_data)
        inv_num = inv.get("invoice_number", "INV-2026-00000")

        if not filename:
            filename = f"Invoice_{inv_num}.pdf"

        file_path = self.output_dir / filename
        file_path.parent.mkdir(parents=True, exist_ok=True)
        doc = SimpleDocTemplate(
            str(file_path),
            pagesize=letter,
            rightMargin=36,
            leftMargin=36,
            topMargin=36,
            bottomMargin=36,
        )

        elements = []

        # Header Block
        biz = get_business_config()
        elements.append(Paragraph(biz["business_name"], self.title_style))
        elements.append(
            Paragraph(
                "Professional Moving & Handyman Solutions | Berlin, Germany",
                self.subtitle_style,
            )
        )
        elements.append(
            Paragraph(
                f"Contact: {biz['email']} | Phone: {biz['phone']}",
                self.subtitle_style,
            )
        )
        elements.append(Spacer(1, 8))
        elements.append(
            HRFlowable(
                width="100%",
                thickness=1.5,
                color=colors.HexColor("#1A365D"),
                spaceAfter=10,
            )
        )

        elements.append(
            Paragraph(f"<b>TAX INVOICE #{inv_num}</b>", self.section_heading)
        )
        elements.append(Spacer(1, 4))

        # Metadata Table
        booking_id = inv.get("booking_id", "N/A")
        customer_name = inv.get("customer_name", "Valued Customer")
        service_type = inv.get("service_type", "N/A")
        created_at = inv.get("created_at_formatted", inv.get("created_at", "N/A"))
        due_date = inv.get("due_date_formatted", inv.get("due_date", "N/A"))
        payment_status = inv.get("payment_status", "Pending")
        workers = inv.get("assigned_workers") or inv.get("estimated_crew")
        vehicle = inv.get("assigned_vehicle")

        status_color = "#2F855A" if payment_status == "Paid" else "#C53030"

        r4_title = "<b>Assigned Workers:</b>" if workers and str(workers) not in ["None", "N/A", ""] else ""
        r4_val = f"{workers} Workers" if r4_title and str(workers).isdigit() else (str(workers) if r4_title else "")

        r5_title = "<b>Assigned Vehicle:</b>" if vehicle and str(vehicle) not in ["None", "N/A", ""] else ""
        r5_val = str(vehicle) if r5_title else ""

        meta_data = [
            [
                Paragraph("<b>Invoice Number:</b>", self.body_style),
                Paragraph(inv_num, self.body_style),
                Paragraph("<b>Service:</b>", self.body_style),
                Paragraph(service_type, self.body_style),
            ],
            [
                Paragraph("<b>Booking ID:</b>", self.body_style),
                Paragraph(str(booking_id), self.body_style),
                Paragraph("<b>Invoice Date:</b>", self.body_style),
                Paragraph(str(created_at), self.body_style),
            ],
            [
                Paragraph("<b>Customer Name:</b>", self.body_style),
                Paragraph(customer_name, self.body_style),
                Paragraph("<b>Due Date:</b>", self.body_style),
                Paragraph(str(due_date), self.body_style),
            ],
            [
                Paragraph("<b>Payment Status:</b>", self.body_style),
                Paragraph(
                    f"<font color='{status_color}'><b>{payment_status}</b></font>",
                    self.body_style,
                ),
                Paragraph(r4_title, self.body_style),
                Paragraph(r4_val, self.body_style),
            ],
        ]
        if r5_title:
            meta_data.append([
                Paragraph(r5_title, self.body_style),
                Paragraph(r5_val, self.body_style),
                Paragraph("", self.body_style),
                Paragraph("", self.body_style),
            ])

        meta_table = Table(
            meta_data, colWidths=[1.3 * inch, 2.2 * inch, 1.4 * inch, 2.3 * inch]
        )
        meta_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F7FAFC")),
                    ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
                    ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#EDF2F7")),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        elements.append(meta_table)
        elements.append(Spacer(1, 10))

        # Charges Breakdown Table
        elements.append(
            Paragraph(
                "<b>Final Services & Charges Breakdown</b>", self.section_heading
            )
        )

        breakdown = inv.get("breakdown", {}) or inv.get("charges", {})
        if not isinstance(breakdown, dict):
            breakdown = {}

        table_rows = [["Line Item Description", "Amount (€)"]]

        base_fee = breakdown.get("base_fee") if "base_fee" in breakdown else inv.get("base_fee")
        if base_fee is None and "Base Service" in breakdown:
            base_fee = breakdown.get("Base Service")
        if base_fee is None and "Base Service Fee" in breakdown:
            base_fee = breakdown.get("Base Service Fee")

        labor = breakdown.get("labor_cost") if "labor_cost" in breakdown else inv.get("labor_cost")
        travel = breakdown.get("travel_cost") if "travel_cost" in breakdown else inv.get("travel_cost")
        materials = breakdown.get("materials_cost") if "materials_cost" in breakdown else inv.get("materials_cost")

        discount = inv.get("discount") or breakdown.get("discount")
        vat_pct = inv.get("vat_percentage") or breakdown.get("vat_percentage")
        tax = inv.get("tax") or inv.get("vat") or breakdown.get("vat")
        total = inv.get("total") or breakdown.get("total") or 0.0

        has_explicit_breakdown = any(x is not None for x in [base_fee, labor, travel, materials])

        if has_explicit_breakdown:
            if base_fee is not None and float(base_fee) > 0:
                table_rows.append(["Base Fee", f"€{float(base_fee):.2f}"])
            if labor is not None and float(labor) > 0:
                table_rows.append(["Labour Cost", f"€{float(labor):.2f}"])
            if travel is not None and float(travel) > 0:
                table_rows.append(["Travel Cost", f"€{float(travel):.2f}"])
            if materials is not None and float(materials) > 0:
                table_rows.append(["Materials Cost", f"€{float(materials):.2f}"])
        else:
            charges = inv.get("charges", {})
            if charges and isinstance(charges, dict):
                for item_name, amt in charges.items():
                    if amt is not None and float(amt) > 0:
                        table_rows.append([item_name, f"€{float(amt):.2f}"])
            elif inv.get("subtotal") and float(inv.get("subtotal")) > 0:
                table_rows.append(["Base Service Fee", f"€{float(inv.get('subtotal')):.2f}"])

        if discount is not None and float(discount) > 0:
            table_rows.append(["Discount", f"-€{float(discount):.2f}"])
        if vat_pct is not None and float(vat_pct) > 0 and tax is not None and float(tax) > 0:
            table_rows.append([f"VAT ({float(vat_pct)}%)", f"€{float(tax):.2f}"])

        table_rows.append(["TOTAL DUE", f"€{float(total):.2f}"])

        pricing_table = Table(table_rows, colWidths=[5.2 * inch, 2.0 * inch])
        ts = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2C5282")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("ALIGN", (1, 0), (1, -1), "RIGHT"),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
            ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
            (
                "BACKGROUND",
                (0, -1),
                (-1, -1),
                colors.HexColor("#FEFCBF")
                if payment_status == "Pending"
                else colors.HexColor("#C6F6D5"),
            ),
        ]
        pricing_table.setStyle(TableStyle(ts))
        elements.append(pricing_table)
        elements.append(Spacer(1, 10))

        # Payment Notice
        notice_text = (
            "<b>Payment Information:</b> Please remit payment by the due date referencing your Invoice Number. "
            "Bank Transfer: IBAN DE89 3704 0044 0532 0130 00 | BIC: COBADEFFXXX | NR Property Services."
        )
        elements.append(Paragraph(notice_text, self.disclaimer_style))

        doc.build(elements)
        return str(file_path.resolve())


# Helper module level functions
_default_generator = PDFGenerator()


def generate_quotation_pdf(
    booking_id: int,
    booking_data: dict[str, Any],
    pricing_data: dict[str, Any],
    filename: str | None = None,
) -> str:
    """Module-level function to generate quotation PDF."""
    return _default_generator.generate_quotation_pdf(
        booking_id=booking_id,
        booking_data=booking_data,
        pricing_data=pricing_data,
        filename=filename,
    )


def generate_invoice_pdf(
    invoice_data: dict[str, Any],
    filename: str | None = None,
) -> str:
    """Module-level function to generate invoice PDF."""
    return _default_generator.generate_invoice_pdf(
        invoice_data=invoice_data,
        filename=filename,
    )
