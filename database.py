from sqlalchemy import create_engine, Column, Integer, String, Text, DateTime
from sqlalchemy.orm import declarative_base, sessionmaker
from datetime import datetime
import os

DB_URL = "sqlite:///./rapidsales.db"

# easy local sqlite db
engine = create_engine(DB_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

class Lead(Base):
    __tablename__ = "leads"
    
    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(String, unique=True, index=True)
    client_id = Column(String)
    industry = Column(String)
    product_category = Column(String)
    lead_name = Column(String)
    client_context = Column(Text)

class CampaignLog(Base):
    __tablename__ = "campaign_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(String, index=True)
    channel = Column(String) # whatsapp, email, voice
    generated_text = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

# just auto-create tables if they don't exist
Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
