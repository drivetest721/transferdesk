"""Permissions are enforced on API requests, independently of visible controls."""
MANAGERS={'manager','developer'}
REVIEWERS={'reviewer',*MANAGERS}


def permitted(role,method,path):
    if path.startswith('/api/transactions/') and path.endswith('/opened'):return role in {'viewer',*REVIEWERS}
    if path=='/api/auth/password':return role in {'viewer',*REVIEWERS}
    if path.startswith('/api/qbo/') and method=='POST':
        if path.endswith(('/authorize','/confirm','/disconnect','/bank-mapping','/import-tokens')):return role in MANAGERS
        return role in REVIEWERS
    if path.startswith('/api/admin/request-logs'):
        return role=='developer'
    if role=='viewer' and method=='GET' and (path in ('/api/admin/users','/api/admin/audit','/api/admin/notifications','/api/admin/notifications/deliveries') or path.startswith('/api/admin/notifications/deliveries/')):
        return True
    if path.startswith('/api/admin/'):
        return role in MANAGERS
    if path.startswith('/api/notifications'):
        return role in {'viewer',*REVIEWERS}
    if method in ('GET','HEAD','OPTIONS'):
        return role in {'viewer',*REVIEWERS}
    if path.startswith('/api/settings/'):
        return role in MANAGERS
    if path.startswith('/api/preferences/'):
        return role!='viewer'
    if path=='/api/auth/logout':
        return True
    return role in REVIEWERS
