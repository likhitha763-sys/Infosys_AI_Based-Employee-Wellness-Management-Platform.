"""Give or remove the admin role from the command line.

Run from the project folder with the virtual environment active:
    python -m backend.app.make_admin someone@example.com
    python -m backend.app.make_admin someone@example.com --remove
"""

import argparse

from .database import SessionLocal, create_tables
from .models import User


def set_admin(db, email, make_admin=True):
    """Set or clear the admin flag. Returns the user, or None if not found."""
    user = db.query(User).filter(User.email == email.strip().lower()).first()
    if user is None:
        return None
    user.is_admin = make_admin
    db.commit()
    return user


def main():
    parser = argparse.ArgumentParser(description="Give or remove the admin role.")
    parser.add_argument("email", help="Email of an account that already exists")
    parser.add_argument("--remove", action="store_true", help="Remove the admin role")
    args = parser.parse_args()

    create_tables()  # makes sure the is_admin column exists
    db = SessionLocal()
    try:
        user = set_admin(db, args.email, make_admin=not args.remove)
        email = user.email if user else None  # read it before the session closes
    finally:
        db.close()

    if email is None:
        print(f"No account found for {args.email}. Register it in the app first.")
    elif args.remove:
        print(f"{email} is no longer an admin.")
    else:
        print(f"{email} is now an admin.")


if __name__ == "__main__":
    main()