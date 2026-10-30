"""Bank identifiers in transfer descriptions are constraints, not confidence flags."""
import re


def transfer_bank_references(description, signed_amount):
    """Extract counter-account suffixes, excluding merchant/card self-identifiers."""
    description=str(description or '')
    pattern=r'\btransfer\s+(to|from)\b[^;\n]{0,120}?(?<!x)x{3}(\d{4})(?!\d)'
    hits=re.findall(pattern,description,re.I)
    refs={number for direction,number in hits}
    expected='to' if signed_amount<0 else 'from'
    inconsistent=any(direction.lower()!=expected for direction,_ in hits)
    # A checking/savings reference is still meaningful when wording is abbreviated.
    refs.update(re.findall(r'\b(?:checking|savings)\s+(?<!x)x{3}(\d{4})(?!\d)',description,re.I))
    return refs,inconsistent


def references_allow_pair(a_description,a_amount,a_account,b_description,b_amount,b_account):
    ar,ae=transfer_bank_references(a_description,a_amount)
    br,be=transfer_bank_references(b_description,b_amount)
    return not (ae or be or (ar and str(b_account) not in ar) or (br and str(a_account) not in br))
