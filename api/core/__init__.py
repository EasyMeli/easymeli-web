"""Core del conversor ZPL -> PDF para etiquetas de MercadoLibre Full.

Esta capa contiene toda la logica (parsear, decodificar, expandir copias y,
en fases posteriores, generar el barcode y el PDF vectorial). No sabe nada de
interfaz: la reutilizan tanto el CLI como, mas adelante, la web app Easy MELI.
"""

from .zpl_model import Etiqueta, Barcode, CampoTexto
from .parser import (
    parsear_zpl, expandir_por_copias, resumen, cargar_texto,
    decodificar_bytes, diagnosticar,
)
from .barcode128 import code128_patron, code128_modulos_totales
from .convertir import (
    convertir, Resultado, LimiteExcedido, SinEtiquetas, MAX_ETIQUETAS_DEFAULT,
)

__all__ = [
    "Etiqueta",
    "Barcode",
    "CampoTexto",
    "parsear_zpl",
    "expandir_por_copias",
    "resumen",
    "cargar_texto",
    "decodificar_bytes",
    "diagnosticar",
    "code128_patron",
    "code128_modulos_totales",
    "convertir",
    "Resultado",
    "LimiteExcedido",
    "SinEtiquetas",
    "MAX_ETIQUETAS_DEFAULT",
]
