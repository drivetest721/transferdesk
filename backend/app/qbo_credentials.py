"""Server-only customer Intuit app profiles. Never returned through the API.

Profiles come from the per-customer configuration file (see customer_config).
- No file configured: the workspace app in backend/.env is used (legacy setup).
- Customer listed with an "intuit" block: that app is used.
- Customer listed without an "intuit" block: the workspace app is used.
- Customer missing from the file: fail closed, never another customer's app.
"""
from fastapi import HTTPException
from .customer_config import ConfigError,config_path,profile_by_customer_id


def customer_credentials(customer_id):
    if config_path() is None:
        return None  # Existing single-app installations remain compatible.
    try:
        profile = profile_by_customer_id(customer_id)
    except ConfigError:
        raise HTTPException(503, 'Customer QBO credentials could not be loaded. Check the private server configuration file.')
    if profile is None:
        return {'client_id': '', 'client_secret': '', 'environment': ''}
    if profile['intuit'] is None:
        return None
    return dict(profile['intuit'])
