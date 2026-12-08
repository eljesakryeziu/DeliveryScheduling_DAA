# Delivery Scheduling

Lënda: Dizajn dhe Analizë e Algoritmeve  
Studentja: Eljesa Kryeziu  
Data: 8.12.2026
## Përmbledhje

Projekti planifikon dërgesat e asteroidëve në 12 stacione dhe
maksimizon `M_min`, totalin më të vogël ndër çiftet stacion–material.
U zbatuan Greedy, kërkimi lokal dhe CP-SAT. Orari më i mirë i gjetur
cakton 308 nga 340 asteroidë. Me evaluatorin zyrtar të ESA-s, të
ekzekutuar lokalisht, u mat `M_min = 9.431701660156`. Optimumi global mbetet
i paprovuar.

## 1. Përshkrimi i problemit

Projekti trajton planifikimin e dërgesave të asteroidëve në stacione përpunimi. Dataseti përmban 340 asteroidë, 12 stacione dhe 13 920 mundësi dërgese. Çdo mundësi përcakton asteroidin, stacionin e destinacionit, kohën e mbërritjes dhe sasitë e tri materialeve.

Në modelin kryesor, çdo asteroid mund të dërgohet më së shumti një herë. Secili stacion i përdorur ka një dritare aktive dhe i pranon dërgesat vetëm brenda saj. Dritaret e stacioneve nuk mbivendosen dhe mes tyre duhet të ketë së paku një ditë hapësirë.

Objektivi i sfidës është të maksimizohet `M_min`. Për secilin stacion mblidhen veçmas sasitë e tri materialeve. `M_min` është minimumi ndër këto 36 totale. Për shembull, nëse totali më i vogël është 6 njësi, një dërgesë që e rrit vetëm një total tjetër nuk i ndryshon pikët.

## 2. Algoritmet

- Greedy. Dritaret u caktohen stacioneve sipas renditjes fillestare. Brenda secilës dritare, mundësitë renditen sipas sasisë më të vogël nga tri materialet e tyre. Një dërgesë pranohet nëse asteroidi nuk është caktuar më herët.

  Shembull me dy stacione dhe dy asteroidë. Dritaret e stacioneve
  janë `[0, 5]` dhe `[6, 11]`. Asteroidi A mund të mbërrijë në ditën
  2 te stacioni 1 ose në ditën 8 te stacioni 2. Në të dyja rastet
  sjell nga 5 njësi të secilit material. Asteroidi B mund të
  mbërrijë vetëm në ditën 3 te stacioni 1 dhe sjell nga 4 njësi
  të secilit material.

  Duke nisur nga stacioni 1, Greedy zgjedh fillimisht A, sepse sjell
  më shumë material. Pastaj zgjedh edhe B. Stacioni 2 mbetet bosh
  dhe `M_min = 0`. Nëse B caktohet te stacioni 1 dhe A te stacioni 2,
  të dy stacionet furnizohen dhe `M_min = 4`.
- Kërkimi lokal. Provohen ndërrime të renditjes së stacioneve, ndryshime të kufijve të dritareve dhe caktime alternative të asteroidëve. Ndryshimet pranohen kur përmirësojnë orarin sipas kriterit të provës.
- CP-SAT. Për secilën mundësi dërgese përdoret një variabël binare që tregon nëse ajo zgjidhet. Në provën përfundimtare, dritaret merren nga orari me 323 dërgesa dhe mbahen fikse. Nga 13 920 mundësi në dataset, 977 bien brenda këtyre dritareve. Solveri maksimizon `M_min` duke zgjedhur mes tyre.
### CP-SAT me dritare të ndryshueshme

Modeli i bashkuar zgjedh njëkohësisht dritaret e stacioneve dhe
dërgesat. Për secilin stacion përdoren dy variabla të plota për
fillimin dhe fundin e dritares. Koha shprehet në të mijtat e ditës,
prandaj horizonti prej 80 ditësh përfaqësohet nga intervali
`[0, 80 000]`.

Për të garantuar një ditë hapësirë, modelit i jepet për secilin stacion
një interval që mbaron 1 000 njësi pas fundit të dritares. Kufizimi
`add_no_overlap` siguron që këto intervale të mos mbivendosen.
Për çdo mundësi dërgese `c`, variabla binare `x_c` tregon nëse ajo
zgjidhet. Kur `x_c = 1`, mbërritja duhet të bjerë brenda dritares së
stacionit përkatës. Për secilin asteroid, më së shumti një nga
mundësitë e tij mund të zgjidhet.

Variabla `M` kufizohet nga secili prej 36 totaleve të materialeve.
Maksimizimi i `M` rrit totalin më të vogël ndër çiftet
stacion–material.

### Kërkimi në lagje të mëdha (LNS)

LNS nis nga një orar i vlefshëm dhe në secilën provë zgjedh një grup
të vogël stacionesh fqinje në kohë. Dërgesat e stacioneve jashtë
grupit mbahen fikse. Solveri mund të ricaktojë dërgesat në stacionet
e zgjedhura dhe të përdorë edhe asteroidët që ishin të pacaktuar.
Orari i ri pranohet vetëm kur e rrit `M_min`.

Në një provë të ruajtur, LNS pranoi 3 përmirësime në 8 tentativa.
Pikëzimi lokal u rrit nga 8.337907 në 8.341739.

### Pseudokodi

**Greedy me dritare të dhëna**

```text
orari ← bosh
të_caktuar ← bashkësi boshe

për secilin stacion sipas renditjes së zgjedhur:
    merr mundësitë që bien brenda dritares së stacionit
    renditi në zbritje sipas sasisë më të vogël nga tri materialet
    për secilën mundësi në atë rend:
        nëse asteroidi nuk është në të_caktuar:
            shtoje dërgesën në orar
            shënoje asteroidin si të caktuar

kthe orarin dhe M_min
```

**Kërkimi lokal mbi renditjen e stacioneve**

```text
ndërto orarin fillestar me Greedy

përsërit:
    për çdo çift stacionesh:
        ndërro pozicionet e tyre në renditje
        ndërto dhe vlerëso orarin fqinj me Greedy
    nëse asnjë fqinj nuk e përmirëson M_min:
        ndalo
    përndryshe:
        vazhdo nga fqinji me M_min më të lartë

kthe orarin më të mirë të gjetur
```

**CP-SAT me dritare të ndryshueshme**

```text
krijo fillimin dhe fundin e dritares për secilin stacion
krijo nga një interval të zgjatur me një ditë për secilën dritare
vendos kufizimin add_no_overlap mbi intervalet

për secilën mundësi dërgese:
    krijo një variabël binare
    nëse mundësia zgjidhet, kërko që mbërritja të bjerë brenda dritares

për secilin asteroid:
    lejo më së shumti një mundësi të zgjedhur

për çdo çift stacion–material:
    kërko që M të mos e kalojë shumën e masave të zgjedhura

maksimizo M brenda limitit të kohës
nëse solveri gjen një zgjidhje, verifiko orarin përpara ruajtjes
```

## 3. Kompleksiteti

Me `N` mundësi dërgese dhe `S` stacione, një ndërtim greedy kushton deri në `O(S·N + N log N)`. Për secilin stacion skanohet lista e mundësive dhe renditen kandidatët që hyjnë në dritaren e tij. Një raund i kërkimit lokal që provon ndërrimin e çdo çifti stacionesh vlerëson `S(S−1)/2` renditje.

Në modelin CP-SAT me dritare fikse, numri i variablave binare është proporcional me numrin e mundësive që mbeten pas filtrimit. Koha e kërkimit varet nga kombinimet që solveri shqyrton. Prova u kufizua në 60 sekonda kërkim, me një worker dhe seed 42.
### Modeli i bashkuar dhe LNS

Le të jenë `N = 13 920` mundësitë e dërgesës, `S = 12` stacionet dhe
`A = 340` asteroidët. Modeli i bashkuar ka `N` variabla binare për
dërgesat, `O(S)` variabla për dritaret dhe një variabël për objektivin
`M`. Grupet e kufizimeve përfshijnë deri në `A` kufizime për zgjedhjen
e më së shumti një dërgese për asteroid, dy implikime kohore për
secilën mundësi, `3S` kufizime për materialet dhe një kufizim global
për intervalet e stacioneve.

Me mundësitë e indeksuara sipas asteroidit dhe stacionit, ndërtimi
i modelit kërkon `O(N + A + S)` kohë dhe hapësirë. Këta kufij
përshkruajnë ndërtimin dhe madhësinë e modelit. Koha dhe memoria
gjatë zgjidhjes varen nga kërkimi i CP-SAT, i cili në rastin më të
keq mund të shqyrtojë një numër eksponencial kombinimesh.

Në LNS, secila tentativë zgjidh një nënproblem. Nëse stacionet e
liruara kanë `K` mundësi dërgese, deri në `K` vendime binare për
dërgesat mund të ndryshojnë. Me `T` tentativa dhe limit `B` sekonda
për secilën thirrje të solverit, buxheti i kërkimit është `T·B`
sekonda, plus koha për përgatitjen e nënproblemeve, validimin dhe
ruajtjen e rezultateve. Një tentativë mund të përfundojë edhe më
herët.
### Argumenti i korrektësisë

Për secilën dërgesë të zgjedhur, validatori kontrollon që mundësia
të ekzistojë në dataset dhe që mbërritja të bjerë brenda dritares
aktive të stacionit. Gjatë kontrollit ai mban një bashkësi të
asteroidëve të caktuar, prandaj e refuzon përsëritjen e një asteroidi.

Dritaret kontrollohen brenda horizontit 0–80 ditë dhe renditen sipas
kohës së fillimit. Për çdo çift dritaresh fqinje, fillimi i së dytës
duhet të jetë të paktën një ditë pas fundit të së parës. Nëse ky kusht
vlen për çdo çift fqinj, dritaret janë të ndara në tërë orarin.

Validatori mbledh masat nga dërgesat e verifikuara dhe merr minimumin
e 36 totaleve, duke përfshirë totalet zero për stacionet pa dërgesa.
Kështu kontrollon si realizueshmërinë e orarit, ashtu edhe pikëzimin
e ruajtur. Optimaliteti kërkon provë shtesë, për shembull një kufi të
sipërm që përputhet me pikëzimin e orarit.

## 4. Rezultatet

| Metoda ose prova | Dërgesa | Stacione me dërgesa | `M_min` |
|---|---:|---:|---:|
| Greedy me renditjen fillestare | 284/340 | — | 1.291848 |
| Greedy dhe kërkim lokal | 289/340 | 12/12 | 3.767548 |
| CP-SAT me përparësi numrit të dërgesave | 323/340 | 12/12 | 6.048056 |
| CP-SAT që maksimizon pikët me dritare fikse | 319/340 | 12/12 | 6.085146 |
| Eksperiment ku dritaret mund të mbivendosen (i pavlefshëm sipas rregullave ESA) | 340/340 | 12/12 | 9.368590 |
| CP-SAT me dritare të ndryshueshme, optimizim të kufijve dhe LNS | 307/340 | 12/12 | 8.341739 |
| Orari final pas kërkimit strukturor dhe rafinimit me CP-SAT | 308/340 | 12/12 | 9.431701 |

Me të njëjtat dritare, optimizimi i caktimeve rriti `M_min` me 0.037090 edhe pse orari përdori katër asteroidë më pak. Solveri dha statusin `FEASIBLE` dhe një kufi të sipërm prej 6.110350 për ato dritare.Rezultati 6.085146 i përket provës me dritare fikse. Rezultati më i mirë i
gjetur për modelin kryesor është 9.431701, me 308 dërgesa në 12 stacione.
Rezultati erdhi nga kërkimi strukturor dhe rafinimi me CP-SAT i
[skripteve të arkivuara](../src/search/archive/), të ndjekura nga modeli i bashkuar.
Optimumi global mbetet i paprovuar.

Provat që kërkuan 340 dërgesa pa mbivendosje dhanë `INFEASIBLE` për
modelet e testuara. Orari me 323 dërgesa është ai me më së shumti
dërgesa ndër oraret e gjetura me kufizimet kryesore. Orari me 308
dërgesa ka pikëzimin më të lartë, sepse objektivi është `M_min`.

Rezultati eksperimental me 340 dërgesa dhe `M_min = 9.368590`
lejon që stacionet të punojnë njëkohësisht. Ky orar është i
pavlefshëm sipas rregullit të mosmbivendosjes dhe pikëzimi i tij
është vlera e një zgjidhjeje të gjetur në modelin e relaksuar.

![Krahasimi i tri orareve](../grafikat/krahasimi_i_tri_orareve.png)

### Kufijtë e sipërm

Krahasimi përdor pikëzimin lokal `M_min = 9.431701`. Hendeku
relativ llogaritet si `(kufiri − rezultati) / kufiri × 100`.

| Kufiri | Vlera | Hendeku absolut | Hendeku relativ |
| --- | ---: | ---: | ---: |
| Analitik, pa dritare | 11.887547 | 2.455846 | 20.66% |
| Relaksimi LP i modelit të bashkuar | 11.879012 | 2.447311 | 20.60% |
| Kufiri i raportuar nga CP-SAT | 11.873931 | 2.442230 | 20.57% |

Kufiri analitik përdor shumën e maksimumeve individuale për secilin
material dhe e ndan me 12. Relaksimi LP u lejon variablave të
zgjedhjes të marrin vlera thyesore. Kufiri më i ngushtë i ruajtur
u raportua nga CP-SAT. Ai e kufizon nga lart optimumin e modelit
të zbatuar. Vlerat vijnë nga [tabela e kufijve](../runs/bounds/bounds.csv).

### Eksperimentet me disa seed-e

Seria përdor katër metoda, pesë seed-e dhe tri buxhete kohore.
Për secilin grup raportohen numri i provave të përfunduara,
mesatarja dhe devijimi standard i `M_min` dhe i kohës së ekzekutimit.
Rezultati 8.341739 vjen nga një ekzekutim i veçantë me modelin
e bashkuar, kërkimin mbi kufijtë e dritareve dhe LNS.

## 5. Verifikimi dhe riprodhimi

Orari final u kontrollua lokalisht me validatorin e projektit dhe me
evaluatorin zyrtar të ESA-s. [Vektori me 1 044 vlera](../results/esa_submission.json)
dha `M_min = 9.431701660156` dhe fitness `−9.431701660156`. Kufizimet
dolën `0, 0, -0.01100003719329834, 0`. Hapësira minimale mes
dritareve është 1.011 ditë dhe mbërritjet janë brenda horizontit 0–80 ditë.

Nga dosja kryesore, këto komanda kontrollojnë orarin dhe vektorin
e ruajtur. Udhëzimet për evaluatorin janë në [README](../README.md).

```powershell
python -m pytest -q
python src/validate_schedule.py runs/improve/best_9.431701.json
python src/export_submission.py runs/improve/best_9.431701.json --output results/esa_submission_check.json --check
```

Rezultati historik 8.341739 u gjet në tri etapa. Modeli i bashkuar dha
8.288294 me seed 42, 8 worker-a dhe limit 600 sekonda. Kërkimi mbi
kufijtë e dritareve e rriti në 8.337907 dhe LNS e rriti në
8.341739. Të dyja etapat pasuese përdorën nga 8 tentativa, seed 42
dhe limit 5 sekonda për tentativë.

Kërkimi strukturor përdori kufijtë LP për të përzgjedhur dritaret dhe
CP-SAT për t’i rafinuar. Prova përfundimtare me modelin e bashkuar,
me seed 509 dhe 8 worker-a, e rriti rezultatin nga 9.431378 në
9.431701 për 905.04 sekonda.

## 6. Kufizimet

Rezultatet me limit kohe mund të ndryshojnë sipas kompjuterit,
veçanërisht kur CP-SAT përdor disa worker-a. Vlera 9.431701
është rezultati më i mirë i gjetur në provat e ruajtura.
Kufijtë janë të dobët. Kufiri LP është pothuajse i njëjtë me atë analitik dhe optimumi mbetet i panjohur.
Eksperimenti me mbivendosje vlerëson një model të relaksuar.

## Burimi

[ESA SpOC Delivery Scheduling](https://optimize.esa.int/challenge/spoc-delivery-scheduling/p/delivery-scheduling)