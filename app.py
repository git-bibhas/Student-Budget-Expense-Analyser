"""
app.py  -  the menu you actually run:    python app.py

Student Expense & Budget Analyzer  |  Bennett University  |  2026CSAE100

Files
  secure_store.py  sign-up / sign-in / encryption      (Member 1)
  finance.py       income, needs vs wants, variance,
                   recurring costs, advice             (Member 2)
  app.py           screens and input checking          (written together)
"""

import getpass
import time
from datetime import date

import finance as fin
import secure_store as store

IDLE_LIMIT = 600      # seconds of silence before we sign the user out
MAX_TRIES = 3
RULE = "=" * 46
DATE_PROMPT = "  Date (YYYY-MM-DD or DD-MM-YYYY, Enter = today): "
inr = fin.inr


# ----------------------------------------------------------------------
# little input helpers
# ----------------------------------------------------------------------
def ask_amount(prompt, allow_blank=False, allow_zero=False):
    while True:
        raw = input(prompt).strip()
        if raw == "" and allow_blank:
            return None
        try:
            return fin.clean_amount(raw, allow_zero=allow_zero)
        except ValueError as err:
            print("   ", err)


def ask_date(prompt=DATE_PROMPT):
    while True:
        raw = input(prompt).strip()
        if raw == "":
            return date.today()
        try:
            return fin.parse_date(raw)
        except ValueError as err:
            print("   ", err)


def ask_month():
    while True:
        raw = input("  Month (YYYY-MM, Enter = this month): ").strip()
        if raw == "":
            return date.today().isoformat()[:7]
        try:
            return fin.parse_date(raw + "-01").isoformat()[:7]
        except ValueError:
            print("    Use the format YYYY-MM, e.g. 2026-11.")


def valid_choice(raw, count):
    """True when raw is a whole number from 1 to count."""
    return raw.isdigit() and 1 <= int(raw) <= count


def pick(options, label="  Choose a number: "):
    for i, opt in enumerate(options, 1):
        print(f"    {i}. {opt}")
    while True:
        raw = input(label).strip()
        if valid_choice(raw, len(options)):
            return options[int(raw) - 1]
        print(f"    Please type a number from 1 to {len(options)}.")


def pick_category():
    everything = fin.NEEDS + fin.WANTS
    print("   NEEDS")
    for i, c in enumerate(fin.NEEDS, 1):
        print(f"    {i:>2}. {c}")
    print("   WANTS")
    for i, c in enumerate(fin.WANTS, len(fin.NEEDS) + 1):
        print(f"    {i:>2}. {c}")
    while True:
        raw = input("  Category number: ").strip()
        if valid_choice(raw, len(everything)):
            return everything[int(raw) - 1]
        print(f"    Please type a number from 1 to {len(everything)}.")


def bar(percent, width=20):
    filled = max(0, min(width, round(percent / 100 * width)))
    return "[" + "#" * filled + "-" * (width - filled) + "]"


def yes(prompt):
    return input(prompt).strip().lower() in ("y", "yes")


# ----------------------------------------------------------------------
# the signed-in workspace
# ----------------------------------------------------------------------
class Workspace:
    def __init__(self, session, data):
        self.session = session
        self.data = data
        self.last_seen = time.monotonic()

    def save(self):
        store.save_data(self.session, self.data)

    def touch(self):
        self.last_seen = time.monotonic()

    def idle_too_long(self):
        return time.monotonic() - self.last_seen > IDLE_LIMIT

    def close(self):
        self.session.end()
        self.data = None


# ----------------------------------------------------------------------
# sign up / sign in
# ----------------------------------------------------------------------
def do_sign_up():
    print("\n-- Create account --")
    name = input("  Username (3-20 letters/digits/_): ").strip()
    if not store.valid_username(name):
        print("  Username must start with a letter and be 3-20 letters, "
              "digits or _.")
        return None
    pw = getpass.getpass("  Password (min 8, letters + digits): ")
    problem = store.password_problem(pw)
    if problem:
        print("  Password too weak.", problem)
        return None
    if getpass.getpass("  Repeat password: ") != pw:
        print("  The two passwords did not match.")
        return None
    try:
        session = store.create_user(name, pw)
    except ValueError as err:
        print("  ", err)
        return None
    data = fin.new_account()
    store.save_data(session, data)
    print("\n  Account created. Your data file is encrypted with your "
          "password.")
    print("  There is no password recovery: if you forget it, the data "
          "stays locked.")
    return Workspace(session, data)


def do_sign_in():
    print("\n-- Sign in --")
    name = input("  Username: ").strip()
    session = None
    for attempt in range(1, MAX_TRIES + 1):
        pw = getpass.getpass("  Password: ")
        try:
            session = store.sign_in(name, pw)
        except store.AuthError as err:
            print(f"  {err} ({MAX_TRIES - attempt} attempt(summary) left)")
            continue          # wrong password: ask again
        break                 # right password: stop asking
    if session is None:
        print("  Too many wrong attempts. Pausing for a few seconds...")
        time.sleep(5)
        return None
    try:
        data = store.load_data(session) or fin.new_account()
    except store.DataError as err:
        print("  ", err)
        session.end()
        return None
    print(f"\n  Welcome back, {session.username.title()}!")
    return Workspace(session, data)


# ----------------------------------------------------------------------
# 1. income
# ----------------------------------------------------------------------
def add_income_ui(ws):
    print("\n-- Add income --")
    source = pick(fin.INCOME_SOURCES)
    amount = ask_amount("  Amount (Rs.): ")
    when = ask_date()
    fin.add_income(ws.data, when, source, amount)
    ws.save()
    month = when.isoformat()[:7]
    month_total = fin.total(fin.in_month(ws.data["income"], month))
    print(f"  Saved {inr(amount)} from {source}.")
    print(f"  Income logged for {month} so far: {inr(month_total)}")


# ----------------------------------------------------------------------
# 2. expenses (+ instant budget feedback)
# ----------------------------------------------------------------------
def budget_feedback(data, category, month):
    month_rows = fin.in_month(data["expenses"], month)
    spent_cats = fin.by_key(month_rows, "category")
    limit = data["budgets"].get(category)
    if limit is not None:
        spent = spent_cats.get(category, 0)
        state = fin.budget_state(limit, spent)
        if state == "leak":
            print(f"  [LEAK] {category} is {inr(spent - limit)} over "
                  "its budget.")
        elif state == "tight":
            print(f"  [WARNING] {category}: {spent / limit * 100:.0f}% of "
                  f"budget used, {inr(limit - spent)} left.")
        else:
            print(f"  {category}: {inr(limit - spent)} left of "
                  f"{inr(limit)}.")
    overall = sum(data["budgets"].values())
    if overall:
        spent_all = fin.total(month_rows)
        if spent_all >= overall:
            print(f"  [ALERT] Total spending {inr(spent_all)} has reached "
                  f"your overall limit {inr(overall)}.")
        elif spent_all >= fin.WARN_AT * overall:
            print(f"  [WARNING] {spent_all / overall * 100:.0f}% of your "
                  "overall monthly limit is used.")


def add_expense_ui(ws):
    print("\n-- Add expense --")
    category = pick_category()
    amount = ask_amount("  Amount (Rs.): ")
    when = ask_date()
    note = input("  Note (optional): ")
    fin.add_expense(ws.data, when, category, amount, note)
    ws.save()
    print(f"  Saved {inr(amount)} under {category} "
          f"({fin.kind_of(category)}).")
    budget_feedback(ws.data, category, when.isoformat()[:7])


# ----------------------------------------------------------------------
# 3. budgets
# ----------------------------------------------------------------------
def budgets_ui(ws):
    print("\n-- Monthly category budgets --")
    month = date.today().isoformat()[:7]
    income = fin.total(fin.in_month(ws.data["income"], month))
    if income > 0:
        guide = fin.split_guide(income)
        print(f"  50/30/20 guide for {inr(income)}: needs up to "
              f"{inr(guide['needs'])}, wants up to {inr(guide['wants'])}, "
              f"save {inr(guide['save'])}.")
    print("  Type a limit to set it, press Enter to keep it, "
          "or 0 to remove it.")
    for cat in fin.NEEDS + fin.WANTS:
        current = ws.data["budgets"].get(cat)
        label = inr(current) if current is not None else "not set"
        amount = ask_amount(f"  {cat:<16}[{label}]: ",
                            allow_blank=True, allow_zero=True)
        if amount is not None:
            fin.set_budget(ws.data, cat, amount)
    ws.save()
    total_limit = sum(ws.data["budgets"].values())
    print(f"  Saved. Total monthly limit: {inr(total_limit)}")


# ----------------------------------------------------------------------
# 4. recurring + semester costs
# ----------------------------------------------------------------------
def show_recurring(data):
    if not data["recurring"]:
        print("  Nothing set up yet.")
        return
    today = date.today()
    print(f"  {'#':<3}{'Name':<20}{'Amount':>13}  {'Every':<10}"
          f"{'Due':<12}{'In':>6}{'Set aside/mo':>16}")
    for n, item in enumerate(data["recurring"], 1):
        due = date.fromisoformat(item["next_due"])
        left = (due - today).days
        share = inr(fin.monthly_share(item))
        print(f"  {n:<3}{item['name'][:19]:<20}"
              f"{inr(item['amount']):>13}  {item['frequency']:<10}"
              f"{item['next_due']:<12}{left:>5}d{share:>16}")
    print("  Total to set aside every month: "
          f"{inr(fin.reserve_per_month(data))}")


def add_recurring_ui(ws):
    name = input("  Name (e.g. Semester fee, Laptop EMI): ").strip()
    amount = ask_amount("  Amount per payment (Rs.): ")
    print("  How often is it paid?")
    freq = pick(list(fin.FREQUENCIES))
    print("  Is it a need or a want?")
    kind = pick(["need", "want"])
    due = ask_date("  Next due date (YYYY-MM-DD or DD-MM-YYYY): ")
    try:
        fin.add_recurring(ws.data, name, amount, freq, kind, due)
    except ValueError as err:
        print("   ", err)
        return
    ws.save()
    monthly = amount / fin.FREQUENCIES[freq]
    print(f"  Added. Set aside {inr(monthly)} a month for it.")


def change_recurring_ui(ws, choice):
    raw = input("  Which number? ").strip()
    if not valid_choice(raw, len(ws.data["recurring"])):
        print("    No such number.")
        return
    idx = int(raw) - 1
    if choice == "2":
        new_due = fin.mark_paid(ws.data, idx, date.today())
        ws.save()
        print("  Logged as paid from your reserve. "
              f"Next due: {new_due.isoformat()}")
    elif yes("  Remove it for good? (y/n): "):
        ws.data["recurring"].pop(idx)
        ws.save()
        print("  Removed.")


def recurring_ui(ws):
    while True:
        print("\n-- Recurring & semester costs --")
        print("  Spread big or repeating bills (fees, EMIs, annual plans) "
              "over the months")
        print("  they cover, so a single bill never wrecks one month.")
        show_recurring(ws.data)
        print("\n    1. Add a cost   2. Mark one as paid   "
              "3. Remove one   4. Back")
        choice = input("  Choice: ").strip()
        if choice == "4":
            break
        if choice == "1":
            add_recurring_ui(ws)
        elif choice in ("2", "3") and ws.data["recurring"]:
            change_recurring_ui(ws, choice)
        else:
            print("    Choose 1-4 (and add something first for options "
                  "2-3).")


# ----------------------------------------------------------------------
# 5. report
# ----------------------------------------------------------------------
def print_income(summary):
    print("\nINCOME")
    if summary["income_by_source"]:
        for src, amt in summary["income_by_source"].items():
            print(f"  {src:<30}{inr(amt):>20}")
    else:
        print("  (none logged)")
    print(f"  {'Total income':<30}{inr(summary['income']):>20}")


def print_spending(summary):
    cats = summary["by_category"]
    print("\nDAY-TO-DAY SPENDING")
    groups = (("NEEDS", fin.NEEDS, summary["needs_spend"]),
              ("WANTS", fin.WANTS, summary["wants_spend"]))
    for title, group, subtotal in groups:
        print(f"  {title:<30}{inr(subtotal):>20}")
        for cat in group:
            if cat in cats:
                print(f"     {cat:<27}{inr(cats[cat]):>20}")
    print(f"  {'Total spending':<30}{inr(summary['spend']):>20}")


def print_reserve(data, summary):
    print("\nRESERVE FOR RECURRING & SEMESTER COSTS")
    if data["recurring"]:
        for item in data["recurring"]:
            share = inr(fin.monthly_share(item))
            print(f"  {item['name'][:26]:<30}{share:>20}  /month")
        print(f"  {'Set aside this month':<30}{inr(summary['reserve']):>20}")
    else:
        print("  (none set up)")
    for paid in summary["paid_from_reserve"]:
        print(f"  paid from reserve: {paid['name']} "
              f"{inr(paid['amount'])} on {paid['date']}")


def print_variance(data, summary):
    print("\nBUDGET VARIANCE   (Budget - Actual, negative = leak)")
    if not summary["variance"]:
        print("  (no budgets and no spending yet)")
        return
    print(f"  {'Category':<17}{'Budget':>13}{'Actual':>13}"
          f"{'Variance':>14}  Status")
    for row in summary["variance"]:
        budget = inr(row["budget"]) if row["budget"] is not None else "-"
        gap = inr(row["variance"]) if row["variance"] is not None else "-"
        print(f"  {row['category']:<17}{budget:>13}"
              f"{inr(row['actual']):>13}{gap:>14}  {row['state'].upper()}")
    unbudgeted, idle, in_use = fin.budget_gaps(data["budgets"],
                                               summary["by_category"])
    if data["budgets"]:
        print(f"  Budgets in use: {in_use} of {len(data['budgets'])}")
    if unbudgeted:
        print("  Spent but no budget: " + ", ".join(unbudgeted))
    if idle:
        print("  Budget but nothing spent: " + ", ".join(idle))


def print_bottom_line(summary):
    line = "-" * 62
    print(f"\nBOTTOM LINE\n  {line}")
    print(f"  {'Income':<38}{inr(summary['income']):>20}")
    print(f"  {'- Total expenses':<38}{inr(summary['spend']):>20}")
    print(f"  {'= Net remaining':<38}{inr(summary['net_remaining']):>20}")
    print(f"  {'- Set aside for recurring costs':<38}"
          f"{inr(summary['reserve']):>20}")
    print(f"  {'= Free cash':<38}{inr(summary['free_cash']):>20}")
    print(f"  {line}")


def print_split_check(summary):
    if summary["income"] <= 0:
        print("\n  Add income for this month to see the 50/30/20 check.")
        return
    print("\n50/30/20 CHECK   (needs incl. reserve, wants incl. reserve, "
          "free)")
    labels = ("Needs", "Wants", "Free")
    percents = (summary["needs_pct"], summary["wants_pct"],
                summary["free_pct"])
    goals = ("max 50%", "max 30%", "min 20%")
    for label, pct, goal in zip(labels, percents, goals):
        print(f"  {label:<6}{bar(max(pct, 0))} {pct:>6.1f}%   ({goal})")


def report_ui(ws):
    print("\n-- Monthly report --")
    month = ask_month()
    summary = fin.summarise_month(ws.data, month)
    print(f"\n{'=' * 62}\n  REPORT FOR {month}\n{'=' * 62}")
    print_income(summary)
    print_spending(summary)
    print_reserve(ws.data, summary)
    print_variance(ws.data, summary)
    print_bottom_line(summary)
    print_split_check(summary)

    top = fin.advice(ws.data, month, date.today())
    if top:
        print("\nTOP ADVICE")
        for tag, text in top[:2]:
            print(f"  [{tag}] {text}")
        print("  (menu option 7 shows all of it)")


# ----------------------------------------------------------------------
# 6. transactions (view, search, delete)
# ----------------------------------------------------------------------
def print_rows(rows):
    print(f"  {'#':<4}{'Date':<12}{'Type':<9}{'Category / source':<18}"
          f"{'Amount':>14}  Note")
    for n, (day, kind, _, rec) in enumerate(rows, 1):
        label = rec["source"] if kind == "income" else rec["category"]
        sign = "+" if kind == "income" else "-"
        shown = sign + inr(rec["amount"])
        kind_name = "income" if kind == "income" else "expense"
        print(f"  {n:<4}{day:<12}{kind_name:<9}{label:<18}"
              f"{shown:>14}  {rec.get('note', '')}")


def search_ui(ws, text):
    rows = fin.search_transactions(ws.data, text)
    word = text.strip().lower()
    if not rows:
        print(f"  Nothing matches '{word}' in any note, category or source.")
        return
    print(f"\n  {len(rows)} match(es) for '{word}' across all months:")
    print_rows(rows)
    spent = sum(rec["amount"] for _, kind, _, rec in rows
                if kind == "expenses")
    print(f"  Spent on matching entries: {inr(spent)}")


def delete_row(ws, row):
    if yes("  Delete it? (y/n): "):
        _, kind, index, _ = row
        ws.data[kind].pop(index)
        ws.save()
        print("  Deleted.")


def transactions_ui(ws):
    print("\n-- Transactions --")
    month = ask_month()
    rows = fin.transaction_rows(ws.data, month)
    if not rows:
        print(f"  Nothing recorded for {month}.")
        return
    print_rows(rows)
    raw = input("\n  Number to delete, or a word to search notes "
                "(Enter = back): ").strip()
    if raw.isdigit():
        if valid_choice(raw, len(rows)):
            delete_row(ws, rows[int(raw) - 1])
        else:
            print("  No such number.")
    elif raw:
        search_ui(ws, raw)


# ----------------------------------------------------------------------
# 7. advice
# ----------------------------------------------------------------------
def advice_ui(ws):
    print("\n-- Financial advice --")
    month = ask_month()
    tips = fin.advice(ws.data, month, date.today())
    print(f"\n  Based on your numbers for {month}:")
    legend = {"!": "ACT NOW", "*": "IMPROVE", "+": "WELL DONE",
              "i": "GOOD TO KNOW"}
    for tag, text in tips:
        print(f"   [{legend[tag]}] {text}")
    if not tips:
        print("   Nothing to flag yet. Log some income and expenses first.")
    print(f"\n  Tip of the day: {fin.daily_tip(date.today())}")
    print("  (General guidance for learning purposes, not professional "
          "financial advice.)")


# ----------------------------------------------------------------------
# menus
# ----------------------------------------------------------------------
def run_workspace(ws):
    actions = {"1": add_income_ui, "2": add_expense_ui, "3": budgets_ui,
               "4": recurring_ui, "5": report_ui, "6": transactions_ui,
               "7": advice_ui}
    try:
        while True:
            print(f"\n{RULE}\n  Signed in as: {ws.session.username}\n{RULE}")
            print("   1. Add income")
            print("   2. Add expense")
            print("   3. Set category budgets")
            print("   4. Recurring & semester costs")
            print("   5. Monthly report")
            print("   6. View / search / delete transactions")
            print("   7. Financial advice")
            print("   8. Sign out")
            choice = input("  Choice: ").strip()
            if ws.idle_too_long():
                print("\n  You were away for over 10 minutes, so you have "
                      "been signed out.")
                return
            ws.touch()
            if choice == "8":
                print("\n  Signed out. Your data stays encrypted on disk.")
                return
            action = actions.get(choice)
            if action:
                action(ws)
            else:
                print("  Please choose a number from 1 to 8.")
    finally:
        ws.close()


def main():
    store.ensure_folder()
    print("\n  STUDENT EXPENSE & BUDGET ANALYZER")
    print("  Your records are encrypted. Sign in to continue.")
    try:
        while True:
            print("\n   1. Sign in\n   2. Create account\n   3. Exit")
            choice = input("  Choice: ").strip()
            if choice == "3":
                print("  Goodbye!")
                break
            if choice == "1":
                ws = do_sign_in()
            elif choice == "2":
                ws = do_sign_up()
            else:
                print("  Please choose 1, 2 or 3.")
                continue
            if ws:
                run_workspace(ws)
    except (EOFError, KeyboardInterrupt):
        print("\n  Closed. Anything already saved is safe and encrypted.")


if __name__ == "__main__":
    main()
