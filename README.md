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

### Oraret e ruajtura

| Orari | Dërgesa | `M_min` | Gjendja |
|---|---:|---:|---|
| [Orari final](runs/improve/best_9.431701.json) | 308/340 | 9.431701 | Kontrolluar lokalisht me evaluatorin zyrtar të ESA-s |
| [Modeli i bashkuar](runs/joint_best.json) | 302/340 | 8.288294 | `FEASIBLE`, validuar me validatorin e projektit |
| [Modeli i bashkuar, pastaj kufijtë dhe LNS](runs/lns_next.json) | 307/340 | 8.341739 | Kontrolluar lokalisht me evaluatorin zyrtar të ESA-s |
| [Eksperimenti me mbivendosje](schedule_340_overlap.json) | 340/340 | 9.368590 | JO I VLEFSHËM për modelin kryesor |


### Demonstrimi i shpejtë

Rezultatet e demonstrimit lexohen nga [`results/summary.csv`](results/summary.csv):

| Metoda | Dërgesa | `M_min` | Statusi | Koha e matur (s) |
|---|---:|---:|---|---:|
| Greedy | 284/340 | 1.291848 | HEURISTIC | 0.010 |
| Kërkim lokal | 289/340 | 3.767548 | HEURISTIC | 12.555 |
| CP-SAT me dritare fikse | 274/340 | 3.767548 | OPTIMAL | 0.048 |

`OPTIMAL` vlen për dritaret që mori CP-SAT nga kërkimi lokal.
[Grafika e rrjedhës së shpejtë](results/comparison.png) përdor këto orare.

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

## Si u gjet orari më i mirë

Rezultati 9.431701 erdhi nga ekzekutime të gjata të [skripteve të arkivuara](src/search/archive/), me kërkim strukturor dhe rafinim CP-SAT, të ndjekura nga prova përfundimtare e modelit të bashkuar. Hapat dhe provat e ruajtura shpjegohen në [raport](docs/report.md).

Komandat më poshtë përshkruajnë pikënisjen historike nga 6.085146 deri te prova 8.341739. Ato përdorin parametrat e ruajtur dhe shkruajnë
në skedarë të rinj. Kërkimi me 8 worker-a mund të japë një
rezultat tjetër brenda të njëjtit limit kohor.

```powershell
python src/solve_joint.py --hint schedule_esa_score_fixed_windows.json --time-limit 600 --workers 8 --seed 42 --output runs/joint_repro.json
python src/improve_schedule.py --method boundary --input runs/joint_repro.json --output runs/boundary_repro.json --trials 8 --seconds 5 --seed 42
python src/improve_schedule.py --method lns --input runs/boundary_repro.json --output runs/lns_repro.json --trials 8 --seconds 5 --seed 42
python src/validate_schedule.py runs/lns_repro.json
```

Orari i dorëzimit është [`runs/improve/best_9.431701.json`](runs/improve/best_9.431701.json).

Hape dashboard-in me `python src/run_project.py`.

## Si mund ta kontrollojë profesori në 5 minuta

Pas instalimit me `python -m pip install -r requirements.txt`,
ekzekuto nga rrënja e repos:

```powershell
python -m pytest -q
python src/validate_schedule.py runs/improve/best_9.431701.json
python src/export_submission.py runs/improve/best_9.431701.json --output results/esa_submission_check.json --check
```

Për një kontroll të përsëritur, zgjidh emër të ri për daljen e eksportit.

## Testet dhe verifikimi lokal

Pas instalimit, komandat janë të njëjta në PowerShell dhe Linux:

```bash
python -m pytest -q
python src/validate_schedule.py results/cp_sat.json
python src/validate_schedule.py runs/improve/best_9.431701.json
```

Testet mbulojnë pikëzimin, oraret e ruajtura, rastet e pavlefshme dhe një
krahasim me kërkim shterues në një instancë të vogël. Validatori kontrollon
datasetin, asteroidët e përsëritur, mbërritjet dhe dritaret, pastaj
rillogarit `M_min`. Vetëm për ta kontrolluar eksperimentin me mbivendosje,
përdor `python src/validate_schedule.py schedule_340_overlap.json --allow-overlap`.

## Eksporti lokal dhe dorëzimi në ESA Optimize

Orari më i mirë i ruajtur, [`runs/improve/best_9.431701.json`](runs/improve/best_9.431701.json),
cakton 308 nga 340 asteroidë në 12 stacione. Vektori përmban
1 044 vlera, duke përfshirë 32 asteroidët e pacaktuar.

- [`results/esa_submission.json`](results/esa_submission.json) — vektori i verifikuar.
- `M_min` lokal (Decimal) — `9.431701`.
- `M_min` nga evaluatori zyrtar i ekzekutuar lokalisht — `9.431701660156`.
- Fitness — `−9.431701660156`.
- Hapësira minimale ndërmjet dritareve — `1.011` ditë.
- Kufizimet e kthyera nga evaluatori — `0, 0, -0.01100003719329834, 0`.

Pikëzimi lokal me `float32` përputhet me evaluatorin brenda tolerancës
`1e-9`. Dallimi ndaj pikëzimit me `Decimal` është `6.602e-7`.

Për ta riprodhuar eksportin, vendose skedarin e evaluatorit të lidhur te
[faqja zyrtare e problemit](https://optimize.esa.int/challenge/spoc-delivery-scheduling/p/delivery-scheduling)
në rrënjën e projektit me emrin
`spoc-delivery-scheduling-delivery-scheduling-1679475416464.py`.
Pastaj ekzekuto nga dosja kryesore:

```powershell
python src/export_submission.py runs/improve/best_9.431701.json --output results/esa_submission_check.json --check
python -m pytest tests/test_esa_submission.py -q
```

Përdor një emër të ri te `--output` nëse skedari dalës ekziston.