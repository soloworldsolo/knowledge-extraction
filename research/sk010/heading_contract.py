"""Offline role vocabulary example; not wired into the frozen native arms."""
from dataclasses import dataclass

LABELS = {
    "account code": "account_code",
    "code no": "account_code",
    "account description": "account_description",
    "description of items": "account_description",
    "schedule no": "schedule_number",
    "schedule number": "schedule_number",
    "current-period amount": "current_amount",
    "current year amount": "current_amount",
    "previous year amount": "prior_amount",
    "prior-period amount": "prior_amount",
    "budget estimate": "budget_estimate",
    "revised estimate": "revised_estimate",
    "actual expenditure": "actual_expenditure",
    "debit": "debit",
    "credit": "credit",
    "receipts": "receipt",
    "payments": "payment",
    "opening balance": "opening_balance",
    "closing balance": "closing_balance",
}
PARENTS = {
    ("budget estimates", "amount"): "budget_estimate",
    ("revised estimates", "amount"): "revised_estimate",
    ("actual expenditure", "amount"): "actual_expenditure",
    ("balance", "opening"): "opening_balance",
    ("balance", "closing"): "closing_balance",
    ("current year", "amount"): "current_amount",
    ("previous year", "amount"): "prior_amount",
    ("bank book", "receipts"): "receipt",
    ("bank book", "payments"): "payment",
    ("voucher", "debit"): "debit",
    ("voucher", "credit"): "credit",
}

def label(t):
    # Heading matching only. Never use this string as a source literal.
    return " ".join(t.casefold().split()).rstrip(".")

@dataclass(frozen=True)
class PrintedColumn:
    column: int
    printed_path: tuple[str,...]
    receipt_ids: tuple[str,...]
    independently_grounded: bool

def map_printed_columns(columns):
    """Return unique roles or reasons to abstain.

    Input paths must already be proven by physical parent/child header geometry
    or independently attested source schema. This code is not a validator for
    those upstream receipts, table attachment, or typed financial observations.
    """
    result={}
    unresolved={}
    roles={}
    seen=set()
    for column in columns:
        i=column.column
        if type(i) is not int or i<0 or i in seen:raise ValueError("ambiguous column identity")
        seen.add(i)
        if (not column.independently_grounded or not column.printed_path
            or len(column.printed_path)!=len(column.receipt_ids) or not all(column.receipt_ids)):
            unresolved[i]="no_grounded_printed_path"; continue
        path=tuple(label(x) for x in column.printed_path)
        role=LABELS.get(path[0]) if len(path)==1 else PARENTS.get(path)
        if role is None:
            unresolved[i]="unrecognized_or_conflicting_header_path"; continue
        roles.setdefault(role,[]).append(column)
    for role,group in roles.items():
        if len(group)!=1:
            unresolved.update({c.column:"role_collision" for c in group});continue
        c=group[0]
        result[c.column]=(role,c.printed_path,c.receipt_ids)
    return result,unresolved
