"""PDF Generator module for EverHome Experts platform.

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
    """Reusable PDF document generation engine for EverHome Experts."""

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

        estimated_crew = breakdown.get("estimated_crew", 2)
        estimated_duration = breakdown.get("estimated_duration_hours", 2.0)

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
                Paragraph("<b>Estimated Crew:</b>", self.body_style),
                Paragraph(f"{estimated_crew} Workers", self.body_style),
            ],
            [
                Paragraph("<b>Phone / Email:</b>", self.body_style),
                Paragraph(f"{phone} / {email}", self.body_style),
                Paragraph("<b>Estimated Duration:</b>", self.body_style),
                Paragraph(f"{estimated_duration} Hours", self.body_style),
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

        charges = breakdown.get("charges", {})
        table_rows = [["Line Item Description", "Amount (€)"]]

        if charges:
            for item_name, amt in charges.items():
                table_rows.append([item_name, f"€{amt:.2f}"])
        else:
            base_fee = breakdown.get("base_fee", 0.0)
            labor = breakdown.get("labor_cost", 0.0)
            travel = breakdown.get("travel_cost", 0.0)
            extra = breakdown.get("extra_charges", 0.0)
            table_rows.append(["Base Service Fee", f"€{base_fee:.2f}"])
            if labor > 0:
                table_rows.append(["Estimated Labor Cost", f"€{labor:.2f}"])
            if travel > 0:
                table_rows.append(["Travel Charge", f"€{travel:.2f}"])
            if extra > 0:
                table_rows.append(["Extra Charges", f"€{extra:.2f}"])

        subtotal = pricing_data.get("subtotal", breakdown.get("subtotal", 0.0))
        discount = pricing_data.get("discount", breakdown.get("discount", 0.0))
        vat = pricing_data.get(
            "tax", pricing_data.get("vat", breakdown.get("vat", 0.0))
        )
        total = pricing_data.get("total", breakdown.get("total", 0.0))

        table_rows.append(["Subtotal", f"€{subtotal:.2f}"])
        table_rows.append(
            [
                f"Discount ({pricing_data.get('discount_type', breakdown.get('discount_type', 'None'))})",
                f"-€{discount:.2f}",
            ]
        )
        table_rows.append(
            [
                f"VAT ({pricing_data.get('vat_percentage', breakdown.get('vat_percentage', 19.0))}%)",
                f"€{vat:.2f}",
            ]
        )
        table_rows.append(["ESTIMATED TOTAL", f"€{total:.2f}"])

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
            "distance, or additional on-site requirements. Thank you for choosing EverHome Experts."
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
        workers = inv.get("assigned_workers") or "None"
        vehicle = inv.get("assigned_vehicle") or "None"

        status_color = "#2F855A" if payment_status == "Paid" else "#C53030"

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
                Paragraph("<b>Assigned Workers:</b>", self.body_style),
                Paragraph(workers, self.body_style),
                Paragraph("<b>Payment Status:</b>", self.body_style),
                Paragraph(
                    f"<font color='{status_color}'><b>{payment_status}</b></font>",
                    self.body_style,
                ),
            ],
            [
                Paragraph("<b>Assigned Vehicle:</b>", self.body_style),
                Paragraph(vehicle, self.body_style),
                Paragraph("", self.body_style),
                Paragraph("", self.body_style),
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

        # Charges Breakdown Table
        elements.append(
            Paragraph(
                "<b>Final Services & Charges Breakdown</b>", self.section_heading
            )
        )

        charges = inv.get("charges", {})
        table_rows = [["Line Item Description", "Amount (€)"]]

        if charges:
            for item_name, amt in charges.items():
                table_rows.append([item_name, f"€{amt:.2f}"])
        else:
            table_rows.append(["Base Service Fee", f"€{inv.get('subtotal', 0.0):.2f}"])

        subtotal = float(inv.get("subtotal", 0.0))
        discount = float(inv.get("discount", 0.0))
        vat = float(inv.get("tax", inv.get("vat", 0.0)))
        total = float(inv.get("total", 0.0))
        disc_type = inv.get("discount_type", "None")
        vat_pct = inv.get("vat_percentage", 19.0)

        table_rows.append(["Subtotal", f"€{subtotal:.2f}"])
        table_rows.append([f"Discount ({disc_type})", f"-€{discount:.2f}"])
        table_rows.append([f"VAT ({vat_pct}%)", f"€{vat:.2f}"])
        table_rows.append(["TOTAL DUE", f"€{total:.2f}"])

        pricing_table = Table(table_rows, colWidths=[5.2 * inch, 2.0 * inch])
        ts = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1A365D")),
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
            "Bank Transfer: IBAN DE89 3704 0044 0532 0130 00 | BIC: COBADEFFXXX | EverHome Experts."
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
