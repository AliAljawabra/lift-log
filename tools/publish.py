#!/usr/bin/env python3
"""Publish Ali's training programme to the Lift Log app, encrypted.

The repo is public, so the programme is never committed in plain text. The
phone app makes a key pair when it is first set up and shows a "link code"
(its public key). The programme is encrypted to that key, so only that phone
can read it. See README.md for the whole workflow.

    python3 tools/publish.py setkey LIFTLOG1.xxxxx   # save the phone's link code
    python3 tools/publish.py check programme.json    # validate + summary
    python3 tools/publish.py publish programme.json  # encrypt -> p/programme.enc

Keep programme.json OUTSIDE the repo (e.g. the session scratchpad).
Needs: pip install cryptography
"""
import base64
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KEYFILE = ROOT / "link_code.txt"
OUT = ROOT / "p" / "programme.enc"
INFO = b"liftlog-programme-v1"
SALT = b"liftlog-salt-v1"
TYPES = {"wr", "r", "t", "d"}
LOAD_RE = re.compile(
    r"^\s*$|^\d+(\.\d+)?\s*(-|–|to)\s*\d+(\.\d+)?\s*%$|^\d+(\.\d+)?\s*%$|^\+\s*\d+(\.\d+)?\s*(kg|lb)?$"
    r"|^\d+(\.\d+)?\s*((-|–)\s*\d+(\.\d+)?)?\s*(kg|lb)?\s*\+?$|^bw.*|^rpe\s*\d+(\.\d+)?.*|^@\s*\d.*|^rir.*",
    re.I)


def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def unb64u(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def read_key():
    if not KEYFILE.exists():
        sys.exit("No link code saved yet. Ask Ali for it (More -> Link code in the app), then run: setkey <code>")
    code = KEYFILE.read_text().strip()
    return code, unb64u(code.split(".", 1)[1])


def check(prog):
    """Raise SystemExit with a readable list of problems; return a summary string."""
    errs, warn = [], []
    for k in ("id", "name", "weeks"):
        if k not in prog:
            errs.append(f"missing top-level '{k}'")
    if "start" in prog:
        try:
            datetime.strptime(prog["start"], "%Y-%m-%d")
        except ValueError:
            errs.append("'start' must be YYYY-MM-DD")
    seen, n_days, n_ex = set(), 0, 0
    for wi, w in enumerate(prog.get("weeks", [])):
        wk = w.get("week", wi + 1)
        for di, d in enumerate(w.get("days", [])):
            dy = d.get("day", di + 1)
            slot = f"{wk}-{dy}"
            if slot in seen:
                errs.append(f"duplicate week {wk} day {dy}")
            seen.add(slot)
            n_days += 1
            if "date" in d:
                try:
                    datetime.strptime(d["date"], "%Y-%m-%d")
                except ValueError:
                    errs.append(f"W{wk}D{dy}: 'date' must be YYYY-MM-DD")
            if not d.get("exercises"):
                warn.append(f"W{wk}D{dy} has no exercises")
            for x in d.get("exercises", []):
                n_ex += 1
                where = f"W{wk}D{dy} {x.get('name', '?')}"
                if not x.get("name"):
                    errs.append(f"W{wk}D{dy}: exercise without a name")
                if x.get("type", "wr") not in TYPES:
                    errs.append(f"{where}: type must be one of {sorted(TYPES)}")
                sets = x.get("sets", 1)
                loads = [s.get("load", x.get("load", "")) for s in sets] if isinstance(sets, list) else [x.get("load", "")]
                for ld in loads:
                    if ld not in (None, "") and not LOAD_RE.match(str(ld)):
                        warn.append(f"{where}: load '{ld}' will show as a note, not a weight")
                    if "%" in str(ld):
                        base = x.get("of", x.get("name"))
                        if base not in prog.get("maxes", {}):
                            warn.append(f"{where}: % load but no max for '{base}' in 'maxes' (app will use logged/estimated max)")
    shown = set()
    for w in warn:  # the same issue repeated on every day is reported once
        key = re.sub(r"^W\d+D\d+ ?", "", w)
        if key not in shown:
            shown.add(key)
            print("warning:", w)
    if errs:
        sys.exit("ERRORS:\n  " + "\n  ".join(errs))
    return f"{prog['name']} ({prog['id']}): {len(prog['weeks'])} weeks, {n_days} days, {n_ex} exercise slots"


def publish(prog):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    from cryptography.hazmat.primitives import serialization

    _, raw = read_key()
    pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), raw)
    eph = ec.generate_private_key(ec.SECP256R1())
    shared = eph.exchange(ec.ECDH(), pub)
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=SALT, info=INFO).derive(shared)
    epk = b64u(eph.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))
    iv = os.urandom(12)
    prog = dict(prog, published=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    ct = AESGCM(key).encrypt(iv, json.dumps(prog, ensure_ascii=False).encode(), epk.encode())
    env = {"v": 1, "kid": hashlib.sha256(raw).hexdigest()[:8], "epk": epk, "iv": b64u(iv), "ct": b64u(ct),
           "updated": prog["published"]}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(env))
    print(f"wrote {OUT.relative_to(ROOT)} ({len(ct)} bytes, key {env['kid']})")


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    cmd, arg = sys.argv[1], sys.argv[2]
    if cmd == "setkey":
        if not re.match(r"^LIFTLOG1\.[A-Za-z0-9_-]{80,90}$", arg.strip()) or len(unb64u(arg.split(".", 1)[1])) != 65:
            sys.exit("That doesn't look like a Lift Log link code (starts LIFTLOG1.)")
        KEYFILE.write_text(arg.strip() + "\n")
        print("saved link code, key id", hashlib.sha256(unb64u(arg.split(".", 1)[1])).hexdigest()[:8])
        return
    prog = json.loads(Path(arg).read_text())
    summary = check(prog)
    print(summary)
    if cmd == "publish":
        publish(prog)


if __name__ == "__main__":
    main()
