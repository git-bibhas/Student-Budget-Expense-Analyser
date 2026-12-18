# Student Budget & Expense Analyzer

A beginner-friendly Python mini-project that helps students record income and expenses, set category budgets, plan recurring/semester costs, and review monthly spending. It runs as a **menu-driven console app** (`app.py`) or as a **Flask web app** (`web.py`). Both versions share the same calculation and storage code.

> **Course project:** Computational Thinking and Programming / Python Mini Project  
> **Academic year:** 2026–27  

## Features

- **Account sign-up and sign-in** with username/password validation.
- **Income recording** with date, source, and amount.
- **Expense recording** with date, category, amount, and optional note; categories are classified as needs or wants.
- **Category budgets** with feedback for spending levels and overspending.
- **Recurring and semester costs** (monthly, quarterly, semester, or annual) with monthly reserve estimates and due-date tracking.
- **Monthly reports** showing income, expenses, remaining balance, needs/wants, recurring reserves, budget variance, and a 50/30/20 guide.
- **Transaction management** to view, search, and delete entries.
- **Rule-based financial tips** based on spending and budget information.
- **Encrypted storage** for account data, in a Postgres database (Neon) when `DATABASE_URL` is set, otherwise in local files.
- **Web interface (Flask)** with pages for income, expenses, budgets, recurring costs, the monthly report, transactions, and advice, plus CSRF protection on every form.
- **Automated tests** for calculations, validation, date handling, security, and edge cases.

## Project structure

```text
Student-Budget-Expense-Analyzer/
├── app.py             # Console interface, menu, prompts, validation, and feature routing
├── web.py             # Flask web interface (routes, sessions, CSRF protection)
├── templates/         # Jinja2 page templates for the web version
├── static/style.css   # Web stylesheet
├── finance.py         # Financial calculations, reports, budget/recurring logic, search, advice
├── secure_store.py    # Accounts, authentication, encrypted storage (Postgres or files), session handling
├── test_app.py        # Automated unit tests
├── requirements.txt   # Python dependencies for the web version (Flask, psycopg)
└── README.md          # Project overview and usage guide
```

## Requirements

- Python 3 (tested with Python 3.x)
- **Console version:** no third-party packages; it uses only the standard library.
- **Web version:** Flask and psycopg (listed in `requirements.txt`). psycopg is only used when `DATABASE_URL` is set.

## Run the web version

1. Create a virtual environment and install Flask:

   ```bash
   python -m venv .venv
   source .venv/bin/activate      # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. Start the server:

   ```bash
   WEB_LOCAL_COOKIES=1 python web.py      # Windows (PowerShell): $env:WEB_LOCAL_COOKIES=1; python web.py
   ```

3. Open <http://localhost:5000>, create an account, and sign in.

Web configuration (environment variables):

| Variable | Purpose |
|---|---|
| `PORT` | Port to listen on (default `5000`). |
| `SECRET_KEY` | Key used to sign session cookies. If unset, a random key is generated at startup, so sessions reset on restart. Set a fixed value for any shared deployment. |
| `WEB_LOCAL_COOKIES` | Set to any value for plain-HTTP local use (`SameSite=Lax`, non-`Secure` cookies). Without it, cookies are `Secure` and need HTTPS, as in an embedded preview. |
| `FLASK_DEBUG` | Set to enable Flask debug mode. Use for development only. |
| `DATABASE_URL` | Postgres connection string. When set, accounts and encrypted data are stored in the `app_users` and `app_vaults` tables (created automatically on startup). When unset, local files are used. |
| `EXPENSE_VAULT_DIR` | Folder for the file store. Setting it forces file storage even if `DATABASE_URL` is set. |

Notes on how the web version works:

- Your decrypted keys stay on the server in memory for the life of the session; the browser cookie holds only a random session ID. Restarting the server signs everyone out.
- All business logic and encrypted storage are reused unchanged from `finance.py` and `secure_store.py`.

## Run the console version

1. Download or clone the repository and open the project folder in a terminal.
2. Run:

   ```bash
   python app.py
   ```

   On some Windows installations, use `py app.py` if `python` is not recognized.
3. Create an account, then sign in.
4. Choose an option from the workspace menu:

   | Option | Action |
   |---:|---|
   | 1 | Add income |
   | 2 | Add expense |
   | 3 | Set category budgets |
   | 4 | Recurring & semester costs |
   | 5 | Monthly report |
   | 6 | View / search / delete transactions |
   | 7 | Financial advice |
   | 8 | Sign out |

## Run the automated tests

From the project folder, run:

```bash
python -m unittest -v
```

The project's verified test run completed **29 tests successfully**. Tests cover money/input validation, date and month handling, budget thresholds, monthly summaries, recurring-cost calculations, transaction search, advice, authentication, encrypted storage, and integrity checks.

## Example calculations

- **Remaining balance:** income − recorded expenses
- **Budget variance:** budget − actual spending
- **Monthly reserve:** recurring amount divided by its frequency interval (for example, a semester cost spread across the planned months)
- **Budget feedback:** below 80% used is `ok`; at least 80% and up to 100% is `tight`; above 100% is `leak`

The budget thresholds are project rules, not universal financial advice.

## Concepts demonstrated

Variables and data types; input/output; arithmetic, comparison, logical, and membership operators; conditionals; `for` and `while` loops; functions; strings and string methods; lists, dictionaries, sets, and tuples; modules and imports; `enumerate()` and `zip()`; file handling and JSON; exception handling; date handling; classes and objects; validation; and unit testing.

## Data and security notes

- With `DATABASE_URL` set, data lives in Postgres. Each user's records are still encrypted with a key derived from their password, so the database only ever holds ciphertext, salts, and a password check value. Without it, data is stored in local files.
- For local development, `secure_store.py` reads `DATABASE_URL` from `.env.development.local` if it is not already in the environment.
- The project includes password-derived keys, encrypted data storage, and integrity checking using Python standard-library cryptographic primitives.
- **This is an educational prototype, not production-grade security.** A real application should use a professionally reviewed cryptographic library and secure key-management practices.
- Password recovery is not implemented. Keep the password safe and back up the local data folder if needed.
- File storage uses the project's local `vault_data` directory unless `EXPENSE_VAULT_DIR` points elsewhere. The console version (`app.py`) also uses the database when `DATABASE_URL` is set.
- Existing accounts in `vault_data/` are not migrated automatically; they stay in the files and will not appear when the database is active.

## Future improvements

- Export reports to CSV/PDF
- Charts for spending trends
- Backup and recovery
- Optional recurring-payment reminders
- Stronger security using a vetted encryption library (such as AES-GCM/Fernet)
- More real-world user testing

---

**Built as a Python learning project** to apply core programming concepts to a practical student-finance problem.
