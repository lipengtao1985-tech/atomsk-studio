"""Local Ollama health check with a bounded, quiet server start on Windows."""
import os,shutil,subprocess,time
from pathlib import Path

URL='http://localhost:11434'

def _executable():
    found=shutil.which('ollama')
    if found:return found
    local=os.environ.get('LOCALAPPDATA')
    if local:
        candidate=Path(local)/'Programs'/'Ollama'/'ollama.exe'
        if candidate.is_file():return str(candidate)
    return None

def tags(session):
    endpoint=URL+'/api/tags'
    try:
        response=session.get(endpoint,timeout=3);response.raise_for_status();return response.json().get('models',[])
    except Exception as first:
        executable=_executable()
        if executable:
            try:
                subprocess.Popen([executable,'serve'],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),close_fds=True)
                deadline=time.monotonic()+10
                while time.monotonic()<deadline:
                    time.sleep(.5)
                    try:
                        response=session.get(endpoint,timeout=2);response.raise_for_status();return response.json().get('models',[])
                    except Exception:pass
            except OSError:pass
        raise ValueError('无法连接本机 Ollama（localhost:11434）。软件已尝试启动服务但仍未就绪；请打开 Ollama 应用确认运行后重试。原因为：'+str(first)[:300]) from first
