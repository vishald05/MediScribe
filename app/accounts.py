"""Local operator only. No HTTP account creation or default account."""
import argparse
from getpass import getpass
import hashlib
import hmac
import re
import secrets

from .db import Access, Account, Audit, Consultation, SessionLocal, init_db


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    key = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=5, dklen=32)
    return salt + ":" + key.hex()


def verify(password, stored):
    return hmac.compare_digest(password_hash(password, stored.split(":")[0]), stored)


def create(db, username, password):
    if not re.fullmatch("[a-z0-9_-]{3,32}", username) or not 14 <= len(password) <= 256:
        raise ValueError("Use a 3–32 character lowercase alias and a 14–256 character passphrase.")
    if db.query(Account).filter_by(username=username).first():
        raise ValueError("That alias already exists.")
    user = Account(username=username, password_hash=password_hash(password))
    db.add(user)
    db.flush()
    db.add(Audit(actor=user.id, event="account_created", target=None, status=201))
    return user


def assign(db, username):
    user = db.query(Account).filter_by(username=username).one_or_none()
    if not user:
        raise ValueError("Unknown account.")
    rows = db.query(Consultation).filter(~Consultation.id.in_(db.query(Access.consultation_id))).all()
    for row in rows:
        db.add(Access(consultation_id=row.id, account_id=user.id, owner=True))
        db.add(Audit(actor=None, target=row.id, event="legacy_assigned", status=200))
    return len(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["setup", "create", "assign-unowned"])
    parser.add_argument("alias", nargs="?")
    args = parser.parse_args()
    init_db()
    with SessionLocal.begin() as db:
        if args.command == "setup" and db.query(Account).first():
            raise SystemExit(0)
        alias = args.alias or input("Local account alias (fictional, lowercase): ").strip()
        try:
            if args.command == "assign-unowned":
                print("Assigned previously unowned consultations:", assign(db, alias))
            else:
                password = getpass("Local passphrase (14-256 characters): ")
                if not hmac.compare_digest(password.encode(), getpass("Repeat passphrase: ").encode()):
                    parser.error("Passphrases differ.")
                create(db, alias, password)
                print("Account created. Existing unowned consultations stay locked until explicitly assigned.")
        except ValueError as exc:
            parser.error(str(exc))
