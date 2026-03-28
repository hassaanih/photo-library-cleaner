# Architecture

- Frontend (optional): Next.js UI
- Backend: FastAPI
- Pipeline: hashing -> feature matching -> embeddings -> ocr -> validation
- Storage: SQLite (docuvision.db) to store documents and invoices
