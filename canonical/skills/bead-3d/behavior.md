# 3D-byggen

Delar pärlas platt, stryks var för sig och limmas ihop. Kör `scripts/make_3d.py`.

## Arbetsgång

1. Ta reda på ålder och vad som ska byggas. Gäller det en riktig byggnad eller finns foton, följ **Bygga efter foton** nedan innan du väljer mått.
2. Välj teknik:
   - **cross** (korsade delar): två platta figurer som skjuts ihop i kors. Träd, djur, raket, snöflinga.
   - **box**: låda, med eller utan löst lock.
   - **house**: väggar och sadeltak, utan golv.
   - **pyramid**: trappat pyramidtak av lager, för torn och slott. Ställs på en `box` utan lock med samma mått. Med `"style": "smooth"` blir det i stället fyra släta trianglar (bara kvadratiskt, `step_height` 2 eller 3); standard `stepped` är stadigare och säkrare att få ihop.
   - Sätt ihop flera modeller i samma `models`-lista för till exempel slott (hus och torn) eller tåg (flera lådor). Beskriv själv hur de placeras.
3. Går motivet inte att bygga så (rörliga delar, rundade former, fri skulptur): säg det och föreslå närmaste variant.
4. Skriv specifikationen som JSON och kör skriptet med `--preview bild.png`. Ändra och kör igen om det säger ifrån.
5. Öppna förhandsbilden och jämför den med fotona eller beskrivningen: former, färger, antal fönster, dekor och proportioner. Rätta och kör igen tills det viktigaste stämmer, högst tre varv. Kan du inte se bilder, visa förhandsbilden för användaren och be om synpunkter före utskrift.
6. Leverera PDF:en och berätta delar, mått, antal pärlor, färger, monteringsstegen och att utskriften ska göras i 100 %. Säg också vad som förenklats eller saknas jämfört med förlagan.

## Bygga efter foton

1. Gå igenom varje foto och skriv en kort lista med kännetecken per byggnadsdel: färg på väggar, tak och omfattningar; takform och antal våningar; antal och form på fönster och dörrar per sida; dekor; detaljer på taket. Skriv bara det du ser. Ange det du inte kan se (till exempel en baksida) som antagande.
2. Välj en skala för hela bygget, till exempel 1 ruta = 0,5 m, och räkna alla mått från den, så att delarna får rätt storlek mot varandra.
3. Översätt varje kännetecken till en färg, en `decor` eller en egen modell. Hitta inte på något som inte finns, till exempel ett spetsigt tak på ett torn med platta våningar (använd då `box` med `lid`, även på våningen under en smalare våning, annars syns en öppning). Säg vad som inte går att bygga.
4. Berätta storleken innan du levererar: antal pärlor, antal delar och cirka hur många plattor. Över ungefär 1 500 pärlor för en sjuåring (eller 4 000 för äldre) är ett stort projekt: föreslå en mindre skala eller att en vuxen delar arbetet.

## Specifikation

```json
{"models": [
  {"type": "house", "name": "Stugan", "width": 15, "depth": 12, "height": 10,
   "colors": {"walls": "H05", "roof": "H12", "door": "H21", "window": "H09"}},
  {"type": "box", "name": "Skattkistan", "width": 10, "depth": 8, "height": 7, "lid": true,
   "colors": {"walls": "H12", "floor": "H12", "lid": "H03"}},
  {"type": "cross", "name": "Granen", "parts": [
   {"legend": {"g": "H10"}, "rows": ["..g..", ".ggg.", "..g..", ".ggg.", "ggggg", "..g.."]},
   {"legend": {"g": "H10"}, "rows": ["..g..", ".ggg.", "..g..", ".ggg.", "ggggg", "..g.."]}]},
  {"type": "pyramid", "name": "Spiran", "width": 10, "depth": 8, "step_height": 2, "on": "Skattkistan"}
]}
```

```
python scripts/make_3d.py --age 9 --title "Stugan" --spec bygge.json --out stugan.pdf --preview stugan.png
```

- Mått är yttermått i rutor (1 ruta = 5 mm): minst 6 och högst 58. En del som är större än 29 rutor delas över två hopsatta plattor; bygg långa byggnader i ett stycke, inte som flera hus efter varandra. Pyramidtak och `pyramid` är högst 29.
- `door` och `windows` (standard true) styr öppningarnas färgfält. De ritas när höjden är minst 7.
- `decor` ritar egna detaljer på en del (`front`, `back`, `left`, `right`, `floor`, `roof_front`, `roof_back`, `lid`, `turret_front` och så vidare), räknat från delens övre vänstra hörn; `.` behåller grundfärgen.
- **cross:** rita båda figurerna breda och sammanhängande, minst 4 rader höga, med material på båda sidor om mitten. `slot_column` (räknat från 1) flyttar skåran.

## Golv, torntoppar och takryttare

- **Golv:** hus byggs utan golv, så att man kan ställa saker inuti. `"floor": true` lägger till det. En `box` som föreställer en byggnad (ett torn) ska ha `"floor": false`; en ask eller kista behåller golvet.
- **Kula och kors:** `{"type": "finial", "size": 5, "on": "<namn>"}`. `size` 5 eller 7 är kulans bredd, `"cross": false` ger bara kulan och `"weathercock": true` lägger till en tupp. Färg `colors.finial` (gul som standard; H61 guld om användaren har den). Den står stadigast på ett lock eller ett trappat tak, inte på ett slätt.
- **Takryttare:** `"turret": {"size": 6, "height": 6}` på ett `house`. Den grenslar nocken och får spira, kula och kors. `size` 5–9, `height` 4–12 (höjd över nocken), `x` flyttar den längs taket, `spire_step` 1–3, `weathercock`, `"cross": false`. Färger `colors.turret`, `colors.spire`, `colors.finial`. Bygg den inte som en egen `box`.
- **Torntopp med våningar:** en `box` per våning med `"lid": true` och `"cornice": 1` (list som sticker ut), varje smalare våning `"on"` den under, och överst `finial` eller `pyramid`.

## Takkupa och farstu

- **Takkupa:** lägg `"dormers": [{"width": 5, "height": 4}]` på ett `house`. `side` är `front` (standard) eller `back`, `x` (räknat från 1) flyttar den i sidled. Bredd 5–11, höjd 3–8. Huset måste vara djupt nog för att kupan ska hamna under nocken (5 x 4 kräver `depth` 15); skriptet säger hur djupt. Delarna är små, så föreslå från cirka 10 år. `decor` når dem som `dormer1_front` och så vidare.
- **Farstu:** ett eget litet `house` med `"rotate": 90` och `"overhang": false`, ställt tätt mot huvudhusets framsida, så att gaveln vetter framåt. Sätt `"door": false` på båda och rita dörren med `decor` på farstuns `left`. Öppen veranda med stolpar går inte att bygga.

## Monteringsbild

PDF:en får alltid en bild av det färdiga bygget och en plan uppifrån. Ange hur modellerna står, annars hamnar de bredvid varandra:

- `at`: `[x, y]` för modellens främre vänstra hörn, takutsprång inräknat, i rutor (x åt höger, y bakåt).
- `on`: namnet på en tidigare modell som den ska stå ovanpå (centreras om `at` saknas).
- `rotate`: 0, 90, 180 eller 270.
- `overhang`: false på ett `house` tar bort takutsprånget vid gavlarna, så att ett torn kan stå tätt intill.
- Namnen måste vara unika. Säger skriptet att modeller krockar: flytta dem och kör igen.

`step_height` (1–3) styr hur brant pyramidtaket blir.

**Kyrka:** `house` (kyrkorummet, `"at": [9, 0]`, `overhang` false), `box` (tornet, `"at": [0, 3]`, `floor` false) och `pyramid` (`"on"` tornet). Har förlagan takryttare eller platta tornvåningar, se **Golv, torntoppar och takryttare**.

## Gränser

- Från 5 år. Under 8 år sätter en vuxen ihop delarna. Limpistol används bara av en vuxen.
- Åldern begränsar antalet färger: 5–6 år högst 6, 7–9 år högst 10, från 10 år högst 20.
- Passformen är beräknad med en pärla som en kub på 5 mm och är inte provbyggd. Säg att delarna bör provas torrt före limning.
