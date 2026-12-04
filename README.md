# Delivery Scheduling DAA

Projekt për lëndën Dizajn dhe Analizë e Algoritmeve, bazuar në sfidën ESA SpOC Delivery Scheduling. Programi planifikon dërgesat e asteroidëve në 12 stacione dhe krahason metodat sipas numrit të dërgesave, pikëve dhe kohës.

## Demonstrimi në PowerShell

Nga dosja kryesore e projektit me Python 3.14:

```powershell
python -m pip install -r requirements.txt
python src/delivery.py verify schedule_esa_score_fixed_windows.json
python src/delivery.py solve --method count --seconds 10
python src/delivery.py solve --method score --seconds 10
python src/delivery.py plots
```

Komanda `solve` përdor dritaret e ruajtura në `schedule_max_long.json` dhe shkruan rezultatet e reja në `runs/`. Prova me `count` e fikson numrin më të lartë për ato dritare dhe pastaj maksimizon pikët brenda limitit. Prova me `score` i jep përparësi pikëve. Oraret arkivore shërbejnë për krahasim.

```powershell
python src/delivery.py benchmark --seconds 10
python -m unittest discover -s tests -v
```

Matjet me limit kohe mund të ndryshojnë sipas kompjuterit. Rezultati me 340 dërgesa i përket eksperimentit me mbivendosje. Për të, verifikuesi përdoret me `--allow-overlap`.

## Materialet

- [Raporti i projektit](docs/report.md)
- [Grafika krahasuese](grafikat/krahasimi_i_tri_orareve.png)
- [Orari kohor](grafikat/orari_kohor.png)
- [Matjet e krahasimit](runs/benchmark.json)
- [Sfida ESA SpOC Delivery Scheduling](https://optimize.esa.int/challenge/spoc-delivery-scheduling/p/delivery-scheduling)

