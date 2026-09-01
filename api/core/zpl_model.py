"""Modelo de datos del ZPL de MercadoLibre.

El objetivo es capturar las coordenadas y estilos TAL CUAL vienen en el ZPL,
para que el render (fase 3) sea fiel al layout que ya calculo MercadoLibre y no
tengamos que inventar posiciones. Por eso los campos guardan sus dots crudos.

Todas las medidas (x, y, alto, fuente) estan en *dots* del ZPL. La conversion a
puntos PDF se hace en el render segun el DPI elegido (203 u 300).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Barcode:
    """Code 128 horizontal (^BCN). Coordenadas y alto en dots."""

    x: int
    y: int
    datos: str          # el texto que codifica el barcode (viene del ^FD)
    alto: int           # alto de las barras en dots (segundo campo de ^BCN)
    modulo: int         # grosor de la barra angosta en dots (del ^BY)
    tipo_pos: str = "FO"  # 'FO' (esquina sup-izq) o 'FT' (baseline)


@dataclass
class CampoTexto:
    """Un bloque de texto (^FD) con su posicion, fuente y ancho de linea.

    MercadoLibre a veces dibuja el mismo texto dos veces con 1 dot de offset
    para simular negrita: esos duplicados se conservan tal cual, porque el
    render debe reproducir el layout fielmente.
    """

    x: int
    y: int
    texto: str                      # ya decodificado (tildes/ñ resueltas)
    font_alto: int                  # alto de fuente en dots (^A0N,alto,ancho)
    font_ancho: int                 # ancho de fuente en dots
    tipo_pos: str = "FO"            # 'FO' o 'FT'
    fb_ancho: Optional[int] = None  # ancho maximo del bloque (^FB), en dots
    fb_lineas: Optional[int] = None  # maximo de lineas (^FB)


@dataclass
class Etiqueta:
    """Una etiqueta = un bloque ^XA...^XZ.

    `copias` es el ^PQ: cuantas veces se imprime fisicamente esta etiqueta.
    """

    copias: int = 1
    barcode: Optional[Barcode] = None
    textos: List[CampoTexto] = field(default_factory=list)

    @property
    def codigo(self) -> str:
        """El codigo del barcode (SKU / identificador del producto)."""
        return self.barcode.datos if self.barcode else ""

    @property
    def titulo(self) -> str:
        """Mejor aproximacion al titulo del producto: el primer texto con ^FB
        (bloque ancho) no vacio. Sirve para el resumen; el render usa `textos`.
        """
        for c in self.textos:
            if c.fb_ancho is not None and c.texto.strip():
                return c.texto
        # fallback: primer texto no vacio que no sea igual al codigo
        for c in self.textos:
            if c.texto.strip() and c.texto != self.codigo:
                return c.texto
        return ""
