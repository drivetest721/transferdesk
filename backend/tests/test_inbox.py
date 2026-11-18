from backend.tests.test_admin import admin,company,PASSWORD
from backend.app.auth import create_user
from backend.app.notifications import smtp_config

def test_mail_environment_aliases(monkeypatch):
    monkeypatch.setenv('SMTP_HOST','')
    for key,value in {'MAIL_SERVER':'smtp.example.test','MAIL_PORT':'465','MAIL_USERNAME':'mailer','MAIL_PASSWORD':'secret','MAIL_FROM':'desk@example.test','MAIL_SSL':'true','MAIL_TLS':'false'}.items():monkeypatch.setenv(key,value)
    c=smtp_config()
    assert c['host']=='smtp.example.test' and c['port']==465 and c['ssl'] and not c['tls']
    assert c['user']=='mailer' and c['sender']=='desk@example.test'
    monkeypatch.setenv('SMTP_HOST','explicit.example.test')
    assert smtp_config()['host']=='explicit.example.test'

def test_inbox_recipient_privacy_read_receipts_and_viewer_access(admin):
    customer=admin.post('/api/admin/customers',json={'name':'Inbox customer'}).json()
    create_user(admin.app.state.storage,'reader@example.test','Reader',PASSWORD,role='viewer',team={'customer_ids':[customer['id']]})
    create_user(admin.app.state.storage,'other@example.test','Other',PASSWORD,role='viewer')
    body={'name':'Company alert','event_type':'company.created','recipients':['reader@example.test'],'condition':{'metric':'event'}}
    assert admin.post('/api/admin/notifications',json=body).status_code==201
    company(admin)
    assert admin.get('/api/notifications').json()['items']==[]
    admin.post('/api/auth/logout');admin.post('/api/auth/login',json={'username':'reader@example.test','password':PASSWORD})
    inbox=admin.get('/api/notifications').json()
    assert inbox['unread']==1
    identifier=inbox['items'][0]['id']
    assert 'Company alert' in inbox['items'][0]['text_body']
    detail=admin.get(f'/api/notifications/{identifier}').json()
    assert 'Transfer Desk notification' in detail['html_body']
    assert 'background:#237c1d' in detail['html_body']
    assert 'Company added' in detail['html_body']
    assert 'PREVIEW ONLY' not in detail['html_body']
    assert admin.post(f'/api/notifications/{identifier}/read',json={}).status_code==200
    assert admin.post(f'/api/notifications/{identifier}/read',json={}).status_code==200
    assert admin.get('/api/notifications').json()['unread']==0
    admin.post('/api/auth/logout');admin.post('/api/auth/login',json={'username':'other@example.test','password':PASSWORD})
    assert admin.get('/api/notifications').json()['items']==[]
    assert admin.post(f'/api/notifications/{identifier}/read',json={}).status_code==404
    assert admin.get(f'/api/notifications/{identifier}').status_code==404
