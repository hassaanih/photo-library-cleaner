from fastapi import APIRouter, UploadFile, File
from .pipeline import hashing, ocr, validation
from .models.schemas import DedupeResult, FraudAlert

router = APIRouter()

@router.post("/dedupe", response_model=DedupeResult)
async def dedupe(files: list[UploadFile] = File(...)):
    images = []
    for f in files:
        path = f.filename
        contents = await f.read()
        with open(path, "wb") as fh:
            fh.write(contents)
        images.append(path)

    groups = hashing.group_near_duplicates(images)
    return {"group_id": 1, "images": groups[0] if groups else [], "type": "duplicate", "confidence": 0.9}

@router.post("/validate", response_model=FraudAlert)
async def validate_document(file: UploadFile = File(...)):
    temp_path = file.filename
    contents = await file.read()
    with open(temp_path, "wb") as fh:
        fh.write(contents)

    text = ocr.extract_text(temp_path)
    fields = ocr.extract_invoice_fields(text)
    issues = validation.validate_invoice_consistency([fields])
    if issues:
        return {"invoice_number": fields.get("invoice_number", ""), "status": "suspicious", "reason": ", ".join(issues)}
    return {"invoice_number": fields.get("invoice_number", ""), "status": "ok", "reason": ""}
