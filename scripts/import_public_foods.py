"""Load the reviewed catalog once; no runtime network or LLM nutrient generation."""
import sys
from pathlib import Path
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from app.db.session import engine
from app.services.public_foods import load_catalog, import_catalog

if __name__ == '__main__':
    try:
        foods = load_catalog()  # Validate the entire catalog before connecting/writing.
        with Session(engine()) as session:
            print(import_catalog(session, foods))
    except Exception:
        raise SystemExit('Public food import failed; inspect source data and private database configuration. No credentials printed.')
