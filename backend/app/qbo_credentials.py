"""Server-only customer Intuit app profiles. Never returned through the API."""
import json
import os
from pathlib import Path
from fastapi import HTTPException

def customer_credentials(customer_id):
    path = os.environ.get('QBO_CUSTOMER_CREDENTIALS_FILE', '').strip()
    if not path:
        return None  # Existing single-app installations remain compatible.
    try:
        profiles = json.loads(Path(path).read_text(encoding='utf-8'))
        profile = profiles['customers'].get(customer_id)
        if not isinstance(profile, dict):
            return {'client_id': '', 'client_secret': '', 'environment': ''}
        if any(not isinstance(profile.get(key, ''), str) for key in ('client_id', 'client_secret', 'environment')):
            raise ValueError()
        return {key: profile.get(key, '').strip() for key in ('client_id', 'client_secret', 'environment')}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(503, 'Customer QBO credentials could not be loaded. Check the private server configuration file.')
