"""Serve the bundled DEM app locally. Python 3.10+, no external packages.

This serves static HTML only. Stock stays in the user's browser, not in Python.
Use the app's JSON backup button to preserve stock, photos, and location pins.
"""
from __future__ import annotations

import argparse
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent


class LocalAppHandler(BaseHTTPRequestHandler):
    """Expose only index.html, not the project directory or local files."""

    def do_GET(self) -> None:
        route = urlsplit(self.path).path
        if route == '/favicon.ico':
            self.send_response(204)
            self.end_headers()
            return
        if route not in ('/', '/index.html'):
            self.send_error(404, 'Not found')
            return
        try:
            body = (ROOT / 'index.html').read_bytes()
        except OSError:
            self.send_error(503, 'index.html missing. Extract the complete project archive.')
            return
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-cache')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.end_headers()
        self.wfile.write(body)


def main() -> int:
    parser = argparse.ArgumentParser(description='DEM Stock Studio - serveur local uniquement')
    parser.add_argument('--port', type=int, default=8765, help='Port local stable (defaut : 8765)')
    parser.add_argument('--no-browser', action='store_true', help='Ne pas ouvrir le navigateur')
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error('Le port doit etre compris entre 1024 et 65535.')
    if not (ROOT / 'index.html').is_file():
        print('index.html introuvable. Extraire tout le ZIP dans un meme dossier.', file=sys.stderr)
        return 1
    try:
        server = ThreadingHTTPServer(('127.0.0.1', args.port), LocalAppHandler)
    except OSError as exc:
        print(f'Impossible de demarrer sur le port {args.port}: {exc}', file=sys.stderr)
        print('Fermer une instance deja ouverte ou utiliser --port 8766.', file=sys.stderr)
        return 1
    url = f'http://127.0.0.1:{args.port}/'
    print(f'DEM CONSTRUCT | Stock Studio\nOuvrir : {url}', flush=True)
    print('Donnees dans ce navigateur uniquement. Exporter regulierement une sauvegarde JSON.', flush=True)
    print('Arret : Ctrl+C. Utiliser toujours le meme navigateur et la meme adresse locale.', flush=True)
    if not args.no_browser:
        try:
            webbrowser.open(url)
        except webbrowser.Error:
            pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\nServeur local arrete.')
    finally:
        server.server_close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
