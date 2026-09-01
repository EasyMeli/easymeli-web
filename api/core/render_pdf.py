"""Render vectorial de las etiquetas a un PDF listo para impresora termica.

Dibuja cada etiqueta en su tamano fisico, interpretando las coordenadas y
estilos que ya trae el ZPL (no inventa layout). El barcode se dibuja como
rectangulos vectoriales y el texto como texto real, para que salga nitido a
cualquier densidad.

Sobre el tamano: el SPEC nombra los formatos "4x3 / 5x3 / 6x4" como pulgadas,
pero al medir los archivos reales el contenido calza con CENTIMETROS (el 6x4
mide ~5.6x3.7 cm). Por eso el default es cm. Si tu etiqueta fisica no calza,
cambia `unidad` a "in".
"""

from __future__ import annotations

from typing import List

from reportlab.pdfgen import canvas
from reportlab.pdfbase.pdfmetrics import stringWidth

from .zpl_model import Etiqueta
from .barcode128 import code128_patron

# (ancho, alto) nominal de cada formato, en la unidad elegida.
TAMANOS = {
    "4x3": (4, 3),
    "5x3": (5, 3),
    "6x4": (6, 4),
}

_PT_POR_UNIDAD = {"cm": 72.0 / 2.54, "in": 72.0}

_FUENTE = "Helvetica"  # sans escalable, aproxima el ^A0 de Zebra


def _dots_a_pt(dots: float, dpi: int) -> float:
    return dots / dpi * 72.0


def _envolver(texto: str, ancho_pt: float, size: float, max_lineas):
    """Word-wrap segun el ancho del ^FB (en puntos), limitado a max_lineas."""
    if ancho_pt <= 0:
        return [texto]
    lineas: List[str] = []
    actual = ""
    for palabra in texto.split():
        prueba = palabra if not actual else actual + " " + palabra
        if stringWidth(prueba, _FUENTE, size) <= ancho_pt or not actual:
            actual = prueba
        else:
            lineas.append(actual)
            actual = palabra
    if actual:
        lineas.append(actual)
    if max_lineas:
        lineas = lineas[:max_lineas]
    return lineas


# Respiro minimo al borde derecho de la etiqueta, en puntos.
_MARGEN_PT = 2.0


def _preparar_texto(campo, dpi: int, ancho_pt: float):
    """Devuelve (size, lineas, x_pt) listos para dibujar, con ajuste
    "shrink-to-fit": si el texto no cabe en el ancho disponible, se reduce el
    tamano de fuente hasta que entre completo.

    Por que hace falta: los campos con ^FB ya se envuelven, pero los que NO
    traen ^FB (tipicamente el SKU) se dibujaban en una sola linea sin limite;
    como usamos Helvetica (mas ancha que la fuente ^A0 de Zebra con la que ML
    calculo el layout), algunos se pasaban del borde y se cortaban al imprimir.
    """
    size = _dots_a_pt(campo.font_alto, dpi) or 8
    x = _dots_a_pt(campo.x, dpi)
    if campo.fb_ancho:
        limite = _dots_a_pt(campo.fb_ancho, dpi)
        lineas = _envolver(campo.texto, limite, size, campo.fb_lineas)
    else:
        limite = ancho_pt - x - _MARGEN_PT
        lineas = [campo.texto]
    ancho_max = max((stringWidth(l, _FUENTE, size) for l in lineas), default=0.0)
    if limite > 0 and ancho_max > limite:
        size *= limite / ancho_max
    return size, lineas, x


def _dibujar_etiqueta(c: "canvas.Canvas", et: Etiqueta, dpi: int,
                      alto_pt: float, ancho_pt: float):
    # Barcode: rectangulos vectoriales.
    if et.barcode:
        bc = et.barcode
        x = _dots_a_pt(bc.x, dpi)
        alto = _dots_a_pt(bc.alto, dpi)
        y = alto_pt - _dots_a_pt(bc.y, dpi) - alto  # ^FO = esquina sup-izq
        mod_pt = _dots_a_pt(bc.modulo, dpi)
        cursor = x
        for es_barra, modulos in code128_patron(bc.datos):
            w = modulos * mod_pt
            if es_barra:
                c.rect(cursor, y, w, alto, stroke=0, fill=1)
            cursor += w

    # Textos: texto real, respetando ^FB y ajustando lo que no cabe.
    for campo in et.textos:
        if not campo.texto.strip():
            continue
        size, lineas, x = _preparar_texto(campo, dpi, ancho_pt)
        interlinea = size * 1.15
        # ^FT da baseline; ^FO da esquina sup-izq (baseline ~ y + alto fuente).
        base0 = campo.y if campo.tipo_pos == "FT" else campo.y + campo.font_alto
        base_pt = alto_pt - _dots_a_pt(base0, dpi)
        c.setFont(_FUENTE, size)
        for i, linea in enumerate(lineas):
            c.drawString(x, base_pt - i * interlinea, linea)


def generar_pdf(
    etiquetas: List[Etiqueta],
    ruta_salida: str,
    tamano: str = "4x3",
    dpi: int = 203,
    unidad: str = "cm",
) -> int:
    """Genera el PDF. `etiquetas` debe venir ya expandido por copias si se
    quiere una pagina por etiqueta fisica. Devuelve la cantidad de paginas.
    """
    if tamano not in TAMANOS:
        raise ValueError("tamano invalido: %r (usa %s)" % (tamano, list(TAMANOS)))
    if unidad not in _PT_POR_UNIDAD:
        raise ValueError("unidad invalida: %r (usa cm|in)" % unidad)

    factor = _PT_POR_UNIDAD[unidad]
    ancho_u, alto_u = TAMANOS[tamano]
    ancho_pt, alto_pt = ancho_u * factor, alto_u * factor

    c = canvas.Canvas(ruta_salida, pagesize=(ancho_pt, alto_pt))
    for et in etiquetas:
        _dibujar_etiqueta(c, et, dpi, alto_pt, ancho_pt)
        c.showPage()
    c.save()
    return len(etiquetas)
