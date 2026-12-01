"""copertura.py v1.2 del 01/12/2026 (v1.2: correzioni elencate in fondo; v1.1 del 18/11/2026: --somma per la copertura complessiva di più file di test) - COPERTURA DELLE RIGHE di script Python, solo libreria standard (Python 3.12+).

Perché: dove coverage.py non c'è e non si può installare nulla, questo strumento misura la copertura delle righe
con la sola libreria standard e la confronta con una soglia.

Autore: Gianluca Vega · Licenza: MIT (file LICENSE).

Uso (da qualsiasi cartella; percorsi interi o relativi alla cartella corrente):
    py -3 -I -X utf8 copertura.py --misura A.py[,B.py] [--soglia 70] [--json esito.json] -- comando.py [argomenti...]
    py -3 -I -X utf8 copertura.py --autotest
    py -3 -I -X utf8 copertura.py --somma a.json b.json [--soglia 70]     (complessiva: unione delle misure --json)
Esempio: py -3 -I -X utf8 copertura.py --misura esempio/conta.py --soglia 80 -- esempio/test_conta.py

Come funziona:
- esegue comando.py in questo processo (runpy, __name__ = "__main__", stessi argomenti) e conta con sys.monitoring le righe
  dei file in --misura (ogni riga una volta sola: costo quasi nullo);
- SEGUE I FIGLI: i subprocess che lanciano un .py con lo stesso interprete vengono rilanciati attraverso questo strumento,
  con gli stessi flag (-I, -X utf8…), stessa cartella, stesso stdout e codice di uscita; ogni figlio scrive le sue righe in una
  cartella temporanea, il padre le somma;
- RICONOSCE LE COPIE: un file con lo stesso nome e lo stesso contenuto byte per byte di un file misurato (i test che copiano lo
  script in una cartella temporanea) conta per l'originale;
- righe eseguibili = righe dei code object compilati dal sorgente (le stesse che l'interprete può eseguire); copertura di
  riga, non di ramo.
Uscite: 0 copertura ≥ soglia e comando ok · 3 sotto soglia · 4 il comando misurato è uscito ≠ 0 o è terminato con
un'eccezione (la copertura si stampa comunque) · 2 uso sbagliato, file da misurare, comando o cartella di --json
inesistente, Python più vecchio del 3.12 · 1 autotest fallito o errore interno (traceback). Lo strumento non scrive
nulla fuori da --json e dalla cartella temporanea.
Limiti: un comando che chiude il processo con os._exit o lo sostituisce con os.exec*, o interrotto con Ctrl+C, esce senza
rapporto; le righe di un figlio ucciso o chiuso con os._exit non si contano; multiprocessing, i figli lanciati con -m o -c
e gli script che non finiscono in .py girano normalmente ma non sono misurati; i percorsi di --misura non contengono
virgole; su Windows i nomi nel rapporto e i percorsi nel JSON sono in minuscolo. Le percentuali sono troncate al decimo
(79,96 si stampa 79.9): il rapporto non mostra mai raggiunta una soglia che non lo è; la soglia si confronta con il
valore esatto.
v1.2: un figlio con un solo flag dell'interprete (-u) parte e viene seguito; i figli con -m o -c (anche attaccati, come
-mmodulo o -Ic) e gli script non .py restano come sono; un figlio seguito vede lo stesso sys.path del lancio diretto;
un'eccezione nel comando dà il rapporto e l'uscita 4 (prima uscita 1 senza rapporto); aiuto e rapporto non cadono più su
un'uscita rediretta senza -X utf8; un --json relativo resta nella cartella di lancio e la sua cartella si controlla prima
di eseguire; un comando che sostituisce sys.stdout non nasconde il rapporto; sys.exit(True) è l'uscita 1; percentuali
troncate; messaggio chiaro sotto il 3.12.
"""
import argparse, atexit, json, os, runpy, subprocess, sys, tempfile, traceback, types
from pathlib import Path

QUESTO = os.path.abspath(__file__)
STATO = {"bersagli": {}, "righe": {}, "alias": {}, "cartella": None, "errori": {}}  # bersagli: chiave → bytes del sorgente


def chiave(p):
    return os.path.normcase(os.path.abspath(p))


def eseguibili(sorgente: bytes, nome: str) -> set:
    code = compile(sorgente, nome, "exec")
    righe, pila = set(), [code]
    while pila:
        c = pila.pop()
        righe |= {r for _, _, r in c.co_lines() if r}
        pila += [k for k in c.co_consts if isinstance(k, types.CodeType)]
    return righe


def bersaglio_di(nomefile):
    """chiave del file misurato a cui conta nomefile (se stesso o copia identica), altrimenti None; con cache."""
    al = STATO["alias"]
    if nomefile in al:
        return al[nomefile]
    k = chiave(nomefile)
    esito = k if k in STATO["bersagli"] else None
    if esito is None:
        for kb, dati in STATO["bersagli"].items():
            if os.path.basename(kb) == os.path.basename(k):
                try:
                    if Path(nomefile).read_bytes() == dati:
                        esito = kb
                        break
                except OSError:
                    pass
    al[nomefile] = esito
    return esito


def avvia_monitor():
    mon = sys.monitoring
    tid = mon.COVERAGE_ID
    mon.use_tool_id(tid, "copertura")

    def riga(code, n):
        kb = bersaglio_di(code.co_filename)
        if kb:
            STATO["righe"].setdefault(kb, set()).add(n)
        return mon.DISABLE

    mon.register_callback(tid, mon.events.LINE, riga)
    mon.set_events(tid, mon.events.LINE)


def ferma_monitor():
    mon = sys.monitoring
    mon.set_events(mon.COVERAGE_ID, 0)
    mon.free_tool_id(mon.COVERAGE_ID)


def script_del_figlio(args):
    """indice dello script .py nella riga di comando dell'interprete; None con -m, -c (anche attaccati o raggruppati),
    «-», opzioni lunghe o script che non finisce in .py: in quei casi il figlio resta com'è (v1.2)."""
    j = 1
    while j < len(args):
        x = str(args[j])
        if not x.startswith("-") or x == "-":
            return j if x.lower().endswith(".py") else None
        if x.startswith("--"):
            return None
        for n, ch in enumerate(x[1:], 1):
            if ch in "mc":
                return None
            if ch in "WX":  # opzione con valore: il resto del gettone oppure il gettone dopo
                if n == len(x) - 1:
                    j += 1
                break
        j += 1
    return None


def tollera(attiva: bool):
    """v1.2: i messaggi dello strumento (aiuto, rapporto) non cadono su un carattere fuori dalla codifica dell'uscita;
    mentre gira il comando misurato i flussi tornano com'erano."""
    for nome in ("stdout", "stderr"):
        flusso = getattr(sys, nome)
        riconfigura = getattr(flusso, "reconfigure", None)
        if not riconfigura:
            continue
        if attiva:
            STATO["errori"].setdefault(nome, getattr(flusso, "errors", None) or "strict")
            riconfigura(errors="replace")
        elif nome in STATO["errori"]:
            riconfigura(errors=STATO["errori"][nome])


def aggancia_figli():
    """i subprocess Python che lanciano un .py passano da questo strumento (anche i nipoti)."""
    originale = subprocess.Popen.__init__
    py = chiave(sys.executable)

    def init(self, args, *a, **k):
        if isinstance(args, (list, tuple)) and args and not k.get("shell") and chiave(str(args[0])) == py:
            args = list(args)
            i = script_del_figlio(args)  # v1.2: con -m, -c o uno script non .py il figlio resta com'è
            flag = [str(x) for x in args[1:i]] if i else []
            if i and chiave(str(args[i])) != chiave(QUESTO):
                args = [args[0], *flag, QUESTO, "--figlio", STATO["cartella"],  # v1.2: «--flag=» regge anche un solo flag (-u)
                        "--misura", ",".join(STATO["bersagli"]), "--flag=" + " ".join(flag), "--", *args[i:]]
        return originale(self, args, *a, **k)

    subprocess.Popen.__init__ = init


def salva_figlio():
    f = Path(STATO["cartella"]) / f"{os.getpid()}-{id(STATO)}.json"
    f.write_text(json.dumps({k: sorted(v) for k, v in STATO["righe"].items()}), encoding="utf-8")


def esegui(comando, argomenti, flag=""):
    """lancia comando.py come __main__ in questo processo; restituisce il codice di uscita."""
    script = os.path.abspath(comando)
    sys.argv = [comando, *argomenti]
    if "-I" not in flag.split() and "-P" not in flag.split():
        if sys.path and chiave(sys.path[0]) == chiave(os.path.dirname(QUESTO)):
            sys.path[0] = os.path.dirname(script)  # v1.2: al posto della cartella dello strumento, non in più
        else:
            sys.path.insert(0, os.path.dirname(script))  # come l'interprete senza -I/-P
    try:
        runpy.run_path(script, run_name="__main__")
        return 0
    except SystemExit as e:
        c = e.code
        if c is None:
            return 0
        if isinstance(c, int):
            return int(c)  # v1.2: sys.exit(True) è l'uscita 1, non «True»
        print(c, file=sys.stderr)
        return 1
    except Exception:  # v1.2: l'eccezione del comando si stampa come farebbe l'interprete, ma il rapporto esce lo stesso
        traceback.print_exc()
        return 1


def decimi(fatte: int, tot: int) -> float:
    """percentuale troncata al decimo con aritmetica intera (v1.2): 79,96 → 79.9, mai arrotondata in su."""
    return (1000 * fatte // tot) / 10 if tot else 100.0


def intervalli(righe):
    out, s = [], sorted(righe)
    for r in s:
        if out and r == out[-1][1] + 1:
            out[-1][1] = r
        else:
            out.append([r, r])
    return ", ".join(f"{a}" if a == b else f"{a}-{b}" for a, b in out)


def rapporto(soglia):
    tot_e = tot_x = 0
    voci = []
    print(f"\nCOPERTURA DELLE RIGHE (soglia {soglia} %)")
    for kb, dati in STATO["bersagli"].items():
        ese = eseguibili(dati, kb)
        fatte = STATO["righe"].get(kb, set()) & ese
        perc = decimi(len(fatte), len(ese))
        tot_e += len(ese); tot_x += len(fatte)
        mancano = ese - fatte
        voci.append({"file": kb, "eseguibili": len(ese), "eseguite": len(fatte), "percento": perc,
                     "non_eseguite": intervalli(mancano), "righe_eseguite": sorted(fatte)})
        print(f"  {perc:5.1f} %  {len(fatte):4}/{len(ese):<4} {os.path.basename(kb)}")
        if mancano:
            print(f"           righe non eseguite: {intervalli(mancano)}")
    totale = 100.0 * tot_x / tot_e if tot_e else 100.0  # esatto: decide la soglia
    mostrato = decimi(tot_x, tot_e)                      # troncato: è quello che si stampa e si scrive nel JSON
    print(f"  {mostrato:5.1f} %  {tot_x:4}/{tot_e:<4} TOTALE")
    return totale, mostrato, voci


def autotest():
    """modulo finto con righe note, chiamato sia in processo sia da un figlio che lancia una COPIA: valori attesi esatti."""
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        mod = ("import sys\n"                      # 1
               "def usata(x):\n"                   # 2
               "    return x + 1\n"                # 3
               "def mai(x):\n"                     # 4
               "    return x - 1\n"                # 5
               "if __name__ == '__main__':\n"      # 6
               "    print(usata(1))\n"             # 7
               "    sys.exit(0)\n")                # 8
        (d / "bersaglio.py").write_text(mod, encoding="utf-8", newline="")
        (d / "copia").mkdir()
        (d / "copia" / "bersaglio.py").write_text(mod, encoding="utf-8", newline="")
        lancio = ("import subprocess, sys\n"
                  f"r = subprocess.run([sys.executable, '-I', '-X', 'utf8', {str(d / 'copia' / 'bersaglio.py')!r}],"
                  " capture_output=True, text=True)\n"
                  "assert r.stdout.strip() == '2', r\n"
                  "sys.exit(r.returncode)\n")
        (d / "lancio.py").write_text(lancio, encoding="utf-8", newline="")
        r = subprocess.run([sys.executable, "-I", "-X", "utf8", QUESTO, "--misura", str(d / "bersaglio.py"),
                            "--soglia", "70", "--json", str(d / "e.json"), "--", str(d / "lancio.py")],
                           capture_output=True, text=True, encoding="utf-8")
        prove = []
        try:
            e = json.loads((d / "e.json").read_text(encoding="utf-8"))
            v = e["file"][0]
            prove.append(("figlio su copia contato", v["eseguite"] > 0))
            prove.append(("righe eseguibili = 8", v["eseguibili"] == 8))
            prove.append(("non eseguite = solo la 5", v["non_eseguite"] == "5"))
            prove.append(("percentuale 87,5", v["percento"] == 87.5))
            prove.append(("uscita 0 sopra soglia", r.returncode == 0))
        except (OSError, ValueError, KeyError, IndexError) as x:
            prove.append((f"esito leggibile ({x})", False))
        r5 = subprocess.run([sys.executable, "-I", "-X", "utf8", QUESTO, "--somma", str(d / "e.json"), str(d / "e.json"),
                             "--soglia", "70"], capture_output=True, text=True, encoding="utf-8")
        prove.append(("--somma: due misure uguali danno ancora 87,5 % e uscita 0",
                      r5.returncode == 0 and "87.5 %" in r5.stdout))
        r2 = subprocess.run([sys.executable, "-I", "-X", "utf8", QUESTO, "--misura", str(d / "bersaglio.py"),
                             "--soglia", "95", "--", str(d / "lancio.py")], capture_output=True, text=True,
                            encoding="utf-8")  # senza encoding il padre decodifica in cp1252 su Windows
        prove.append(("uscita 3 sotto soglia", r2.returncode == 3))
        r3 = subprocess.run([sys.executable, "-I", "-X", "utf8", QUESTO, "--misura", str(d / "manca.py"),
                             "--", str(d / "lancio.py")], capture_output=True, text=True, encoding="utf-8")
        prove.append(("uscita 2 se il file da misurare manca", r3.returncode == 2))
        (d / "rotto.py").write_text("import sys\nsys.exit(5)\n", encoding="utf-8")
        r4 = subprocess.run([sys.executable, "-I", "-X", "utf8", QUESTO, "--misura", str(d / "bersaglio.py"),
                             "--", str(d / "rotto.py")], capture_output=True, text=True, encoding="utf-8")
        prove.append(("uscita 4 se il comando fallisce", r4.returncode == 4))
        # v1.2: figlio con un solo flag, figlio con -m, eccezione nel comando, aiuto rediretto
        (d / "lancio_u.py").write_text(lancio.replace("'-I', '-X', 'utf8', ", "'-u', "), encoding="utf-8", newline="")
        r6 = subprocess.run([sys.executable, "-I", "-X", "utf8", QUESTO, "--misura", str(d / "bersaglio.py"),
                             "--soglia", "70", "--", str(d / "lancio_u.py")], capture_output=True, text=True, encoding="utf-8")
        prove.append(("figlio con un solo flag (-u) seguito: 87,5 % e uscita 0", r6.returncode == 0 and "87.5 %" in r6.stdout))
        (d / "dati.py").write_text('{"a": 1}\n', encoding="utf-8", newline="")
        (d / "lancio_m.py").write_text(
            "import subprocess, sys\n"
            f"r = subprocess.run([sys.executable, '-m', 'json.tool', {str(d / 'dati.py')!r}], capture_output=True, text=True)\n"
            "assert r.returncode == 0 and r.stdout.strip().startswith('{'), r\n", encoding="utf-8", newline="")
        r7 = subprocess.run([sys.executable, "-I", "-X", "utf8", QUESTO, "--misura", str(d / "bersaglio.py"),
                             "--soglia", "0", "--", str(d / "lancio_m.py")], capture_output=True, text=True, encoding="utf-8")
        prove.append(("figlio con -m lasciato com'è: uscita 0", r7.returncode == 0))
        (d / "eccezione.py").write_text("raise ValueError('prova')\n", encoding="utf-8", newline="")
        r8 = subprocess.run([sys.executable, "-I", "-X", "utf8", QUESTO, "--misura", str(d / "bersaglio.py"),
                             "--", str(d / "eccezione.py")], capture_output=True, text=True, encoding="utf-8")
        prove.append(("eccezione nel comando: uscita 4 e rapporto stampato", r8.returncode == 4 and "ESITO:" in r8.stdout))
        r9 = subprocess.run([sys.executable, "-I", QUESTO, "--help"], capture_output=True)
        prove.append(("--help rediretto senza -X utf8: uscita 0", r9.returncode == 0))
    for nome, ok in prove:
        print(("ok  " if ok else "KO  ") + nome)
    buone = sum(ok for _, ok in prove)
    print(f"autotest {buone}/{len(prove)}")
    if buone != len(prove):
        print(r.stdout[-1500:], r.stderr[-1500:])
    return 0 if buone == len(prove) else 1


def main():
    if sys.version_info < (3, 12):  # v1.2: sys.monitoring non c'è prima del 3.12
        print("ESITO: serve Python 3.12 o successivo"); return 2
    if "--" in sys.argv:
        i = sys.argv.index("--")
        mie, comando = sys.argv[1:i], sys.argv[i + 1:]
    else:
        mie, comando = sys.argv[1:], []
    tollera(True)  # v1.2: l'aiuto ha caratteri fuori da cp1252; rediretto senza -X utf8 cadeva
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--misura", help="file .py da misurare, separati da virgola")
    ap.add_argument("--soglia", type=float, default=70.0)
    ap.add_argument("--json", help="scrive qui l'esito in JSON")
    ap.add_argument("--autotest", action="store_true")
    ap.add_argument("--somma", nargs="+", metavar="ESITO.json",
                    help="v1.1: copertura complessiva unendo le righe eseguite di più misure --json (più file di test)")
    ap.add_argument("--figlio", help=argparse.SUPPRESS)
    ap.add_argument("--flag", default="", help=argparse.SUPPRESS)
    a = ap.parse_args(mie)
    if a.json:  # v1.2: fissato prima del comando, che può cambiare cartella
        a.json = os.path.abspath(a.json)
        if not os.path.isdir(os.path.dirname(a.json)):
            print(f"ESITO: cartella di --json inesistente: {a.json}"); return 2
    if a.autotest:
        return autotest()
    if a.somma:  # v1.1: unione delle righe eseguite per file, poi lo stesso rapporto
        uscite_cmd = 0
        for j in a.somma:
            try:
                e = json.loads(Path(j).read_text(encoding="utf-8"))
            except (OSError, ValueError) as x:
                print(f"ESITO: esito illeggibile {j}: {x}"); return 2
            uscite_cmd = uscite_cmd or e.get("uscita_comando", 0)
            for v in e.get("file", []):
                if "righe_eseguite" not in v:
                    print(f"ESITO: {j} è di una versione senza righe_eseguite: rimisura"); return 2
                kb = v["file"]
                if kb not in STATO["bersagli"]:
                    if not os.path.isfile(kb):
                        print(f"ESITO: file misurato non più presente: {kb}"); return 2
                    STATO["bersagli"][kb] = Path(kb).read_bytes()
                STATO["righe"].setdefault(kb, set()).update(v["righe_eseguite"])
        totale, mostrato, voci = rapporto(a.soglia)
        esito = 4 if uscite_cmd else (0 if totale >= a.soglia else 3)
        print(f"ESITO: somma di {len(a.somma)} misure · copertura {mostrato:.1f} % · soglia {a.soglia:g} % · "
              + {0: "SUPERATA", 3: "SOTTO SOGLIA", 4: "UN COMANDO ERA FALLITO"}[esito])
        return esito
    if not a.misura or not comando:
        ap.print_usage(); print("serve --misura FILE e, dopo --, il comando .py da eseguire"); return 2
    for p in a.misura.split(","):
        if not os.path.isfile(p):
            print(f"ESITO: file da misurare inesistente: {p}"); return 2
        STATO["bersagli"][chiave(p)] = Path(p).read_bytes()
    if not os.path.isfile(comando[0]):
        print(f"ESITO: comando inesistente: {comando[0]}"); return 2

    if a.figlio:  # processo figlio: misura, salva, esce con il codice del comando
        STATO["cartella"] = a.figlio
        aggancia_figli()
        atexit.register(salva_figlio)
        avvia_monitor()
        tollera(False)
        # v1.2: isolamento letto dall'interprete, non dal testo dei flag (regge anche i flag raggruppati come -IB)
        return esegui(comando[0], comando[1:], "-I" if (sys.flags.isolated or sys.flags.safe_path) else "")

    with tempfile.TemporaryDirectory(prefix="copertura_") as cart:
        STATO["cartella"] = cart
        aggancia_figli()
        avvia_monitor()
        uscita, errori = sys.stdout, sys.stderr
        tollera(False)
        uscita_cmd = esegui(comando[0], comando[1:], "-I")
        sys.stdout, sys.stderr = uscita, errori  # v1.2: un comando che li sostituisce non nasconde il rapporto
        tollera(True)
        ferma_monitor()
        for f in Path(cart).glob("*.json"):
            for kb, righe in json.loads(f.read_text(encoding="utf-8")).items():
                STATO["righe"].setdefault(kb, set()).update(righe)
    sys.stdout.flush()
    totale, mostrato, voci = rapporto(a.soglia)
    esito = 4 if uscita_cmd else (0 if totale >= a.soglia else 3)
    print(f"ESITO: comando uscito {uscita_cmd} · copertura {mostrato:.1f} % · soglia {a.soglia:g} % · "
          + {0: "SUPERATA", 3: "SOTTO SOGLIA", 4: "COMANDO FALLITO"}[esito])
    if a.json:
        Path(a.json).write_text(json.dumps({"totale": mostrato, "soglia": a.soglia, "uscita_comando": uscita_cmd,
                                            "esito": esito, "file": voci}, ensure_ascii=False, indent=1),
                                encoding="utf-8", newline="\n")
    return esito


if __name__ == "__main__":
    sys.exit(main())
