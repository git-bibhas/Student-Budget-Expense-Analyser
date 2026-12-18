# Student Budget & Expense Analyzer

A beginner-friendly, menu-driven Python mini-project that helps students record income and expenses, set category budgets, plan recurring/semester costs, and review monthly spending.

> **Course project:** Computational Thinking and Programming / Python Mini Project  
> **Academic year:** 2026–27  
> **Team:** Bibhas Bhattacharjee and Darsh Jha

## Features

- **Account sign-up and sign-in** with username/password validation.
- **Income recording** with date, source, and amount.
- **Expense recording** with date, category, amount, and optional note; categories are classified as needs or wants.
- **Category budgets** with feedback for spending levels and overspending.
- **Recurring and semester costs** (monthly, quarterly, semester, or annual) with monthly reserve estimates and due-date tracking.
- **Monthly reports** showing income, expenses, remaining balance, needs/wants, recurring reserves, budget variance, and a 50/30/20 guide.
- **Transaction management** to view, search, and delete entries.
- **Rule-based financial tips** based on spending and budget information.
- **Local encrypted storage** for account data.
- **Automated tests** for calculations, validation, date handling, security, and edge cases.

## Project structure

```text
Student-Budget-Expense-Analyzer/
├── app.py             # Console interface, menu, prompts, validation, and feature routing
├── finance.py         # Financial calculations, reports, budget/recurring logic, search, advice
├── secure_store.py    # Accounts, authentication, encrypted local storage, session handling
├── test_app.py        # Automated unit tests
└── README.md           # Project overview and usage guide
```

## Requirements

- Python 3 (tested with Python 3.x)
- No third-party packages are required; the project uses Python's standard library.

## Run the project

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

## Team contributions

- **Bibhas Bhattacharjee:** Menu/UI integration, input validation, automated testing, report preparation, and demonstration coordination (`app.py`, `test_app.py`).
- **Darsh Jha:** Financial calculations, budgets, recurring costs, monthly reports, advice, and secure account/storage implementation (`finance.py`, `secure_store.py`).
- **Both members:** Requirements review, debugging, demo preparation, and final verification.

## Data and security notes

- Data is stored locally, not in an online service.
- The project includes password-derived keys, encrypted data storage, and integrity checking using Python standard-library cryptographic primitives.
- **This is an educational prototype, not production-grade security.** A real application should use a professionally reviewed cryptographic library and secure key-management practices.
- Password recovery is not implemented. Keep the password safe and back up the local data folder if needed.
- The storage directory can be configured using the `EXPENSE_VAULT_DIR` environment variable; otherwise, it uses the project's local `vault_data` directory.

## Future improvements

- Graphical user interface
- Export reports to CSV/PDF
- Charts for spending trends
- Backup and recovery
- Optional recurring-payment reminders
- Stronger security using a vetted encryption library (such as AES-GCM/Fernet)
- More real-world user testing

---

**Built as a Python learning project** to apply core programming concepts to a practical student-finance problem.
