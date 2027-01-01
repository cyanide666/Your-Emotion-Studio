"""Your Emotion 3D. Read the existing Windows OAuth grant and check the selected channel."""
import ctypes as ct
import json
import os
from pathlib import Path
import re
import tempfile
import urllib.error
import urllib.parse as url
import urllib.request as http
import http.client as client_http

TOKEN = 'https://oauth2.googleapis.com/token'
CHANNELS = 'https://youtube.googleapis.com/youtube/v3/channels'
SCOPE = 'https://www.googleapis.com/auth/youtube.readonly'
from channel_config import read as read_profile
_profile=read_profile()
TARGET=_profile['title'] if _profile else 'Unconfigured channel'
HANDLE=_profile['handle'] if _profile else ''
ZONE_NAME=_profile['zone'] if _profile else 'Asia/Dhaka'
UPLOAD = 'https://www.googleapis.com/auth/youtube.upload'
SCOPES = (SCOPE, UPLOAD)
PLAYLIST = 'https://youtube.googleapis.com/youtube/v3/playlistItems'
VIDEOS = 'https://youtube.googleapis.com/youtube/v3/videos'
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
DHAKA=ZoneInfo(ZONE_NAME)


class Problem(Exception):
    pass


def require(ok, message):
    if not ok:
        raise Problem(message)


def display(text):
    return ''.join(ch if ch.isprintable() else ' ' for ch in str(text))[:160]


def protect(payload, decrypt=False):
    """Windows DPAPI with current-user scope and no UI. Only encrypted data is written."""
    from ctypes import wintypes as w
    class Blob(ct.Structure):
        _fields_ = [('size', w.DWORD), ('data', ct.c_void_p)]
    ptr = ct.POINTER(Blob)
    crypt = ct.WinDLL('crypt32', use_last_error=True)
    kernel = ct.WinDLL('kernel32', use_last_error=True)
    crypt.CryptProtectData.argtypes = [ptr, w.LPCWSTR, ptr, ct.c_void_p, ct.c_void_p, w.DWORD, ptr]
    crypt.CryptUnprotectData.argtypes = [ptr, ct.POINTER(w.LPWSTR), ptr, ct.c_void_p, ct.c_void_p, w.DWORD, ptr]
    crypt.CryptProtectData.restype = crypt.CryptUnprotectData.restype = w.BOOL
    kernel.LocalFree.argtypes = [ct.c_void_p]
    kernel.LocalFree.restype = ct.c_void_p
    buffer = ct.create_string_buffer(payload)
    raw = Blob(len(payload), ct.cast(buffer, ct.c_void_p))
    result = Blob()
    operation = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    try:
        ok = operation(ct.byref(raw), None, None, None, None, 1, ct.byref(result))
        require(ok and result.data and result.size, 'Windows protection failed. Use the same Windows profile.')
        return ct.string_at(result.data, result.size)
    finally:
        ct.memset(ct.addressof(buffer), 0, len(buffer))
        if result.data:
            if decrypt:
                ct.memset(result.data, 0, result.size)
            kernel.LocalFree(result.data)


def save_binding(path, binding):
    raw = json.dumps(binding, ensure_ascii=False).encode('utf-8')
    encrypted = protect(raw)
    require(protect(encrypted, True) == raw, 'Windows protection check failed.')
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='yt-check-', dir=str(path.parent))
    try:
        with os.fdopen(fd, 'wb') as handle:
            handle.write(encrypted)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


class NoRedirect(http.HTTPRedirectHandler):
    def http_error_308(self, req, fp, code, msg, headers):
        raise urllib.error.HTTPError(req.full_url, code, msg, headers, fp)

    def redirect_request(self, *args, **kwargs):
        raise Problem('Unexpected redirect. No credentials were forwarded.')


def request(endpoint, *, form=None, access=None, params=None):
    if endpoint == TOKEN:
        require(form and access is None, 'Token request rejected.')
        req = http.Request(TOKEN, data=url.urlencode(form).encode('ascii'),
                           headers={'Content-Type': 'application/x-www-form-urlencoded'})
    elif endpoint in (CHANNELS, PLAYLIST, VIDEOS):
        require(access and form is None and params and not any(k in params for k in ('access_token','key')),
                'Invalid read request.')
        req = http.Request(endpoint+'?'+url.urlencode(params), method='GET', headers={'Authorization':'Bearer '+access})
    else:
        raise Problem('Unsupported endpoint.')
    try:
        with http.build_opener(NoRedirect()).open(req, timeout=35) as response:
            doc = json.loads(response.read(1024*1024))
    except urllib.error.HTTPError as exc:
        try:
            err = json.loads(exc.read(65536)).get('error')
        except (ValueError, OSError, AttributeError):
            err = None
        finally:
            exc.close()
        if err == 'invalid_grant' or exc.code == 401:
            raise Problem('Authorization expired or was revoked. Run again with Connections > Choose JSON or Reconnect YouTube.') from None
        if err == 'invalid_client':
            raise Problem('Google rejected the Desktop client. Check the selected JSON.') from None
        if exc.code == 403:
            raise Problem('Google denied access. Check the selected project, API, test user, consent and quota.') from None
        raise Problem('Google request failed (HTTP %d). No response details printed.' % exc.code) from None
    require(isinstance(doc, dict), 'Unexpected reply from Google.')
    return doc


def stored(file):
    require(file.is_file() and not file.is_symlink() and file.stat().st_size < 131072,
            'Missing or invalid protected file. First use the original YouTube Check ZIP in this Windows account.')
    return json.loads(protect(file.read_bytes(), True))


def client_data(info):
    client = info['client']
    require(re.fullmatch(r'[0-9A-Za-z_-]{5,200}\.apps\.googleusercontent\.com',client['client_id'])
            and client['client_secret'],'Invalid desktop client. Check the original sign-in.')
    return {k:client[k] for k in ('client_id','client_secret')}


def verify_token(token, refreshing=False):
    require(token.get('access_token') and token.get('token_type','').casefold()=='bearer',
            'Missing Google authorization. Run Connections > Choose JSON or Reconnect YouTube.')
    # A refresh response may omit unchanged scopes. The stored grant was checked at authorization.
    granted = token.get('scope', ' '.join(SCOPES) if refreshing else '')
    require(set(granted.split()) == set(SCOPES),
            'Expected only youtube.readonly and youtube.upload. Check both permissions and retry Connections > Choose JSON or Reconnect YouTube.')
    return token['access_token']


def account(access, expected):
    require(bool(HANDLE),'Run first-time setup before connecting YouTube.')
    result = request(CHANNELS, access=access, params=dict(
        mine='true', part='snippet,contentDetails', maxResults=50,
        fields='nextPageToken,items(id,snippet(title,customUrl),contentDetails/relatedPlaylists/uploads)'))
    rows=result.get('items',[])
    require(len(rows)==1 and not result.get('nextPageToken'),
            'Select only '+TARGET+' using the Google account that owns the channel.')
    row=rows[0]
    require(row.get('id')==expected, 'Different YouTube channel ID. Access was not saved.')
    snippet=row['snippet']
    require(' '.join(snippet['title'].split()).casefold()==TARGET.casefold()
            and snippet.get('customUrl','').strip().casefold()==HANDLE.casefold(),
            'The channel title or handle did not match. Check '+TARGET+' in YouTube Studio.')
    playlist=row.get('contentDetails',{}).get('relatedPlaylists',{}).get('uploads')
    require(playlist and re.fullmatch(r'[A-Za-z0-9_-]{5,150}', playlist),
            'No uploads playlist available. Check channel access.')
    print('CHANNEL MATCHED | '+TARGET+' | '+HANDLE)
    return playlist


def authorize(folder):
    original=folder/'youtube-readonly.dpapi'
    target=folder/'youtube-publisher.dpapi'
    require(not target.is_symlink(), 'Unexpected protected settings path.')
    prior=stored(original)
    expected=prior.get('channel_id','')
    require(re.fullmatch(r'UC[A-Za-z0-9_-]{22}',expected) and prior.get('scope')==SCOPE,
            'Use the read-only channel verification first.')
    client=client_data(prior)
    if target.exists():
        grant=stored(target)
        require(grant.get('channel_id')==expected and grant.get('handle')==HANDLE
                and grant.get('scopes')==list(SCOPES) and client_data(grant)==client,
                'The saved upload authorization does not match. Review your channel and use Connections > Choose JSON or Reconnect YouTube.')
        token=request(TOKEN, form={**client, 'refresh_token':grant['refresh_token'],'grant_type':'refresh_token'})
        access=verify_token(token,refreshing=True)
        playlist=account(access,expected)
        if token.get('refresh_token'):
            save_binding(target,dict(grant,refresh_token=token['refresh_token']))

    else:
        raise Problem('No upload grant. Reconnect in Studio Connections.')
    return access,playlist,expected


def timestamp(value):
    stamp=datetime.fromisoformat(value.replace('Z','+00:00'))
    require(stamp.utcoffset() is not None,'Unrecognized YouTube timestamp. No slot suggested.')
    return stamp.astimezone(DHAKA)


def title_key(title):
    return ' '.join(re.findall(r'\w+', title.casefold().replace('’','').replace("'","")))


def inventory(access,playlist,expected,title):
    page=None
    seen=set()
    listed=set()
    busy=set()
    same=False
    for _ in range(20):
        params=dict(part='contentDetails',playlistId=playlist,maxResults=50,
                    fields='nextPageToken,items(contentDetails/videoId)')
        if page:params['pageToken']=page
        data=request(PLAYLIST,access=access,params=params)
        ids=set()
        for entry in data.get('items',[]):
            video=entry['contentDetails']['videoId']
            require(re.fullmatch(r'[A-Za-z0-9_-]{5,64}',video),'Unexpected video identifier.')
            ids.add(video)
        ids-=listed
        if ids:
            result=request(VIDEOS,access=access,params=dict(part='snippet,status',id=','.join(sorted(ids)),
                           fields='items(id,snippet(channelId,title,publishedAt),status(privacyStatus,publishAt))'))
            rows=result.get('items',[])
            require({row['id'] for row in rows}==ids,'Some upload details were unavailable. Check the schedule in Studio.')
            for row in rows:
                snip=row['snippet']
                require(snip['channelId']==expected,'A video belongs to another channel. Aborted.')
                if title and title_key(snip['title'])==title_key(title):
                    same=True
                status=row['status']
                if status.get('publishAt'):
                    busy.add(timestamp(status['publishAt']).date())
                if status['privacyStatus']=='public':
                    busy.add(timestamp(snip['publishedAt']).date())
            listed.update(ids)
        page=data.get('nextPageToken')
        if not page:return busy, same, len(listed)
        require(page not in seen,'Repeated playlist page. Check the schedule in Studio.')
        seen.add(page)
    raise Problem('Over 1,000 uploads. Stopping before suggesting a possibly conflicting date.')


def next_slot(busy,now):
    here=now.astimezone(DHAKA)
    slot=here.replace(hour=6,minute=0,second=0,microsecond=0)
    if slot<=here:slot+=timedelta(days=1)
    while slot.date() in busy:
        slot+=timedelta(days=1)
    return slot


UPLOAD_PATH = '/upload/youtube/v3/videos'
INSERT = 'https://www.googleapis.com'+UPLOAD_PATH+'?'+url.urlencode(
    dict(uploadType='resumable', part='snippet,status'))
ID_PATTERN = r'[A-Za-z0-9_-]{11}'


class Interrupted(Exception):
    pass


def valid_session(location):
    parts = url.urlsplit(location)
    require(parts.scheme == 'https' and parts.netloc in ('www.googleapis.com', 'youtube.googleapis.com',
            'upload.youtube.googleapis.com', 'upload.googleapis.com') and parts.path == UPLOAD_PATH
            and parts.query and not parts.fragment and all(32 < ord(c) < 127 for c in location),
            'Unexpected YouTube upload location. No file was sent to it.')
    return location


def exchange(req):
    try:
        with http.build_opener(NoRedirect()).open(req, timeout=90) as response:
            return response.status, response.headers, response.read(1024*1024)
    except urllib.error.HTTPError as exc:
        with exc:
            if exc.code == 308 and req.get_method() == 'PUT':
                return 308, exc.headers, b''
            if exc.code in (408,500,502,503,504):
                raise Interrupted() from None
            try:
                reason = json.loads(exc.read(65536))['error']['errors'][0]['reason']
                if not re.fullmatch('[A-Za-z]{2,55}',reason): reason='see Studio'
            except Exception:
                reason='see Studio'
            if exc.code == 401:
                raise Problem('Sign in again with Connections > Choose JSON or Reconnect YouTube.') from None
            if exc.code in (404,410):
                raise Problem('Upload session unavailable. Check Studio before taking any action.') from None
            raise Problem('YouTube upload HTTP %d (%s). Check Studio and API quota.' % (exc.code,reason)) from None
    except (OSError, client_http.HTTPException):
        raise Interrupted() from None


def begin(access,metadata,total):
    headers={'Authorization':'Bearer '+access, 'Content-Type':'application/json; charset=utf-8',
             'X-Upload-Content-Length':str(total), 'X-Upload-Content-Type':'video/mp4'}
    request=http.Request(INSERT, data=json.dumps(metadata,ensure_ascii=False).encode('utf8'),
                         headers=headers, method='POST')
    try:
        code, response, _ = exchange(request)
    except Interrupted:
        raise Problem('Cannot start a resumable session. No video bytes were sent. Retry once.') from None
    require(code in (200,201) and response.get('Location'), 'YouTube did not provide a resumable upload session.')
    return valid_session(response['Location'])


def transfer(access, location, content, resume, guard, pause):
    """A retry queries the same session. A new insert never happens here."""
    location=valid_session(location)
    from yeweb import live
    size=len(content)
    offset = None if resume else 0
    for attempt in range(8):
        headers={'Authorization':'Bearer '+access,'Content-Type':'video/mp4'}
        if offset is None:
            payload=b''
            headers['Content-Range']='bytes */%d'%size
        else:
            require(0<=offset<size,'Unclear upload progress. Check Studio.')
            guard()
            payload=memoryview(content)[offset:]
            if offset:
                headers['Content-Range']='bytes %d-%d/%d'%(offset,size-1,size)
        headers['Content-Length']=str(len(payload))
        live.emit('UPLOAD','sending',offset if offset is not None else 0,size)
        try:
            code, response, body=exchange(http.Request(location,data=payload,headers=headers,method='PUT'))
        except Interrupted:
            offset=None
            pause(min(2**attempt,32))
            continue
        if code in (200,201):
            try:
                ident=json.loads(body)['id']
            except Exception:
                raise Problem('Missing video ID. Check Studio. Retry only this saved session.') from None
            require(isinstance(ident,str) and re.fullmatch(ID_PATTERN,ident), 'Invalid video ID. Check Studio.')
            live.emit('UPLOAD','accepted',size,size)
            return ident
        require(code==308,'Unexpected session response. Check Studio.')
        rng=response.get('Range')
        require(not rng or re.fullmatch(r'bytes=0-\d+',rng), 'Unexpected progress response. Check Studio.')
        next_byte=int(rng.split('-')[1])+1 if rng else 0
        require(next_byte <= size,'Invalid upload offset. Check Studio.')
        live.emit('UPLOAD','confirmed',next_byte,size)
        offset=next_byte if next_byte<size else None
        delay=response.get('Retry-After','0')
        require(delay.isdigit() and int(delay)<=300,'Retry later with the same session.')
        pause(max(int(delay), 1))
    raise Problem('Upload incomplete. Run once again to check the saved session. Do not upload a second copy.')


def remote(access,expected,ident,meta):
    require(re.fullmatch(ID_PATTERN,ident),'Expected an 11-character YouTube video ID.')
    answer=request(VIDEOS, access=access, params=dict(id=ident,part='snippet,status',
        fields='items(id,snippet(title,channelId),status(privacyStatus,publishAt,uploadStatus))'))
    video=answer.get('items',[])
    if not video:return None
    require(len(video)==1 and video[0]['id']==ident and video[0]['snippet']['channelId']==expected,
            'Different video or channel. Check Studio.')
    row=video[0]
    require(row['snippet']['title']==meta['snippet']['title'], 'Title mismatch. Review this upload in Studio.')
    status=row['status']
    require(status.get('uploadStatus') not in ('failed','rejected','deleted'), 'Upload failed or rejected. Review in Studio.')
    want=meta['status']
    if status.get('privacyStatus')!=want['privacyStatus']:return None
    if want.get('publishAt'):
        if not status.get('publishAt') or timestamp(status['publishAt'])!=timestamp(want['publishAt']):return None
    elif status.get('publishAt'):return None
    return status.get('uploadStatus') if status.get('uploadStatus') in ('uploaded','processed') else None
