from typing import List, Dict


def fraud_rule_same_invoice_different_amount(entries: List[Dict]) -> List[str]:
    alerts = []
    invoice_map = {}
    for entry in entries:
        num = entry.get("invoice_number")
        amount = entry.get("amount")
        if not num:
            continue
        if num in invoice_map and invoice_map[num] != amount:
            alerts.append(f"Same invoice {num} has different amounts: {invoice_map[num]} vs {amount}")
        invoice_map[num] = amount
    return alerts


def validate_invoice_consistency(entries: List[Dict]) -> List[str]:
    alerts = []
    alerts += fraud_rule_same_invoice_different_amount(entries)
    # Additional checks can be added here
    return alerts
