from app.pipeline import validation


def evaluate(entries):
    return validation.validate_invoice_consistency(entries)
