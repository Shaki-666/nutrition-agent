"""Import reviewed public sources, never personal data or arbitrary uploaded documents."""
import json
import sys
from pathlib import Path
from sqlalchemy.orm import Session
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from app.db.session import engine
from app.services.knowledge import KnowledgeRetrievalService

def main():
    source=ROOT/'database/knowledge/approved-v1.json'
    with Session(engine()) as session:
        count=KnowledgeRetrievalService(session).import_documents(json.loads(source.read_text(encoding='utf-8')))
        session.commit()
    print(f'Reviewed source records: {count}; import committed (idempotent).')

if __name__=='__main__':
    main()
