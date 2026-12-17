# Śpiewnik polskich kolęd i pastorałek

Najnowsza wersja w formacie PDF:

- [śpiewnik (sam tekst)](https://github.com/antonimarek/spiewnik-koled/releases/latest/download/spiewnik_koled.pdf)
- [śpiewnik z akordami](https://github.com/antonimarek/spiewnik-koled/releases/latest/download/spiewnik_koled_akordy.pdf)

Do druku w domu (A4, druk dwustronny z obracaniem wzdłuż krótszej krawędzi, potem złożyć na pół i zszyć):

- [broszura (sam tekst)](https://github.com/antonimarek/spiewnik-koled/releases/latest/download/spiewnik_koled_druk.pdf)
- [broszura z akordami](https://github.com/antonimarek/spiewnik-koled/releases/latest/download/spiewnik_koled_akordy_druk.pdf)

## Budowanie

PDF-y buduje automatycznie GitHub Actions przy każdym pushu na `main` (do pobrania jako artefakt). Nowe wydanie powstaje po wypchnięciu tagu, np.:

```bash
git tag v1.1.0 && git push origin v1.1.0
```

Lokalnie (LuaLaTeX):

```bash
latexmk -lualatex spiewnik_koled.tex
latexmk -lualatex spiewnik_koled_akordy.tex
latexmk -lualatex spiewnik_koled_druk.tex spiewnik_koled_akordy_druk.tex
```
