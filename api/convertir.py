"""Funcion serverless (Vercel Python) que genera el PDF de etiquetas.

Recibe el archivo .txt como body crudo y los parametros por query string:
    POST /api/convertir?tamano=5x3&dpi=203&unidad=cm&por_producto=false&nombre=envio
Reusa el mismo `core.convertir` probado (barcode escaneable, layout fiel).
"""

from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import json
import os
import sys

# core/ vive en la raiz del proyecto (incluido via vercel.json includeFiles).
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.convertir import (  # noqa: E402
    convertir, LimiteExcedido, SinEtiquetas, MAX_ETIQUETAS_DEFAULT,
)


class handler(BaseHTTPRequestHandler):
    def _error(self, code, msg):
        cuerpo = json.dumps({"error": msg}).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def do_POST(self):
        q = parse_qs(urlparse(self.path).query)

        def g(k, d):
            v = q.get(k)
            return v[0] if v else d

        tamano = g("tamano", "5x3")
        unidad = g("unidad", "cm")
        por_producto = g("por_producto", "false") == "true"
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
                crudo, tamano=tamano, dpi=dpi, unidad=unidad,
                por_producto=por_producto, max_etiquetas=MAX_ETIQUETAS_DEFAULT,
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
