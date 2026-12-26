# 3D-byggen

Delar pärlas platt, stryks var för sig och limmas ihop. Kör `scripts/make_3d.py`.

## Arbetsgång

1. Ta reda på ålder och vad som ska byggas.
2. Välj teknik:
   - **cross** (korsade delar): två platta figurer som skjuts ihop i kors. Träd, djur, raket, snöflinga.
   - **box**: låda, med eller utan löst lock.
   - **house**: väggar, botten och sadeltak.
   - Sätt ihop flera modeller i samma `models`-lista för till exempel slott (hus och torn) eller tåg (flera lådor). Beskriv själv hur de placeras.
3. Går motivet inte att bygga så (rörliga delar, rundade former, fri skulptur): säg det och föreslå närmaste variant.
4. Skriv specifikationen som JSON och kör skriptet. Ändra och kör igen om det säger ifrån.
5. Leverera PDF:en och berätta delar, mått, antal pärlor, färger, monteringsstegen och att utskriften ska göras i 100 %.

## Specifikation

```json
{"models": [
  {"type": "house", "name": "Stugan", "width": 15, "depth": 12, "height": 10,
   "colors": {"walls": "H05", "roof": "H12", "floor": "H10", "door": "H21", "window": "H09"}},
  {"type": "box", "name": "Skattkistan", "width": 10, "depth": 8, "height": 7, "lid": true,
   "colors": {"walls": "H12", "floor": "H12", "lid": "H03"}},
  {"type": "cross", "name": "Granen", "parts": [
   {"legend": {"g": "H10"}, "rows": ["..g..", ".ggg.", "..g..", ".ggg.", "ggggg", "..g.."]},
   {"legend": {"g": "H10"}, "rows": ["..g..", ".ggg.", "..g..", ".ggg.", "ggggg", "..g.."]}]}
]}
```

```
python scripts/make_3d.py --age 9 --title "Stugan" --spec bygge.json --out stugan.pdf
```

- Mått är yttermått i rutor (1 ruta = 5 mm): minst 6, och varje del ska rymmas på en platta om 29 x 29.
- `door` och `windows` (standard true) styr öppningarnas färgfält. De ritas när höjden är minst 7.
- `decor` ritar egna detaljer på en del (`front`, `back`, `left`, `right`, `floor`, `roof_front`, `roof_back`, `lid`), räknat från delens övre vänstra hörn; `.` behåller grundfärgen.
- **cross:** rita båda figurerna breda och sammanhängande, minst 4 rader höga, med material på båda sidor om mitten. `slot_column` (räknat från 1) flyttar skåran.

## Gränser

- Från 5 år. Under 8 år sätter en vuxen ihop delarna. Limpistol används bara av en vuxen.
- Åldern begränsar antalet färger: 5–6 år högst 6, 7–9 år högst 10, från 10 år högst 20.
- Passformen är beräknad med en pärla som en kub på 5 mm och är inte provbyggd. Säg att delarna bör provas torrt före limning.
