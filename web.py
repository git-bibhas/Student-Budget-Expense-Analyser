"""
web.py  -  the Flask version of the analyser:    python web.py

It reuses finance.py (the money maths) and secure_store.py (accounts and
encryption) unchanged, so the web app and the terminal app (app.py) read and
write the same encrypted files.

How sign-in works on the web
  * The decryption keys never leave the server. They live in the in-memory
    Session object from secure_store.py, exactly like the terminal version.
  * The browser only gets a signed cookie holding a random session id.
  * Signing out, going idle for 10 minutes, or restarting the server throws
    the keys away, so the data is unreadable until the password is typed again.
"""

import os
import secrets
import time
from datetime import date

from flask import (Flask, abort, flash, redirect, render_template, request,
                   session, url_for)

import finance as fin
import secure_store as store

IDLE_LIMIT = 600            # seconds of silence before auto sign-out
MAX_FAILS = 5               # wrong passwords allowed per window
FAIL_WINDOW = 300           # seconds

def load_secret_key():
    """SECRET_KEY from the environment, else a key persisted in the ignored
    vault_data/ folder so restarts do not invalidate sessions or CSRF tokens."""
    env_key = os.environ.get("SECRET_KEY")
    if env_key:
        return env_key
    folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vault_data")
    path = os.path.join(folder, ".dev_secret_key")
    try:
        with open(path, encoding="utf-8") as fh:
            saved = fh.read().strip()
        if saved:
            return saved
    except OSError:
        pass
    key = secrets.token_hex(32)
    try:
        os.makedirs(folder, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(key)
        os.chmod(path, 0o600)
    except OSError:
        pass
    return key


app = Flask(__name__)
app.config.update(
    SECRET_KEY=load_secret_key(),
    SESSION_COOKIE_HTTPONLY=True,
    # The v0 preview shows the app inside an iframe on another origin, which
    # needs a cross-site cookie. Set WEB_LOCAL_COOKIES=1 for plain http use.
    SESSION_COOKIE_SAMESITE="Lax" if os.environ.get("WEB_LOCAL_COOKIES")
    else "None",
    SESSION_COOKIE_SECURE=not os.environ.get("WEB_LOCAL_COOKIES"),
    # Partitioned (CHIPS) cookies still work in an iframe when the browser
    # blocks ordinary third-party cookies.
    SESSION_COOKIE_PARTITIONED=not os.environ.get("WEB_LOCAL_COOKIES"),
    MAX_CONTENT_LENGTH=64 * 1024,
)

WORKSPACES = {}             # session id -> {"session", "data", "last_seen"}
FAILS = {}                  # (ip, username) -> [timestamps of wrong tries]

app.jinja_env.filters["inr"] = fin.inr


# ----------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------
def current():
    """The signed-in workspace for this browser, or None."""
    sid = session.get("sid")
    ws = WORKSPACES.get(sid)
    if ws is None:
        return None
    if time.monotonic() - ws["last_seen"] > IDLE_LIMIT:
        end_workspace(sid)
        session.clear()
        flash("You were away for over 10 minutes, so you were signed out.",
              "warn")
        return None
    ws["last_seen"] = time.monotonic()
    return ws


def end_workspace(sid):
    ws = WORKSPACES.pop(sid, None)
    if ws:
        ws["session"].end()
        ws["data"] = None


def start_workspace(user_session, data):
    sid = secrets.token_urlsafe(24)
    WORKSPACES[sid] = {"session": user_session, "data": data,
                       "last_seen": time.monotonic()}
    session.clear()
    session["sid"] = sid
    session["csrf"] = secrets.token_urlsafe(24)


def save(ws):
    store.save_data(ws["session"], ws["data"])


def signed_in(view):
    """Decorator: send visitors who are not signed in to the sign-in page."""
    def wrapper(*args, **kwargs):
        ws = current()
        if ws is None:
            return redirect(url_for("sign_in"))
        return view(ws, *args, **kwargs)
    wrapper.__name__ = view.__name__
    return wrapper


def month_arg(raw=None):
    """A valid YYYY-MM from the query/form, falling back to this month."""
    raw = (raw if raw is not None else request.values.get("month", "")).strip()
    if raw:
        try:
            return fin.parse_date(raw + "-01").isoformat()[:7]
        except ValueError:
            flash("Month must look like 2026-11. Showing this month.", "warn")
    return date.today().isoformat()[:7]


def date_arg(name="date"):
    raw = request.form.get(name, "").strip()
    return date.today() if raw == "" else fin.parse_date(raw)


def too_many_fails(key):
    now = time.monotonic()
    recent = [t for t in FAILS.get(key, []) if now - t < FAIL_WINDOW]
    FAILS[key] = recent
    return len(recent) >= MAX_FAILS


@app.before_request
def check_csrf():
    if request.method != "POST":
        return
    sent = request.form.get("csrf", "")
    wanted = session.get("csrf", "")
    if not wanted or not secrets.compare_digest(sent, wanted):
        # Sign-in / sign-up forms get their token from a GET first.
        abort(400, "Your form expired. Go back, reload the page and try again.")


@app.context_processor
def inject():
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(24)
    ws = WORKSPACES.get(session.get("sid"))
    return {"csrf": session["csrf"], "fin": fin,
            "username": ws["session"].username if ws else None}


@app.after_request
def security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.errorhandler(400)
def bad_request(err):
    return render_template("error.html", message=err.description), 400


# ----------------------------------------------------------------------
# sign up / sign in / sign out
# ----------------------------------------------------------------------
@app.route("/")
def home():
    return redirect(url_for("report" if current() else "sign_in"))


@app.route("/signup", methods=["GET", "POST"])
def sign_up():
    if request.method == "POST":
        name = request.form.get("username", "").strip()
        pw = request.form.get("password", "")
        problem = None
        if not store.valid_username(name):
            problem = ("Username must start with a letter and be 3-20 "
                       "letters, digits or _.")
        elif store.password_problem(pw):
            problem = "Password too weak. " + store.password_problem(pw)
        elif pw != request.form.get("repeat", ""):
            problem = "The two passwords did not match."
        if not problem:
            try:
                user_session = store.create_user(name, pw)
            except ValueError as err:
                problem = str(err)
        if problem:
            flash(problem, "error")
            return render_template("auth.html", mode="signup", name=name)
        data = fin.new_account()
        store.save_data(user_session, data)
        start_workspace(user_session, data)
        flash("Account created. Your data file is encrypted with your "
              "password. There is no recovery: if you forget it, the data "
              "stays locked.", "ok")
        return redirect(url_for("report"))
    return render_template("auth.html", mode="signup", name="")


@app.route("/signin", methods=["GET", "POST"])
def sign_in():
    if request.method == "POST":
        name = request.form.get("username", "").strip()
        key = (request.remote_addr, name.lower())
        if too_many_fails(key):
            flash("Too many wrong attempts. Wait a few minutes and try "
                  "again.", "error")
            return render_template("auth.html", mode="signin", name=name)
        try:
            user_session = store.sign_in(name, request.form.get("password", ""))
            data = store.load_data(user_session) or fin.new_account()
        except store.AuthError as err:
            FAILS.setdefault(key, []).append(time.monotonic())
            flash(str(err), "error")
            return render_template("auth.html", mode="signin", name=name)
        except store.DataError as err:
            user_session.end()
            flash(str(err), "error")
            return render_template("auth.html", mode="signin", name=name)
        FAILS.pop(key, None)
        start_workspace(user_session, data)
        return redirect(url_for("report"))
    return render_template("auth.html", mode="signin", name="")


@app.post("/signout")
def sign_out():
    end_workspace(session.get("sid"))
    session.clear()
    flash("Signed out. Your data stays encrypted on disk.", "ok")
    return redirect(url_for("sign_in"))


# ----------------------------------------------------------------------
# income and expenses
# ----------------------------------------------------------------------
def budget_feedback(data, category, month):
    """Same checks as the terminal app, returned as (level, text) pairs."""
    notes = []
    month_rows = fin.in_month(data["expenses"], month)
    spent_cats = fin.by_key(month_rows, "category")
    limit = data["budgets"].get(category)
    if limit is not None:
        spent = spent_cats.get(category, 0)
        state = fin.budget_state(limit, spent)
        if state == "leak":
            notes.append(("error", f"{category} is {fin.inr(spent - limit)} "
                                   "over its budget."))
        elif state == "tight":
            notes.append(("warn", f"{category}: {spent / limit * 100:.0f}% "
                                  f"of budget used, {fin.inr(limit - spent)} "
                                  "left."))
        else:
            notes.append(("ok", f"{category}: {fin.inr(limit - spent)} left "
                                f"of {fin.inr(limit)}."))
    overall = sum(data["budgets"].values())
    if overall:
        spent_all = fin.total(month_rows)
        if spent_all >= overall:
            notes.append(("error", f"Total spending {fin.inr(spent_all)} has "
                                   f"reached your overall limit "
                                   f"{fin.inr(overall)}."))
        elif spent_all >= fin.WARN_AT * overall:
            notes.append(("warn", f"{spent_all / overall * 100:.0f}% of your "
                                  "overall monthly limit is used."))
    return notes


@app.route("/income", methods=["GET", "POST"])
@signed_in
def income(ws):
    if request.method == "POST":
        try:
            when = date_arg()
            source = request.form.get("source", "")
            amount = fin.clean_amount(request.form.get("amount", ""))
            fin.add_income(ws["data"], when, source, amount)
        except ValueError as err:
            flash(str(err), "error")
        else:
            save(ws)
            month = when.isoformat()[:7]
            month_total = fin.total(fin.in_month(ws["data"]["income"], month))
            flash(f"Saved {fin.inr(amount)} from {source}. Income logged for "
                  f"{month} so far: {fin.inr(month_total)}.", "ok")
        return redirect(url_for("income"))
    return render_template("income.html", today=date.today().isoformat())


@app.route("/expenses", methods=["GET", "POST"])
@signed_in
def expenses(ws):
    if request.method == "POST":
        try:
            when = date_arg()
            category = request.form.get("category", "")
            amount = fin.clean_amount(request.form.get("amount", ""))
            note = request.form.get("note", "")[:200]
            fin.add_expense(ws["data"], when, category, amount, note)
        except ValueError as err:
            flash(str(err), "error")
        else:
            save(ws)
            flash(f"Saved {fin.inr(amount)} under {category} "
                  f"({fin.kind_of(category)}).", "ok")
            for level, text in budget_feedback(ws["data"], category,
                                               when.isoformat()[:7]):
                flash(text, level)
        return redirect(url_for("expenses"))
    return render_template("expenses.html", today=date.today().isoformat())


# ----------------------------------------------------------------------
# budgets
# ----------------------------------------------------------------------
@app.route("/budgets", methods=["GET", "POST"])
@signed_in
def budgets(ws):
    month = date.today().isoformat()[:7]
    if request.method == "POST":
        staged = {}
        try:
            for cat in fin.NEEDS + fin.WANTS:
                raw = request.form.get(f"b_{cat}", "").strip()
                if raw != "":
                    staged[cat] = fin.clean_amount(raw, allow_zero=True)
        except ValueError as err:
            flash(f"{err} (nothing was saved)", "error")
            return redirect(url_for("budgets"))
        for cat, amount in staged.items():
            fin.set_budget(ws["data"], cat, amount)
        save(ws)
        flash("Budgets saved. Total monthly limit: "
              f"{fin.inr(sum(ws['data']['budgets'].values()))}.", "ok")
        return redirect(url_for("budgets"))
    income_now = fin.total(fin.in_month(ws["data"]["income"], month))
    guide = fin.split_guide(income_now) if income_now > 0 else None
    return render_template("budgets.html", income_now=income_now,
                           guide=guide, month=month,
                           budgets=ws["data"]["budgets"])


# ----------------------------------------------------------------------
# recurring and semester costs
# ----------------------------------------------------------------------
@app.route("/recurring", methods=["GET", "POST"])
@signed_in
def recurring(ws):
    data = ws["data"]
    if request.method == "POST":
        try:
            fin.add_recurring(
                data, request.form.get("name", "")[:60],
                fin.clean_amount(request.form.get("amount", "")),
                request.form.get("frequency", ""),
                request.form.get("kind", ""),
                fin.parse_date(request.form.get("next_due", "")))
        except ValueError as err:
            flash(str(err), "error")
        else:
            save(ws)
            flash("Added. It now counts toward your monthly reserve.", "ok")
        return redirect(url_for("recurring"))
    today = date.today()
    rows = [{"n": i, "item": item, "share": fin.monthly_share(item),
             "left": (date.fromisoformat(item["next_due"]) - today).days}
            for i, item in enumerate(data["recurring"])]
    return render_template("recurring.html", rows=rows,
                           reserve=fin.reserve_per_month(data),
                           today=today.isoformat())


def recurring_index(ws):
    raw = request.form.get("index", "")
    if not (raw.isdigit() and int(raw) < len(ws["data"]["recurring"])):
        abort(400, "That recurring cost no longer exists.")
    return int(raw)


@app.post("/recurring/pay")
@signed_in
def recurring_pay(ws):
    index = recurring_index(ws)
    new_due = fin.mark_paid(ws["data"], index, date.today())
    save(ws)
    flash(f"Logged as paid from your reserve. Next due: "
          f"{new_due.isoformat()}.", "ok")
    return redirect(url_for("recurring"))


@app.post("/recurring/delete")
@signed_in
def recurring_delete(ws):
    ws["data"]["recurring"].pop(recurring_index(ws))
    save(ws)
    flash("Removed.", "ok")
    return redirect(url_for("recurring"))


# ----------------------------------------------------------------------
# report, transactions, advice
# ----------------------------------------------------------------------
@app.route("/report")
@signed_in
def report(ws):
    month = month_arg()
    summary = fin.summarise_month(ws["data"], month)
    unbudgeted, idle, in_use = fin.budget_gaps(ws["data"]["budgets"],
                                               summary["by_category"])
    tips = fin.advice(ws["data"], month, date.today())[:2]
    split = None
    if summary["income"] > 0:
        split = [("Needs", summary["needs_pct"], "max 50%", 50, "max"),
                 ("Wants", summary["wants_pct"], "max 30%", 30, "max"),
                 ("Free", summary["free_pct"], "min 20%", 20, "min")]
    return render_template("report.html", month=month, s=summary, tips=tips,
                           unbudgeted=unbudgeted, idle=idle, in_use=in_use,
                           budget_count=len(ws["data"]["budgets"]),
                           recurring=ws["data"]["recurring"], split=split)


@app.route("/transactions")
@signed_in
def transactions(ws):
    month = month_arg()
    query = request.args.get("q", "").strip()[:60]
    if query:
        rows = fin.search_transactions(ws["data"], query)
    else:
        rows = fin.transaction_rows(ws["data"], month)
    spent = sum(r[3]["amount"] for r in rows if r[1] == "expenses")
    return render_template("transactions.html", month=month, query=query,
                           rows=rows, spent=spent)


@app.post("/transactions/delete")
@signed_in
def transaction_delete(ws):
    kind = request.form.get("kind", "")
    raw = request.form.get("index", "")
    if kind not in ("income", "expenses") or not raw.isdigit():
        abort(400, "That entry could not be found.")
    index = int(raw)
    records = ws["data"][kind]
    stale = (index >= len(records)
             or records[index]["date"] != request.form.get("date")
             or str(records[index]["amount"]) != request.form.get("amount"))
    if stale:
        flash("That list changed since you loaded it. Nothing was deleted.",
              "warn")
    else:
        records.pop(index)
        save(ws)
        flash("Deleted.", "ok")
    return redirect(request.form.get("back") if
                    (request.form.get("back") or "").startswith("/transactions")
                    else url_for("transactions"))


@app.route("/advice")
@signed_in
def advice(ws):
    month = month_arg()
    return render_template(
        "advice.html", month=month,
        tips=fin.advice(ws["data"], month, date.today()),
        daily=fin.daily_tip(date.today()),
        legend={"!": "Act now", "*": "Improve", "+": "Well done",
                "i": "Good to know"})


if __name__ == "__main__":
    store.ensure_folder()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)),
            debug=bool(os.environ.get("FLASK_DEBUG")))
