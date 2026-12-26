# Pärlmönsterskaparen

GPT som gör mönster för Hama Midi-pärlor: ange ålder, beskriv ett motiv eller ladda upp ett foto, få en PDF i skala 1:1 med färglista och rekommenderad platta.

## Kör generatorn

```
pip install -r requirements.txt
python scripts/make_pattern.py --age 8 --title "Hunden" --image foto.jpg --remove-background
```

## Utveckla

```
python -m pytest -q tests
python scripts/build_distributions.py --project-root . --version 0.1.0-dev
python scripts/validate_distributions.py --project-root .
```

Instruktionen finns i `src/instructions/system.md`. Planen finns i `docs/development-plan.md` och läget i `project-status.yaml`.
Färgdata och licens: `docs/third-party-licenses.md`.

## Begränsningar per plattform

- Claude Projects-paketet innehåller bara instruktionen; ladda upp `scripts/make_pattern.py` och `scripts/hama_palette.py` själv om projektet kan köra kod.
- Övriga paket innehåller skripten, men kräver att värdmiljön kan köra Python med Pillow och reportlab. Detta är inte testat i någon värdmiljö ännu.

## Release

Publicera en GitHub Release med tagg `vX.Y.Z` (från en commit som innehåller workflow-filerna). `release.yml` bygger då alla distributioner och bifogar dem till releasen.
