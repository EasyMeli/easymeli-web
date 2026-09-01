#!/usr/bin/env python3
"""Servidor local para probar el proyecto unificado tal como correra en Vercel.

Sirve los estaticos (calculadora en /, conversor en /etiquetas) y replica la
funcion /api/convertir. Uso:
    python3 dev_server.py    # -> http://localhost:5001
"""

import json
import os
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

RAIZ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, RAIZ)
from core.convertir import (
    convertir, LimiteExcedido, SinEtiquetas, MAX_ETIQUETAS_DEFAULT,
)


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=RAIZ, **k)

    def do_POST(self):
        if urlparse(self.path).path != "/api/convertir":
            return self.send_error(404)
        q = parse_qs(urlparse(self.path).query)
        g = lambda k, d: (q.get(k) or [d])[0]
        try:
            dpi = int(g("dpi", "203"))
        except ValueError:
            dpi = 203
        length = int(self.headers.get("Content-Length", "0") or 0)
        crudo = self.rfile.read(length) if length else b""
        if not crudo:
            return self._error(400, "Falta el archivo .txt.")
        try:
            res = convertir(
                crudo, tamano=g("tamano", "5x3"), dpi=dpi, unidad=g("unidad", "cm"),
                por_producto=g("por_producto", "false") == "true",
                max_etiquetas=MAX_ETIQUETAS_DEFAULT,
            )
        except SinEtiquetas as e:
            return self._error(422, str(e))
        except LimiteExcedido as e:
            return self._error(413, str(e))
        except ValueError as e:
            return self._error(400, str(e))
        nombre = (g("nombre", "etiquetas") or "etiquetas") + ".pdf"
        self.send_response(200)
        self.send_header("Content-Type", "application/pdf")
        self.send_header("Content-Disposition", 'attachment; filename="%s"' % nombre)
        self.send_header("X-Productos", str(res.resumen["productos"]))
        self.send_header("X-Etiquetas", str(res.resumen["etiquetas_fisicas"]))
        self.send_header("Content-Length", str(len(res.pdf)))
        self.end_headers()
        self.wfile.write(res.pdf)

    def _error(self, code, msg):
        cuerpo = json.dumps({"error": msg}).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 5001), Handler).serve_forever()
