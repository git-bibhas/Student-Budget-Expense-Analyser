"""
finance.py  -  all the money maths and the advice engine.
(Member 2's part of the project)

Nothing in here calls input() or print(), so every function can be tested
on its own (see test_app.py).

The account data is one dictionary:
    {
      "income":       [{"date", "source", "amount"}, ...],
      "expenses":     [{"date", "category", "amount", "note"}, ...],
      "budgets":      {"Transport": 1200.0, ...},            # monthly limits
      "recurring":    [{"name", "amount", "frequency", "kind", "next_due"}],
      "reserve_paid": [{"date", "name", "amount", "kind"}, ...]
    }
Dates are stored as ISO text ("2026-11-29") so they save cleanly as JSON.
"""

import calendar
import math
from datetime import date, datetime

NEEDS = ["Hostel/Rent", "Mess/Groceries", "Tuition/Fees", "Transport",
         "Mobile/Internet", "Study Material"]
WANTS = ["Dining Out", "Subscriptions", "Shopping", "Entertainment",
         "Other Wants"]
INCOME_SOURCES = ["Pocket Money", "Scholarship", "Tutoring", "Freelance",
                  "Other"]

# how many months one payment has to last
FREQUENCIES = {"monthly": 1, "quarterly": 3, "semester": 6, "annual": 12}

# the classic 50/30/20 guide, used only as a yardstick
NEEDS_SHARE, WANTS_SHARE, SAVE_SHARE = 0.50, 0.30, 0.20
WARN_AT = 0.80


# ----------------------------------------------------------------------
# small utilities
# ----------------------------------------------------------------------
def inr(x):
    """Rupee text with Indian digit grouping: 150000 -> Rs.1,50,000.00"""
    x = round(x, 2)
    sign = "-" if x < 0 else ""
    whole, frac = f"{abs(x):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    return f"{sign}Rs.{whole}.{frac}"


def clean_amount(raw, allow_zero=False):
    """Turn typed text into a safe positive amount, or raise ValueError."""
    try:
        value = float(str(raw).replace(",", "").strip())
    except ValueError:
        raise ValueError(
            "Enter the amount as a number, e.g. 250 or 99.50.") from None
    if not math.isfinite(value):
        raise ValueError("That is not a usable number.")
    if value < 0:
        raise ValueError("Amount cannot be negative.")
    if value == 0 and not allow_zero:
        raise ValueError("Amount must be more than zero.")
    return round(value, 2)


def parse_date(text):
    """Accepts 2026-11-29, 29-11-2026 or 29/11/2026."""
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(text.strip(), fmt).date()
        except ValueError:
            continue
    raise ValueError("Use YYYY-MM-DD or DD-MM-YYYY, e.g. 2026-11-29.")


def add_months(d, n):
    """Move a date forward n months, clamping the day (31 Jan + 1 = 28 Feb)."""
    year, month0 = divmod(d.year * 12 + d.month - 1 + n, 12)
    month = month0 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def kind_of(category):
    return "need" if category in NEEDS else "want"


# ----------------------------------------------------------------------
# recording things
# ----------------------------------------------------------------------
def new_account():
    return {"income": [], "expenses": [], "budgets": {},
            "recurring": [], "reserve_paid": []}


def add_income(data, when, source, amount):
    if source not in INCOME_SOURCES:
        raise ValueError("Unknown income source.")
    amount = clean_amount(amount)
    data["income"].append({"date": when.isoformat(), "source": source,
                           "amount": amount})


def add_expense(data, when, category, amount, note=""):
    if category not in NEEDS + WANTS:
        raise ValueError("Unknown category.")
    amount = clean_amount(amount)
    data["expenses"].append({"date": when.isoformat(), "category": category,
                             "amount": amount, "note": note.strip()})


def set_budget(data, category, amount):
    """amount 0 removes the budget for that category."""
    if category not in NEEDS + WANTS:
        raise ValueError("Unknown category.")
    amount = clean_amount(amount, allow_zero=True)
    if amount == 0:
        data["budgets"].pop(category, None)
    else:
        data["budgets"][category] = amount


# ----------------------------------------------------------------------
# slicing the records
# ----------------------------------------------------------------------
def in_month(records, month):
    """month looks like '2026-11'."""
    return [r for r in records if r["date"][:7] == month]


def total(records):
    return round(sum(r["amount"] for r in records), 2)


def by_key(records, key):
    out = {}
    for rec in records:
        out[rec[key]] = round(out.get(rec[key], 0) + rec["amount"], 2)
    return out


# ----------------------------------------------------------------------
# recurring + semester costs  (the "reserve")
# ----------------------------------------------------------------------
def add_recurring(data, name, amount, frequency, kind, next_due):
    if frequency not in FREQUENCIES:
        raise ValueError("Unknown frequency.")
    if kind not in ("need", "want"):
        raise ValueError("Kind must be need or want.")
    if not name.strip():
        raise ValueError("Give the cost a name.")
    data["recurring"].append({
        "name": name.strip(), "amount": clean_amount(amount),
        "frequency": frequency, "kind": kind,
        "next_due": next_due.isoformat()})


def monthly_share(item):
    """How much to park every month so the big bill never hurts."""
    return item["amount"] / FREQUENCIES[item["frequency"]]


def reserve_per_month(data, kind=None):
    items = [i for i in data["recurring"] if kind in (None, i["kind"])]
    return round(sum(monthly_share(i) for i in items), 2)


def due_within(data, today, days=30):
    """[(item, days_left)] for bills due soon or already overdue."""
    soon = []
    for item in data["recurring"]:
        left = (date.fromisoformat(item["next_due"]) - today).days
        if left <= days:
            soon.append((item, left))
    return sorted(soon, key=lambda pair: pair[1])


def mark_paid(data, index, paid_on):
    """Log the payment (paid out of the reserve) and roll the due date on."""
    item = data["recurring"][index]
    data["reserve_paid"].append({"date": paid_on.isoformat(),
                                 "name": item["name"],
                                 "amount": item["amount"],
                                 "kind": item["kind"]})
    new_due = add_months(date.fromisoformat(item["next_due"]),
                         FREQUENCIES[item["frequency"]])
    item["next_due"] = new_due.isoformat()
    return new_due


# ----------------------------------------------------------------------
# the analysis
# ----------------------------------------------------------------------
def budget_state(budget, actual):
    if actual > budget:
        return "leak"
    if actual >= WARN_AT * budget:
        return "tight"
    return "ok"


def variance_rows(budgets, spent_by_cat):
    """Budget - Actual for every category that has either one.

    variance < 0  means that category is leaking money.
    """
    rows = []
    for cat in NEEDS + WANTS:
        if cat not in budgets and cat not in spent_by_cat:
            continue
        actual = spent_by_cat.get(cat, 0)
        if cat in budgets:
            rows.append({"category": cat, "budget": budgets[cat],
                         "actual": actual,
                         "variance": round(budgets[cat] - actual, 2),
                         "state": budget_state(budgets[cat], actual)})
        else:
            rows.append({"category": cat, "budget": None, "actual": actual,
                         "variance": None, "state": "no budget"})
    return rows


def split_guide(income):
    """What the 50/30/20 guide would allow for this income."""
    return {"needs": round(income * NEEDS_SHARE, 2),
            "wants": round(income * WANTS_SHARE, 2),
            "save": round(income * SAVE_SHARE, 2)}


def summarise_month(data, month):
    incomes = in_month(data["income"], month)
    expenses = in_month(data["expenses"], month)
    cats = by_key(expenses, "category")

    income = total(incomes)
    spend = total(expenses)
    needs_spend = round(
        sum(v for c, v in cats.items() if kind_of(c) == "need"), 2)
    wants_spend = round(spend - needs_spend, 2)

    reserve_needs = reserve_per_month(data, "need")
    reserve_wants = reserve_per_month(data, "want")
    reserve = round(reserve_needs + reserve_wants, 2)

    net = round(income - spend, 2)            # Income - Total Expenses
    # what is truly free after reserving
    free = round(net - reserve, 2)
    needs_total = round(needs_spend + reserve_needs, 2)
    wants_total = round(wants_spend + reserve_wants, 2)

    def pct(x):
        return round(x / income * 100, 1) if income > 0 else None

    return {
        "month": month, "income": income,
        "income_by_source": by_key(incomes, "source"),
        "by_category": cats, "spend": spend,
        "needs_spend": needs_spend, "wants_spend": wants_spend,
        "reserve": reserve, "reserve_needs": reserve_needs,
        "reserve_wants": reserve_wants,
        "needs_total": needs_total, "wants_total": wants_total,
        "net_remaining": net, "free_cash": free,
        "needs_pct": pct(needs_total), "wants_pct": pct(wants_total),
        "free_pct": pct(free),
        "paid_from_reserve": in_month(data["reserve_paid"], month),
        "variance": variance_rows(data["budgets"], cats),
    }


# ----------------------------------------------------------------------
# looking things up  (sets for gaps, strings for search)
# ----------------------------------------------------------------------
def budget_gaps(budgets, spent_by_cat):
    """Compare two SETS of category names (the E7 set operators).

    Returns (unbudgeted, idle, in_use):
      unbudgeted - money was spent but the category has no budget  (a - b)
      idle       - a budget exists but nothing was spent           (b - a)
      in_use     - how many budgets were actually used             (a & b)
    """
    budgeted = set(budgets)
    spent = set(spent_by_cat)
    return (sorted(spent - budgeted), sorted(budgeted - spent),
            len(budgeted & spent))


def transaction_rows(data, month=None):
    """Every income/expense row as (date, kind, index, record), oldest first.

    month=None means all months.  index is the record's position in its own
    list, so a row can be deleted later.
    """
    rows = []
    for kind in ("income", "expenses"):
        for index, rec in enumerate(data[kind]):
            if month and rec["date"][:7] != month:
                continue
            rows.append((rec["date"], kind, index, rec))
    rows.sort(key=lambda row: row[0])
    return rows


def search_transactions(data, text):
    """Rows whose note, category or source contains the text (any case)."""
    needle = text.strip().lower()
    if not needle:
        return []
    found = []
    for row in transaction_rows(data):
        rec = row[3]
        label = rec.get("source") or rec.get("category", "")
        haystack = f"{rec.get('note', '')} {label}".lower()
        if haystack.find(needle) == -1:
            continue
        found.append(row)
    return found


# ----------------------------------------------------------------------
# advice  (rule-based: it reads YOUR numbers, nothing is random)
# ----------------------------------------------------------------------
GENERAL_TIPS = [
    "Pay yourself first: move your savings out the day money arrives, "
    "then spend what is left.",
    "Wait 24 hours before any non-essential purchase above Rs.1,000. "
    "Most urges fade.",
    "UPI makes small payments invisible. Scroll through your payment "
    "history every Sunday.",
    "Ask for student discounts on software, music, travel and food "
    "before paying full price.",
    "Dining out is usually the first 'want' to explode. Set a weekly "
    "cap, not a monthly one.",
    "Build one month of needs as a buffer before thinking about "
    "investing.",
    "Avoid buy-now-pay-later or card EMIs for wants. The interest often "
    "costs more than the saving.",
    "Treat a scholarship like a salary: divide it by the months it has "
    "to last.",
    "Review subscriptions every semester and cancel anything unused for "
    "30 days.",
    "Park fee and semester costs in a reserve so they never land on "
    "pocket money in one go.",
    "Only lend what you can afford to lose. A polite 'no' protects the "
    "friendship and the wallet.",
]


def daily_tip(today):
    return GENERAL_TIPS[today.toordinal() % len(GENERAL_TIPS)]


def _top(by_cat, kind):
    pool = {c: v for c, v in by_cat.items() if kind_of(c) == kind}
    if not pool:
        return None
    name = max(pool, key=pool.get)
    return name, pool[name]


def advice(data, month, today):
    """Tagged tips: '!' act now, '*' improve, '+' well done, 'i' info."""
    summary = summarise_month(data, month)
    tips = []

    if summary["income"] <= 0:
        tips.append(("!", "No income is logged for this month, so I can't "
                          "judge your balance yet. Add pocket money, "
                          "scholarship or tutoring income first."))
    else:
        top_want = _top(summary["by_category"], "want")
        top_need = _top(summary["by_category"], "need")

        if summary["free_cash"] < 0:
            msg = (f"You are {inr(-summary['free_cash'])} short after setting "
                   "money aside for recurring costs.")
            if top_want:
                msg += (f" Trim {top_want[0]} first "
                        f"({inr(top_want[1])} this month).")
            tips.append(("!", msg))

        if summary["needs_pct"] > NEEDS_SHARE * 100:
            msg = (f"Needs take {summary['needs_pct']:.0f}% of your income "
                   f"(guide: {NEEDS_SHARE * 100:.0f}%).")
            if top_need:
                msg += (f" {top_need[0]} is the biggest part; compare "
                        "cheaper plans or shared options.")
            tips.append(("*", msg))

        if summary["wants_pct"] > WANTS_SHARE * 100:
            msg = (f"Wants take {summary['wants_pct']:.0f}% of your income "
                   f"(guide: {WANTS_SHARE * 100:.0f}%).")
            if top_want:
                msg += f" {top_want[0]} leads; give it a weekly limit."
            tips.append(("*", msg))

        subs = summary["by_category"].get("Subscriptions", 0)
        if subs / summary["income"] >= 0.05:
            share = subs / summary["income"] * 100
            tips.append(("*", f"Subscriptions cost {inr(subs)}, about "
                              f"{share:.0f}% of your income. Keep only the "
                              "ones you used this week."))

    leaks = [row for row in summary["variance"]
             if row["state"] == "leak"]
    if leaks:
        worst = min(leaks, key=lambda row: row["variance"])
        tips.append(("*", f"{worst['category']} is "
                          f"{inr(-worst['variance'])} over its budget. "
                          "Either cut it back or raise the budget honestly "
                          "and trim elsewhere."))

    unbudgeted, _, _ = budget_gaps(data["budgets"], summary["by_category"])
    if data["budgets"] and unbudgeted:
        tips.append(("*", "You spent in categories with no budget ("
                          + ", ".join(unbudgeted) + "). Give each one a "
                          "limit so leaks can be spotted."))
    if not data["budgets"]:
        tips.append(("*", "You have no category budgets yet. Without limits "
                          "there is no way to spot a leak."))

    due = due_within(data, today, 30)
    if due:
        names = ", ".join(item["name"] for item, _ in due[:3])
        lump = sum(item["amount"] for item, _ in due)
        overdue = [item for item, left in due if left < 0]
        extra = f" ({len(overdue)} already overdue)" if overdue else ""
        tips.append(("!", f"{len(due)} payment(s) fall due within 30 "
                          f"days{extra}: {names}, {inr(lump)} in total. "
                          "Make sure that money is already in your "
                          "reserve."))

    if summary["income"] > 0 and summary["free_pct"] is not None:
        if 0 <= summary["free_pct"] < SAVE_SHARE * 100:
            tips.append(("*", f"You kept {summary['free_pct']:.0f}% free this "
                              f"month. Aim for {SAVE_SHARE * 100:.0f}%: move "
                              "savings first, spend second."))
        elif summary["free_pct"] >= SAVE_SHARE * 100 and not leaks:
            free_pct = summary["free_pct"]
            tips.append(("+", f"Nice: {free_pct:.0f}% of your income is "
                              "free and no category is leaking. Keep "
                              "this routine."))

    if summary["needs_total"] > 0:
        goal = inr(3 * summary["needs_total"])
        tips.append(("i", "Emergency-fund goal: three months of needs, "
                          f"about {goal}. Even Rs.500 a month builds a "
                          "cushion for a phone repair or a medical bill."))
    return tips
