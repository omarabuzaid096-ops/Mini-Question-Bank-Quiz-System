"""Start the Mini Question Bank & Quiz System on http://127.0.0.1:5000

    python run.py            # creates database/quiz_system.db with demo data on first run
    python run.py --reset    # re-creates the database from schema.sql + demo data
"""
import sys

from database.seed import seed
from src.db import DEFAULT_DB
from src.web.app import create_app

if __name__ == "__main__":
    if "--reset" in sys.argv or not DEFAULT_DB.exists():
        seed(DEFAULT_DB)
        print("Database ready with demo data:", DEFAULT_DB)
    create_app(DEFAULT_DB).run(host="127.0.0.1", port=5000, debug=False)
