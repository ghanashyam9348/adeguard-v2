"""Create an administrator, or promote an existing user. Asks for the password."""

import argparse
import getpass
import sys

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from adeguard.config import get_settings
from adeguard.db.models import AuditLog, User
from adeguard.db.session import get_engine
from adeguard.security import hash_password


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email")
    parser.add_argument("--cloud", action="store_true", help="use CLOUD_DATABASE_URL")
    args = parser.parse_args()
    email, engine = args.email.lower(), get_engine()
    if args.cloud:
        url = get_settings().cloud_database_url
        if not url:
            sys.exit("Add CLOUD_DATABASE_URL to .env first.")
        engine = create_engine(url)
    with Session(engine) as session, session.begin():
        user = session.scalar(select(User).where(User.email == email))
        if user is None:
            password = getpass.getpass("Password (at least 12 characters): ")
            if len(password) < 12:
                sys.exit("Too short")
            user = User(email=email, password_hash=hash_password(password))
            session.add(user)
        user.role = "admin"
        session.flush()
        session.add(AuditLog(user_id=user.id, action="grant_admin", detail={"via": "cli"}))
    print(f"{email} is an administrator")


if __name__ == "__main__":
    main()
