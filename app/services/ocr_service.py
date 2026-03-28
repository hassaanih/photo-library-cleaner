from app.pipeline import ocr


def process_document(path):
    text = ocr.extract_text(path)
    fields = ocr.extract_invoice_fields(text)
    return fields
