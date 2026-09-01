"""Parser del ZPL de MercadoLibre Full.

Responsabilidades (Fase 1):
  1. Separar el archivo en bloques ^XA...^XZ (una etiqueta cada uno).
  2. Tokenizar cada bloque respetando que ^FD lleva datos arbitrarios hasta ^FS.
  3. Decodificar los `_XX` (bytes UTF-8 por el ^CI28 + ^FH) a texto real.
  4. Extraer barcode, textos con sus coordenadas/estilos, y el ^PQ (copias).
  5. Exponer una funcion que expande la lista de etiquetas por copias.

No genera barcode ni PDF: eso son las fases 2 y 3.
"""

from __future__ import annotations

import re
from typing import List, Optional, Tuple

from .zpl_model import Etiqueta, Barcode, CampoTexto

# Un bloque de etiqueta: desde ^XA hasta ^XZ (inclusive), sin importar saltos.
_BLOQUE = re.compile(r"\^XA.*?\^XZ", re.DOTALL)
_INICIO = re.compile(r"\^XA")  # para detectar bloques abiertos sin cerrar

# Umbrales para avisar de cantidades sospechosas (posible archivo corrupto).
# NO son un tope duro: el tope de negocio se define en la capa web (Fase 5).
COPIAS_SOSPECHOSAS = 5000   # una sola etiqueta con ^PQ mayor a esto
TOTAL_SOSPECHOSO = 20000    # total de etiquetas fisicas mayor a esto

# Corridas de bytes hex `_XX` que hay que decodificar juntas como UTF-8.
_HEX = re.compile(r"(?:_[0-9A-Fa-f]{2})+")


def _decodificar_hex(s: str) -> str:
    """Convierte las secuencias `_C3_A9` -> 'é', decodificando cada corrida de
    bytes junta (UTF-8 multibyte). El texto normal se deja intacto.
    """

    def repl(m: "re.Match[str]") -> str:
        hex_bytes = m.group(0).replace("_", "")
        try:
            return bytes.fromhex(hex_bytes).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            return m.group(0)

    return _HEX.sub(repl, s)


def _tokenizar(bloque: str):
    """Genera (comando, contenido) por cada `^` del bloque.

    ^FD es especial: su contenido son datos que van hasta el proximo ^FS, y
    pueden contener cualquier caracter. El resto de comandos toma como
    contenido lo que hay hasta el siguiente `^`.
    """
    i = 0
    n = len(bloque)
    while i < n:
        if bloque[i] != "^":
            i += 1
            continue
        cmd = bloque[i + 1 : i + 3]
        rest_start = i + 3
        if cmd == "FD":
            fin = bloque.find("^FS", rest_start)
            if fin == -1:
                fin = n
            contenido = bloque[rest_start:fin]
            yield cmd, contenido
            i = fin  # el ^FS se procesa como comando vacio en la proxima vuelta
        else:
            nxt = bloque.find("^", rest_start)
            if nxt == -1:
                nxt = n
            contenido = bloque[rest_start:nxt]
            yield cmd, contenido
            i = nxt


def _int_partes(contenido: str) -> List[int]:
    """Extrae los enteros de una lista de params separados por coma."""
    nums = []
    for p in contenido.split(","):
        p = p.strip()
        m = re.match(r"-?\d+", p)
        nums.append(int(m.group(0)) if m else 0)
    return nums


def _parsear_bloque(bloque: str) -> Etiqueta:
    et = Etiqueta()

    # Estado "pendiente" que fija el proximo ^FD (asi funciona ZPL: los
    # comandos de posicion/fuente preceden al dato).
    pos = None          # (x, y, tipo_pos)
    font = (0, 0)       # (alto, ancho) del ultimo ^A0
    fb = None           # (ancho, lineas) del ultimo ^FB
    barcode_pend = None  # (alto,) si el proximo ^FD es un barcode
    modulo = 2          # grosor de barra angosta del ultimo ^BY
    fh = False          # el proximo ^FD trae bytes hex

    for cmd, cont in _tokenizar(bloque):
        if cmd in ("FO", "FT"):
            xy = _int_partes(cont)
            x = xy[0] if len(xy) > 0 else 0
            y = xy[1] if len(xy) > 1 else 0
            pos = (x, y, cmd)
        elif cmd == "A0":
            # formato: N,alto,ancho  (la N es orientacion, no numero)
            nums = _int_partes(cont)
            alto = nums[1] if len(nums) > 1 else (nums[0] if nums else 0)
            ancho = nums[2] if len(nums) > 2 else alto
            font = (alto, ancho)
        elif cmd == "BY":
            nums = _int_partes(cont)
            modulo = nums[0] if nums else 2
        elif cmd == "BC":
            # ^BCN,alto,linea,texto,...  -> alto de barras
            nums = _int_partes(cont)
            alto = nums[1] if len(nums) > 1 else (nums[0] if nums else 0)
            barcode_pend = alto
        elif cmd == "FB":
            nums = _int_partes(cont)
            ancho = nums[0] if nums else None
            lineas = nums[1] if len(nums) > 1 else None
            fb = (ancho, lineas)
        elif cmd == "FH":
            fh = True
        elif cmd == "FD":
            texto = _decodificar_hex(cont) if fh else cont
            px, py, tp = pos if pos else (0, 0, "FO")
            if barcode_pend is not None:
                et.barcode = Barcode(
                    x=px, y=py, datos=texto, alto=barcode_pend,
                    modulo=modulo, tipo_pos=tp,
                )
            else:
                et.textos.append(CampoTexto(
                    x=px, y=py, texto=texto,
                    font_alto=font[0], font_ancho=font[1],
                    tipo_pos=tp,
                    fb_ancho=fb[0] if fb else None,
                    fb_lineas=fb[1] if fb else None,
                ))
            # reset de lo que aplica solo a este campo
            fh = False
            fb = None
            barcode_pend = None
        elif cmd == "PQ":
            nums = _int_partes(cont)
            et.copias = nums[0] if nums and nums[0] > 0 else 1

    return et


def decodificar_bytes(crudo: bytes) -> Tuple[str, str]:
    """Decodifica bytes tolerando el encoding. Devuelve (texto, encoding_usado).

    ML exporta en UTF-8, pero un cliente puede subir un archivo mal guardado.
    Intentamos UTF-8 (con y sin BOM) y como ultimo recurso latin-1, que nunca
    falla al decodificar bytes. Asi la decodificacion JAMAS crashea por encoding.
    Lo usan tanto el CLI (desde archivo) como la web (desde bytes subidos).
    """
    for enc in ("utf-8-sig", "utf-8"):
        try:
            return crudo.decode(enc), enc
        except UnicodeDecodeError:
            pass
    return crudo.decode("latin-1"), "latin-1"


def cargar_texto(ruta: str) -> Tuple[str, str]:
    """Lee un archivo del disco tolerando el encoding. (texto, encoding_usado)."""
    with open(ruta, "rb") as f:
        return decodificar_bytes(f.read())


def parsear_zpl(contenido: str) -> List[Etiqueta]:
    """Parsea el texto ZPL completo y devuelve una etiqueta por bloque
    ^XA...^XZ, en orden. NO expande copias (usar `expandir_por_copias`)."""
    return [_parsear_bloque(b) for b in _BLOQUE.findall(contenido)]


def diagnosticar(contenido: str, etiquetas: List[Etiqueta]) -> List[str]:
    """Detecta problemas que hay que ADVERTIR (no silenciar) antes de generar.

    Principal: un ^XA sin su ^XZ (descarga cortada) hace que ese bloque se
    pierda. Detectamos la diferencia entre aperturas y bloques cerrados para
    avisar en vez de perder etiquetas en silencio.
    """
    avisos: List[str] = []
    aperturas = len(_INICIO.findall(contenido))
    cerrados = len(etiquetas)
    if aperturas > cerrados:
        avisos.append(
            "Se encontraron %d etiquetas abiertas (^XA) pero solo %d cerradas "
            "(^XZ). El archivo parece cortado: se perderian %d etiqueta(s). "
            "Revisa la descarga." % (aperturas, cerrados, aperturas - cerrados)
        )
    sin_barcode = sum(1 for e in etiquetas if e.barcode is None)
    if sin_barcode:
        avisos.append("%d etiqueta(s) sin codigo de barras." % sin_barcode)
    # Cantidad de copias sospechosamente alta: posible dato corrupto. Avisar
    # para no generar por error miles de paginas (riesgo de memoria en la web).
    total = sum(max(1, e.copias) for e in etiquetas)
    if any(e.copias > COPIAS_SOSPECHOSAS for e in etiquetas) or total > TOTAL_SOSPECHOSO:
        peor = max((e.copias for e in etiquetas), default=0)
        avisos.append(
            "Cantidad de copias muy alta (max ^PQ=%d, total=%d). Verifica que "
            "el archivo no este corrupto antes de generar." % (peor, total)
        )
    return avisos


def expandir_por_copias(etiquetas: List[Etiqueta]) -> List[Etiqueta]:
    """Expande cada etiqueta segun su ^PQ: una etiqueta con copias=5 aparece 5
    veces. El total resultante es la cantidad de etiquetas fisicas a imprimir.
    """
    salida: List[Etiqueta] = []
    for et in etiquetas:
        salida.extend([et] * max(1, et.copias))
    return salida


def resumen(etiquetas: List[Etiqueta]) -> dict:
    """Datos agregados para mostrar antes de generar el PDF."""
    total_copias = sum(max(1, e.copias) for e in etiquetas)
    return {
        "productos": len(etiquetas),
        "etiquetas_fisicas": total_copias,
    }
