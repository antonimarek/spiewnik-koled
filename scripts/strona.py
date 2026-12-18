#!/usr/bin/env python3
"""Generuje stronę internetową śpiewnika (GitHub Pages) z plików Teksty/*.tex.

Wynik: _site/index.html (spis), _site/<kolęda>/index.html (osobna strona każdej
piosenki, żeby wyszukiwarki widziały je pod własnym adresem), sitemap.xml, ikonki.
Kolejność i numeracja piosenek jak w spiewnik_koled.tex, więc zgadzają się z PDF-ami.

Obsługiwany podzbiór pakietu songs (pilnuje go scripts/sprawdz.py):
  \\beginsong{Tytuł}[by={...}, pastoralka] ... \\endsong
  \\beginverse ... \\endverse, \\beginchorus ... \\endchorus
  \\[akord], \\echo{...}, \\rep{n}; \\chordson, \\chordsoff i \\vspace są pomijane.

Uruchomienie z katalogu głównego repozytorium:  python3 scripts/strona.py
"""
import html
import json
import re
import shutil
from datetime import date
from pathlib import Path

GLOWNY = Path("spiewnik_koled.tex")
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


def linia_html(linia):
    """Jedna linia tekstu z akordami -> HTML (segmenty akord + tekst)."""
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
    bloki = []
    nr_zwrotki = 0
    for b in re.finditer(r"\\begin(verse|chorus)(.*?)\\end\1", tekst, re.S):
        rodzaj, tresc = b.group(1), b.group(2)
        linie = [l for l in tresc.splitlines() if l.strip()]
        wnetrze = "".join(linia_html(l) for l in linie)
        if rodzaj == "verse":
            nr_zwrotki += 1
            bloki.append(f'<div class="zw"><span class="nr">{nr_zwrotki}.</span>{wnetrze}</div>')
        else:
            bloki.append(f'<div class="ref">{wnetrze}</div>')
    pierwszy = re.search(r"\\\[([^\]]*)\]", tekst)
    pierwsza_linia = ""
    for l in re.sub(r"\\\[[^\]]*\]", "", tekst).splitlines():
        l = re.sub(r"\\(rep|echo)\{([^}]*)\}", lambda m: "" if m.group(1) == "rep" else m.group(2), l).strip()
        if l and not l.startswith("\\"):
            pierwsza_linia = l.rstrip(" ,;:.!")
            break
    return {
        "nr": numer,
        "tytul": tytul,
        "autor": opcje.get("by", ""),
        "pastoralka": bool(opcje.get("pastoralka")),
        "akordy": bool(pierwszy),
        "html": "".join(bloki),
        "id": plik.stem.lower(),
        "slug": plik.stem.lower().replace("_", "-"),
        "poczatek": pierwsza_linia,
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
    narzedzia = ""
    if p["akordy"]:
        narzedzia = (
            '<div class="tr" aria-label="Transpozycja">'
            '<button class="dol" aria-label="O pół tonu niżej">−</button>'
            '<span class="ton"></span>'
            '<button class="gora" aria-label="O pół tonu wyżej">+</button>'
            '<button class="zero">oryginał</button>'
            '</div><p class="kapo"></p>')
    return (
        f'<article id="p-{p["id"]}" class="piosenka">'
        f'<a class="wstecz" href="../">← spis</a>'
        f'<h1 class="tytul"><span class="hn">{p["nr"]}</span>{html.escape(p["tytul"])}</h1>'
        f'{autor}{znacznik}{narzedzia}<div class="tekst">{p["html"]}</div>{nawig}</article>')


def spis(piosenki):
    lista = []
    for p in piosenki:
        znacznik = '<span class="past">pastorałka</span>' if p["pastoralka"] else ""
        lista.append(
            f'<li><a href="{p["slug"]}/" data-szukaj="{html.escape(p["tytul"].lower())}">'
            f'<span class="ln">{p["nr"]}</span><span class="lt">{html.escape(p["tytul"])}</span>{znacznik}</a></li>')
    return SPIS.format(lista="\n".join(lista), pobierz=POBIERZ, repo=REPO)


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
  <input id="szukaj" type="search" placeholder="Szukaj kolędy…" autocomplete="off" aria-label="Szukaj kolędy">
  <ol id="lista">
{lista}
  </ol>
  <p class="stopka">
    Do druku z akordami: <a href="{pobierz}spiewnik_koled_akordy_druk.pdf">broszura A4</a><br>
    <a href="{repo}">github.com/antonimarek/spiewnik-koled</a>
  </p>
</section>"""


SZABLON = r"""<!DOCTYPE html>
<html lang="pl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{tytul}</title>
{meta}
<link rel="icon" href="{baza}favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="{baza}ikona-180.png">
<link rel="manifest" href="{baza}manifest.webmanifest">
<meta name="theme-color" content="#fbfaf7" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#17181b" media="(prefers-color-scheme: dark)">
<meta name="apple-mobile-web-app-title" content="Śpiewnik">
<meta name="apple-mobile-web-app-capable" content="yes">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=EB+Garamond:ital,wght@0,400;0,600;1,400&display=swap" rel="stylesheet">
<style>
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
body.w-piosence .ustawienia {{ justify-content: flex-end; margin: 0; }}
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
.stopka {{ text-align: center; color: var(--slaby); font-size: .85rem; margin-top: 2rem; }}
.stopka a {{ color: var(--slaby); }}
.wstecz {{ color: var(--slaby); text-decoration: none; font-size: .9rem; }}
h1.tytul {{ font-weight: 400; font-variant: small-caps; font-size: 1.6rem; line-height: 1.15; margin: .8rem 0 .2rem;
  display: flex; gap: .6rem; align-items: baseline; }}
.hn {{ color: var(--akcent); font-size: .85em; }}
.autor {{ color: var(--slaby); font-size: .8rem; margin: 0; }}
article > .past {{ display: block; }}
.tr {{ display: flex; align-items: center; gap: .4rem; margin: .9rem 0 .2rem; flex-wrap: wrap; }}
.tr button {{ font: inherit; font-size: .95rem; min-width: 2.4rem; height: 2.2rem; border: 1px solid var(--linia);
  background: var(--pole); color: var(--tekst); border-radius: 6px; cursor: pointer; }}
.tr .zero {{ padding: 0 .7rem; color: var(--slaby); }}
.tr .zero[disabled] {{ opacity: .4; cursor: default; }}
.ton {{ min-width: 7.5rem; text-align: center; font-size: .95rem; }}
.ton b {{ color: var(--akord); }}
.kapo {{ color: var(--slaby); font-size: .85rem; margin: .2rem 0 0; min-height: 1.2em; }}
.tekst {{ margin-top: 1rem; }}
.zw, .ref {{ margin: 0 0 1rem; position: relative; }}
.zw {{ padding-left: 1.6rem; }}
.nr {{ position: absolute; left: 0; color: var(--akcent); font-size: .75em; top: .15em; }}
.ref {{ font-style: italic; border-left: 1px solid var(--tekst); padding-left: .7rem; margin-left: .2rem; }}
.zw:has(.a) .nr {{ top: 1.3em; }}
.l {{ min-height: 1.35em; }}
.l.a {{ display: flex; flex-wrap: wrap; align-items: flex-end; }}
.s {{ display: inline-flex; flex-direction: column; white-space: pre; }}
.c {{ color: var(--akord); font-weight: 600; font-style: normal; font-size: .82em; line-height: 1.2;
  min-height: 1.2em; padding-right: .35em; font-family: "EB Garamond", Georgia, serif; }}
body.bez-akordow .c {{ display: none; }}
body.bez-akordow .tr, body.bez-akordow .kapo {{ display: none; }}
.rep {{ color: var(--slaby); font-style: normal; font-size: .85em; margin-left: .4em; }}
.pn {{ display: flex; justify-content: space-between; gap: 1rem; margin-top: 2rem; padding-top: 1rem;
  border-top: 1px solid var(--linia); font-size: .9rem; }}
.pn a {{ text-decoration: none; color: var(--slaby); }}
.pn a:last-child {{ text-align: right; }}
.ustawienia {{ display: flex; justify-content: center; gap: .5rem; margin: .5rem 0; flex-wrap: wrap; }}
.ustawienia button {{ font: inherit; font-size: .85rem; padding: .3rem .7rem; border: 1px solid var(--linia);
  background: var(--pole); color: var(--slaby); border-radius: 999px; cursor: pointer; }}
.ustawienia button[aria-pressed="true"] {{ color: var(--akcent); border-color: var(--akcent); }}
</style>
</head>
<body{klasa}>
<main>
<header>
  <a href="{baza}"><img src="{baza}gwiazda.svg" alt=""></a>
  <h1>Śpiewnik<small>kolęd i pastorałek</small></h1>
</header>
<div class="ustawienia">
  <button id="przelacz-akordy" aria-pressed="true">akordy</button>
  <button id="mniejsza" aria-label="Mniejsza czcionka">A−</button>
  <button id="wieksza" aria-label="Większa czcionka">A+</button>
</div>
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

  function ustaw(art, o) {{
    o = ((o % 12) + 18) % 12 - 6;      // zakres -6..+5
    art.dataset.o = o;
    var akordy = art.querySelectorAll('.c[data-c]');
    akordy.forEach(function (el) {{ el.textContent = przesun(el.dataset.c, o); }});
    var ton = art.querySelector('.ton');
    if (ton && akordy.length) {{
      var pierwszy = akordy[0].dataset.c;
      var oryg = nazwaTonacji(pierwszy), teraz = nazwaTonacji(przesun(pierwszy, o));
      ton.innerHTML = o === 0 ? '<b>' + oryg + '</b>'
        : '<b>' + teraz + '</b> <small>(' + (o > 0 ? '+' : '−') + Math.abs(o) + ')</small>';
      art.querySelector('.zero').disabled = o === 0;
      var kapo = art.querySelector('.kapo');
      if (o < 0) kapo.textContent = 'Z kapodastrem na ' + (-o) + '. progu zagrasz w oryginalnej tonacji (' + oryg + ').';
      else if (o > 0) kapo.textContent = 'Albo: chwyty z oryginału (' + oryg + ') i kapodaster na ' + o + '. progu.';
      else kapo.textContent = '';
    }}
    zapisz(art.id, o);
  }}

  document.querySelectorAll('article.piosenka').forEach(function (art) {{
    if (!art.querySelector('.tr')) return;
    art.querySelector('.dol').onclick = function () {{ ustaw(art, +art.dataset.o - 1); }};
    art.querySelector('.gora').onclick = function () {{ ustaw(art, +art.dataset.o + 1); }};
    art.querySelector('.zero').onclick = function () {{ ustaw(art, 0); }};
    ustaw(art, zapis(art.id));
  }});

  // --- wyszukiwanie bez polskich znaków
  function bezOgonkow(s) {{ return s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/ł/g, 'l'); }}
  var szukaj = document.getElementById('szukaj');
  if (szukaj) szukaj.addEventListener('input', function () {{
    var q = bezOgonkow(szukaj.value.trim());
    document.querySelectorAll('#lista a').forEach(function (a) {{
      a.parentNode.hidden = q && bezOgonkow(a.dataset.szukaj).indexOf(q) < 0;
    }});
  }});

  // --- ustawienia: akordy, wielkość czcionki (zapamiętywane)
  var przycisk = document.getElementById('przelacz-akordy');
  function akordy(wl) {{
    document.body.classList.toggle('bez-akordow', !wl);
    przycisk.setAttribute('aria-pressed', wl);
    try {{ localStorage.setItem('akordy', wl ? '1' : '0'); }} catch (e) {{}}
  }}
  przycisk.onclick = function () {{ akordy(document.body.classList.contains('bez-akordow')); }};
  try {{ akordy(localStorage.getItem('akordy') !== '0'); }} catch (e) {{ akordy(true); }}
  var rozmiar = 19;
  try {{ rozmiar = parseInt(localStorage.getItem('rozmiar'), 10) || 19; }} catch (e) {{}}
  function czcionka(r) {{
    rozmiar = Math.max(14, Math.min(30, r));
    document.documentElement.style.setProperty('--rozmiar', rozmiar + 'px');
    try {{ localStorage.setItem('rozmiar', rozmiar); }} catch (e) {{}}
  }}
  document.getElementById('mniejsza').onclick = function () {{ czcionka(rozmiar - 2); }};
  document.getElementById('wieksza').onclick = function () {{ czcionka(rozmiar + 2); }};
  czcionka(rozmiar);
}})();
</script>
</body>
</html>
"""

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
    for plik in Path("web").iterdir():          # ikonki, favicon, manifest
        shutil.copy(plik, WYJSCIE / plik.name)
    (WYJSCIE / ".nojekyll").write_text("")
    print(f"Zapisano {WYJSCIE}/: spis + {len(piosenki)} stron piosenek + sitemap.xml")
