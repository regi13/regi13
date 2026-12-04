#!/usr/bin/env python3
"""Baixa mídias geradas no ElevenLabs para a pasta assets/ de um episódio.

Uso:
  python3 baixar_assets.py producoes/<episodio>/downloads.json

downloads.json:
  [{"url": "https://elevenlabsusercontent.com/...", "arquivo": "assets/cena01.png"}, ...]

Segurança: só aceita URLs https de hosts do ElevenLabs e só grava dentro da
pasta do episódio (que precisa estar dentro de producoes/).
"""
import json
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

HOSTS_PERMITIDOS = ("elevenlabsusercontent.com", "storage.googleapis.com")


def host_ok(url):
    p = urlparse(url)
    h = (p.hostname or "").lower()
    return p.scheme == "https" and any(h == d or h.endswith("." + d) for d in HOSTS_PERMITIDOS)


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    manifesto = Path(sys.argv[1]).resolve()
    base = manifesto.parent
    if "producoes" not in base.parts:
        sys.exit("O manifesto precisa estar dentro de producoes/<episodio>/.")
    itens = json.loads(manifesto.read_text(encoding="utf-8"))
    falhas = 0
    for item in itens:
        url, destino = item["url"], (base / item["arquivo"]).resolve()
        if not host_ok(url):
            print(f"RECUSADO (host não permitido): {item['arquivo']}")
            falhas += 1
            continue
        if base not in destino.parents:
            print(f"RECUSADO (fora da pasta do episódio): {item['arquivo']}")
            falhas += 1
            continue
        destino.parent.mkdir(parents=True, exist_ok=True)
        try:
            with urllib.request.urlopen(url, timeout=120) as r, open(destino, "wb") as f:
                f.write(r.read())
            print(f"ok  {item['arquivo']}  ({destino.stat().st_size // 1024} KB)")
        except Exception as e:  # noqa: BLE001
            print(f"ERRO {item['arquivo']}: {e}")
            falhas += 1
    sys.exit(1 if falhas else 0)


if __name__ == "__main__":
    main()
