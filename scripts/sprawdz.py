#!/usr/bin/env python3
"""Kontrola plików śpiewnika (uruchamiana w CI przed budowaniem PDF-ów).

Sprawdza:
  - końce linii: tylko LF, bez CRLF,
  - sklejone akordy, np. \\[GDG] zamiast \\[G D G],
  - czy każda piosenka z Teksty/ jest wczytana w spiewnik_koled.tex (i odwrotnie),
  - czy piosenki są wczytane w kolejności alfabetycznej tytułów,
  - czy każde \\beginsong ma swoje \\endsong,
  - czy pliki piosenek używają tylko komend obsługiwanych przez stronę
    internetową (scripts/strona.py),
  - czy mapy melodii (% akordy zwrotki: 1 2 1 2) pasują do liczby wersów i wskazują
    wersy z akordami,
  - czy każda piosenka ma wpis w historia.toml (i odwrotnie) z kompletem pól.
"""
import re
import subprocess
import sys
import tomllib
from pathlib import Path

GLOWNY = Path("spiewnik_koled.tex")
ALFABET = "aąbcćdeęfghijklłmnńoóprsśtuvwxyzźż"
AKORD = re.compile(r"[A-Ha-h][#b]?(?:sus\d|maj7|m7|7)?(?:/[A-Ha-h][#b]?)?")
DOZWOLONE = {"beginsong", "endsong", "beginverse", "endverse", "beginchorus", "endchorus",
             "chordson", "chordsoff", "echo", "rep", "vspace", "dopisek"}
bledy = []


def blad(plik, opis):
    bledy.append(f"{plik}: {opis}")


def klucz_polski(tekst):
    # porządek alfabetyczny po polsku; spacja i interpunkcja przed literami
    wynik = []
    for znak in tekst.lower():
        if znak in ALFABET:
            wynik.append(ALFABET.index(znak) + 1)
        elif znak == " ":
            wynik.append(0)
    return wynik


# 1. końce linii
pliki_git = subprocess.run(["git", "ls-files"], capture_output=True, text=True,
                           check=True).stdout.split()
for nazwa in pliki_git:
    if nazwa.endswith((".tex", ".sty", ".md", ".yml", ".py", ".gitignore", ".gitattributes")):
        if b"\r\n" in Path(nazwa).read_bytes():
            blad(nazwa, "końce linii CRLF (dozwolone tylko LF)")

# 2. sklejone akordy i 5. \beginsong/\endsong
for plik in sorted(Path("Teksty").glob("*.tex")):
    tekst = plik.read_text(encoding="utf-8")
    for nr, linia in enumerate(tekst.splitlines(), 1):
        for akord in re.findall(r"\\\[([^\]]*)\]", linia):
            if " " in akord or "(" in akord:
                continue
            czesci = AKORD.findall(akord)
            if len(czesci) > 1 and "".join(czesci) == akord:
                blad(f"{plik}:{nr}", f"sklejone akordy \\[{akord}], powinno być \\[{' '.join(czesci)}]")
    for komenda in sorted(set(re.findall(r"\\([a-zA-Z]+)", tekst)) - DOZWOLONE):
        blad(plik, f"komenda \\{komenda} nie jest obsługiwana przez stronę (scripts/strona.py)")
    if tekst.count("\\beginsong") != tekst.count("\\endsong"):
        blad(plik, "liczba \\beginsong różni się od liczby \\endsong")

# 6. mapy melodii: skąd wers bierze akordy
for plik in sorted(Path("Teksty").glob("*.tex")):
    tekst = plik.read_text(encoding="utf-8")
    czysty = re.sub(r"\\(chordson|chordsoff)\b|\\vspace\{[^}]*\}", "", tekst)
    for nazwa, rodzaj in (("zwrotki", "verse"), ("refrenu", "chorus")):
        blok = re.search(rf"\\begin{rodzaj}(.*?)\\end{rodzaj}", czysty, re.S)
        wersy = [w for w in blok.group(1).splitlines() if w.strip()] if blok else []
        z_akordami = {i for i, w in enumerate(wersy, 1) if "\\[" in w}
        mapa = re.search(rf"^% akordy {nazwa}:(.*)$", tekst, re.M)
        if mapa:
            numery = mapa.group(1).split()
            if len(numery) != len(wersy):
                blad(plik, f"„% akordy {nazwa}” ma {len(numery)} pozycji, a wersów jest {len(wersy)}")
            for n in numery:
                if not n.isdigit() or int(n) not in z_akordami:
                    blad(plik, f"„% akordy {nazwa}”: {n} nie jest numerem wersu z akordami")
        elif z_akordami and len(z_akordami) < len(wersy):
            blad(plik, f"wersy bez akordów: dopisz „% akordy {nazwa}: ...” (zob. README)")

# 7. pochodzenie kolęd
try:
    historia = tomllib.loads(Path("historia.toml").read_text(encoding="utf-8"))
except tomllib.TOMLDecodeError as e:
    historia = {}
    blad("historia.toml", f"błąd składni: {e}")
nazwy = {p.stem for p in Path("Teksty").glob("*.tex")}
if historia:
    for n in sorted(nazwy ^ set(historia)):
        blad("historia.toml", f"brak wpisu [{n}]" if n in nazwy else f"[{n}] nie ma pliku w Teksty/")
    for n, h in historia.items():
        if not (isinstance(h.get("rok"), int) and h.get("kiedy") and h.get("opis") and h.get("zrodla")):
            blad("historia.toml", f"[{n}]: potrzebne są rok (liczba), kiedy, opis i zrodla")

# 3. kompletność i 4. kolejność
glowny = GLOWNY.read_text(encoding="utf-8")
wczytane = re.findall(r"^\\input\{(Teksty/[^}]+)\}", glowny, re.M)
wczytane = [w if w.endswith(".tex") else w + ".tex" for w in wczytane]
istniejace = {str(p) for p in Path("Teksty").glob("*.tex")}
for brak in sorted(istniejace - set(wczytane)):
    blad(brak, f"piosenka nie jest wczytana w {GLOWNY}")
for brak in sorted(set(wczytane) - istniejace):
    blad(GLOWNY, f"wczytuje nieistniejący plik {brak}")

tytuly = []
for w in wczytane:
    if w in istniejace:
        m = re.search(r"\\beginsong\{([^}]*)\}", Path(w).read_text(encoding="utf-8"))
        if m:
            tytuly.append((m.group(1), w))
        else:
            blad(w, "brak \\beginsong{tytuł}")
for (t1, p1), (t2, p2) in zip(tytuly, tytuly[1:]):
    if klucz_polski(t1) > klucz_polski(t2):
        blad(GLOWNY, f"kolejność: „{t2}” ({p2}) powinno być przed „{t1}” ({p1})")

if bledy:
    print("Znalezione problemy:")
    for b in bledy:
        print("  -", b)
    sys.exit(1)
print(f"OK: {len(tytuly)} piosenek, wszystko w porządku.")
