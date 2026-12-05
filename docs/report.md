# Delivery Scheduling

Lënda: Dizajn dhe Analizë e Algoritmeve  
Studentja: Eljesa Kryeziu  
Data: 8.12.2026

## 1. Përshkrimi i problemit

Projekti trajton planifikimin e dërgesave të asteroidëve në stacione përpunimi. Dataseti përmban 340 asteroidë, 12 stacione dhe 13 920 mundësi dërgese. Çdo mundësi përcakton asteroidin, stacionin e destinacionit, kohën e mbërritjes dhe sasitë e tri materialeve.

Në modelin kryesor, çdo asteroid mund të dërgohet më së shumti një herë. Secili stacion i përdorur ka një dritare aktive dhe i pranon dërgesat vetëm brenda saj. Dritaret e stacioneve nuk mbivendosen dhe mes tyre duhet të ketë së paku një ditë hapësirë.

Objektivi i sfidës është të maksimizohet `M_min`. Për secilin stacion mblidhen veçmas sasitë e tri materialeve. `M_min` është minimumi ndër këto 36 totale. Për shembull, nëse totali më i vogël është 6 njësi, një dërgesë që e rrit vetëm një total tjetër nuk i ndryshon pikët.

## 2. Algoritmet

- Greedy. Dritaret u caktohen stacioneve sipas renditjes fillestare. Brenda secilës dritare, mundësitë renditen sipas sasisë më të vogël nga tri materialet e tyre. Një dërgesë pranohet nëse asteroidi nuk është caktuar më herët.
- Kërkimi lokal. Provohen ndërrime të renditjes së stacioneve, ndryshime të kufijve të dritareve dhe caktime alternative të asteroidëve. Ndryshimet pranohen kur përmirësojnë orarin sipas kriterit të provës.
- CP-SAT. Për secilën mundësi dërgese përdoret një variabël binare që tregon nëse ajo zgjidhet. Në provën përfundimtare, dritaret merren nga orari me 323 dërgesa dhe mbahen fikse. Nga 13 920 mundësi në dataset, 977 bien brenda këtyre dritareve. Solveri maksimizon `M_min` duke zgjedhur mes tyre.

## 3. Kompleksiteti

Me `N` mundësi dërgese dhe `S` stacione, një ndërtim greedy kushton deri në `O(S·N + N log N)`. Për secilin stacion skanohet lista e mundësive dhe renditen kandidatët që hyjnë në dritaren e tij. Një raund i kërkimit lokal që provon ndërrimin e çdo çifti stacionesh vlerëson `S(S−1)/2` renditje.

Në modelin CP-SAT me dritare fikse, numri i variablave binare është proporcional me numrin e mundësive që mbeten pas filtrimit. Koha e kërkimit varet nga kombinimet që solveri shqyrton. Prova u kufizua në 60 sekonda kërkim, me një worker dhe seed 42.

## 4. Rezultatet

| Metoda ose prova | Dërgesa | Stacione me dërgesa | `M_min` |
|---|---:|---:|---:|
| Greedy me renditjen fillestare | 284/340 | — | 1.291848 |
| Greedy dhe kërkim lokal | 289/340 | 12/12 | 3.767548 |
| CP-SAT me përparësi numrit të dërgesave | 323/340 | 12/12 | 6.048056 |
| CP-SAT që maksimizon pikët me dritare fikse | 319/340 | 12/12 | 6.085146 |
| Eksperiment ku dritaret mund të mbivendosen | 340/340 | 12/12 | 9.368590 |

Me të njëjtat dritare, optimizimi i caktimeve rriti `M_min` me 0.037090 edhe pse orari përdori katër asteroidë më pak. Solveri dha statusin `FEASIBLE` dhe një kufi të sipërm prej 6.110350 për ato dritare. Rezultati më i mirë i gjetur sipas objektivit të pikëve është 6.085146. Optimumi ende nuk është provuar.

Modeli që kërkoi 340 dërgesa pa mbivendosje dha `INFEASIBLE` edhe kur hapësira mes dritareve u ul në zero. Numri 323 mbetet më i madhi që gjetëm me kufizimet kryesore. Rezultati me 340 dërgesa u arrit në eksperimentin ku stacionet mund të punonin njëkohësisht.

![Krahasimi i tri orareve](../grafikat/krahasimi_i_tri_orareve.png)

## 5. Verifikimi dhe riprodhimi

Oraret e ruajtura u kontrolluan lokalisht kundrejt datasetit. U verifikua që secila dërgesë ekziston në dataset, çdo asteroid përdoret më së shumti një herë dhe çdo mbërritje bie brenda dritares së stacionit të vet. Pikët u rillogaritën nga sasitë e materialeve. Për dy oraret kryesore u verifikua edhe hapësira prej së paku një dite mes dritareve. Pikët e raportuara vijnë nga verifikimi lokal. Vlerësimi me evaluatorin zyrtar të ESA Optimize mbetet i pakryer.

Nga dosja kryesore e projektit:

```powershell
python -m pip install ortools matplotlib
python src/main.py
$env:PYTHONPATH = (Resolve-Path ./src).Path
python -m delivery esa-score
python -m delivery solve-340 --overlap
python src/plot_results.py
```

`python -m delivery esa-score` lexon dritaret nga `schedule_max_long.json`, orari i ruajtur me 323 dërgesa, dhe shkruan `schedule_esa_score_fixed_windows.json`. `plot_results.py` lexon oraret e ruajtura dhe gjeneron grafikën krahasuese.

## Burimi

[ESA SpOC Delivery Scheduling](https://optimize.esa.int/challenge/spoc-delivery-scheduling/p/delivery-scheduling)