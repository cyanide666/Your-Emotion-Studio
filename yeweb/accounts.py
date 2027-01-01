"""Use official desktop login flows only. The web client never handles OAuth secrets."""
import os, re, shutil, secrets, subprocess as sp
from pathlib import Path
import autopilot as ap
import ye_publish as pub
import ye_youtube as yt
from ye_youtube import require, Problem
from . import oauth

SELECT=ap.DATA/'studio-login.json'
CONNECT=pub.PRIVATE/'youtube-studio.dpapi'

def private():
    p=pub.PRIVATE
    require(not p.is_symlink() and p.resolve()==p and not CONNECT.is_symlink(),'Check private settings folder.')
    p.mkdir(exist_ok=True,mode=0o700)
    return p

def stored_id():
    p=private()/'youtube-readonly.dpapi'
    if not p.exists():return None
    val=yt.stored(p)['channel_id']
    require(re.fullmatch('UC[A-Za-z0-9_-]{22}',val),'Unexpected saved channel.')
    return val

def authorize():
    private()
    if not CONNECT.exists():raise Problem('Choose JSON in Studio Connections to connect your YouTube account.')
    grant=yt.stored(CONNECT)
    expected=stored_id() or grant['channel_id']
    require(grant['channel_id']==expected and grant['handle']==yt.HANDLE and grant['scopes']==list(yt.SCOPES),
            'Google authorization does not match this channel.')
    result=yt.request(yt.TOKEN,form={**yt.client_data(grant),'grant_type':'refresh_token',
                                     'refresh_token':grant['refresh_token']})
    access=yt.verify_token(result,refreshing=True)
    playlist=yt.account(access,expected)
    if result.get('refresh_token'):yt.save_binding(CONNECT,dict(grant,refresh_token=result['refresh_token']))
    return access,playlist,expected

def google(change=False):
    expected=stored_id()
    if CONNECT.exists():
        current=yt.stored(CONNECT)
        expected=expected or current['channel_id']
    original=private()/'youtube-readonly.dpapi'
    if change:client=oauth.read_client(oauth.select_file())
    elif CONNECT.exists():client=yt.client_data(current)
    elif original.exists():client=yt.client_data(yt.stored(original))
    else:raise Problem('Use Choose JSON to connect a Desktop OAuth client first.')
    result=oauth.browser_login(client)
    access=yt.verify_token(result)
    require(result.get('refresh_token'),'Google did not return offline permission. Previous settings kept.')
    if not expected:
        found=yt.request(yt.CHANNELS,access=access,params=dict(mine='true',part='id',fields='items(id)')).get('items',[])
        require(len(found)==1 and re.fullmatch(r'UC[A-Za-z0-9_-]{22}',found[0]['id']),'Select the right channel.')
        expected=found[0]['id']
    yt.account(access,expected)
    yt.save_binding(CONNECT,dict(client=client,channel_id=expected,handle=yt.HANDLE,scopes=list(yt.SCOPES),
                                  refresh_token=result['refresh_token']))

def cli():
    default=Path(os.environ.get('APPDATA',''))/'npm'/'codex.cmd'
    path=str(default) if default.is_file() else shutil.which('codex')
    require(path and Path(path).is_absolute(),'Codex CLI missing. See the ChatGPT guide.')
    return path

def selected():
    key=ap.read(SELECT)['profile'] if SELECT.exists() else 'default'
    require(key=='default' or re.fullmatch(r'profile-[a-f0-9]{20}',key),'Invalid Codex profile.')
    return key

def cli_env(profile):
    env=os.environ.copy()
    for name in ['OPENAI_API_KEY','CODEX_API_KEY','OPENAI_BASE_URL','AZURE_OPENAI_API_KEY','CODEX_ACCESS_TOKEN']:
        env.pop(name,None)
    if profile!='default':
        require(re.fullmatch('profile-[a-f0-9]{20}',profile),'Invalid profile.')
        path=private()/profile
        require(path.resolve()==path and path.is_dir(),'Missing Codex profile. Sign in again.')
        env['CODEX_HOME']=str(path)
    return env

def use_selected():
    # Called in the child worker only.
    env=cli_env(selected())
    for name in ['OPENAI_API_KEY','CODEX_API_KEY','OPENAI_BASE_URL','AZURE_OPENAI_API_KEY','CODEX_ACCESS_TOKEN']:
        os.environ.pop(name,None)
    if 'CODEX_HOME' in env:os.environ['CODEX_HOME']=env['CODEX_HOME']

def execute(args,key,timeout):
    return sp.run([cli(),*args],cwd=private(),env=cli_env(key),stdin=sp.DEVNULL,
                  stdout=sp.PIPE,stderr=sp.PIPE,creationflags=getattr(sp,'CREATE_NO_WINDOW',0),timeout=timeout)

def signed_in(key=None):
    check=execute(['login','status'],key or selected(),25)
    return not check.returncode and b'logged in using chatgpt' in (check.stdout+check.stderr).lower()

def chat(default=False):
    key='default' if default else 'profile-'+secrets.token_hex(10)
    if not default:
        path=private()/key
        path.mkdir()
        (path/'config.toml').write_text('cli_auth_credentials_store = "keyring"\n',encoding='ascii')
        result=execute(['login'],key,300)
        require(not result.returncode,'Browser login was not completed. Existing account kept. Check Codex access.')
    require(signed_in(key),'ChatGPT login not verified. Existing account kept.')
    ap.save(SELECT,dict(profile=key))

def signout():
    key=selected()
    require(key!='default','Default Windows CLI login is managed by Codex.')
    require(execute(['logout'],key,30).returncode==0,'Codex sign out did not finish.')
