import copy
import json
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from backend.tests.test_api import client,upload,run_sync
from backend.app.database import observations,candidates,runs


def test_failed_result_save_rolls_back_observations_candidates_and_public_result(client):
    identifier=run_sync(client,upload(client));storage=client.app.state.storage
    run=storage.get_run(identifier);payload=json.loads(run['result_data'])
    public_before=client.get(f'/api/runs/{identifier}/transactions').json()
    def stored():
        with storage.connection() as db:
            return {
                'observations':[dict(r) for r in db.sa.execute(select(observations).where(observations.c.run_id==identifier).order_by(observations.c.id)).mappings()],
                'candidates':[dict(r) for r in db.sa.execute(select(candidates).where(candidates.c.run_id==identifier).order_by(candidates.c.id)).mappings()],
                'result':dict(db.sa.execute(select(runs).where(runs.c.id==identifier)).mappings().one()),
            }
    before=stored();transactions=[json.loads(row['data']) for row in before['observations']]
    broken=copy.deepcopy(payload);broken['rows'].append(copy.deepcopy(broken['rows'][0]))
    with pytest.raises(IntegrityError):storage.save_result(identifier,broken,transactions)
    assert stored()==before
    assert client.get(f'/api/runs/{identifier}/transactions').json()==public_before
