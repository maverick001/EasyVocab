"""
Add missing tables and columns, logged in as the database admin.

The app can log in as a limited user that may not change tables. Then run this
by hand when a change adds a table or column, before it reaches the live site:

    python scripts/update_schema.py

It reads DB_ADMIN_USER and DB_ADMIN_PASSWORD from .env.
"""

import os
import sys

from dotenv import load_dotenv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    load_dotenv(os.path.join(ROOT, ".env"))
    if not os.environ.get("DB_ADMIN_USER"):
        sys.exit("Set DB_ADMIN_USER and DB_ADMIN_PASSWORD in .env first.")
    # Set before the app is imported: its settings are read at import time
    os.environ["DB_USER"] = os.environ["DB_ADMIN_USER"]
    os.environ["DB_PASSWORD"] = os.environ.get("DB_ADMIN_PASSWORD", "")

    sys.path.insert(0, ROOT)
    import app

    app.init_db_pool()
    app.ensure_schema()
    print("Schema check finished. Any [ERROR] line above means something was not added.")


if __name__ == "__main__":
    main()
