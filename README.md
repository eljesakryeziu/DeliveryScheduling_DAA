# Delivery Scheduling DAA

Projekt për lëndën Dizajn dhe Analizë e Algoritmeve, i bazuar në sfidën ESA
SpOC Delivery Scheduling. Projekti planifikon dërgesat e asteroidëve në
12 stacione dhe maksimizon `M_min`, totalin më të vogël ndër çiftet
stacion–material. Shpjegimi i modelit dhe algoritmeve është te
[raporti i projektit](docs/report.md).

## Nisja e shpejtë

Ekzekuto komandat nga dosja kryesore e projektit. Në Windows provat u
ekzekutuan me Python 3.14 dhe versionet e fiksuara në
[`requirements.txt`](requirements.txt).

### Windows — PowerShell

Për instalimin dhe ekzekutimin e parë:

```powershell
.\run_all.ps1 -InstallDependencies
```

Për ekzekutimet e tjera:

```powershell
.\run_all.ps1 -Seed 42 -TimeLimit 10 -Trials 100
```

### Linux — terminal

Me Python 3.14 dhe modulin `venv`:

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python src/run_pipeline.py --seed 42 --time-limit 10 --trials 100
```

Komandat nisin të njëjtën rrjedhë Python: Greedy → kërkim lokal →
CP-SAT → verifikim → grafikë. Daljet shkruhen te `results/`. Limiti
i kohës i përket kërkimit CP-SAT, ndërsa `Trials` cakton sa renditje
të rastësishme provohen para kërkimit lokal.

## Harta e dosjeve

| Shtegu | Përmbajtja |
|---|---|
| [`src/`](src/) | Komandat për ekzekutimin, solverët, verifikimin dhe grafikat. |
| [`src/delivery/`](src/delivery/) | Leximi i datasetit, modelet, pikëzimi, validatori dhe algoritmet e përbashkëta. |
| [`data/spoc/scheduling/`](data/spoc/scheduling/) | Dataseti `candidates.txt`. |
| [`tests/`](tests/) | Testet e modelit lokal. |
| [`docs/report.md`](docs/report.md) | Raporti. |
| [`results/`](results/) | Tre oraret JSON, `summary.csv` dhe grafika e rrjedhës kryesore. |
| [`runs/`](runs/) | Provat e solverëve, oraret e tjera, kufijtë e sipërm dhe statistikat. |
| [`grafikat/`](grafikat/) | Grafikat krahasuese, Gantt dhe heatmap. |

## Rezultatet

Rrjedha e shpejtë e lexuar nga [`results/summary.csv`](results/summary.csv):

| Metoda | Dërgesa | `M_min` | Statusi | Koha e matur (s) |
|---|---:|---:|---|---:|
| Greedy | 284/340 | 1.291848 | HEURISTIC | 0.010 |
| Kërkim lokal | 289/340 | 3.767548 | HEURISTIC | 12.555 |
| CP-SAT me dritare fikse | 274/340 | 3.767548 | OPTIMAL | 0.048 |

`OPTIMAL` vlen për dritaret që mori CP-SAT nga kërkimi lokal.
[Grafika e rrjedhës së shpejtë](results/comparison.png) përdor këto orare.

Prova të ruajtura veçmas:

| Orari | Dërgesa | `M_min` | Gjendja |
|---|---:|---:|---|
| [Modeli i bashkuar](runs/joint_best.json) | 302/340 | 8.288294 | `FEASIBLE`, i verifikuar lokalisht |
| [Modeli i bashkuar, pastaj kufijtë dhe LNS](runs/lns_next.json) | 307/340 | 8.341739 | I verifikuar lokalisht |
| [Eksperimenti me mbivendosje](schedule_340_overlap.json) | 340/340 | 9.368590 | JO I VLEFSHËM për modelin kryesor |

## Kohët e pritura dhe provat e gjata

- Rrjedha e shpejtë mori rreth 12.6 sekonda gjithsej për tri
  etapat e matura në CSV. Instalimi, verifikimi dhe grafikat marrin
  kohë shtesë. Përdore këtë si orientim.
- Prova e ruajtur e modelit të bashkuar kishte limit 600 sekonda dhe
  mori 604.69 sekonda. Për provë të re, zgjidh një skedar dalës
  që nuk ekziston. Një worker e mban ngarkesën më të ulët:

  ```bash
  python src/solve_joint.py --time-limit 600 --workers 1 --output runs/joint_new.json
  ```

- Seria me pesë seed-e dhe limite 30, 120 e 600 sekonda nis me
  `python src/run_experiments.py --workers 1`. Mund të zgjasë mbi një orë.
  Programi i ruan provat një nga një dhe i kapërcen të përfunduarat kur
  riniset. Shiko [`statistics.csv`](runs/experiments/full/statistics.csv)
  dhe kolonën `completed_seeds` për të dalluar grupet e plota.

Për kufijtë e sipërm përdor `python src/compute_bounds.py`.
[Tabela e kufijve](runs/bounds/bounds.csv) është ruajtur në projekt.

## Testet dhe verifikimi lokal

Pas instalimit, komandat janë të njëjta në PowerShell dhe Linux:

```bash
python -m pytest -q
python src/validate_schedule.py results/cp_sat.json
python src/validate_schedule.py runs/lns_next.json
```

Testet mbulojnë pikëzimin, oraret e ruajtura, rastet e pavlefshme dhe një
krahasim me kërkim shterues në një instancë të vogël. Validatori kontrollon
datasetin, asteroidët e përsëritur, mbërritjet dhe dritaret, pastaj
rillogarit `M_min`. Vetëm për ta kontrolluar eksperimentin me mbivendosje,
përdor `python src/validate_schedule.py schedule_340_overlap.json --allow-overlap`.

## Eksporti lokal dhe dorëzimi në ESA Optimize

Komanda më poshtë ruan një kopje JSON ku çdo dritare shtrihet nga
mbërritja e parë deri te e fundit e stacionit. Për përsëritje, përdor një
emër të ri te `--output`.

```bash
python src/export_windows.py runs/lns_next.json --output runs/local_export.json
python src/validate_schedule.py runs/local_export.json
```

Ky JSON verifikohet me validatorin lokal. Eksporti zyrtar i ESA Optimize
nuk gjenerohet ende. [Faqja e sfidës](https://optimize.esa.int/challenge/spoc-delivery-scheduling/p/delivery-scheduling)
liston vektorin me 1 044 dimensione dhe burimin e vlerësimit.
Për dorëzim duhet të merret skedari zyrtar i evaluatorit, të konfirmohet
kodimi i vektorit dhe të verifikohen pikët e kufizimet me atë skedar.
Depoja aktualisht nuk ka një rezultat të konfirmuar nga evaluatori zyrtar.
