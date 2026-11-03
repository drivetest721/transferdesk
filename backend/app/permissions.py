"""Permissions are enforced on API requests, independently of visible controls."""
MANAGERS={'manager','developer'}
REVIEWERS={'reviewer',*MANAGERS}


def permitted(role,method,path):
    if path.startswith('/api/admin/request-logs'):
        return role=='developer'
    if path.startswith('/api/admin/'):
        return role in MANAGERS
    if path.startswith('/api/notifications'):
        return role in {'viewer',*REVIEWERS}
    if method in ('GET','HEAD','OPTIONS'):
        return role in {'viewer',*REVIEWERS}
    if path.startswith('/api/settings/'):
        return role in MANAGERS
    if path.startswith('/api/preferences/') or path=='/api/auth/logout':
        return True
    return role in REVIEWERS
