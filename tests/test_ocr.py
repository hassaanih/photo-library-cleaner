from app.pipeline.ocr import extract_invoice_fields


def test_extract_invoice_fields():
    sample = "INV-1234\nAmount: $100.00\nVendor: ACME Corp"
    fields = extract_invoice_fields(sample)
    assert fields['invoice_number'] == 'INV-1234'
    assert fields['amount'] == 100.0
    assert fields['vendor'] == 'ACME Corp'
