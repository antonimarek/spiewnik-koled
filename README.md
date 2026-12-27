# Śpiewnik polskich kolęd i pastorałek

32 kolędy i pastorałki w porządku alfabetycznym, w wersji z samym tekstem i z akordami, do czytania na ekranie, na telefonie albo do wydrukowania w domu jako broszura A5.

![Podgląd stron śpiewnika: okładka, spis treści, strona z akordami i wersja na telefon](docs/podglad.png)

## Strona internetowa

**[antonimarek.github.io/spiewnik-koled](https://antonimarek.github.io/spiewnik-koled/)**: wszystkie kolędy w przeglądarce, z wyszukiwarką (po tytule i po tekście) i **transpozycją akordów** (przyciski − / +, z podpowiedzią kapodastra). W kolejnych zwrotkach akordy są przygaszone z boku wersu; można je pokazać wszędzie, tylko w 1. zwrotce albo wcale. Ustawienia zapamiętują się w przeglądarce; tryb ciemny według ustawień telefonu. Przy otwartej piosence ekran nie gaśnie, a po pierwszym wejściu strona działa też bez internetu. Przesunięcie palcem w bok przechodzi do następnej lub poprzedniej kolędy, a dotknięcie akordu pokazuje chwyt. Pod każdą kolędą jest krótka notka o jej pochodzeniu, a spis można ułożyć od najstarszej.

Stronę można dodać do ekranu głównego telefonu i otwierać jak aplikację: na iPhonie w Safari **Udostępnij → Do ekranu początkowego**, na Androidzie w Chrome **⋮ → Dodaj do ekranu głównego**. Kod QR na tylnej okładce PDF-ów prowadzi na stronę.

Strona generuje się automatycznie z tych samych plików co PDF-y (`scripts/strona.py`; ikonki i manifest w `web/`) przy każdym pushu na `main`. Lokalnie: `python3 scripts/strona.py`, wynik w `_site/index.html`.

## Pobierz

Najnowsza wersja w formacie PDF:

- [śpiewnik (sam tekst)](https://github.com/antonimarek/spiewnik-koled/releases/latest/download/spiewnik_koled.pdf)
- [śpiewnik z akordami](https://github.com/antonimarek/spiewnik-koled/releases/latest/download/spiewnik_koled_akordy.pdf)
- [na telefon](https://github.com/antonimarek/spiewnik-koled/releases/latest/download/spiewnik_koled_telefon.pdf): większa czcionka, każda piosenka na osobnej stronie, klikalny spis treści

Do druku w domu (A4, druk dwustronny z obracaniem wzdłuż krótszej krawędzi, potem złożyć na pół i zszyć):

- [broszura (sam tekst)](https://github.com/antonimarek/spiewnik-koled/releases/latest/download/spiewnik_koled_druk.pdf)
- [broszura z akordami](https://github.com/antonimarek/spiewnik-koled/releases/latest/download/spiewnik_koled_akordy_druk.pdf)

## Jak dodać kolędę

1. Utwórz plik w katalogu `Teksty/`, np. `Teksty/Nowa_koleda.tex` (nazwa bez polskich znaków i spacji). Szablon:

   ```latex
   \beginsong{Tytuł kolędy}
   \beginverse
   \chordson
   \[D]Pierwsza linia \[A]pierwszej zwrotki,
   \[G]druga linia z \[D]akordami.
   \endverse
   \beginchorus
   Refren (jeśli jest).
   \endchorus
   \beginverse
   Druga zwrotka,
   już bez akordów.
   \endverse
   \endsong
   ```

2. Dopisz `\input{Teksty/Nowa_koleda.tex}` w `spiewnik_koled.tex`, **w kolejności alfabetycznej tytułów**. Numeracja i spis treści ułożą się same.
3. Pastorałkę oznacz kluczem w nagłówku: `\beginsong{Tytuł}[pastoralka]`. Autorów podaje się tak: `\beginsong{Tytuł}[by={Imię Nazwisko}]` (oba klucze można łączyć przecinkiem).
4. Dodaj w `historia.toml` wpis o pochodzeniu: rok, opis i źródła (opis pól jest na początku pliku).

**Akordy**
- Zapis polski: dur wielką literą (`D`), moll małą (`e`), `H` to h-dur, `B` to b-dur; krzyżyk przez `#` (`f#`, `c#`).
- Akord stawia się przed sylabą, nad którą ma się pojawić: `\[A]Bóg się \[D]rodzi`.
- Kilka akordów nad jedną sylabą rozdziela się spacją: `\[G D G]`, nie `\[GDG]`.
- Akordy wpisuje się zwykle tylko w pierwszej zwrotce, po `\chordson`. W wersji bez akordów są pomijane automatycznie.
- Jeśli część wersów zwrotki nie ma akordów, bo powtarza melodię, wpisz na początku pliku, z którego wersu je brać: `% akordy zwrotki: 1 2 1 2` znaczy, że 3. wers gra się jak 1., a 4. jak 2. Tak samo `% akordy refrenu: ...`. Strona pokazuje według tego akordy w kolejnych zwrotkach.
- Krótką uwagę pod piosenką (np. inny wariant wersu) wpisuje się po ostatniej zwrotce: `\dopisek{Zamiast … śpiewa się też: …}`.

Przed wysłaniem zmian warto uruchomić kontrolę plików (to samo sprawdza CI przy każdym PR): końce linii, sklejone akordy, czy piosenka jest dopisana i czy kolejność jest alfabetyczna.

```bash
python3 scripts/sprawdz.py
```

## Budowanie

PDF-y buduje automatycznie GitHub Actions przy każdym pushu na `main` (do pobrania jako artefakt). Nowe wydanie powstaje po wypchnięciu tagu, np.:

```bash
git tag v1.3.0 && git push origin v1.3.0
```

Lokalnie (LuaLaTeX):

```bash
latexmk -lualatex spiewnik_koled.tex
latexmk -lualatex spiewnik_koled_akordy.tex
latexmk -lualatex spiewnik_koled_telefon.tex
latexmk -lualatex spiewnik_koled_druk.tex spiewnik_koled_akordy_druk.tex
```

Podgląd stron w README (`docs/podglad.png`) odświeża się po zbudowaniu PDF-ów (wymaga `pdftoppm` i Pillow):

```bash
python3 scripts/podglad.py
```
