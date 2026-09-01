"""Generacion del patron Code 128 para dibujarlo VECTORIAL en el PDF.

MercadoLibre usa Code 128 (^BCN). Aqui generamos el patron de barras a partir
del texto del codigo y lo exponemos como una secuencia de (es_barra, modulos),
lista para que el render (fase 3) la dibuje como rectangulos. El ancho fisico de
un modulo lo define el ^BY del ZPL.

No dependemos de librerias externas: incluimos la tabla estandar de patrones y
un decodificador propio para verificar por round-trip (ver tests).
"""

from __future__ import annotations

from typing import List, Tuple

# Tabla estandar Code 128: patron de anchos (barra,espacio,barra,...) por valor.
# Indices 0..105 tienen 6 modulos; el 106 (STOP) tiene 7.
_PATRONES = [
    "212222", "222122", "222221", "121223", "121322", "131222", "122213",
    "122312", "132212", "221213", "221312", "231212", "112232", "122132",
    "122231", "113222", "123122", "123221", "223211", "221132", "221231",
    "213212", "223112", "312131", "311222", "321122", "321221", "312212",
    "322112", "322211", "212123", "212321", "232121", "111323", "131123",
    "131321", "112313", "132113", "132311", "211313", "231113", "231311",
    "112133", "112331", "132131", "113123", "113321", "133121", "313121",
    "211331", "231131", "213113", "213311", "213131", "311123", "311321",
    "331121", "312113", "312311", "332111", "314111", "221411", "431111",
    "111224", "111422", "121124", "121421", "141122", "141221", "112214",
    "112412", "122114", "122411", "142112", "142211", "241211", "221114",
    "413111", "241112", "134111", "111242", "121142", "121241", "114212",
    "124112", "124211", "411212", "421112", "421211", "212141", "214121",
    "412121", "111143", "111341", "131141", "114113", "114311", "411113",
    "411311", "113141", "114131", "311141", "411131", "211412", "211214",
    "211232", "2331112",
]

_START_B = 104
_START_C = 105
_STOP = 106

# indice inverso patron -> valor, para el decodificador de verificacion
_VALOR_POR_PATRON = {p: i for i, p in enumerate(_PATRONES)}


def _valores(datos: str) -> Tuple[int, List[int]]:
    """Codifica el texto en valores Code 128. Usa Code C si es todo digitos
    ASCII y de largo par (mas compacto); si no, Code B.

    Robustez: los caracteres fuera del rango imprimible de Code B (ASCII 32-126)
    se reemplazan por '?' en vez de crashear. Un SKU con acentos o simbolos raros
    NO debe tumbar la generacion de toda la tanda.
    """
    if datos and datos.isascii() and datos.isdigit() and len(datos) % 2 == 0:
        valores = [int(datos[i:i + 2]) for i in range(0, len(datos), 2)]
        return _START_C, valores
    # Code B: valor = ord - 32, valido solo para ASCII 32..126 (valores 0..94).
    valores = []
    for c in datos:
        v = ord(c) - 32
        valores.append(v if 0 <= v <= 94 else ord("?") - 32)
    return _START_B, valores


def code128_valores(datos: str) -> List[int]:
    """Secuencia completa de valores: start, datos, checksum, stop."""
    start, cuerpo = _valores(datos)
    suma = start + sum(v * (i + 1) for i, v in enumerate(cuerpo))
    check = suma % 103
    return [start] + cuerpo + [check, _STOP]


def code128_patron(datos: str) -> List[Tuple[bool, int]]:
    """Patron de barras listo para dibujar.

    Devuelve una lista de (es_barra, modulos): cada elemento es una barra
    (True) o un espacio (False) con su ancho en modulos. El primer elemento
    siempre es barra. El ancho fisico = modulos * (dots del ^BY).
    """
    patron: List[Tuple[bool, int]] = []
    for val in code128_valores(datos):
        anchos = _PATRONES[val]
        for j, ch in enumerate(anchos):
            patron.append((j % 2 == 0, int(ch)))  # par=barra, impar=espacio
    return patron


def code128_modulos_totales(datos: str) -> int:
    """Cantidad total de modulos del simbolo (sin quiet zone)."""
    return sum(m for _, m in code128_patron(datos))


# --- Verificacion (usado por los tests): decodifica el patron de vuelta ---

def _decodificar_valores(valores: List[int]) -> str:
    """Traduce la lista de valores Code 128 (start..stop) al texto original."""
    if not valores or valores[-1] != _STOP:
        raise ValueError("simbolo sin STOP")
    start = valores[0]
    cuerpo = valores[1:-2]
    check = valores[-2]
    suma = start + sum(v * (i + 1) for i, v in enumerate(cuerpo))
    if suma % 103 != check:
        raise ValueError("checksum invalido")
    if start == _START_C:
        return "".join("%02d" % v for v in cuerpo)
    if start == _START_B:
        return "".join(chr(v + 32) for v in cuerpo)
    raise ValueError("start no soportado")


def decodificar_patron(patron: List[Tuple[bool, int]]) -> str:
    """Round-trip: reconstruye el texto desde el patron de barras."""
    anchos = "".join(str(m) for _, m in patron)
    valores: List[int] = []
    pos = 0
    while pos < len(anchos):
        # STOP mide 7 modulos; el resto 6.
        trozo6 = anchos[pos:pos + 6]
        trozo7 = anchos[pos:pos + 7]
        if trozo7 in _VALOR_POR_PATRON:
            valores.append(_VALOR_POR_PATRON[trozo7])
            pos += 7
        elif trozo6 in _VALOR_POR_PATRON:
            valores.append(_VALOR_POR_PATRON[trozo6])
            pos += 6
        else:
            raise ValueError("patron irreconocible en pos %d" % pos)
    return _decodificar_valores(valores)
