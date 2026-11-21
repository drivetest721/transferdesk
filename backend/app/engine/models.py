from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal


@dataclass(frozen=True)
class InputFile:
    company: str
    role: Literal['raw', 'categorized', 'coa']
    path: Path
    filename: str
    account: str | None = None
    account_type: str = 'Bank'
    currency: str = ''
    ownership_verified: bool = False
    excluded_date_ranges: tuple = ()


@dataclass(frozen=True)
class EngineConfig:
    focus_company: str
    output_root: Path
    date_window_days: int = 2
    date_from: str | None = None
    date_to: str | None = None
    supplement_categorized: bool = True
    registered_accounts: list[dict] = field(default_factory=list)
    aliases: dict = field(default_factory=lambda: {
        'NGASW': ['NGASW', 'NGA SW', 'NGASW LLC'],
        'Augusta': ['Augusta', 'Augusta SW LLC'],
        'Anderson': ['Anderson', 'Anderson SW LLC'],
        'JSB': ['JSB', 'JSB Subways LLC'],
    })


@dataclass
class ReconciliationResult:
    rows: list[dict]
    summary: dict
    unclassified: list[dict]
    tables: dict
    audits: list[dict]


class InputValidationError(ValueError):
    def __init__(self, errors):
        self.errors = errors
        super().__init__(f'{len(errors)} input validation errors; matching stopped')
