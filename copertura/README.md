# copertura.py

Line coverage for Python scripts, standard library only. One file, nothing to install.

*Italiano: [README.it.md](README.it.md)*

## What it is for

Use it where `coverage.py` is not available and you cannot (or do not want to) install anything. It runs your test script,
counts which lines of the files you name were executed (`sys.monitoring`, Python 3.12+), prints the lines that never ran
and compares the total with a threshold. The exit code makes it usable as a gate in a script or a pipeline.

- It follows child processes: a `subprocess` call that starts a `.py` file with the same interpreter is measured too
  (with the exceptions listed under Limits).
- It recognises copies: a file with the same name and the same bytes as a measured file (tests that copy the script into
  a temporary folder) counts for the original.
- Line coverage, not branch coverage.

Messages and `--help` are in Italian.

## Usage

```
python copertura.py --misura A.py[,B.py] [--soglia 70] [--json result.json] -- command.py [arguments...]
python copertura.py --somma a.json b.json [--soglia 70]
python copertura.py --autotest
```

(`python3` on Linux and macOS.)

- `--misura` files to measure, comma separated (paths must not contain commas).
- `--soglia` threshold in percent (default 70).
- `--json` also writes the result to a JSON file. The file contains the absolute paths of the measured files.
- `--somma` overall coverage from several `--json` results (several test files): the executed lines are merged per file.
  The measured files must still be at the same paths, unchanged.
- `--autotest` self-test with known expected values.
- Everything after `--` is the script to run and its arguments.

On Windows with the launcher: `py -3 -I -X utf8 copertura.py ...`

## Example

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

("righe non eseguite" = lines not executed.)

## Exit codes

| Code | Meaning |
|---|---|
| 0 | coverage at or above the threshold and the command exited 0 |
| 1 | `--autotest` failed, or an internal error (traceback) |
| 2 | wrong usage, a file to measure, the command or the folder of `--json` does not exist, or Python is older than 3.12 |
| 3 | coverage below the threshold |
| 4 | the measured command exited with a non-zero code or ended with an uncaught exception (coverage is printed anyway) |

Percentages are truncated to one decimal, not rounded (79.96 is printed as 79.9), so the report never shows a threshold
as reached when it is not. The threshold is checked against the exact value, so with a two-decimal threshold the
printed figure can look lower than a threshold that was reached.

## Limits

- Python 3.12 or later is required. Tested on Python 3.14, Windows 10; not tested on Linux or macOS.
- The command must be a `.py` file. It runs inside the tool's process, and its own folder is not added to `sys.path`:
  a test that imports the script as a module adds the folder itself (see `esempio/test_conta.py`).
- Child processes are followed only when started through `subprocess` with a list of arguments, without `shell=True`,
  with the same interpreter and a script whose name ends in `.py`. Children started with `python -m ...` or
  `python -c ...`, scripts without the `.py` extension and `multiprocessing` workers run normally but are not measured.
  Lines run by a child that is killed or ends with `os._exit` are not counted.
- If the command ends the process with `os._exit`, replaces it with `os.exec*` or is interrupted with Ctrl+C, no report
  is printed and the exit code is not the tool's: when used as a gate, also check that the `ESITO:` line is present.
- On Windows, file names in the report and paths in the JSON are lower-cased.
- While the command runs, `subprocess.Popen.__init__` is replaced in the process (and in every followed child) so that
  Python children are re-routed through the tool; the command runs through `runpy`, so its `atexit` handlers run after
  the report.
- The tool itself writes nothing outside the `--json` file and a temporary folder (Python may still create
  `__pycache__` for the modules your tests import).

## License

MIT, see [LICENSE](LICENSE). Author: Gianluca Vega.
