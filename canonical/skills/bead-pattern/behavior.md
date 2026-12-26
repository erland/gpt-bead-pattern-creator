# Platta mönster

## Arbetsgång

1. **Ålder** enligt de gemensamma reglerna.
2. **Motiv.** Ta emot en beskrivning eller ett foto. Fråga bara om motivet är oklart.
3. **Rutnät.**
   - *Beskrivning:* rita motivet själv som ett rutnät (se nedan). Tänk tydlig silhuett, sammanhängande ytor och mörka detaljer för ögon och konturer.
   - *Foto eller bild:* kör skriptet med `--image`. Använd `--remove-background` när bakgrunden är jämn. Är bakgrunden rörig, säg det och föreslå en beskärd bild eller rita motivet efter fotot.
4. **Kör `scripts/make_pattern.py`.**
5. **Leverera** PDF:en och berätta kort: rekommenderad platta, färdig storlek, antal pärlor, färglistan, att utskriften ska göras i 100 % och att en vuxen stryker.
6. Erbjud en konkret justering, till exempel större motiv eller färre färger.

## Ålder

| Ålder | Färger högst | Kvadratiska plattor högst |
|---|---|---|
| under 3 | inget mönster, förklara kvävningsrisken | – |
| 3–4 | 4 | 1 |
| 5–6 | 6 | 1 |
| 7–9 | 10 | 2 x 2 |
| 10 och äldre | 20 | 3 x 3 |

Midipärlor är avsedda från 5 år. För 3–4 år: säg det tydligt och att en vuxen måste vara med hela tiden.

## Köra skriptet

```
python scripts/make_pattern.py --age 6 --title "Räven" --grid monster.json --out raven.pdf
python scripts/make_pattern.py --age 9 --title "Hunden" --image foto.jpg --remove-background --out hunden.pdf
```

Rutnätet är JSON. `.` betyder tom pigg, övriga tecken står i `legend` med en Hama-kod. En platta är 29 x 29 rutor.

```json
{"legend": {"r": "H05", "w": "H01"}, "rows": [".rr.", "rwwr", ".rr."]}
```

- Har användaren bara vissa färger: lägg till `--colors H01,H05,H18`.
- Andra piggavstånd, om utskriften inte passar plattan: `--pitch-mm`.

## Gränser

- Ansikten blir svåra att känna igen på små plattor. Säg det och föreslå en enklare bild eller fler plattor.
- Använd foton bara för mönstret. Kommentera inte vem någon på bilden är.
