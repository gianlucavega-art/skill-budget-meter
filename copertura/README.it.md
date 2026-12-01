# copertura.py

Copertura delle righe di script Python, solo libreria standard. Un file, niente da installare.

*English: [README.md](README.md)*

## A che cosa serve

Serve dove `coverage.py` non c'è e non si può (o non si vuole) installare nulla. Lancia lo script di test, conta quali
righe dei file indicati sono state eseguite (`sys.monitoring`, Python 3.12+), stampa le righe mai eseguite e confronta il
totale con una soglia. Il codice di uscita permette di usarlo come cancello in uno script o in una pipeline.

- Segue i processi figli: un `subprocess` che lancia un file `.py` con lo stesso interprete viene misurato (con le
  eccezioni elencate nei Limiti).
- Riconosce le copie: un file con lo stesso nome e gli stessi byte di un file misurato (i test che copiano lo script in
  una cartella temporanea) conta per l'originale.
- Copertura di riga, non di ramo.

## Uso

```
python copertura.py --misura A.py[,B.py] [--soglia 70] [--json esito.json] -- comando.py [argomenti...]
python copertura.py --somma a.json b.json [--soglia 70]
python copertura.py --autotest
```

(`python3` su Linux e macOS.)

- `--misura` file da misurare, separati da virgola (i percorsi non devono contenere virgole).
- `--soglia` soglia in percentuale (predefinita 70).
- `--json` scrive l'esito anche in un file JSON. Il file contiene i percorsi assoluti dei file misurati.
- `--somma` copertura complessiva da più esiti `--json` (più file di test): le righe eseguite si uniscono per file.
  I file misurati devono essere ancora agli stessi percorsi, immutati.
- `--autotest` prova interna con valori attesi noti.
- Tutto ciò che segue `--` è lo script da eseguire con i suoi argomenti.

Su Windows con il lanciatore: `py -3 -I -X utf8 copertura.py ...`

## Esempio

```
python copertura.py --misura esempio/conta.py --soglia 80 -- esempio/test_conta.py
```

```
COPERTURA DELLE RIGHE (soglia 80.0 %)
   80.0 %     8/10   conta.py
           righe non eseguite: 11, 16
   80.0 %     8/10   TOTALE
ESITO: comando uscito 0 · copertura 80.0 % · soglia 80 % · SUPERATA
```

## Codici di uscita

| Codice | Significato |
|---|---|
| 0 | copertura pari o sopra la soglia e comando uscito con 0 |
| 1 | `--autotest` è fallito, oppure errore interno (traceback) |
| 2 | uso sbagliato, un file da misurare, il comando o la cartella di `--json` non esiste, oppure Python è più vecchio del 3.12 |
| 3 | copertura sotto la soglia |
| 4 | il comando misurato è uscito con un codice diverso da 0 o è terminato con un'eccezione non gestita (la copertura si stampa comunque) |

Le percentuali sono troncate al decimo, non arrotondate (79,96 si stampa 79.9): il rapporto non mostra mai raggiunta
una soglia che non lo è. La soglia si confronta con il valore esatto: con una soglia a due decimali la cifra stampata
può sembrare più bassa di una soglia raggiunta.

## Limiti

- Serve Python 3.12 o successivo. Provato su Python 3.14, Windows 10; non provato su Linux né su macOS.
- Il comando deve essere un file `.py`. Gira dentro il processo dello strumento e la sua cartella non viene aggiunta a
  `sys.path`: un test che importa lo script come modulo aggiunge da sé la cartella (vedi `esempio/test_conta.py`).
- I processi figli sono seguiti solo se lanciati con `subprocess` e una lista di argomenti, senza `shell=True`, con lo
  stesso interprete e uno script il cui nome finisce in `.py`. I figli lanciati con `python -m ...` o
  `python -c ...`, gli script senza estensione `.py` e i processi di `multiprocessing` girano normalmente ma non vengono
  misurati. Le righe eseguite da un figlio ucciso o chiuso con `os._exit` non vengono contate.
- Se il comando chiude il processo con `os._exit`, lo sostituisce con `os.exec*` o viene interrotto con Ctrl+C, il
  rapporto non viene stampato e il codice di uscita non è quello dello strumento: usato come cancello, controllare anche
  che la riga `ESITO:` ci sia.
- Su Windows i nomi dei file nel rapporto e i percorsi nel JSON sono in minuscolo.
- Mentre il comando gira, `subprocess.Popen.__init__` è sostituito nel processo (e in ogni figlio seguito) per far
  passare i figli Python dallo strumento; il comando gira con `runpy`, quindi i suoi `atexit` scattano dopo il rapporto.
- Lo strumento in sé non scrive nulla fuori dal file di `--json` e da una cartella temporanea (Python può comunque
  creare `__pycache__` per i moduli importati dai test).

## Licenza

MIT, vedi [LICENSE](LICENSE). Autore: Gianluca Vega.
