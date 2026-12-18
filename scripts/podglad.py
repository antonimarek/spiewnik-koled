#!/usr/bin/env python3
"""Generuje docs/podglad.png: podgląd stron śpiewnika do README.

Wymaga zbudowanych PDF-ów (spiewnik_koled.pdf, spiewnik_koled_akordy.pdf,
spiewnik_koled_telefon.pdf), programu pdftoppm (poppler-utils) i Pillow.
Uruchomienie z katalogu głównego repozytorium:  python3 scripts/podglad.py
"""
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

# (plik PDF, numer strony) - okładka, spis treści, strona z akordami, telefon
STRONY = [
    ("spiewnik_koled.pdf", 1),
    ("spiewnik_koled.pdf", 3),
    ("spiewnik_koled_akordy.pdf", 6),
    ("spiewnik_koled_telefon.pdf", 5),
]
WYSOKOSC = 700          # wysokość każdej strony w pikselach
ODSTEP = 40
TLO = (243, 240, 235)
WYJSCIE = Path("docs/podglad.png")


def renderuj(pdf, strona, katalog):
    prefiks = Path(katalog) / f"{Path(pdf).stem}-{strona}"
    subprocess.run(["pdftoppm", "-r", "200", "-png", "-singlefile",
                    "-f", str(strona), "-l", str(strona), pdf, str(prefiks)], check=True)
    obraz = Image.open(f"{prefiks}.png").convert("RGB")
    szer = round(obraz.width * WYSOKOSC / obraz.height)
    return obraz.resize((szer, WYSOKOSC), Image.LANCZOS)


with tempfile.TemporaryDirectory() as tmp:
    strony = [renderuj(pdf, nr, tmp) for pdf, nr in STRONY]

szerokosc = sum(s.width for s in strony) + ODSTEP * (len(strony) + 1)
plotno = Image.new("RGB", (szerokosc, WYSOKOSC + 2 * ODSTEP), TLO)
rysuj = ImageDraw.Draw(plotno)
x = ODSTEP
for s in strony:
    # delikatny cień pod stroną
    rysuj.rectangle([x + 6, ODSTEP + 6, x + s.width + 6, ODSTEP + WYSOKOSC + 6], fill=(214, 209, 200))
    plotno.paste(s, (x, ODSTEP))
    rysuj.rectangle([x, ODSTEP, x + s.width - 1, ODSTEP + WYSOKOSC - 1], outline=(200, 195, 186))
    x += s.width + ODSTEP

WYJSCIE.parent.mkdir(exist_ok=True)
plotno.save(WYJSCIE, optimize=True)
print(f"Zapisano {WYJSCIE} ({plotno.width}x{plotno.height})")
