#!/usr/bin/env python3
"""Generuje stronę internetową śpiewnika (GitHub Pages) z plików Teksty/*.tex.

Wynik: _site/index.html (spis), _site/<kolęda>/index.html (osobna strona każdej
piosenki, żeby wyszukiwarki widziały je pod własnym adresem), sitemap.xml, ikonki.
Kolejność i numeracja piosenek jak w spiewnik_koled.tex, więc zgadzają się z PDF-ami.

Obsługiwany podzbiór pakietu songs (pilnuje go scripts/sprawdz.py):
  \\beginsong{Tytuł}[by={...}, pastoralka] ... \\endsong
  \\beginverse ... \\endverse, \\beginchorus ... \\endchorus
  \\[akord], \\echo{...}, \\rep{n}; \\chordson, \\chordsoff i \\vspace są pomijane.
  \\dopisek{...} (uwaga pod piosenką, np. inny wariant wersu).

Akordy są w plikach tylko w 1. zwrotce i 1. refrenie; kolejne dostają je z boku wersu.
Wers bez akordów bierze je z wersu o tej samej melodii, wskazanego w komentarzu
"% akordy zwrotki: 1 2 1 2" (albo "refrenu"): 3. wers gra się jak 1., 4. jak 2.
Refren jest powtarzany po każdej zwrotce, po której w pliku nie ma innego.

Uruchomienie z katalogu głównego repozytorium:  python3 scripts/strona.py
"""
import hashlib
import html
import json
import re
import shutil
import tomllib
from datetime import date
from pathlib import Path
from urllib.parse import quote, urlparse

GLOWNY = Path("spiewnik_koled.tex")
HISTORIA = tomllib.loads(Path("historia.toml").read_text(encoding="utf-8"))
WYJSCIE = Path("_site")
REPO = "https://github.com/antonimarek/spiewnik-koled"
POBIERZ = REPO + "/releases/latest/download/"
STRONA = "https://antonimarek.github.io/spiewnik-koled/"
NAZWA = "Śpiewnik kolęd i pastorałek"
# Kod z Google Search Console (weryfikacja przez tag HTML): sama wartość content="..."
GOOGLE_WERYFIKACJA = "KBGRqH5lFFZjZEeYpye7SnJCXBmFV4Pk0um3mduMyts"


def wczytaj_liste():
    tekst = GLOWNY.read_text(encoding="utf-8")
    pliki = re.findall(r"^\\input\{(Teksty/[^}]+)\}", tekst, re.M)
    return [Path(p if p.endswith(".tex") else p + ".tex") for p in pliki]


def klucze(opcje):
    """Rozbiera [by={...}, pastoralka] na słownik."""
    wynik = {}
    if not opcje:
        return wynik
    for m in re.finditer(r"(\w+)\s*(?:=\s*(\{[^}]*\}|[^,]*))?", opcje):
        nazwa, wartosc = m.group(1), m.group(2)
        if wartosc is None:
            wynik[nazwa] = True
        else:
            wynik[nazwa] = wartosc.strip().strip("{}").strip()
    return wynik


def akordy_wersow(tekst, rodzaj, linie):
    """Akordy każdego wersu 1. zwrotki lub refrenu, z uwzględnieniem mapy melodii."""
    wlasne = [" ".join(re.findall(r"\\\[([^\]]*)\]", l)).split() for l in linie]
    m = re.search(rf"^% akordy {rodzaj}: ([\d ]+)$", tekst, re.M)
    return [wlasne[int(n) - 1] for n in m.group(1).split()] if m else wlasne


def czysty_wers(linia):
    """Sam tekst wersu, bez akordów i komend (do wyszukiwarki)."""
    linia = re.sub(r"\\\[[^\]]*\]|\\rep\{\d+\}", "", linia)
    return re.sub(r"\s+", " ", re.sub(r"\\echo\{([^}]*)\}", r"\1", linia)).strip()


def linia_html(linia, bok=None):
    """Jedna linia tekstu z akordami -> HTML (segmenty akord + tekst).

    bok: akordy do pokazania z boku wersu, który nie ma własnych."""
    linia = linia.strip()
    # \rep{n} -> znacznik powtórzenia
    linia = re.sub(r"\\rep\{(\d+)\}", lambda m: f"\x00REP{m.group(1)}\x00", linia)
    # \echo{...} -> kursywa w nawiasie (może zawierać akordy)
    linia = re.sub(r"\\echo\{([^}]*)\}", lambda m: f"\x00EO\x00({m.group(1)})\x00EC\x00", linia)
    czesci = re.split(r"\\\[([^\]]*)\]", linia)
    # czesci: [tekst, akord, tekst, akord, tekst, ...]
    ma_akordy = len(czesci) > 1
    segmenty = []
    if czesci[0]:
        segmenty.append((None, czesci[0]))
    for i in range(1, len(czesci), 2):
        segmenty.append((czesci[i], czesci[i + 1]))

    def tekst_html(t):
        t = html.escape(t)
        t = t.replace("\x00EO\x00", "<i>").replace("\x00EC\x00", "</i>")
        t = re.sub(r"\x00REP(\d+)\x00", r'<span class="rep">×\1</span>', t)
        return t

    if not ma_akordy and bok:
        akordy = "".join(f'<span class="c" data-c="{html.escape(a)}">{html.escape(a)}</span>' for a in bok)
        return f'<div class="l b"><span>{tekst_html(czesci[0])}</span><span class="bok">{akordy}</span></div>'
    if not ma_akordy:
        return f'<div class="l">{tekst_html(czesci[0])}</div>'
    out = []
    for akord, tekst in segmenty:
        c = (f'<span class="c" data-c="{html.escape(akord)}">{html.escape(akord)}</span>'
             if akord is not None else '<span class="c"></span>')
        # pusty tekst pod akordem: odstęp, żeby akordy się nie zlepiały
        t = tekst_html(tekst) if tekst else "&#8203;"
        out.append(f'<span class="s">{c}<span class="t">{t}</span></span>')
    # domknięcie kursywy, jeśli \echo przecięło segmenty
    wynik = "".join(out)
    otw, zam = wynik.count("<i>"), wynik.count("</i>")
    if otw != zam:
        wynik = fix_italics(out)
    return f'<div class="l a">{wynik}</div>'


def fix_italics(segmenty):
    """Kursywa z \\echo rozcięta przez akordy: domknij i otwórz w każdym segmencie."""
    wynik, otwarta = [], False
    for s in segmenty:
        if otwarta:
            s = s.replace('<span class="t">', '<span class="t"><i>', 1)
        o, z = s.count("<i>"), s.count("</i>")
        otwarta = o > z
        if otwarta:
            s = s[: s.rfind("</span></span>")] + "</i></span></span>"
        wynik.append(s)
    return "".join(wynik)


def piosenka(plik, numer):
    tekst = plik.read_text(encoding="utf-8")
    m = re.search(r"\\beginsong\{([^}]*)\}(?:\[(.*?)\])?\s*$", tekst, re.M)
    tytul, opcje = m.group(1), klucze(m.group(2))
    tekst = re.sub(r"\\(chordson|chordsoff)\b", "", tekst)
    tekst = re.sub(r"\\vspace\{[^}]*\}", "", tekst)
    dopiski = re.findall(r"\\dopisek\{([^}]*)\}", tekst)
    tekst = re.sub(r"\\dopisek\{[^}]*\}", "", tekst)
    czesci = [(m.group(1), [l for l in m.group(2).splitlines() if l.strip()])
              for m in re.finditer(r"\\begin(verse|chorus)(.*?)\\end\1", tekst, re.S)]
    refren = next((linie for rodzaj, linie in czesci if rodzaj == "chorus"), None)
    if refren:                                  # refren po każdej zwrotce
        pelne = []
        for i, (rodzaj, linie) in enumerate(czesci):
            pelne.append((rodzaj, linie))
            if rodzaj == "verse" and (i + 1 == len(czesci) or czesci[i + 1][0] == "verse"):
                pelne.append(("chorus", refren))
        czesci = pelne
    bloki = []
    nr_zwrotki = 0
    akordy = {}                                 # rodzaj -> akordy wersów pierwszego bloku
    for rodzaj, linie in czesci:
        bok = [None] * len(linie)
        if rodzaj not in akordy:
            akordy[rodzaj] = akordy_wersow(tekst, "zwrotki" if rodzaj == "verse" else "refrenu", linie)
        elif len(akordy[rodzaj]) == len(linie):
            bok = akordy[rodzaj]
            linie = [re.sub(r"\\\[[^\]]*\]", "", l) for l in linie]
        wnetrze = "".join(linia_html(l, b) for l, b in zip(linie, bok))
        if rodzaj == "verse":
            nr_zwrotki += 1
            bloki.append(f'<div class="zw"><span class="nr">{nr_zwrotki}.</span>{wnetrze}</div>')
        else:
            bloki.append(f'<div class="ref">{wnetrze}</div>')
    pierwszy = re.search(r"\\\[([^\]]*)\]", tekst)
    pierwsza_linia = ""
    for l in re.sub(r"\\\[[^\]]*\]", "", tekst).splitlines():
        l = re.sub(r"\\(rep|echo)\{([^}]*)\}", lambda m: "" if m.group(1) == "rep" else m.group(2), l).strip()
        if l and not l.startswith(("\\", "%")):
            pierwsza_linia = l.rstrip(" ,;:.!")
            break
    return {
        "nr": numer,
        "tytul": tytul,
        "autor": opcje.get("by", ""),
        "pastoralka": bool(opcje.get("pastoralka")),
        "akordy": bool(pierwszy),
        "html": "".join(bloki),
        "dopiski": dopiski,
        "id": plik.stem.lower(),
        "slug": plik.stem.lower().replace("_", "-"),
        "poczatek": pierwsza_linia,
        "wersy": [w for _, linie in czesci for w in map(czysty_wers, linie) if w],
        "historia": HISTORIA.get(plik.stem),
    }


def meta(tytul, opis, adres, jsonld):
    """Znaczniki dla wyszukiwarek i podglądu linku (Open Graph)."""
    e = html.escape
    w = [f'<meta name="description" content="{e(opis)}">',
         f'<link rel="canonical" href="{adres}">',
         '<meta property="og:type" content="website">',
         '<meta property="og:locale" content="pl_PL">',
         f'<meta property="og:site_name" content="{NAZWA}">',
         f'<meta property="og:title" content="{e(tytul)}">',
         f'<meta property="og:description" content="{e(opis)}">',
         f'<meta property="og:url" content="{adres}">',
         f'<meta property="og:image" content="{STRONA}ikona-512.png">',
         '<meta name="twitter:card" content="summary">']
    if GOOGLE_WERYFIKACJA:
        w.append(f'<meta name="google-site-verification" content="{e(GOOGLE_WERYFIKACJA)}">')
    dane = json.dumps(jsonld, ensure_ascii=False).replace("</", "<\\/")
    w.append(f'<script type="application/ld+json">{dane}</script>')
    return "\n".join(w)


def artykul(p, poprz, nast):
    znacznik = '<span class="past">pastorałka</span>' if p["pastoralka"] else ""
    nawig = '<nav class="pn">'
    nawig += (f'<a href="../{poprz["slug"]}/">← {html.escape(poprz["tytul"])}</a>' if poprz else "<span></span>")
    nawig += (f'<a href="../{nast["slug"]}/">{html.escape(nast["tytul"])} →</a>' if nast else "<span></span>")
    nawig += "</nav>"
    autor = f'<p class="autor">{html.escape(p["autor"])}</p>' if p["autor"] else ""
    h, historia = p["historia"], ""
    if h:
        zrodla = ", ".join(f'<a href="{html.escape(quote(z, safe=":/?=&;,()#%"))}">'
                           f'{urlparse(z).hostname.removeprefix("www.")}</a>' for z in h["zrodla"])
        historia = (f'<details class="hist"><summary>Skąd ta kolęda? <span>{html.escape(h["kiedy"])}</span></summary>'
                    f'<p>{html.escape(h["opis"])}</p><p class="zrodla">Źródła: {zrodla}</p></details>')
    kapo = '<p class="kapo"></p>' if p["akordy"] else ""
    dopiski = "".join(f'<p class="dopisek">{html.escape(d)}</p>' for d in p["dopiski"])
    transpozycja = (
        '<button id="dol" aria-label="O pół tonu niżej">−</button>'
        '<button id="ton" aria-label="Wróć do oryginalnej tonacji"></button>'
        '<button id="gora" aria-label="O pół tonu wyżej">+</button>'
        '<button id="akordy"></button>') if p["akordy"] else ""
    pasek = (f'<div class="pasek" role="toolbar" aria-label="Ustawienia">{transpozycja}'
             '<button id="mniejsza" aria-label="Mniejsza czcionka">A−</button>'
             '<button id="wieksza" aria-label="Większa czcionka">A+</button></div>')
    if p["akordy"]:
        pasek += '<div id="chwyt" role="status" hidden></div>'
    return (
        f'<article id="p-{p["id"]}" class="piosenka">'
        f'<a class="wstecz" href="../">← spis</a>'
        f'<h1 class="tytul"><span class="hn">{p["nr"]}</span>{html.escape(p["tytul"])}</h1>'
        f'{autor}{znacznik}{kapo}<div class="tekst">{p["html"]}</div>{dopiski}{historia}{nawig}</article>{pasek}')


def spis(piosenki):
    lista = []
    for p in piosenki:
        znacznik = '<span class="past">pastorałka</span>' if p["pastoralka"] else ""
        h = p["historia"] or {"rok": 9999, "kiedy": ""}
        lista.append(
            f'<li data-rok="{h["rok"]}"><a href="{p["slug"]}/" data-tekst="{html.escape("|".join(p["wersy"]))}">'
            f'<span class="ln">{p["nr"]}</span><span class="lt">{html.escape(p["tytul"])}</span>{znacznik}'
            f'<span class="kiedy">{html.escape(h["kiedy"])}</span></a></li>')
    orszak = Path("cover/kolednicy.svg").read_text(encoding="utf-8").strip()
    # sam turoń, do pustego wyniku wyszukiwania
    turon = re.search(r'<g class="kto turon">.*?(?=\s*<g class="kto )', orszak, re.S).group()
    turon = f'<svg class="kolednicy sam" viewBox="8 8 75 60" aria-hidden="true">{turon}</svg>'
    return SPIS.format(lista="\n".join(lista), pobierz=POBIERZ, repo=REPO, kolednicy=orszak, turon=turon)


def strona_glowna(piosenki):
    opis = (f"{len(piosenki)} kolęd i pastorałek z tekstem i akordami: transpozycja, "
            "wersja bez akordów, PDF do druku i na telefon.")
    jsonld = {"@context": "https://schema.org", "@type": "WebSite", "name": NAZWA,
              "url": STRONA, "inLanguage": "pl", "description": opis,
              "author": {"@type": "Person", "name": "Antoni Marek"}}
    # stare linki #kolęda (sprzed osobnych stron) przekierowują na nowe adresy
    przekier = ('<script>(function(){var h=decodeURIComponent(location.hash.slice(1));'
                'if(/^[a-z0-9_]+$/.test(h))location.replace(h.replace(/_/g,"-")+"/");})();</script>')
    return SZABLON.format(baza="", tytul=NAZWA,
                          meta=meta(NAZWA + " – teksty i akordy", opis, STRONA, jsonld) + "\n" + przekier,
                          klasa="", tresc=spis(piosenki))


def strona_piosenki(p, poprz, nast):
    tytul = f'{p["tytul"]} – {"tekst i akordy" if p["akordy"] else "tekst"}'
    adres = f'{STRONA}{p["slug"]}/'
    rodzaj = "Pastorałka" if p["pastoralka"] else "Kolęda"
    opis = f'{rodzaj} „{p["tytul"]}”'
    if p["poczatek"] and p["poczatek"].lower() != p["tytul"].lower():
        opis += f': „{p["poczatek"]}…”'
    opis += (". Pełny tekst z akordami, transpozycja tonacji, wersja bez akordów."
             if p["akordy"] else ". Pełny tekst.")
    jsonld = {"@context": "https://schema.org", "@type": "MusicComposition", "name": p["tytul"],
              "url": adres, "inLanguage": "pl", "genre": rodzaj,
              "isPartOf": {"@type": "WebSite", "name": NAZWA, "url": STRONA}}
    if p["autor"]:
        jsonld["creditText"] = p["autor"]
    return SZABLON.format(baza="../", tytul=f"{tytul} | Śpiewnik",
                          meta=meta(tytul, opis, adres, jsonld),
                          klasa=' class="w-piosence"', tresc=artykul(p, poprz, nast))


def mapa(piosenki):
    dzis = date.today().isoformat()
    adresy = [STRONA] + [f'{STRONA}{p["slug"]}/' for p in piosenki]
    wpisy = "".join(f"<url><loc>{a}</loc><lastmod>{dzis}</lastmod></url>\n" for a in adresy)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + wpisy + "</urlset>\n")


SPIS = """<section id="spis">
  <p class="pdf">Pobierz PDF:
    <a href="{pobierz}spiewnik_koled.pdf">tekst</a> ·
    <a href="{pobierz}spiewnik_koled_akordy.pdf">z akordami</a> ·
    <a href="{pobierz}spiewnik_koled_telefon.pdf">na telefon</a> ·
    <a href="{pobierz}spiewnik_koled_druk.pdf">do druku</a></p>
  <input id="szukaj" type="search" placeholder="Tytuł albo fragment tekstu…" autocomplete="off" aria-label="Szukaj po tytule albo tekście">
  <p class="kolejnosc"><button id="kolejnosc">od najstarszej</button></p>
  <p id="brak" role="status" hidden>{turon}Nic nie znalazłem. Spróbuj krótszego fragmentu.</p>
  <ol id="lista">
{lista}
  </ol>
  <div class="orszak">{kolednicy}</div>
  <p class="stopka">
    Do druku z akordami: <a href="{pobierz}spiewnik_koled_akordy_druk.pdf">broszura A4</a><br>
    <a href="{repo}">github.com/antonimarek/spiewnik-koled</a>
  </p>
</section>"""


SZABLON = r"""<!DOCTYPE html>
<html lang="pl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{tytul}</title>
{meta}
<link rel="icon" href="{baza}favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="{baza}ikona-180.png">
<link rel="manifest" href="{baza}manifest.webmanifest">
<meta name="theme-color" content="#fbfaf7" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#17181b" media="(prefers-color-scheme: dark)">
<meta name="apple-mobile-web-app-title" content="Śpiewnik">
<meta name="apple-mobile-web-app-capable" content="yes">
<style>
@font-face {{ font-family: "EB Garamond"; font-style: normal; font-weight: 400 800; font-display: swap;
  src: url({baza}fonty/prosta-ext.woff2) format("woff2"); unicode-range: U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304, U+0308, U+0329, U+1D00-1DBF, U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, U+20AD-20C4, U+2113, U+2C60-2C7F, U+A720-A7FF; }}
@font-face {{ font-family: "EB Garamond"; font-style: normal; font-weight: 400 800; font-display: swap;
  src: url({baza}fonty/prosta.woff2) format("woff2"); unicode-range: U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD; }}
@font-face {{ font-family: "EB Garamond"; font-style: italic; font-weight: 400; font-display: swap;
  src: url({baza}fonty/kursywa-ext.woff2) format("woff2"); unicode-range: U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304, U+0308, U+0329, U+1D00-1DBF, U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, U+20AD-20C4, U+2113, U+2C60-2C7F, U+A720-A7FF; }}
@font-face {{ font-family: "EB Garamond"; font-style: italic; font-weight: 400; font-display: swap;
  src: url({baza}fonty/kursywa.woff2) format("woff2"); unicode-range: U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD; }}
:root {{
  --tlo: #fbfaf7; --tekst: #1d1f22; --slaby: #6b6f76; --akcent: #801818;
  --linia: #e4e0d8; --pole: #ffffff; --akord: #801818;
  --rozmiar: 19px;
}}
@media (prefers-color-scheme: dark) {{
  :root {{ --tlo: #17181b; --tekst: #e8e6e1; --slaby: #9a9ea6; --akcent: #e07a6e;
          --linia: #2c2e33; --pole: #202226; --akord: #f0a08f; }}
}}
* {{ box-sizing: border-box; }}
html {{ -webkit-text-size-adjust: 100%; }}
body {{ margin: 0; background: var(--tlo); color: var(--tekst);
  font-family: "EB Garamond", Garamond, Georgia, serif; font-size: var(--rozmiar); line-height: 1.35; }}
main {{ max-width: 40rem; margin: 0 auto; padding: 1.2rem 1rem 3rem; }}
a {{ color: inherit; }}
header {{ text-align: center; padding: 1.5rem 0 1rem; }}
header img {{ width: 64px; height: 64px; }}
@media (prefers-color-scheme: dark) {{ header img {{ filter: invert(.85); }} }}
/* w widoku piosenki bez dużego nagłówka: tekst od razu na ekranie */
body.w-piosence header {{ display: none; }}
body.w-piosence main {{ padding-bottom: calc(5.5rem + env(safe-area-inset-bottom)); }}
h1 {{ font-weight: 400; font-variant: small-caps; letter-spacing: .03em; margin: .6rem 0 0; font-size: 1.9rem; line-height: 1.1; }}
h1 small {{ display: block; font-size: 1.05rem; color: var(--slaby); margin-top: .3rem; }}
#szukaj {{ width: 100%; font: inherit; padding: .55rem .8rem; border: 1px solid var(--linia);
  border-radius: 8px; background: var(--pole); color: var(--tekst); margin: 1rem 0 .5rem; }}
#lista {{ list-style: none; padding: 0; margin: 0; }}
#lista a {{ display: flex; align-items: baseline; gap: .7rem; padding: .45rem .2rem;
  text-decoration: none; border-bottom: 1px solid var(--linia); }}
#lista a:hover {{ background: var(--pole); }}
.ln {{ color: var(--akcent); min-width: 1.6rem; text-align: right; font-size: .85em; }}
.past {{ color: var(--akcent); font-style: italic; font-size: .78em; }}
#lista .past {{ margin-left: auto; padding-left: .5rem; }}
.pdf {{ text-align: center; font-size: .9rem; color: var(--slaby); margin: .3rem 0 0; }}
.pdf a {{ color: var(--akcent); }}
.stopka {{ text-align: center; color: var(--slaby); font-size: .85rem; margin-top: 1rem; }}
/* kolędnicy pod spisem: stoją w miejscu i każdy buja się w swoim rytmie */
.orszak {{ margin-top: 1.5rem; border-bottom: 1px solid var(--linia); }}
.kolednicy {{ display: block; width: 190px; height: 70px; margin: 0 auto -3px; fill: var(--tekst); overflow: visible; }}
.kolednicy .kreska, .kolednicy .noga {{ fill: none; stroke: var(--tekst); stroke-width: 1.5; stroke-linecap: round; }}
.kolednicy .noga {{ stroke-width: 2.4; }}
.kolednicy .akcent {{ fill: var(--akcent); }}
.kolednicy .jasne {{ fill: var(--tlo); }}
.kolednicy .szczeka {{ transform-origin: 56px 38px; }}
.kolednicy .drzewce {{ transform-origin: 171px 58px; }}
@media (prefers-reduced-motion: no-preference) {{
  .kto {{ transform-box: fill-box; transform-origin: 50% 100%; animation: gibanie 1.5s ease-in-out infinite alternate; }}
  .turon {{ animation-duration: 2.1s; }}
  .dziecko {{ animation-duration: 1.1s; animation-delay: -.5s; }}
  .krol {{ animation-duration: 1.9s; animation-delay: -1.2s; }}
  .turon .leb {{ transform-origin: 48px 44px; animation: leb 2.8s ease-in-out infinite alternate; }}
  .drzewce {{ animation: leb 2.3s -.8s ease-in-out infinite alternate; }}
  .szczeka {{ animation: klap 5s 2s infinite; }}
  .sam .szczeka {{ animation-duration: 2.8s; animation-delay: .4s; }}
}}
@keyframes gibanie {{ from {{ transform: rotate(-3.5deg); }} to {{ transform: rotate(3.5deg); }} }}
@keyframes leb {{ from {{ transform: rotate(-4deg); }} to {{ transform: rotate(4deg); }} }}
@keyframes klap {{ 0%, 3%, 6%, 100% {{ transform: none; }} 1.5%, 4.5% {{ transform: rotate(16deg); }} }}
.stopka a {{ color: var(--slaby); }}
.kolejnosc {{ text-align: right; margin: 0; }}
.kolejnosc button {{ font: inherit; font-size: .85rem; color: var(--slaby); background: none; border: 0; padding: .4rem .2rem;
  text-decoration: underline; text-underline-offset: .2em; cursor: pointer; }}
#brak {{ color: var(--slaby); text-align: center; }}
#brak:not([hidden]) ~ .orszak {{ display: none; }}
.kolednicy.sam {{ width: 100px; height: 80px; margin: 1.5rem auto .6rem; }}
.lt small {{ display: block; color: var(--slaby); font-style: italic; font-size: .8em; }}
.kiedy {{ display: none; margin-left: auto; padding-left: .5rem; color: var(--slaby); font-size: .8em; white-space: nowrap; }}
.wg-wieku .kiedy {{ display: inline; }}
.wg-wieku .past {{ display: none; }}
.wstecz {{ display: inline-block; padding: .6rem 1rem .6rem 0; margin: -.6rem 0 0; color: var(--slaby); text-decoration: none; font-size: .9rem; }}
h1.tytul {{ font-weight: 400; font-variant: small-caps; font-size: 1.6rem; line-height: 1.15; margin: .8rem 0 .2rem;
  display: flex; gap: .6rem; align-items: baseline; }}
.hn {{ color: var(--akcent); font-size: .85em; }}
.autor {{ color: var(--slaby); font-size: .8rem; margin: 0; }}
article > .past {{ display: block; }}
/* pasek przy kciuku: rozmiary w px, żeby nie rósł razem z czcionką tekstu */
.pasek {{ position: fixed; left: 0; right: 0; bottom: 0; display: flex; justify-content: center; gap: 5px;
  padding: 7px 8px calc(7px + env(safe-area-inset-bottom)); background: var(--tlo); border-top: 1px solid var(--linia); }}
.pasek button {{ font: inherit; font-size: 16px; line-height: 1.1; min-width: 44px; height: 44px; padding: 0 4px;
  border: 1px solid var(--linia); background: var(--pole); color: var(--tekst); border-radius: 8px; cursor: pointer;
  touch-action: manipulation; }}
#ton {{ width: 66px; border-color: transparent; background: none; color: var(--akord); font-weight: 600; }}
#ton small {{ display: block; font-size: 12px; font-weight: 400; color: var(--slaby); }}
#akordy {{ width: 72px; margin-right: auto; }}
#akordy small {{ display: block; font-size: 12px; color: var(--akcent); }}
#mniejsza:first-child {{ margin-left: auto; }}
@media (min-width: 40rem) {{ #akordy {{ margin-right: 1rem; }} #mniejsza:first-child {{ margin-left: 0; }} }}
@media (max-width: 359px) {{ .pasek {{ gap: 2px; padding-left: 3px; padding-right: 3px; }} #ton {{ width: 56px; }} #akordy {{ width: 64px; }} }}
.kapo {{ color: var(--slaby); font-size: .85rem; margin: .2rem 0 0; min-height: 1.2em; }}
.tekst {{ margin-top: 1rem; max-width: 28rem; }}
.zw, .ref {{ margin: 0 0 1rem; position: relative; }}
.zw {{ padding-left: 1.6rem; }}
.nr {{ position: absolute; left: 0; color: var(--akcent); font-size: .75em; top: .15em; }}
.ref {{ font-style: italic; border-left: 1px solid var(--tekst); padding-left: .7rem; margin-left: .2rem; }}
.zw:has(.a) .nr {{ top: 1.3em; }}
.l {{ min-height: 1.35em; }}
.l.a {{ display: flex; flex-wrap: wrap; align-items: flex-end; }}
.s {{ display: inline-flex; flex-direction: column; white-space: pre-wrap; }}
.c {{ color: var(--akord); font-weight: 600; font-style: normal; font-size: .82em; line-height: 1.2;
  min-height: 1.2em; padding-right: .35em; font-family: "EB Garamond", Georgia, serif; }}
/* kolejne zwrotki: akordy z boku wersu, przygaszone */
.l.b {{ display: flex; align-items: baseline; justify-content: space-between; gap: .8rem; }}
.l.b > :first-child {{ padding-left: 1em; text-indent: -1em; }}
.bok {{ flex: none; white-space: nowrap; }}
.bok .c {{ color: var(--slaby); font-weight: 400; font-size: .72em; padding: 0 0 0 .4em; }}
body.akordy-raz .bok, body.bez-akordow .bok, body.bez-akordow .c, body.bez-akordow .kapo {{ display: none; }}
body.bez-akordow #dol, body.bez-akordow #ton, body.bez-akordow #gora {{ visibility: hidden; }}
.rep {{ color: var(--slaby); font-style: normal; font-size: .85em; margin-left: .4em; }}
.dopisek {{ color: var(--akcent); font-style: italic; font-size: .85rem; margin: .8rem 0 0; max-width: 28rem; }}
.hist {{ margin-top: 1.5rem; max-width: 28rem; font-size: .88rem; color: var(--slaby); }}
.hist summary {{ cursor: pointer; padding: .5rem 0; }}
.hist summary span {{ color: var(--akcent); margin-left: .3em; }}
.hist p {{ margin: .2rem 0 .5rem; }}
.hist .zrodla {{ font-size: .9em; }}
.c[data-c], .hist summary {{ cursor: pointer; -webkit-tap-highlight-color: transparent; }}
#chwyt {{ position: fixed; left: 50%; transform: translateX(-50%); bottom: calc(66px + env(safe-area-inset-bottom));
  display: flex; gap: 14px; padding: 8px 14px; background: var(--pole); border: 1px solid var(--linia); border-radius: 10px;
  box-shadow: 0 3px 14px rgba(0,0,0,.18); }}
#chwyt[hidden] {{ display: none; }}
#chwyt figure {{ margin: 0; text-align: center; font-size: 16px; }}
#chwyt figcaption {{ color: var(--akord); font-weight: 600; }}
#chwyt svg {{ display: block; width: 84px; height: 96px; stroke: var(--tekst); fill: var(--tekst); }}
#chwyt text {{ stroke: none; font-size: 10px; }}
#chwyt .pusta {{ fill: none; }}
.pn {{ display: flex; justify-content: space-between; gap: 1rem; margin-top: 2rem; padding-top: 1rem;
  border-top: 1px solid var(--linia); font-size: .9rem; }}
.pn a {{ text-decoration: none; color: var(--slaby); }}
.pn a:last-child {{ text-align: right; }}
</style>
</head>
<body{klasa}>
<main>
<header>
  <a href="{baza}"><img src="{baza}gwiazda.svg" alt=""></a>
  <h1>Śpiewnik<small>kolęd i pastorałek</small></h1>
</header>
{tresc}
</main>
<script>
(function () {{
  // --- transpozycja w notacji polskiej: H = h-dur, B = b-dur, mała litera = moll
  var NUTY = ['C','C#','D','D#','E','F','F#','G','G#','A','B','H'];
  var POZYCJA = {{C:0, D:2, E:4, F:5, G:7, A:9, B:10, H:11}};
  var NUTA = /(^|[\s\/(])([A-Ha-h])(#?)/g;
  function przesun(akord, o) {{
    return akord.replace(NUTA, function (_, przed, litera, krzyzyk) {{
      var moll = litera === litera.toLowerCase();
      var i = (POZYCJA[litera.toUpperCase()] + (krzyzyk ? 1 : 0) + o) % 12;
      if (i < 0) i += 12;
      var n = NUTY[i];
      return przed + (moll ? n.toLowerCase() : n);
    }});
  }}
  function nazwaTonacji(akord) {{
    var m = /^[(]?([A-Ha-h]#?)/.exec(akord);
    if (!m) return '';
    var t = m[1], moll = t[0] === t[0].toLowerCase();
    return (moll ? t.toLowerCase() : t) + (moll ? '-moll' : '-dur');
  }}
  function zapis(id) {{ try {{ return parseInt(localStorage.getItem('tr:' + id), 10) || 0; }} catch (e) {{ return 0; }} }}
  function zapisz(id, o) {{ try {{ o ? localStorage.setItem('tr:' + id, o) : localStorage.removeItem('tr:' + id); }} catch (e) {{}} }}

  function el(id) {{ return document.getElementById(id); }}
  var art = document.querySelector('article.piosenka');
  var polton = 0;
  function ustaw(o) {{
    polton = o = ((o % 12) + 18) % 12 - 6;      // zakres -6..+5
    var akordy = art.querySelectorAll('.c[data-c]');
    akordy.forEach(function (e) {{ e.textContent = przesun(e.dataset.c, o); }});
    var pierwszy = akordy[0].dataset.c;
    var oryg = nazwaTonacji(pierwszy), teraz = nazwaTonacji(przesun(pierwszy, o));
    el('ton').innerHTML = teraz + (o ? '<small>' + (o > 0 ? '+' : '−') + Math.abs(o) + ' ↺</small>' : '');
    var kapo = art.querySelector('.kapo');
    if (o < 0) kapo.textContent = 'Z kapodastrem na ' + (-o) + '. progu zagrasz w oryginalnej tonacji (' + oryg + ').';
    else if (o > 0) kapo.textContent = 'Albo: chwyty z oryginału (' + oryg + ') i kapodaster na ' + o + '. progu.';
    else kapo.textContent = '';
    zapisz(art.id, o);
  }}
  if (el('ton')) {{
    el('dol').onclick = function () {{ ustaw(polton - 1); }};
    el('gora').onclick = function () {{ ustaw(polton + 1); }};
    el('ton').onclick = function () {{ ustaw(0); }};
    ustaw(zapis(art.id));
  }}

  // --- wyszukiwanie bez polskich znaków
  function bezOgonkow(s) {{ return s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/ł/g, 'l'); }}
  var szukaj = document.getElementById('szukaj');
  function prosto(s) {{ return bezOgonkow(s).replace(/[^a-z0-9]+/g, ' ').trim(); }}
  if (szukaj) {{
    var lista = el('lista');
    var pozycje = [].map.call(lista.children, function (li) {{
      var a = li.firstChild, wersy = a.dataset.tekst.split('|');
      var proste = wersy.map(prosto), tytul = li.querySelector('.lt');
      return {{li: li, lt: tytul, nazwa: tytul.textContent, tytul: prosto(tytul.textContent),
              wersy: wersy, proste: proste, tekst: proste.join(' ')}};
    }});
    var filtruj = function () {{
      var q = prosto(szukaj.value), ile = 0;
      pozycje.forEach(function (p) {{
        var wTytule = p.tytul.indexOf(q) >= 0, gdzie = p.tekst.indexOf(q);
        var jest = !q || wTytule || (q.length > 2 && gdzie >= 0);
        p.li.hidden = !jest;
        if (jest) ile++;
        p.lt.textContent = p.nazwa;
        if (q && jest && !wTytule) {{               // pokaż wers, w którym zaczyna się fragment
          for (var i = 0, n = 0; n + p.proste[i].length < gdzie; i++) n += p.proste[i].length + 1;
          p.lt.appendChild(document.createElement('small')).textContent = p.wersy[i];
        }}
      }});
      el('brak').hidden = ile > 0;
    }};
    szukaj.addEventListener('input', filtruj);
    if (szukaj.value) filtruj();                 // po powrocie przeglądarka pamięta wpisany tekst
    el('kolejnosc').onclick = function () {{
      var wiek = lista.classList.toggle('wg-wieku');
      this.textContent = wiek ? 'alfabetycznie' : 'od najstarszej';
      pozycje.slice().sort(function (a, b) {{ return wiek ? a.li.dataset.rok - b.li.dataset.rok : 0; }})
        .forEach(function (p) {{ lista.appendChild(p.li); }});
    }};
  }}

  // --- przesunięcie palcem: następna / poprzednia kolęda
  if (art) {{
    var start = null;
    document.addEventListener('touchstart', function (e) {{
      var t = e.touches[0];
      // brzeg ekranu zostaje dla gestu „wstecz” telefonu, pasek dla przycisków
      start = e.touches.length === 1 && t.clientX > 30 && t.clientX < innerWidth - 30 && !e.target.closest('.pasek')
        ? {{x: t.clientX, y: t.clientY, kiedy: Date.now()}} : null;
    }}, {{passive: true}});
    document.addEventListener('touchcancel', function () {{ start = null; }});
    document.addEventListener('touchend', function (e) {{
      if (!start || e.touches.length) return;
      var t = e.changedTouches[0], dx = t.clientX - start.x, dy = t.clientY - start.y, czas = Date.now() - start.kiedy;
      start = null;
      if (Math.abs(dx) < 70 || Math.abs(dx) < 2 * Math.abs(dy) || czas > 700 || String(getSelection())) return;
      if (window.visualViewport && visualViewport.scale > 1.05) return;
      var cel = art.querySelector('.pn').children[dx < 0 ? 1 : 0];
      if (cel.href) location.replace(cel.href);     // „wstecz” wraca od razu do spisu
    }});
  }}

  // --- chwyt gitarowy po dotknięciu akordu. Struny od E do e1, -1 = nie grać
  var OTWARTE = {{'C': [-1,3,2,0,1,0], 'C7': [-1,3,2,3,1,0], 'Csus2': [-1,3,0,0,1,3], 'D': [-1,-1,0,2,3,2], 'd': [-1,-1,0,2,3,1],
    'D7': [-1,-1,0,2,1,2], 'Dsus2': [-1,-1,0,2,3,0], 'Dsus4': [-1,-1,0,2,3,3], 'Esus2': [0,2,4,4,0,0],
    'G': [3,2,0,0,0,3], 'G7': [3,2,0,0,0,1], 'H7': [-1,2,1,2,0,2]}};
  var NA_E = {{'': [0,2,2,1,0,0], 'm': [0,2,2,0,0,0], '7': [0,2,0,1,0,0], 'm7': [0,2,0,0,0,0], 'sus4': [0,2,2,2,0,0], 'sus7': [0,2,0,2,0,0]}};
  var NA_A = {{'': [-1,0,2,2,2,0], 'm': [-1,0,2,2,1,0], '7': [-1,0,2,0,2,0], 'm7': [-1,0,2,0,1,0], 'sus2': [-1,0,2,2,0,0], 'sus4': [-1,0,2,2,3,0], 'sus7': [-1,0,2,0,3,0]}};
  function chwyt(litera, krzyzyk, rodzaj) {{
    if (rodzaj === 'sus') rodzaj = 'sus4';
    var dur = litera.toUpperCase(), moll = litera !== dur && rodzaj.indexOf('sus') < 0;
    var gotowy = OTWARTE[(moll ? litera : dur) + krzyzyk + rodzaj];
    if (gotowy) return gotowy;
    var n = POZYCJA[dur] + (krzyzyk ? 1 : 0), k = (moll ? 'm' : '') + rodzaj;
    var e = (n + 8) % 12, a = (n + 3) % 12;          // próg prymy na strunie E i A
    var naE = NA_E[k] && (e <= a || !NA_A[k]);
    return (naE ? NA_E : NA_A)[k].map(function (p) {{ return p < 0 ? p : p + (naE ? e : a); }});
  }}
  function rysunek(progi) {{
    var grane = progi.filter(function (p) {{ return p > 0; }});
    var od = Math.max.apply(null, grane) <= 4 ? 1 : Math.min.apply(null, grane), s = '';
    for (var i = 0; i < 6; i++) s += '<path d="M' + (17 + i * 11) + ' 16v72"/>';
    for (i = 0; i < 5; i++) s += '<path d="M17 ' + (16 + i * 18) + 'h55"' + (i === 0 && od === 1 ? ' stroke-width="3"' : '') + '/>';
    if (od > 1) s += '<text x="1" y="29">' + od + '</text>';
    progi.forEach(function (p, i) {{
      var x = 17 + i * 11;
      if (p < 0) s += '<path d="M' + (x - 3) + ' 5l6 6m0 -6l-6 6"/>';
      else if (p === 0) s += '<circle class="pusta" cx="' + x + '" cy="8" r="3"/>';
      else s += '<circle cx="' + x + '" cy="' + (25 + (p - od) * 18) + '" r="4"/>';
    }});
    return '<svg viewBox="0 0 84 96" aria-hidden="true">' + s + '</svg>';
  }}
  if (el('chwyt')) document.addEventListener('click', function (e) {{
    var c = e.target.closest('.c[data-c]'), okno = el('chwyt'), nazwa = c ? c.textContent : '';
    if (!c || (!okno.hidden && okno.dataset.nazwa === nazwa)) {{ okno.hidden = true; return; }}
    var h = '';
    nazwa.replace(/([A-Ha-h])(#?)(sus[247]?|m?7)?/g, function (cale, l, k, r) {{
      h += '<figure><figcaption>' + cale + '</figcaption>' + rysunek(chwyt(l, k, r || '')) + '</figure>';
    }});
    okno.innerHTML = h; okno.dataset.nazwa = nazwa; okno.hidden = false;
  }});

  // --- akordy: wszędzie / tylko w 1. zwrotce / wcale (zapamiętywane)
  var TRYBY = {{'1': 'wszędzie', 'raz': '1. zwrotka', '0': 'ukryte'}}, KOLEJNY = {{'1': 'raz', 'raz': '0', '0': '1'}};
  var tryb = '1';
  function akordy(t) {{
    tryb = TRYBY[t] ? t : '1';
    document.body.classList.toggle('bez-akordow', tryb === '0');
    document.body.classList.toggle('akordy-raz', tryb === 'raz');
    el('akordy').innerHTML = 'akordy<small>' + TRYBY[tryb] + '</small>';
    try {{ localStorage.setItem('akordy', tryb); }} catch (e) {{}}
  }}
  if (el('akordy')) {{
    try {{ tryb = localStorage.getItem('akordy'); }} catch (e) {{}}
    akordy(tryb);
    el('akordy').onclick = function () {{ akordy(KOLEJNY[tryb]); }};
  }}

  // --- wielkość czcionki (zapamiętywana)
  var rozmiar = 19;
  try {{ rozmiar = parseInt(localStorage.getItem('rozmiar'), 10) || 19; }} catch (e) {{}}
  function czcionka(r) {{
    rozmiar = Math.max(14, Math.min(30, r));
    document.documentElement.style.setProperty('--rozmiar', rozmiar + 'px');
    try {{ localStorage.setItem('rozmiar', rozmiar); }} catch (e) {{}}
  }}
  czcionka(rozmiar);
  if (art) {{
    el('mniejsza').onclick = function () {{ czcionka(rozmiar - 2); }};
    el('wieksza').onclick = function () {{ czcionka(rozmiar + 2); }};
  }}

  // --- ekran nie gaśnie przy otwartej piosence; po 20 min bez dotknięcia już może
  if (art && 'wakeLock' in navigator) {{
    var blokada = null, prosba = false, zegar;
    var czuwaj = function () {{
      clearTimeout(zegar);
      zegar = setTimeout(function () {{ if (blokada) blokada.release(); }}, 20 * 60 * 1000);
      if (blokada || prosba || document.visibilityState !== 'visible') return;
      prosba = true;
      navigator.wakeLock.request('screen').then(function (b) {{
        blokada = b; prosba = false;
        b.addEventListener('release', function () {{ blokada = null; }});
      }}, function () {{ prosba = false; }});      // np. tryb oszczędzania baterii
    }};
    document.addEventListener('visibilitychange', czuwaj);
    ['click', 'scroll'].forEach(function (z) {{ window.addEventListener(z, czuwaj, {{passive: true}}); }});
    czuwaj();
  }}

  // --- działanie bez internetu
  if ('serviceWorker' in navigator) navigator.serviceWorker.register('{baza}sw.js').catch(function () {{}});
}})();
</script>
</body>
</html>
"""

# Po pierwszym wejściu cała strona jest w pamięci telefonu. Nazwa pamięci zależy od
# treści plików, więc po zmianie na stronie przeglądarka pobiera nowy komplet.
SW = """const PAMIEC = "spiewnik-@WERSJA@";
const PLIKI = @PLIKI@;
self.addEventListener("install", e => {
  e.waitUntil(caches.open(PAMIEC)
    .then(p => p.addAll(PLIKI.map(u => new Request(u, {cache: "reload"}))))
    .then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys()
    .then(n => Promise.all(n.filter(x => x.startsWith("spiewnik-") && x !== PAMIEC).map(x => caches.delete(x))))
    .then(() => self.clients.claim()));
});
self.addEventListener("fetch", e => {
  if (e.request.method !== "GET" || new URL(e.request.url).origin !== location.origin) return;
  e.respondWith(caches.open(PAMIEC).then(async p => {
    const jest = await p.match(e.request, {ignoreSearch: true});
    if (jest) return jest;
    try { return await fetch(e.request); }
    catch (b) { if (e.request.mode === "navigate") return p.match("./"); throw b; }
  }));
});
"""


def service_worker():
    pliki = sorted(p for p in WYJSCIE.rglob("*") if p.is_file()
                   and p.name not in {".nojekyll", "sitemap.xml", "OFL.txt"})
    skrot = hashlib.sha256()
    adresy = []
    for p in pliki:
        adres = p.relative_to(WYJSCIE).as_posix()
        skrot.update(adres.encode() + p.read_bytes())
        adresy.append(re.sub(r"index\.html$", "", adres) or "./")
    skrot.update(SW.encode())
    return SW.replace("@WERSJA@", skrot.hexdigest()[:12]).replace("@PLIKI@", json.dumps(adresy))


if __name__ == "__main__":
    piosenki = [piosenka(p, i) for i, p in enumerate(wczytaj_liste(), 1)]
    if WYJSCIE.exists():
        shutil.rmtree(WYJSCIE)
    WYJSCIE.mkdir()
    (WYJSCIE / "index.html").write_text(strona_glowna(piosenki), encoding="utf-8")
    for i, p in enumerate(piosenki):
        poprz = piosenki[i - 1] if i > 0 else None
        nast = piosenki[i + 1] if i + 1 < len(piosenki) else None
        (WYJSCIE / p["slug"]).mkdir()
        (WYJSCIE / p["slug"] / "index.html").write_text(strona_piosenki(p, poprz, nast), encoding="utf-8")
    (WYJSCIE / "sitemap.xml").write_text(mapa(piosenki), encoding="utf-8")
    shutil.copy("cover/gwiazda.svg", WYJSCIE / "gwiazda.svg")
    shutil.copytree("web", WYJSCIE, dirs_exist_ok=True)     # ikonki, manifest, fonty
    (WYJSCIE / ".nojekyll").write_text("")
    (WYJSCIE / "sw.js").write_text(service_worker(), encoding="utf-8")   # na końcu: spisuje wszystkie pliki
    print(f"Zapisano {WYJSCIE}/: spis + {len(piosenki)} stron piosenek + sitemap.xml")
