from backend.tests.test_admin import admin,company,PASSWORD


def test_bank_mention_has_readable_context_and_escapes_user_text(admin):
    from backend.tests.test_admin import account
    co=company(admin);bank=account(admin,co,'0143')
    me=admin.get('/api/auth/me').json()
    response=admin.post('/api/notes',json={'entity_type':'bank_account','entity_id':bank['id'],
        'body':'@Workspace Admin please check <script>alert(1)</script>', 'mention_ids':[me['id']]})
    assert response.status_code==200,response.text
    notice=next(n for n in admin.get('/api/notifications').json()['items'] if n['id'].startswith('mention-'))
    assert 'Checking 0143' in notice['text_body']
    assert 'NGASW Company' in notice['text_body']
    assert 'Companies & banks / Bank account' in notice['text_body']
    assert bank['id'] not in notice['html_body']
    assert '<script>' not in notice['html_body']
    assert '&lt;script&gt;' in notice['html_body']


def test_mentions_are_persisted_private_readable_and_archivable(admin):
    co=company(admin)
    person=admin.post('/api/admin/users',json={'username':'reviewer','display_name':'Test Reviewer','password':PASSWORD,'role':'reviewer','team':{'customer_ids':[co['customer_id']]}}).json()
    assert admin.get('/api/notes/users').status_code==200
    payload={'entity_type':'company','entity_id':co['id'],'body':'@Test Reviewer check the receiving bank.','mention_ids':[person['id']]}
    response=admin.post('/api/notes',json=payload)
    assert response.status_code==200,response.text
    assert response.json()['notified']==1
    assert not any(n['id'].startswith('mention-') for n in admin.get('/api/notifications').json()['items'])
    assert admin.get('/api/notes',params={'entity_type':'company','entity_id':co['id']}).json()['items'][0]['body']==payload['body']
    admin.post('/api/auth/logout');assert admin.post('/api/auth/login',json={'username':'reviewer','password':PASSWORD}).status_code==200
    notice=next(n for n in admin.get('/api/notifications').json()['items'] if n['id'].startswith('mention-'))
    identifier=notice['id']
    assert admin.get('/api/notifications/'+identifier).json()['context']['id']==co['id']
    assert admin.post('/api/notifications/'+identifier+'/read').json()['read']
    assert admin.post('/api/notifications/'+identifier+'/archive').json()['archived']
    assert not admin.get('/api/notifications').json()['items']
    assert admin.get('/api/notifications?archived=true').json()['items'][0]['id']==identifier


def test_notes_reject_deleted_transfers_inactive_users_and_blank_text(admin):
    assert admin.post('/api/notes',json={'entity_type':'transfer','entity_id':'removed:source','body':'test'}).status_code==404
    co=company(admin)
    base={'entity_type':'company','entity_id':co['id'],'body':'test'}
    assert admin.post('/api/notes',json={**base,'mention_ids':['not-an-active-user']}).status_code==422
    assert admin.post('/api/notes',json={**base,'body':'  '}).status_code==422
