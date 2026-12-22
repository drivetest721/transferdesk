"""Setup-guide walkthrough videos, served to signed-in users with seeking support.

Videos are plain files in backend/app/Videos (or QBO_HELP_VIDEO_DIR). Adding or
removing a file there is enough; no restart or code change is needed. Requests
name a video by its listed id only, never by a path, so no other file is reachable.
"""
import os
import re
from pathlib import Path
from fastapi import APIRouter,HTTPException
from fastapi.responses import FileResponse

router=APIRouter(prefix='/api/help/videos')
TYPES={'.mp4':'video/mp4','.webm':'video/webm'}
DEFAULT_DIR=Path(__file__).resolve().parent/'Videos'


def video_dir():
    configured=os.environ.get('QBO_HELP_VIDEO_DIR','').strip()
    return Path(configured) if configured else DEFAULT_DIR


def title_for(path):
    # "AccuVelocity InterCo Transaction Reco Website - Initial Settings" -> "Initial Settings"
    return path.stem.rpartition(' - ')[2].strip() or path.stem


def slug(text):return re.sub(r'[^a-z0-9]+','-',text.lower()).strip('-')


def catalogue():
    folder=video_dir()
    if not folder.is_dir():return {}
    found={}
    for path in sorted(folder.iterdir(),key=lambda p:p.name.lower()):
        if not path.is_file() or path.suffix.lower() not in TYPES or path.name.startswith('.'):continue
        title=title_for(path);identifier=slug(title) or slug(path.stem)
        if identifier and identifier not in found:found[identifier]={'id':identifier,'title':title,'path':path}
    return found


@router.get('')
def list_videos():
    return {'items':[{'id':v['id'],'title':v['title'],'bytes':v['path'].stat().st_size,'type':TYPES[v['path'].suffix.lower()]}
                     for v in sorted(catalogue().values(),key=lambda v:v['title'].lower())]}


@router.get('/{identifier}')
def stream_video(identifier:str):
    video=catalogue().get(identifier)
    if not video:raise HTTPException(404,'Video not found')
    # FileResponse answers Range requests (206), so the player can seek without
    # downloading the whole file. Private caching avoids refetching on replay.
    return FileResponse(video['path'],media_type=TYPES[video['path'].suffix.lower()],
                        headers={'Cache-Control':'private, max-age=86400','Content-Disposition':'inline'})
