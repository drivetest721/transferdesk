from datetime import datetime,timedelta,timezone
from starlette.routing import Match
from sqlalchemy import select
from backend.tests.test_admin import admin,company
from backend.app.audit import event
from backend.app.database import audit_events,request_logs,users


def test_registered_static_api_routes_are_not_shadowed(admin):
    def flatten(routes):
        for route in routes:
            if hasattr(route,'original_router'):yield from flatten(route.original_router.routes)
            elif hasattr(route,'path') and hasattr(route,'methods'):yield route
    routes=list(flatten(admin.app.routes))
    assert len(routes)>100
    seen=set()
    for index,route in enumerate(routes):
        for method in route.methods-{'HEAD','OPTIONS'}:
            assert (method,route.path) not in seen,(method,route.path)
            seen.add((method,route.path))
            if '{' in route.path:continue
            scope={'type':'http','path':route.path,'root_path':'','method':method}
            assert all(earlier.matches(scope)[0]!=Match.FULL for earlier in routes[:index]),(method,route.path)


def test_audit_pagination_is_stable_when_new_records_arrive(admin):
    co=company(admin);storage=admin.app.state.storage
    stamp=(datetime.now(timezone.utc)-timedelta(minutes=1)).isoformat()
    with storage.connection() as db:
        ids=[event(db,'sync.audit_test','customer',co['customer_id']) for _ in range(65)]
        db.sa.execute(audit_events.update().where(audit_events.c.id.in_(ids)).values(time=stamp))
    first=admin.get('/api/admin/audit',params={'action':'sync.audit_test'}).json()
    assert first['total']==65 and len(first['items'])==50
    with storage.connection() as db:event(db,'sync.audit_test','customer',co['customer_id'])
    second=admin.get('/api/admin/audit',params={'action':'sync.audit_test','page':2,'before':first['snapshot_before']}).json()
    assert second['total']==65 and len(second['items'])==15
    assert {r['id'] for r in first['items']+second['items']}==set(ids)
    assert [r['id'] for r in first['items']+second['items']]==sorted(ids,reverse=True)


def test_log_pagination_excludes_its_own_requests_and_later_writes(admin):
    storage=admin.app.state.storage
    with storage.connection() as db:
        db.sa.execute(users.update().values(role='developer'))
        template=dict(db.sa.execute(select(request_logs).limit(1)).mappings().one())
        stamp=(datetime.now(timezone.utc)-timedelta(minutes=1)).isoformat()
        ids=[f'{i:032x}' for i in range(70)]
        db.sa.execute(request_logs.insert(),[{**template,'id':key,'time':stamp} for key in ids])
    response=admin.get('/api/admin/request-logs')
    assert response.status_code==200,response.text
    first=response.json()
    collected=list(first['items'])
    for page in range(2,(first['total']+49)//50+1):
        response=admin.get('/api/admin/request-logs',params={'page':page,'before':first['snapshot_before']}).json()
        assert response['total']==first['total']
        collected.extend(response['items'])
    assert len(collected)==len({row['id'] for row in collected})==first['total']
    assert set(ids)<={row['id'] for row in collected}
