"""Fetch only the upstream Kokoro model assets, on explicit user consent."""
from pathlib import Path
import tempfile, urllib.request, shutil

ROOT=Path(__file__).resolve().parent
DIR=ROOT/'assets'/'voices'/'kokoro'
BASE='https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/'
MODELS={'kokoro-v1.0.onnx':10*1024**2,'voices-v1.0.bin':1024**2}
def main():
    DIR.mkdir(parents=True,exist_ok=True)
    missing=[name for name,size in MODELS.items() if not (DIR/name).is_file() or (DIR/name).stat().st_size<size]
    if not missing:
        print('Local voice assets already present.');return
    print('Kokoro model files required (several hundred MB). Official release:',BASE)
    print('Alternatively download these files manually into',DIR)
    print('Review the model and voice licenses at the upstream project. Downloads use HTTPS; no published checksum is pinned here.')
    if input('Download missing files from the official release? [y/N] ').strip().lower()!='y':
        raise SystemExit('Setup paused; place the model files locally and rerun setup.')
    if shutil.disk_usage(DIR).free<2*1024**3:raise SystemExit('At least 2 GiB free required to install voice assets.')
    for name in missing:
        path=DIR/name
        if path.exists():raise SystemExit('Incomplete model exists; verify or move it manually: '+name)
        with tempfile.NamedTemporaryFile(dir=DIR,suffix='.part',delete=False) as f:
            tmp=Path(f.name)
        try:
            print('Downloading',name,flush=True)
            with urllib.request.urlopen(BASE+name,timeout=60) as response, tmp.open('wb') as dst:
                if not response.geturl().startswith('https://'):raise RuntimeError('Unexpected redirect.')
                total=0
                while chunk:=response.read(1024*1024):
                    total+=len(chunk)
                    if total>1024**3:raise RuntimeError('Unexpected file size.')
                    dst.write(chunk)
                if total<MODELS[name]:raise RuntimeError('Download too small.')
            if path.exists():raise RuntimeError('Model already exists; not overwriting.')
            tmp.rename(path)
        finally:tmp.unlink(missing_ok=True)
        print('Saved',name,flush=True)
if __name__=='__main__':main()
