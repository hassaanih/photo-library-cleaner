from fastapi import FastAPI
from .api import router

app = FastAPI(title="DocuVision AI - Offline Deduplication & Validation")

app.include_router(router, prefix="/api/v1")

@app.get("/")
def welcome():
    return {"message": "DocuVision AI API is running"}
