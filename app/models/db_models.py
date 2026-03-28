from sqlalchemy import Column, Integer, String, Float, Boolean, Text
from app.db.session import Base

class Document(Base):
    __tablename__ = "documents"
    id = Column(Integer, primary_key=True, index=True)
    path = Column(String, unique=True, nullable=False)
    p_hash = Column(String, index=True)
    status = Column(String, default="pending")

class InvoiceRecord(Base):
    __tablename__ = "invoices"
    id = Column(Integer, primary_key=True, index=True)
    invoice_number = Column(String, index=True)
    amount = Column(Float)
    vendor = Column(String)
    extracted_text = Column(Text)
    suspicious = Column(Boolean, default=False)
    reason = Column(String, nullable=True)
