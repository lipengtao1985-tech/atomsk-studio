"""Project-scoped, expiring requests for ZCode's supported desktop sampling API."""
import json,time,uuid,os
from pathlib import Path

MAX_BYTES=2_000_000
def write_json(path,value):
    tmp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    tmp.write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8');os.replace(tmp,path)

class Queue:
    def __init__(self,base):
        self.root=Path(base)/'zcode-bridge';self.root.mkdir(parents=True,exist_ok=True)
    def path(self,id):
        if not isinstance(id,str) or len(id)!=32 or any(c not in '0123456789abcdef' for c in id):raise ValueError('Invalid request ID')
        return self.root/(id+'.json')
    def read(self,path):
        if path.is_symlink() or path.stat().st_size>MAX_BYTES:raise ValueError('Invalid bridge file')
        return json.loads(path.read_text(encoding='utf-8'))
    def alive(self):
        try:return time.time()-self.read(self.root/'heartbeat.json')['time']<12
        except (OSError,ValueError,KeyError,TypeError):return False
    def heartbeat(self):write_json(self.root/'heartbeat.json',{'time':time.time()})
    def submit(self,messages,schema,timeout=240):
        id=uuid.uuid4().hex
        value={'id':id,'expires':time.time()+timeout,'status':'pending','messages':messages,'schema':schema}
        if len(json.dumps(value,ensure_ascii=False).encode('utf-8'))>MAX_BYTES:raise ValueError('规划上下文超过 2 MB')
        write_json(self.path(id),value);return id
    def claim(self,owner):
        if not isinstance(owner,str) or len(owner)>100:raise ValueError('Invalid owner')
        self.heartbeat()
        for path in sorted(self.root.glob('*.json')):
            if path.name=='heartbeat.json':continue
            try:d=self.read(path)
            except (OSError,ValueError):continue
            if d.get('status')!='pending' or d.get('expires',0)<time.time():continue
            # Exclusive lease prevents two open panels from processing one request.
            lock=path.with_suffix('.lease')
            try:
                with lock.open('x',encoding='utf-8') as f:f.write(owner)
            except FileExistsError:continue
            d['status']='running';d['owner']=owner;write_json(path,d);return d
        return None
    def respond(self,id,owner,text='',model='',error=''):
        path=self.path(id);d=self.read(path)
        if d['status']!='running' or d.get('owner')!=owner or d['expires']<time.time():raise ValueError('Request expired, cancelled or owned by another panel')
        if not isinstance(text,str) or len(text)>200000:raise ValueError('Response too large')
        if not error and (model.lower()!='glm-5.3'):
            error='桌面模型返回 '+str(model)+'；请在 ZCode 当前会话选择 GLM-5.3 后重试。'
        d.update(status='failed' if error else 'done',text=text,model=model,error=str(error)[:2000]);write_json(path,d)
    def cancel(self,id):
        path=self.path(id);d=self.read(path)
        if d['status'] in ['pending','running']:d['status']='cancelled';write_json(path,d)

def chat(messages,schema,project):
    from paths import BASE
    from zcode_backend import parse_response
    q=Queue(BASE)
    if not q.alive():raise ValueError('请先在 ZCode 当前 GLM-5.3 会话打开「Atomsk 建模连接」面板并点击连接，然后返回工作台发送需求。无需命令行登录。')
    id=q.submit(messages,schema)
    write_json(Path(project)/('zcode-desktop-'+id+'.json'),{'id':id,'transport':'desktop-sampling'})
    try:
        while True:
            d=q.read(q.path(id))
            if d['status']=='done':
                write_json(Path(project)/('zcode-output-'+id+'.json'),{'response':d['text'],'model':d['model']})
                return parse_response(json.dumps({'response':d['text']}),schema)
            if d['status']=='failed':raise ValueError(d['error'])
            if d['status']=='cancelled':raise ValueError('ZCode 请求已取消')
            if d['expires']<time.time():raise ValueError('ZCode 桌面请求超时，已有方案保留。')
            time.sleep(.25)
    finally:q.cancel(id)
