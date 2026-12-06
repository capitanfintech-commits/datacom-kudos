# Kudos

A working employee-recognition portal for the Datacom Forage simulation. Employees thank colleagues in a shared feed. Administrators review, hide and delete posts. The approved requirements, design and review decisions are in [SPECIFICATION.md](SPECIFICATION.md).

## Run locally

Requires Python 3.10 or later with SQLite. From the project directory:

```sh
python app.py --demo
```

Open **http://127.0.0.1:8000**. On first launch the terminal prints random demo passwords for Maya and Leo (employees) and Nora (administrator). Sign in as Maya to post a thank-you to Leo, then sign in as Nora to moderate it. An existing database retains its accounts and messages across restarts. To start a separate demo, supply a new filename with `--db`.

## Verify

```sh
python -m unittest -v
```

Tests use temporary databases. No accounts, passwords or live data ship with the repository. The local server is intended for demonstration on the loopback interface.
