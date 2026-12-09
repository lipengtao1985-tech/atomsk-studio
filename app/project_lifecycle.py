"""Only explicitly owned, direct-child project directories can be erased."""
import json, uuid, shutil, stat
from pathlib import Path
from paths import PROJECTS

MARKER='.atomsk-project.json'
def mark(path):
    path=Path(path).resolve()
    if path.parent!=PROJECTS.resolve():raise ValueError('工程必须位于工作台 projects 目录内。')
    path.mkdir(parents=True,exist_ok=True)
    marker=path/MARKER
    if not marker.exists():marker.write_text(json.dumps({'application':'AtomskStudio','id':uuid.uuid4().hex}),encoding='utf-8')
    return path

def validate(path):
    raw=Path(path)
    if raw.is_symlink() or raw.resolve().parent!=PROJECTS.resolve():raise ValueError('不能清理工程目录以外的位置。')
    path=raw.resolve()
    if json.loads((path/MARKER).read_text())['application']!='AtomskStudio':raise ValueError('工程归属标记无效。')
    for p in [path,*path.rglob('*')]:
        if p.is_symlink() or getattr(p.lstat(),'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError('工程含链接或目录联接，请先人工检查：'+str(p))
    return path

def erase(path):
    path=validate(path)
    shutil.rmtree(path)

def stop_process(proc):
    if proc is None:return
    proc.blockSignals(True)
    # Stop only the owned process tree (planner may have a ZCode child).
    if __import__('os').name=='nt' and proc.processId():
        import subprocess
        subprocess.run(['taskkill','/PID',str(proc.processId()),'/T','/F'],capture_output=True,
                       timeout=15,creationflags=subprocess.CREATE_NO_WINDOW)
    proc.kill()
    if not proc.waitForFinished(10000) and proc.state()!=proc.ProcessState.NotRunning:
        proc.blockSignals(False)
        raise RuntimeError('进程尚未退出，保留工程文件。')
    proc.deleteLater()
