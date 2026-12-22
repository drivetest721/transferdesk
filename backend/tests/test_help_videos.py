from fastapi.testclient import TestClient
from backend.app.main import create_app
from backend.tests.test_admin import admin,PASSWORD


def videos(tmp_path,monkeypatch):
    folder=tmp_path/'videos';folder.mkdir()
    (folder/'AccuVelocity InterCo Transaction Reco Website - Initial Settings.mp4').write_bytes(bytes(range(256))*40)
    (folder/'notes.txt').write_text('not a video')
    (tmp_path/'secret.mp4').write_bytes(b'outside the folder')
    monkeypatch.setenv('QBO_HELP_VIDEO_DIR',str(folder))
    return folder


def test_lists_only_videos_with_readable_titles(admin,tmp_path,monkeypatch):
    videos(tmp_path,monkeypatch)
    items=admin.get('/api/help/videos').json()['items']
    assert items==[{'id':'initial-settings','title':'Initial Settings','bytes':10240,'type':'video/mp4'}]


def test_streams_whole_file_and_byte_ranges_for_seeking(admin,tmp_path,monkeypatch):
    folder=videos(tmp_path,monkeypatch);content=next(folder.glob('*.mp4')).read_bytes()
    whole=admin.get('/api/help/videos/initial-settings')
    assert whole.status_code==200 and whole.content==content and whole.headers['content-type']=='video/mp4'
    assert whole.headers['accept-ranges']=='bytes' and whole.headers['cache-control']=='private, max-age=86400'
    part=admin.get('/api/help/videos/initial-settings',headers={'Range':'bytes=100-199'})
    assert part.status_code==206 and part.content==content[100:200]
    assert 'content-encoding' not in part.headers


def test_unknown_ids_and_paths_are_not_served(admin,tmp_path,monkeypatch):
    videos(tmp_path,monkeypatch)
    for path in ('notes','secret','..%2Fsecret.mp4','..%5Csecret.mp4'):
        assert admin.get('/api/help/videos/'+path).status_code==404


def test_missing_folder_lists_nothing(admin,tmp_path,monkeypatch):
    monkeypatch.setenv('QBO_HELP_VIDEO_DIR',str(tmp_path/'absent'))
    assert admin.get('/api/help/videos').json()=={'items':[]}


def test_videos_require_sign_in(admin,tmp_path,monkeypatch):
    videos(tmp_path,monkeypatch)
    admin.post('/api/auth/logout')
    assert admin.get('/api/help/videos').status_code==401
    assert admin.get('/api/help/videos/initial-settings').status_code==401


def test_other_api_responses_stay_no_store(admin):
    assert admin.get('/api/registry').headers['cache-control']=='no-store'
