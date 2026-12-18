"""
secure_store.py  -  accounts, sign-in and the encrypted data file.
(Member 1's part of the project)

How it works, in plain words
----------------------------
* Nobody's password is ever written to disk.  When you sign up we make a
  random salt and stretch your password with PBKDF2 (200,000 rounds) into
  64 bytes.  The first 32 bytes become the ENCRYPTION key, the last 32
  become the INTEGRITY (MAC) key.
* users.json only keeps the salt and a "check" value, so we can tell if
  a password is right.  Without the password the data file can't be opened.
* Each user's money data is one JSON blob, scrambled with a keystream made
  from HMAC-SHA256 (counter mode) and sealed with an HMAC tag.  If even one
  byte of the file is changed, opening it fails instead of showing wrong data.
* Signing out throws the keys away, so the data can't be read again until the
  password is typed again.

Honest limits: this is built only from Python's standard library so the
project stays "core Python".  It is good for a college project and for
keeping casual snoopers out, but a real product should use a vetted library
(e.g. `cryptography`'s Fernet / AES-GCM).  There is NO password recovery.
"""

import base64
import hashlib
import hmac
import json
import os
import re
import secrets

ITERATIONS = 200_000
MAGIC = b"SEB1"                      # file marker + format version
NONCE_LEN = 16
TAG_LEN = 32

DATA_DIR = os.environ.get(
    "EXPENSE_VAULT_DIR",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "vault_data"),
)


class AuthError(Exception):
    """Wrong username or password."""


class DataError(Exception):
    """Data file is damaged, edited, or not ours."""


# ----------------------------------------------------------------------
# folder helpers
# ----------------------------------------------------------------------
def use_folder(path):
    """Point the store at another folder (the tests use this)."""
    global DATA_DIR
    DATA_DIR = path


def ensure_folder():
    os.makedirs(DATA_DIR, exist_ok=True)


def _users_path():
    return os.path.join(DATA_DIR, "users.json")


def _data_path(username):
    return os.path.join(DATA_DIR, username + ".dat")


def _load_users():
    try:
        with open(_users_path(), "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        raise DataError("users.json is unreadable.")


def _write_atomic(path, payload, mode):
    """Write to a temp file first, then swap, so a crash can't half-write."""
    ensure_folder()
    tmp = path + ".tmp"
    with open(tmp, mode) as f:
        f.write(payload)
    os.replace(tmp, path)


# ----------------------------------------------------------------------
# the crypto bits
# ----------------------------------------------------------------------
def _derive(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt,
                               ITERATIONS, dklen=64)


def _check_value(master):
    return hmac.new(master, b"signin-check", hashlib.sha256).hexdigest()


def _xor_stream(enc_key, nonce, data):
    """XOR data with an HMAC-SHA256 keystream (same call encrypts/decrypts)."""
    out = bytearray(len(data))
    for block, start in enumerate(range(0, len(data), 32)):
        pad = hmac.new(enc_key, nonce + block.to_bytes(8, "big"),
                       hashlib.sha256).digest()
        for i, byte in enumerate(data[start:start + 32]):
            out[start + i] = byte ^ pad[i]
    return bytes(out)


class Session:
    """Holds the keys while a user is signed in. end() forgets them."""

    def __init__(self, username, master):
        self.username = username
        self._enc = master[:32]
        self._mac = master[32:]

    @property
    def active(self):
        return self._enc is not None

    def seal(self, plain):
        if not self.active:
            raise AuthError("Session has ended. Sign in again.")
        nonce = secrets.token_bytes(NONCE_LEN)
        cipher = _xor_stream(self._enc, nonce, plain)
        tag = hmac.new(self._mac, MAGIC + nonce + cipher,
                       hashlib.sha256).digest()
        return MAGIC + nonce + cipher + tag

    def unseal(self, blob):
        if not self.active:
            raise AuthError("Session has ended. Sign in again.")
        too_short = len(blob) < len(MAGIC) + NONCE_LEN + TAG_LEN
        if too_short or not blob.startswith(MAGIC):
            raise DataError("This data file is not in the expected format.")
        nonce = blob[len(MAGIC):len(MAGIC) + NONCE_LEN]
        cipher = blob[len(MAGIC) + NONCE_LEN:-TAG_LEN]
        tag = blob[-TAG_LEN:]
        wanted = hmac.new(self._mac, MAGIC + nonce + cipher,
                          hashlib.sha256).digest()
        if not hmac.compare_digest(tag, wanted):
            raise DataError(
                "Data file is damaged or was changed outside the app.")
        return _xor_stream(self._enc, nonce, cipher)

    def end(self):
        self._enc = None
        self._mac = None


# ----------------------------------------------------------------------
# accounts
# ----------------------------------------------------------------------
def valid_username(name):
    return bool(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{2,19}", name))


def password_problem(password):
    """Return a message if the password is too weak, else None."""
    if len(password) < 8:
        return "Use at least 8 characters."
    if not any(c.isalpha() for c in password):
        return "Include at least one letter."
    if not any(c.isdigit() for c in password):
        return "Include at least one digit."
    return None


def create_user(username, password):
    users = _load_users()
    key = username.lower()
    if key in users:
        raise ValueError("That username is already taken.")
    salt = secrets.token_bytes(16)
    master = _derive(password, salt)
    users[key] = {"salt": base64.b64encode(salt).decode(),
                  "check": _check_value(master)}
    _write_atomic(_users_path(), json.dumps(users, indent=1), "w")
    return Session(key, master)


def sign_in(username, password):
    users = _load_users()
    record = users.get(username.lower())
    if record is None:
        # same delay as a real check, so timing reveals nothing
        _derive(password, b"\x00" * 16)
        raise AuthError("Wrong username or password.")
    master = _derive(password, base64.b64decode(record["salt"]))
    if not hmac.compare_digest(_check_value(master), record["check"]):
        raise AuthError("Wrong username or password.")
    return Session(username.lower(), master)


# ----------------------------------------------------------------------
# the encrypted data file
# ----------------------------------------------------------------------
def save_data(session, data):
    blob = session.seal(json.dumps(data).encode("utf-8"))
    _write_atomic(_data_path(session.username), blob, "wb")


def load_data(session):
    """Return the user's data dict, or None if no file exists yet."""
    try:
        with open(_data_path(session.username), "rb") as f:
            blob = f.read()
    except FileNotFoundError:
        return None
    try:
        return json.loads(session.unseal(blob).decode("utf-8"))
    except ValueError:
        raise DataError("Data decrypted but its contents are not valid.")
