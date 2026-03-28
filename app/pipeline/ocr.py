import pytesseract
from PIL import Image
import re


def extract_text(image_path: str) -> str:
    img = Image.open(image_path)
    return pytesseract.image_to_string(img)


def extract_invoice_fields(text: str) -> dict:
    invoice_number = ''
    amount = ''
    vendor = ''

    inv_match = re.search(r"INV[\w-]+", text, re.IGNORECASE)
    if inv_match:
        invoice_number = inv_match.group(0)

    amt_match = re.search(r"\$?\s*([0-9]+(?:\.[0-9]{2})?)", text)
    if amt_match:
        amount = amt_match.group(1)

    vend_match = re.search(r"Vendor\s*[:\-]\s*(.+)", text, re.IGNORECASE)
    if vend_match:
        vendor = vend_match.group(1).strip()

    return {
        "invoice_number": invoice_number,
        "amount": float(amount) if amount else 0.0,
        "vendor": vendor,
        "extracted_text": text,
    }
