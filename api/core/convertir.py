"""API de alto nivel: un solo punto de entrada para todo el flujo.

`convertir(bytes, ...)` hace: decodificar tolerante -> parsear -> diagnosticar ->
expandir/tope -> render PDF, y devuelve un `Resultado` con el PDF en bytes, el
resumen y los avisos. Lo reusan el CLI y (Fase 5) la web, para que cada interfaz
sea un cascaron delgado sobre la misma pieza ya probada.

Incluye el TOPE DURO de cantidad: si la tanda supera `max_etiquetas`, se aborta
con `LimiteExcedido` en vez de generar millones de paginas (proteccion de
memoria/DoS en la web). Umbral configurable; el CLI permite subirlo a proposito.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from typing import List, Optional

from .parser import (
    decodificar_bytes, parsear_zpl, expandir_por_copias, resumen, diagnosticar,
)
from .render_pdf import generar_pdf

# Tope duro por defecto. Una tanda real son cientos/miles; 20000 deja margen
# amplio y aun asi frena un archivo corrupto con ^PQ absurdo.
MAX_ETIQUETAS_DEFAULT = 20000


class LimiteExcedido(Exception):
    """La tanda supera el tope de etiquetas permitido."""

    def __init__(self, total: int, limite: int):
        self.total = total
        self.limite = limite
        super().__init__(
            "La tanda tiene %d etiquetas y supera el limite de %d. Revisa que el "
            "archivo no este corrupto, o sube el limite a proposito." % (total, limite)
        )


class SinEtiquetas(Exception):
    """El archivo no contiene ningun bloque ^XA...^XZ valido."""


@dataclass
class Resultado:
    pdf: Optional[bytes]      # None si solo_resumen=True
    resumen: dict             # {'productos', 'etiquetas_fisicas'}
    avisos: List[str]         # mensajes para mostrar (no bloqueantes)
    paginas: int              # paginas que tiene (o tendria) el PDF
    encoding: str             # encoding con que se leyo el archivo
    tamano: str
    dpi: int


def convertir(
    crudo: bytes,
    tamano: str = "5x3",
    dpi: int = 203,
    unidad: str = "cm",
    por_producto: bool = False,
    max_etiquetas: Optional[int] = MAX_ETIQUETAS_DEFAULT,
    solo_resumen: bool = False,
) -> Resultado:
    """Convierte el contenido crudo (bytes) de un archivo ZPL de ML en un PDF.

    Lanza `SinEtiquetas` si el archivo no tiene bloques, y `LimiteExcedido` si la
    cantidad supera `max_etiquetas` (pasar `max_etiquetas=None` desactiva el tope).
    """
    texto, encoding = decodificar_bytes(crudo)
    etiquetas = parsear_zpl(texto)
    if not etiquetas:
        raise SinEtiquetas(
            "No se encontraron etiquetas (^XA...^XZ) en el archivo."
        )

    avisos: List[str] = []
    if encoding not in ("utf-8", "utf-8-sig"):
        avisos.append(
            "El archivo no estaba en UTF-8 (se leyo como %s); revisa las tildes "
            "y la ñ." % encoding
        )
    avisos.extend(diagnosticar(texto, etiquetas))

    res = resumen(etiquetas)
    lista = etiquetas if por_producto else expandir_por_copias(etiquetas)
    n = len(lista)

    if max_etiquetas is not None and n > max_etiquetas:
        raise LimiteExcedido(n, max_etiquetas)

    pdf_bytes: Optional[bytes] = None
    if not solo_resumen:
        buf = io.BytesIO()
        generar_pdf(lista, buf, tamano=tamano, dpi=dpi, unidad=unidad)
        pdf_bytes = buf.getvalue()

    return Resultado(
        pdf=pdf_bytes, resumen=res, avisos=avisos, paginas=n,
        encoding=encoding, tamano=tamano, dpi=dpi,
    )
