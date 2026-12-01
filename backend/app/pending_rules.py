"""Classify observed QBO rule evidence without inferring book posting."""
import re


def rule_applied(row):
    # IDs/names identify a rule; ADD/MATCH/category alone are not rule evidence.
    identifier = str(row.get('rule_id') or '').strip()
    name = str(row.get('rule_name') or '').strip()
    source = re.sub(r'[^a-z]', '', str(row.get('category_source') or '').lower())
    return (identifier.lower() not in ('', '0', '-1', 'null', 'none', 'false')
            or name.lower() not in ('', 'null', 'none', 'false')
            or source in ('rule', 'rules', 'bankrule', 'bankrules', 'ruleapplied', 'rulebased'))
