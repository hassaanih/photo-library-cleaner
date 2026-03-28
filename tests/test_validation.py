from app.pipeline.validation import fraud_rule_same_invoice_different_amount


def test_fraud_same_invoice_diff_amount():
    entries = [
        {'invoice_number': 'INV-1', 'amount': 100.0},
        {'invoice_number': 'INV-1', 'amount': 120.0}
    ]
    alerts = fraud_rule_same_invoice_different_amount(entries)
    assert len(alerts) == 1
