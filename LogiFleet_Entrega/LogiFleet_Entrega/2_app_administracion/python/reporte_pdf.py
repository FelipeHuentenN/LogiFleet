"""Genera el reporte operacional en PDF (RF-23) con ReportLab.

Recibe el diccionario que arma db.reporte(desde, hasta) y devuelve los bytes
del PDF, que la página descarga con ui.download.content. No toca la base de datos.
"""
from io import BytesIO
from datetime import datetime

from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from reglas import fmt_fecha, fmt_km, fmt_miles, fmt_pesos

AZUL = colors.HexColor("#1F3A5F")
GRIS = colors.HexColor("#F1F4F8")
VERDE = colors.HexColor("#2E7D5B")
ROJO = colors.HexColor("#C0392B")


def _estilos():
    base = getSampleStyleSheet()
    return {
        "titulo": ParagraphStyle("t", parent=base["Title"], textColor=AZUL, alignment=TA_LEFT, fontSize=20,
                                 spaceAfter=2),
        "sub": ParagraphStyle("s", parent=base["Normal"], textColor=colors.HexColor("#5B6B7F"), fontSize=10),
        "h2": ParagraphStyle("h", parent=base["Heading2"], textColor=AZUL, fontSize=13, spaceBefore=12, spaceAfter=6),
        "normal": ParagraphStyle("n", parent=base["Normal"], fontSize=9.5, leading=13),
    }


def _tabla(filas, anchos, cabecera=True):
    t = Table(filas, colWidths=anchos, hAlign="LEFT")
    estilo = [
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1 if cabecera else 0), (-1, -1), [colors.white, GRIS]),
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#D5DCE5")),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    if cabecera:
        estilo += [("BACKGROUND", (0, 0), (-1, 0), AZUL), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                   ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold")]
    t.setStyle(TableStyle(estilo))
    return t


def _grafico_costos(costos):
    """Barras agrupadas: combustible y mantención por vehículo (miles de pesos)."""
    d = Drawing(17 * cm, 6 * cm)
    if not costos:
        d.add(String(10, 80, "Sin costos registrados en el período.", fontName="Helvetica", fontSize=9))
        return d
    g = VerticalBarChart()
    g.x, g.y, g.width, g.height = 40, 25, 15.5 * cm - 40, 4.6 * cm
    g.data = [[c["combustible"] / 1000 for c in costos], [c["mantencion"] / 1000 for c in costos]]
    g.categoryAxis.categoryNames = [c["patente"] for c in costos]
    g.categoryAxis.labels.fontSize = 8
    g.categoryAxis.labels.fontName = "Helvetica"
    g.valueAxis.labels.fontName = "Helvetica"
    g.valueAxis.labels.fontSize = 8
    g.valueAxis.valueMin = 0
    g.bars[0].fillColor = AZUL
    g.bars[1].fillColor = colors.HexColor("#E0913A")
    g.barSpacing, g.groupSpacing = 2, 10
    d.add(g)
    d.add(String(40, 6 * cm - 10, "Miles de pesos ·", fontName="Helvetica", fontSize=8, fillColor=colors.HexColor("#5B6B7F")))
    d.add(String(105, 6 * cm - 10, "■ Combustible", fontName="Helvetica", fontSize=8, fillColor=AZUL))
    d.add(String(170, 6 * cm - 10, "■ Mantención", fontName="Helvetica", fontSize=8, fillColor=colors.HexColor("#E0913A")))
    return d


def generar(rep):
    """Devuelve el PDF del reporte como bytes."""
    e = _estilos()
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm,
                            topMargin=1.6 * cm, bottomMargin=1.6 * cm,
                            title="Reporte operacional LogiFleet", author="LogiFleet")
    ancho = A4[0] - 3.6 * cm
    h = []

    h.append(Paragraph("Reporte operacional", e["titulo"]))
    h.append(Paragraph(f"{rep['empresa']} · Período {fmt_fecha(rep['desde'])} al {fmt_fecha(rep['hasta'])} · "
                       f"generado el {datetime.now().strftime('%d/%m/%Y %H:%M')}", e["sub"]))
    h.append(Spacer(1, 10))

    tasa = f"{rep['tasa_entrega']} %" if rep["tasa_entrega"] is not None else "—"
    cpk = fmt_pesos(rep["costo_por_km"]) if rep["costo_por_km"] else "—"
    a_tiempo = f"{rep['a_tiempo']} %" if rep.get("a_tiempo") is not None else "—"
    kpis = [["Órdenes", "Entregadas", "Rechazadas", "Tasa entrega", "A tiempo", "Km recorridos", "Costo por km"],
            [str(rep["ordenes"]), str(rep["por_estado"]["Entregado"]), str(rep["por_estado"]["Rechazado"]),
             tasa, a_tiempo, fmt_km(rep["km_recorridos"]), cpk]]
    t = _tabla(kpis, [ancho / 7] * 7)
    t.setStyle(TableStyle([("FONTSIZE", (0, 1), (-1, 1), 13), ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
                           ("ALIGN", (0, 0), (-1, -1), "CENTER"), ("TOPPADDING", (0, 1), (-1, 1), 8),
                           ("BOTTOMPADDING", (0, 1), (-1, 1), 8)]))
    h.append(t)

    h.append(Paragraph("Despachos por estado (RF-19)", e["h2"]))
    h.append(_tabla([["Estado", "Cantidad"]] + [[k, str(v)] for k, v in rep["por_estado"].items()],
                    [ancho * 0.6, ancho * 0.4]))
    if rep["motivos_rechazo"]:
        h.append(Spacer(1, 6))
        h.append(_tabla([["Motivo de rechazo", "Veces"]] + [[m, str(n)] for m, n in rep["motivos_rechazo"]],
                        [ancho * 0.8, ancho * 0.2]))

    h.append(Paragraph("Costos del período (RF-21)", e["h2"]))
    h.append(Paragraph(
        f"Combustible: <b>{fmt_pesos(rep['costo_combustible'])}</b> ({fmt_miles(rep['litros'])} L) · "
        f"Mantenciones: <b>{fmt_pesos(rep['costo_mantencion'])}</b> ({rep['mantenciones']}) · "
        f"Total: <b>{fmt_pesos(rep['costo_total'])}</b>", e["normal"]))
    h.append(Spacer(1, 4))
    h.append(_grafico_costos(rep["costo_por_vehiculo"]))
    if rep["costo_por_vehiculo"]:
        h.append(_tabla([["Vehículo", "Combustible", "Mantención", "Total"]] +
                        [[c["patente"], fmt_pesos(c["combustible"]), fmt_pesos(c["mantencion"]),
                          fmt_pesos(c["combustible"] + c["mantencion"])] for c in rep["costo_por_vehiculo"]],
                        [ancho * 0.25] * 4))

    h.append(Paragraph("Vehículos con mantención próxima (RF-22)", e["h2"]))
    proximas = rep["mantenciones_proximas"]
    if proximas:
        filas = [["Vehículo", "Nivel", "Próxima", "Km restantes", "Fecha"]]
        for v in proximas:
            km = "—" if v["km_restantes"] is None else (
                f"vencida ({fmt_km(-v['km_restantes'])})" if v["km_restantes"] < 0 else fmt_km(v["km_restantes"]))
            filas.append([v["patente"], v["nivel"].capitalize(), v["proxima_tipo"], km, v["proxima_fecha"]])
        t = _tabla(filas, [ancho * 0.15, ancho * 0.15, ancho * 0.3, ancho * 0.22, ancho * 0.18])
        for i, v in enumerate(proximas, start=1):
            t.setStyle(TableStyle([("TEXTCOLOR", (1, i), (1, i), ROJO if v["nivel"] == "peligro"
                                    else colors.HexColor("#B9770E"))]))
        h.append(t)
    else:
        h.append(Paragraph("Todos los vehículos están al día.", e["normal"]))

    if rep["alertas"]:
        h.append(Paragraph("Alertas vigentes", e["h2"]))
        h.append(_tabla([["Nivel", "Tipo", "Sujeto", "Detalle"]] +
                        [[a["nivel"].capitalize(), a["categoria"], a["sujeto"], Paragraph(a["mensaje"], e["normal"])]
                         for a in rep["alertas"]],
                        [ancho * 0.13, ancho * 0.15, ancho * 0.2, ancho * 0.52]))

    def pie(canvas, _doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#5B6B7F"))
        canvas.drawString(1.8 * cm, 1 * cm, "LogiFleet · Reporte operacional")
        canvas.drawRightString(A4[0] - 1.8 * cm, 1 * cm, f"Página {canvas.getPageNumber()}")
        canvas.restoreState()

    doc.build(h, onFirstPage=pie, onLaterPages=pie)
    return buffer.getvalue()
