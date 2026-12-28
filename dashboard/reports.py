from django.http import HttpResponse


def export(contracts, kind):
    headers = ("Tender", "Supplier", "Buyer", "Country", "Year", "CPV", "Risk", "Case")
    rows = contracts.values_list("tender_id", "supplier__bidder_id", "buyer__buyer_id",
                                 "country", "tender_year", "cpv2", "risk_score", "case_status")
    if kind == "xlsx":
        from openpyxl import Workbook
        from openpyxl.cell import WriteOnlyCell
        book = Workbook(write_only=True)
        sheet = book.create_sheet("Contract screening")
        sheet.freeze_panes = "A2"
        for col in "ABCDEFGH":
            sheet.column_dimensions[col].width = 23
        sheet.append(headers)
        for row in rows.iterator():
            cells = []
            for value in row:
                cell = WriteOnlyCell(sheet, value=value)
                if isinstance(value, str):
                    cell.data_type = "s"
                cells.append(cell)
            sheet.append(cells)
        response = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        book.save(response)
    else:
        from reportlab.pdfgen.canvas import Canvas
        from reportlab.lib.pagesizes import A4, landscape
        response = HttpResponse(content_type="application/pdf")
        pdf = Canvas(response, pagesize=landscape(A4))
        for index, row in enumerate(rows.iterator()):
            if index % 30 == 0:
                if index:
                    pdf.showPage()
                pdf.setFont("Helvetica-Bold", 15)
                pdf.drawString(30, 550, f"Contract screening   /   Page {index // 30 + 1}")
                pdf.setFont("Helvetica", 9)
                pdf.drawString(30, 530, "Risk scores prioritize review. Download Excel for full identifiers.")
                for x, title in zip((30, 182, 335, 485, 570, 620, 675, 740), headers):
                    pdf.drawString(x, 506, title)
            pdf.setFont("Courier", 8)
            for x, value, limit in zip((30, 182, 335, 485, 570, 620, 675, 740), row, (30,30,30,16,8,8,10,14)):
                text = f"{value:.3f}" if isinstance(value, float) else str(value if value is not None else "-")
                pdf.drawString(x, 488 - index % 30 * 15, text if len(text)<=limit else text[:limit-3]+"...")
        pdf.save()
    response["Content-Disposition"] = f'attachment; filename="contracts.{kind}"'
    return response


def case_pdf(case, evidence):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen.canvas import Canvas
    from textwrap import wrap

    response = HttpResponse(content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="case-{case.pk}.pdf"'
    pdf = Canvas(response, pagesize=A4)
    pdf.setTitle(f"Procurement case {case.pk}")
    y = 0

    def line(text, heading=False):
        nonlocal y
        for paragraph in str(text).splitlines():
            for part in wrap(paragraph, width=70 if heading else 89):
                if y < 60:
                    if y:
                        pdf.showPage()
                    pdf.setFont("Helvetica-Bold", 14)
                    pdf.drawString(42, 790, f"Procurement review   /   Case {case.pk}")
                    pdf.drawRightString(550, 790, str(pdf.getPageNumber()))
                    y = 755
                pdf.setFont("Helvetica-Bold" if heading else "Courier", 11 if heading else 9)
                pdf.drawString(42, y, part)
                y -= 18 if heading else 13
        y -= 5

    line(f"Status {case.status}   |   Assigned to {case.assignee or 'nobody'}   |   Score {case.score:.3f}")
    line("Indicators support review. They do not establish collusion.")
    if evidence:
        row, (pred, flags, clusters) = case.contract, evidence
        line(f"Contract #{row.pk}   /   {row.tender_year}   /   {row.country}", True)
        line(f"Tender {row.tender_id}   CPV {row.cpv2 or 'unknown'}")
        line(f"Supplier {row.supplier}   Buyer {row.buyer or 'unknown'}")
        line("Current screening evidence", True)
        for text in flags.values():
            line(text)
        if pred:
            line(f"Model {pred.model_version}   Current score {pred.risk_score:.3f}")
            for f in pred.top_features[:5]:
                line(f"{f['feature']}   value {f['value']}   SHAP {f['impact']:+.3f}")
        for cluster in clusters:
            line(f"Community #{cluster.pk}   {cluster.year_from}-{cluster.year_to}, {cluster.size} suppliers")
    else:
        c = case.cluster
        line(f"Community #{c.pk}   /   {c.year_from}-{c.year_to}", True)
        line(f"{c.size} suppliers, {c.n_buyers} buyers, {c.n_contracts} contracts")
        for m in c.members.select_related("supplier"):
            line(f"{m.supplier}   {m.contract_count} contracts with {m.n_buyers} buyers")
    line("Investigation history", True)
    if case.reviewed_at:
        line(f"{case.reviewed_at:%Y-%m-%d}   {case.reviewed_by}   {case.comment}")
    for event in case.events.order_by("created"):
        line(f"{event.created:%Y-%m-%d %H:%M}   {event.author}   {event.message}")
    pdf.save()
    return response
