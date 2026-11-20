"""
High-quality PDF generation for Govt. Islamia Graduate College Fee System.
- A4 3-copy Counterfoil Challan (Bank, College, Student copies)
- Batch multi-page Challan printing for an entire class
- Official Payment Receipt PDF
- Tabular Reports PDF export
"""
import io
import os
import qrcode
from decimal import Decimal
from django.utils import timezone

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape, letter
from reportlab.lib.units import inch, mm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak, KeepTogether
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT, TA_JUSTIFY
from reportlab.graphics.barcode import createBarcodeDrawing
from reportlab.pdfgen import canvas

from fees.models import CollegeBankConfig


def amount_to_words(amount):
    """
    Converts numeric PKR currency into words (Pakistani numbering: Lakh, Thousand, etc.)
    """
    try:
        n = int(round(Decimal(str(amount))))
    except Exception:
        return "Zero Rupees Only"

    if n == 0:
        return "Zero Rupees Only"

    units = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
             "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
             "Seventeen", "Eighteen", "Nineteen"]
    tens = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]

    def convert_below_thousand(num):
        words = []
        if num >= 100:
            words.append(units[num // 100] + " Hundred")
            num %= 100
        if num >= 20:
            words.append(tens[num // 10] + (" " + units[num % 10] if num % 10 != 0 else ""))
        elif num > 0:
            words.append(units[num])
        return " ".join(words)

    parts = []
    # Crores (10,000,000)
    if n >= 10000000:
        cr = n // 10000000
        parts.append(convert_below_thousand(cr) + " Crore")
        n %= 10000000

    # Lakhs (100,000)
    if n >= 100000:
        lk = n // 100000
        parts.append(convert_below_thousand(lk) + " Lakh")
        n %= 100000

    # Thousands (1,000)
    if n >= 1000:
        th = n // 1000
        parts.append(convert_below_thousand(th) + " Thousand")
        n %= 1000

    if n > 0:
        parts.append(convert_below_thousand(n))

    return "Rupees " + " ".join(parts) + " Only"


class NumberedCanvas(canvas.Canvas):
    """Canvas supporting page numbers and cutting lines between counterfoils."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            # Draw cutting divider lines for 3-part counterfoil (A4 landscape: 841.89 x 595.27 pt)
            if getattr(self, '_is_challan_page', False):
                self.saveState()
                self.setStrokeColor(colors.HexColor('#999999'))
                self.setLineWidth(0.75)
                self.setDash(3, 3)
                # First divider at 1/3 width (~280 pt)
                self.line(280, 20, 280, 575)
                # Second divider at 2/3 width (~561 pt)
                self.line(561, 20, 561, 575)
                self.restoreState()
            super().showPage()
        super().save()


def build_counterfoil_flowables(challan, copy_title, bank_config, width=255):
    """
    Builds the visual flowable elements for a single counterfoil (Bank, College, or Student Copy).
    Width: ~255 pt.
    """
    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        'CounterTitle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8.5,
        leading=10.5,
        alignment=TA_CENTER,
        textColor=colors.HexColor('#002B49')
    )
    sub_style = ParagraphStyle(
        'CounterSub',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=7,
        leading=8.5,
        alignment=TA_CENTER,
        textColor=colors.HexColor('#333333')
    )
    badge_style = ParagraphStyle(
        'CounterBadge',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8,
        leading=9.5,
        alignment=TA_CENTER,
        textColor=colors.white
    )
    body_bold = ParagraphStyle(
        'CounterBodyBold',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=6.5,
        leading=8,
    )
    body_norm = ParagraphStyle(
        'CounterBodyNorm',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=6.5,
        leading=8,
    )

    elements = []

    # 1. Header
    elements.append(Paragraph("GOVT. ISLAMIA GRADUATE COLLEGE", title_style))
    elements.append(Paragraph("CIVIL LINES, LAHORE", sub_style))
    elements.append(Paragraph("BS Department Fee Challan", sub_style))
    elements.append(Spacer(1, 2))

    # Copy badge (Bank / College / Student)
    badge_color = '#005a9c' if copy_title == 'BANK COPY' else ('#1b5e20' if copy_title == 'COLLEGE COPY' else '#b71c1c')
    badge_table = Table(
        [[Paragraph(f"<b>[ {copy_title} ]</b>", badge_style)]],
        colWidths=[width],
        rowHeights=[14]
    )
    badge_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor(badge_color)),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
        ('TOPPADDING', (0, 0), (-1, -1), 1),
    ]))
    elements.append(badge_table)
    elements.append(Spacer(1, 3))

    # 2. Bank Details Box
    bank_text = (
        f"<b>Bank:</b> {bank_config.bank_name} ({bank_config.branch_name})<br/>"
        f"<b>A/C Title:</b> {bank_config.account_title}<br/>"
        f"<b>A/C No:</b> {bank_config.account_number} &nbsp;|&nbsp; <b>IBAN:</b> {bank_config.iban}"
    )
    bank_table = Table([[Paragraph(bank_text, body_norm)]], colWidths=[width])
    bank_table.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 0.5, colors.HexColor('#002B49')),
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#F4F7F9')),
        ('TOPPADDING', (0, 0), (-1, -1), 2),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
        ('LEFTPADDING', (0, 0), (-1, -1), 4),
        ('RIGHTPADDING', (0, 0), (-1, -1), 4),
    ]))
    elements.append(bank_table)
    elements.append(Spacer(1, 3))

    # 3. Challan & Student Metadata
    meta_data = [
        [Paragraph(f"<b>Challan No:</b> {challan.challan_no}", body_bold),
         Paragraph(f"<b>Issue Date:</b> {challan.issue_date.strftime('%d-%b-%Y')}", body_norm)],
        [Paragraph(f"<b>Roll No:</b> {challan.student.roll_no}", body_bold),
         Paragraph(f"<b>Due Date:</b> <font color='red'><b>{challan.due_date.strftime('%d-%b-%Y')}</b></font>", body_bold)],
        [Paragraph(f"<b>Student:</b> {challan.student.name}", body_norm),
         Paragraph(f"<b>Term:</b> {challan.term.name}", body_norm)],
        [Paragraph(f"<b>Father:</b> {challan.student.father_name}", body_norm),
         Paragraph(f"<b>CNIC:</b> {challan.student.cnic}", body_norm)],
        [Paragraph(f"<b>Program:</b> {challan.student.program.code} - Sem {challan.student.semester} ({challan.student.section})", body_norm),
         Paragraph(f"<b>Status:</b> {challan.get_status_display()}", body_norm)],
    ]
    meta_table = Table(meta_data, colWidths=[width * 0.52, width * 0.48])
    meta_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('TOPPADDING', (0, 0), (-1, -1), 1),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
        ('LEFTPADDING', (0, 0), (-1, -1), 2),
        ('RIGHTPADDING', (0, 0), (-1, -1), 2),
    ]))
    elements.append(meta_table)
    elements.append(Spacer(1, 3))

    # 4. Itemized Fee Table
    fee_rows = [[
        Paragraph("<b>Sr. Fee Description</b>", body_bold),
        Paragraph("<b>Amount (PKR)</b>", ParagraphStyle('R', parent=body_bold, alignment=TA_RIGHT))
    ]]
    for idx, item in enumerate(challan.items.all(), start=1):
        fee_rows.append([
            Paragraph(f"{idx}. {item.fee_head.name}", body_norm),
            Paragraph(f"{item.amount:,.2f}", ParagraphStyle('R', parent=body_norm, alignment=TA_RIGHT))
        ])

    # Subtotal
    fee_rows.append([
        Paragraph("<b>Gross Subtotal</b>", body_bold),
        Paragraph(f"<b>{challan.subtotal:,.2f}</b>", ParagraphStyle('R', parent=body_bold, alignment=TA_RIGHT))
    ])

    # Concession
    if challan.concession_amount > 0:
        concession_label = f"Concession ({challan.concession.get_concession_type_display() if challan.concession else 'Granted'})"
        fee_rows.append([
            Paragraph(f"<i>- {concession_label}</i>", body_norm),
            Paragraph(f"- {challan.concession_amount:,.2f}", ParagraphStyle('R', parent=body_norm, alignment=TA_RIGHT))
        ])

    # Fine
    if challan.fine_amount > 0:
        fee_rows.append([
            Paragraph("<i>+ Late Fine</i>", body_norm),
            Paragraph(f"+ {challan.fine_amount:,.2f}", ParagraphStyle('R', parent=body_norm, alignment=TA_RIGHT))
        ])

    # Total Payable Row
    fee_rows.append([
        Paragraph("<b>TOTAL PAYABLE</b>", ParagraphStyle('Tot', parent=body_bold, fontSize=7, textColor=colors.HexColor('#002B49'))),
        Paragraph(f"<b>PKR {challan.total_payable:,.2f}</b>", ParagraphStyle('TotR', parent=body_bold, fontSize=7, alignment=TA_RIGHT, textColor=colors.HexColor('#002B49')))
    ])

    fee_table = Table(fee_rows, colWidths=[width * 0.68, width * 0.32])
    fee_table.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#CCCCCC')),
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#EAECEE')),
        ('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#D5D8DC')),
        ('TOPPADDING', (0, 0), (-1, -1), 1),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
        ('LEFTPADDING', (0, 0), (-1, -1), 3),
        ('RIGHTPADDING', (0, 0), (-1, -1), 3),
    ]))
    elements.append(fee_table)
    elements.append(Spacer(1, 2))

    # Amount in words
    words_style = ParagraphStyle(
        'Words', parent=body_norm, fontSize=6, fontName='Helvetica-Oblique', alignment=TA_LEFT
    )
    elements.append(Paragraph(f"<b>In Words:</b> {amount_to_words(challan.total_payable)}", words_style))
    elements.append(Spacer(1, 3))

    # 5. Barcode & QR Code Section
    barcode_drawing = createBarcodeDrawing('Code128', value=challan.challan_no, width=120, height=18)
    
    # QR image in memory
    qr_data = (
        f"GIGCCL-BS-FEE|{challan.challan_no}|{challan.student.roll_no}|"
        f"TOTAL:{challan.total_payable}|DUE:{challan.due_date}"
    )
    qr = qrcode.QRCode(version=1, box_size=3, border=1)
    qr.add_data(qr_data)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="black", back_color="white")
    qr_buf = io.BytesIO()
    qr_img.save(qr_buf, format='PNG')
    qr_buf.seek(0)
    qr_reportlab = Image(qr_buf, width=38, height=38)

    codes_table = Table([[barcode_drawing, qr_reportlab]], colWidths=[width * 0.65, width * 0.35])
    codes_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('TOPPADDING', (0, 0), (-1, -1), 1),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
    ]))
    elements.append(codes_table)
    elements.append(Spacer(1, 4))

    # 6. Signature Lines
    sig_data = [
        [Paragraph("_______________________<br/><b>Depositor Signature</b>", ParagraphStyle('S1', parent=body_norm, alignment=TA_CENTER, fontSize=5.5)),
         Paragraph("_______________________<br/><b>Bank Cashier / Officer</b>", ParagraphStyle('S2', parent=body_norm, alignment=TA_CENTER, fontSize=5.5))]
    ]
    sig_table = Table(sig_data, colWidths=[width * 0.5, width * 0.5])
    sig_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'BOTTOM'),
        ('TOPPADDING', (0, 0), (-1, -1), 2),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 0),
    ]))
    elements.append(sig_table)

    return elements


def generate_challan_pdf(challan):
    """
    Generates an official A4 landscape 3-copy Counterfoil PDF for a single Challan.
    Bank Copy, College Copy, Student Copy side-by-side with cutting guides.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=14,
        rightMargin=14,
        topMargin=14,
        bottomMargin=14
    )

    bank_config = CollegeBankConfig.objects.filter(is_active=True).first()
    if not bank_config:
        bank_config = CollegeBankConfig(
            bank_name="National Bank of Pakistan",
            branch_name="Civil Lines Branch, Lahore",
            branch_code="0123",
            account_title="Principal Govt. Islamia Graduate College Civil Lines Lahore BS Fee A/C",
            account_number="12345678901234",
            iban="PK36NBPA0123001234567890"
        )

    col_width = 258

    bank_flowables = build_counterfoil_flowables(challan, "BANK COPY", bank_config, width=col_width)
    college_flowables = build_counterfoil_flowables(challan, "COLLEGE COPY", bank_config, width=col_width)
    student_flowables = build_counterfoil_flowables(challan, "STUDENT COPY", bank_config, width=col_width)

    # Place in a 3-column table
    page_table = Table(
        [[bank_flowables, college_flowables, student_flowables]],
        colWidths=[264, 264, 264]
    )
    page_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 3),
        ('RIGHTPADDING', (0, 0), (-1, -1), 3),
        ('TOPPADDING', (0, 0), (-1, -1), 0),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 0),
    ]))

    def on_page(canvas_obj, document):
        canvas_obj._is_challan_page = True

    doc.build([page_table], canvasmaker=NumberedCanvas, onFirstPage=on_page)
    buffer.seek(0)
    return buffer.getvalue()


def generate_batch_challans_pdf(challans):
    """
    Generates a multi-page PDF containing 3-copy challans for each student in the query.
    Useful for printing the entire class at once.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=14,
        rightMargin=14,
        topMargin=14,
        bottomMargin=14
    )

    bank_config = CollegeBankConfig.objects.filter(is_active=True).first()
    if not bank_config:
        bank_config = CollegeBankConfig()

    story = []
    col_width = 258

    total = len(challans)
    for idx, challan in enumerate(challans):
        bank_flowables = build_counterfoil_flowables(challan, "BANK COPY", bank_config, width=col_width)
        college_flowables = build_counterfoil_flowables(challan, "COLLEGE COPY", bank_config, width=col_width)
        student_flowables = build_counterfoil_flowables(challan, "STUDENT COPY", bank_config, width=col_width)

        page_table = Table(
            [[bank_flowables, college_flowables, student_flowables]],
            colWidths=[264, 264, 264]
        )
        page_table.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LEFTPADDING', (0, 0), (-1, -1), 3),
            ('RIGHTPADDING', (0, 0), (-1, -1), 3),
            ('TOPPADDING', (0, 0), (-1, -1), 0),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 0),
        ]))
        story.append(page_table)
        if idx < total - 1:
            story.append(PageBreak())

    def on_page(canvas_obj, document):
        canvas_obj._is_challan_page = True

    doc.build(story, canvasmaker=NumberedCanvas, onFirstPage=on_page, onLaterPages=on_page)
    buffer.seek(0)
    return buffer.getvalue()


def generate_receipt_pdf(payment):
    """
    Generates an official Payment Receipt PDF in A5 / Portrait format.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=36,
        rightMargin=36,
        topMargin=36,
        bottomMargin=36
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'ReceiptTitle',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=15,
        alignment=TA_CENTER,
        textColor=colors.HexColor('#002B49')
    )
    sub_style = ParagraphStyle(
        'ReceiptSub',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=10,
        alignment=TA_CENTER,
        textColor=colors.HexColor('#444444')
    )
    badge_style = ParagraphStyle(
        'ReceiptBadge',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=12,
        alignment=TA_CENTER,
        textColor=colors.white
    )
    label_style = ParagraphStyle('L', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=9)
    val_style = ParagraphStyle('V', parent=styles['Normal'], fontName='Helvetica', fontSize=9)

    elements = []

    # College Header
    elements.append(Paragraph("GOVT. ISLAMIA GRADUATE COLLEGE, CIVIL LINES, LAHORE", title_style))
    elements.append(Paragraph("BS Programs Department - Official Fee Collection Receipt", sub_style))
    elements.append(Spacer(1, 12))

    # Badge: Valid or Reversed
    badge_color = '#d32f2f' if payment.is_reversed else '#2e7d32'
    badge_text = "FEE PAYMENT RECEIPT (OFFICIAL)" if not payment.is_reversed else "RECEIPT CANCELLED / REVERSED"
    badge_tbl = Table([[Paragraph(badge_text, badge_style)]], colWidths=[520], rowHeights=[24])
    badge_tbl.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor(badge_color)),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
    ]))
    elements.append(badge_tbl)
    elements.append(Spacer(1, 14))

    # Payment info table
    challan = payment.challan
    student = challan.student

    info_data = [
        [Paragraph("<b>Receipt Number:</b>", label_style), Paragraph(payment.receipt_no, val_style),
         Paragraph("<b>Date of Payment:</b>", label_style), Paragraph(payment.payment_date.strftime('%d-%b-%Y'), val_style)],
        [Paragraph("<b>Challan Number:</b>", label_style), Paragraph(challan.challan_no, val_style),
         Paragraph("<b>Academic Term:</b>", label_style), Paragraph(challan.term.name, val_style)],
        [Paragraph("<b>Student Roll No:</b>", label_style), Paragraph(student.roll_no, val_style),
         Paragraph("<b>Student Name:</b>", label_style), Paragraph(student.name, val_style)],
        [Paragraph("<b>Father's Name:</b>", label_style), Paragraph(student.father_name, val_style),
         Paragraph("<b>CNIC:</b>", label_style), Paragraph(student.cnic, val_style)],
        [Paragraph("<b>Program:</b>", label_style), Paragraph(f"{student.program.name} (Sem {student.semester})", val_style),
         Paragraph("<b>Payment Mode:</b>", label_style), Paragraph(payment.get_payment_method_display(), val_style)],
        [Paragraph("<b>Bank / Ref Slip No:</b>", label_style), Paragraph(payment.reference_no or "N/A", val_style),
         Paragraph("<b>Cashier / Staff:</b>", label_style), Paragraph(payment.received_by.username, val_style)],
    ]
    info_tbl = Table(info_data, colWidths=[120, 140, 120, 140])
    info_tbl.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#DDDDDD')),
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#F8F9F9')),
        ('BACKGROUND', (2, 0), (2, -1), colors.HexColor('#F8F9F9')),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ]))
    elements.append(info_tbl)
    elements.append(Spacer(1, 14))

    # Financial Summary Table
    fin_data = [
        [Paragraph("<b>Description</b>", label_style), Paragraph("<b>Amount (PKR)</b>", ParagraphStyle('R', parent=label_style, alignment=TA_RIGHT))],
        [Paragraph("Total Challan Fee Due", val_style), Paragraph(f"Rs. {challan.total_payable:,.2f}", ParagraphStyle('R', parent=val_style, alignment=TA_RIGHT))],
        [Paragraph("<b>Amount Paid in this Receipt</b>", label_style), Paragraph(f"<b>Rs. {payment.amount:,.2f}</b>", ParagraphStyle('R', parent=label_style, alignment=TA_RIGHT))],
        [Paragraph("Total Amount Paid to Date", val_style), Paragraph(f"Rs. {challan.paid_amount:,.2f}", ParagraphStyle('R', parent=val_style, alignment=TA_RIGHT))],
        [Paragraph("Remaining Balance Due", label_style), Paragraph(f"<b>Rs. {challan.balance_due:,.2f}</b>", ParagraphStyle('R', parent=label_style, alignment=TA_RIGHT))],
    ]
    fin_tbl = Table(fin_data, colWidths=[360, 160])
    fin_tbl.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#CCCCCC')),
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#002B49')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('BACKGROUND', (0, 2), (-1, 2), colors.HexColor('#E8F8F5')),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
    ]))
    elements.append(fin_tbl)
    elements.append(Spacer(1, 8))

    elements.append(Paragraph(f"<b>Amount in Words:</b> {amount_to_words(payment.amount)}", val_style))
    elements.append(Spacer(1, 14))

    if payment.is_reversed:
        rev_box = [
            [Paragraph(f"<b>WARNING:</b> This receipt was reversed on {payment.reversed_at.strftime('%d-%b-%Y %H:%M')} by {payment.reversed_by.username}.<br/><b>Reason:</b> {payment.reversal_reason}", ParagraphStyle('Rev', parent=val_style, textColor=colors.HexColor('#b71c1c')))]
        ]
        rev_tbl = Table(rev_box, colWidths=[520])
        rev_tbl.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#FFEBEE')),
            ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#E57373')),
            ('PADDING', (0, 0), (-1, -1), 8),
        ]))
        elements.append(rev_tbl)
        elements.append(Spacer(1, 14))

    # Stamp & QR code section
    qr_data = f"GIGCCL-RECEIPT|{payment.receipt_no}|ROLL:{student.roll_no}|PAID:{payment.amount}|DATE:{payment.payment_date}"
    qr = qrcode.QRCode(version=1, box_size=3, border=1)
    qr.add_data(qr_data)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="black", back_color="white")
    qr_buf = io.BytesIO()
    qr_img.save(qr_buf, format='PNG')
    qr_buf.seek(0)
    qr_reportlab = Image(qr_buf, width=60, height=60)

    footer_data = [
        [qr_reportlab,
         Paragraph("___________________________<br/><b>College Cashier Stamp & Sign</b>", ParagraphStyle('St', parent=val_style, alignment=TA_CENTER)),
         Paragraph("___________________________<br/><b>Accounts Officer / Principal</b>", ParagraphStyle('Pr', parent=val_style, alignment=TA_CENTER))]
    ]
    footer_tbl = Table(footer_data, colWidths=[100, 210, 210])
    footer_tbl.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 15),
    ]))
    elements.append(footer_tbl)

    doc.build(elements)
    buffer.seek(0)
    return buffer.getvalue()


def generate_report_pdf(title, subtitle, headers, rows, summary_text=''):
    """
    Generates a clean, branded PDF report from arbitrary tabular data.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=24,
        rightMargin=24,
        topMargin=24,
        bottomMargin=24
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'RepTitle', parent=styles['Heading1'], fontName='Helvetica-Bold', fontSize=14, alignment=TA_CENTER, textColor=colors.HexColor('#002B49')
    )
    sub_style = ParagraphStyle(
        'RepSub', parent=styles['Normal'], fontName='Helvetica', fontSize=9, alignment=TA_CENTER, textColor=colors.HexColor('#555555')
    )
    hdr_style = ParagraphStyle(
        'RepHdr', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=8, textColor=colors.white, alignment=TA_CENTER
    )
    cell_style = ParagraphStyle(
        'RepCell', parent=styles['Normal'], fontName='Helvetica', fontSize=7.5, leading=9
    )

    elements = [
        Paragraph("GOVT. ISLAMIA GRADUATE COLLEGE, CIVIL LINES, LAHORE", title_style),
        Paragraph(title, ParagraphStyle('T2', parent=title_style, fontSize=12, textColor=colors.HexColor('#0277bd'))),
        Paragraph(subtitle, sub_style),
        Spacer(1, 10)
    ]

    # Convert table headers and rows to Paragraphs
    table_data = [[Paragraph(f"<b>{h}</b>", hdr_style) for h in headers]]
    for r in rows:
        row_cells = []
        for c in r:
            row_cells.append(Paragraph(str(c), cell_style))
        table_data.append(row_cells)

    # Dynamic column widths
    avail_width = 842 - 48
    col_width = avail_width / max(1, len(headers))
    tbl = Table(table_data, colWidths=[col_width] * len(headers))
    tbl.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#002B49')),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#CCCCCC')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
        ('LEFTPADDING', (0, 0), (-1, -1), 4),
        ('RIGHTPADDING', (0, 0), (-1, -1), 4),
    ]))
    elements.append(tbl)

    if summary_text:
        elements.append(Spacer(1, 10))
        elements.append(Paragraph(f"<b>Summary:</b> {summary_text}", sub_style))

    doc.build(elements)
    buffer.seek(0)
    return buffer.getvalue()


def generate_student_statement_pdf(student):
    """
    Generates an official Student Fee Ledger & Clearance Statement PDF (A4 Portrait).
    Includes complete semester-wise history of challans, payments, and clearance status.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=36,
        rightMargin=36,
        topMargin=36,
        bottomMargin=36
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'StatTitle', parent=styles['Heading1'], fontName='Helvetica-Bold', fontSize=14, alignment=TA_CENTER, textColor=colors.HexColor('#002B49')
    )
    sub_style = ParagraphStyle(
        'StatSub', parent=styles['Normal'], fontName='Helvetica', fontSize=9.5, alignment=TA_CENTER, textColor=colors.HexColor('#444444')
    )
    badge_style = ParagraphStyle(
        'StatBadge', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=10, alignment=TA_CENTER, textColor=colors.white
    )
    label_style = ParagraphStyle('L', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=8.5)
    val_style = ParagraphStyle('V', parent=styles['Normal'], fontName='Helvetica', fontSize=8.5)
    val_bold = ParagraphStyle('VB', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=8.5)
    tbl_hdr = ParagraphStyle('TH', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=8, textColor=colors.white, alignment=TA_CENTER)
    tbl_cell = ParagraphStyle('TC', parent=styles['Normal'], fontName='Helvetica', fontSize=8)
    tbl_cell_r = ParagraphStyle('TCR', parent=styles['Normal'], fontName='Helvetica', fontSize=8, alignment=TA_RIGHT)

    elements = []

    # 1. Header
    elements.append(Paragraph("GOVT. ISLAMIA GRADUATE COLLEGE, CIVIL LINES, LAHORE", title_style))
    elements.append(Paragraph("BS Programs Department — Student Fee Ledger & Clearance Statement", sub_style))
    elements.append(Spacer(1, 10))

    # Calculate lifetime aggregates
    challans = student.challans.select_related('term').order_by('term__start_date', 'created_at')
    payments = [p for ch in challans for p in ch.payments.all() if not p.is_reversed]

    total_billed = sum((ch.total_payable for ch in challans if ch.status != 'CANCELLED'), Decimal('0.00'))
    total_paid = sum((p.amount for p in payments), Decimal('0.00'))
    total_balance = max(Decimal('0.00'), total_billed - total_paid)

    is_cleared = (total_balance == Decimal('0.00') and total_billed > Decimal('0.00'))

    # Clearance Badge
    badge_color = '#15803d' if is_cleared else '#b91c1c'
    badge_label = "FEE ACCOUNT CLEAR — NO OUTSTANDING DUES" if is_cleared else f"OUTSTANDING BALANCE PENDING: PKR {total_balance:,.2f}"
    badge_tbl = Table([[Paragraph(f"<b>[ {badge_label} ]</b>", badge_style)]], colWidths=[520], rowHeights=[22])
    badge_tbl.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor(badge_color)),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
    ]))
    elements.append(badge_tbl)
    elements.append(Spacer(1, 10))

    # 2. Student Information Table
    student_info = [
        [Paragraph("<b>Student Roll No:</b>", label_style), Paragraph(student.roll_no, val_bold),
         Paragraph("<b>Student Name:</b>", label_style), Paragraph(student.name, val_bold)],
        [Paragraph("<b>Father's Name:</b>", label_style), Paragraph(student.father_name, val_style),
         Paragraph("<b>CNIC:</b>", label_style), Paragraph(student.cnic, val_style)],
        [Paragraph("<b>Program:</b>", label_style), Paragraph(student.program.name, val_style),
         Paragraph("<b>Current Semester:</b>", label_style), Paragraph(f"Semester {student.semester} ({student.section})", val_style)],
        [Paragraph("<b>Student Mobile:</b>", label_style), Paragraph(student.phone, val_style),
         Paragraph("<b>Guardian Mobile:</b>", label_style), Paragraph(student.guardian_phone, val_style)],
    ]
    info_tbl = Table(student_info, colWidths=[110, 150, 110, 150])
    info_tbl.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#CCCCCC')),
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#F4F7F9')),
        ('BACKGROUND', (2, 0), (2, -1), colors.HexColor('#F4F7F9')),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
    ]))
    elements.append(info_tbl)
    elements.append(Spacer(1, 12))

    # 3. Semester-by-Semester Challans Table
    elements.append(Paragraph("<b>1. Semester Fee Challans History</b>", ParagraphStyle('SecH', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=10, textColor=colors.HexColor('#002B49'))))
    elements.append(Spacer(1, 4))

    ch_data = [[
        Paragraph("<b>Term</b>", tbl_hdr),
        Paragraph("<b>Challan No</b>", tbl_hdr),
        Paragraph("<b>Due Date</b>", tbl_hdr),
        Paragraph("<b>Total Fee</b>", tbl_hdr),
        Paragraph("<b>Paid Amount</b>", tbl_hdr),
        Paragraph("<b>Balance Due</b>", tbl_hdr),
        Paragraph("<b>Status</b>", tbl_hdr),
    ]]
    for ch in challans:
        ch_data.append([
            Paragraph(ch.term.name, tbl_cell),
            Paragraph(ch.challan_no, tbl_cell),
            Paragraph(ch.due_date.strftime('%d-%b-%Y'), tbl_cell),
            Paragraph(f"{ch.total_payable:,.2f}", tbl_cell_r),
            Paragraph(f"{ch.paid_amount:,.2f}", tbl_cell_r),
            Paragraph(f"{ch.balance_due:,.2f}", tbl_cell_r),
            Paragraph(ch.get_status_display(), tbl_cell),
        ])

    ch_tbl = Table(ch_data, colWidths=[75, 115, 65, 70, 70, 65, 60])
    ch_tbl.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#002B49')),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#CCCCCC')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
        ('LEFTPADDING', (0, 0), (-1, -1), 3),
        ('RIGHTPADDING', (0, 0), (-1, -1), 3),
    ]))
    elements.append(ch_tbl)
    elements.append(Spacer(1, 12))

    # 4. Payments Ledger Table
    elements.append(Paragraph("<b>2. Fee Payments Ledger & Receipts</b>", ParagraphStyle('SecH2', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=10, textColor=colors.HexColor('#002B49'))))
    elements.append(Spacer(1, 4))

    pay_data = [[
        Paragraph("<b>Receipt No</b>", tbl_hdr),
        Paragraph("<b>Challan No</b>", tbl_hdr),
        Paragraph("<b>Payment Date</b>", tbl_hdr),
        Paragraph("<b>Mode</b>", tbl_hdr),
        Paragraph("<b>Bank Ref / Slip</b>", tbl_hdr),
        Paragraph("<b>Amount (PKR)</b>", tbl_hdr),
    ]]
    for p in payments:
        pay_data.append([
            Paragraph(p.receipt_no, tbl_cell),
            Paragraph(p.challan.challan_no, tbl_cell),
            Paragraph(p.payment_date.strftime('%d-%b-%Y'), tbl_cell),
            Paragraph(p.get_payment_method_display(), tbl_cell),
            Paragraph(p.reference_no or "-", tbl_cell),
            Paragraph(f"<b>{p.amount:,.2f}</b>", tbl_cell_r),
        ])

    if len(payments) == 0:
        pay_data.append([Paragraph("No payments recorded yet.", tbl_cell), "", "", "", "", ""])

    pay_tbl = Table(pay_data, colWidths=[105, 115, 75, 75, 75, 75])
    pay_tbl.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#005A9C')),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#CCCCCC')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
        ('LEFTPADDING', (0, 0), (-1, -1), 3),
        ('RIGHTPADDING', (0, 0), (-1, -1), 3),
    ]))
    elements.append(pay_tbl)
    elements.append(Spacer(1, 10))

    # 5. Financial Summary Totals Table
    sum_data = [
        [Paragraph("<b>Lifetime Billed:</b>", label_style), Paragraph(f"Rs. {total_billed:,.2f}", val_style),
         Paragraph("<b>Lifetime Paid:</b>", label_style), Paragraph(f"Rs. {total_paid:,.2f}", val_style),
         Paragraph("<b>Net Balance Due:</b>", label_style), Paragraph(f"<b>Rs. {total_balance:,.2f}</b>", ParagraphStyle('Bal', parent=val_bold, textColor=colors.HexColor('#b91c1c') if total_balance > 0 else colors.HexColor('#15803d')))],
    ]
    sum_tbl = Table(sum_data, colWidths=[90, 85, 85, 85, 95, 80])
    sum_tbl.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#002B49')),
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#EAECEE')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
    ]))
    elements.append(sum_tbl)
    elements.append(Spacer(1, 14))

    # 6. Verification QR & Official Stamp Section
    qr_data = (
        f"GIGCCL-STATEMENT|ROLL:{student.roll_no}|NAME:{student.name}|"
        f"BILLED:{total_billed}|PAID:{total_paid}|DUE:{total_balance}|DATE:{timezone.now().strftime('%Y-%m-%d')}"
    )
    qr = qrcode.QRCode(version=1, box_size=3, border=1)
    qr.add_data(qr_data)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="black", back_color="white")
    qr_buf = io.BytesIO()
    qr_img.save(qr_buf, format='PNG')
    qr_buf.seek(0)
    qr_reportlab = Image(qr_buf, width=55, height=55)

    footer_data = [
        [qr_reportlab,
         Paragraph("___________________________<br/><b>Student Signature</b>", ParagraphStyle('FS1', parent=val_style, alignment=TA_CENTER)),
         Paragraph("___________________________<br/><b>Accounts Officer / Fee Branch</b>", ParagraphStyle('FS2', parent=val_style, alignment=TA_CENTER)),
         Paragraph("___________________________<br/><b>Principal Seal & Signature</b>", ParagraphStyle('FS3', parent=val_style, alignment=TA_CENTER))]
    ]
    footer_tbl = Table(footer_data, colWidths=[70, 150, 150, 150])
    footer_tbl.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 12),
    ]))
    elements.append(footer_tbl)

    doc.build(elements)
    buffer.seek(0)
    return buffer.getvalue()

