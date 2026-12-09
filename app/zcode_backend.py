"""Bridge to the installed ZCode runtime; Atomsk remains the sole executor."""
import json, os, shutil, subprocess, time
from pathlib import Path


def runtime():
    root=Path(os.environ.get('LOCALAPPDATA',''))/'Programs/ZCode/resources'
    entry=root/'glm/zcode.cjs'; node=shutil.which('node')
    if not entry.is_file() or not node:
        raise ValueError('未找到 ZCode 运行器或 Node.js，请检查本机安装。')
    if not (Path(__file__).parent/'vendor/zcode/node_modules/@napi-rs/keyring/keyring.win32-x64-msvc.node').is_file():
        raise ValueError('ZCode Windows 凭据依赖缺失，请修复软件安装；不会改用明文凭据。')
    env=os.environ.copy()
    env['ZCODE_BUILTIN_PROVIDER_CONFIG_FILE']=str(root/'config/provider/zcode-builtin.json')
    env['ZCODE_PERSONAL_PROVIDER_CONFIG_FILE']=str(Path(__file__).with_name('zcode-provider.json'))
    return [node,'--import',Path(__file__).with_name('zcode_loader.mjs').resolve().as_uri(),str(entry)],env


def parse_response(text,schema):
    import jsonschema
    envelope=json.loads(text)
    response=envelope.get('response')
    if not isinstance(response,str):raise ValueError('ZCode 未返回完整 response。')
    response=response.strip()
    if response.startswith('```') and response.endswith('```'):
        response=response.split('\n',1)[1].rsplit('```',1)[0].strip()
    value=json.loads(response)
    jsonschema.validate(value,schema)
    return value


def cli_chat(messages,schema,project):
    args,env=runtime();project=Path(project)
    stamp=time.time_ns();request=project/f'zcode-request-{stamp}.json'
    request.write_text(json.dumps({'messages':messages,'output_schema':schema},ensure_ascii=False),encoding='utf-8')
    args+=['--cwd',str(project),'--mode','plan','--json','--no-color',
           '--toolsearch-mode','off','--workflow-mode','disabled',
           '--disallowed-tools','Bash,Write,Edit,Read,Glob,Grep,Task,ToolSearch,WebSearch,WebFetch',
           '--attach',str(request),'--prompt',
           '你是 Atomsk Studio 规划后端。附件包含本轮完整消息和输出 JSON Schema。遵循 messages 中的建模规则，只返回符合 output_schema 的 JSON 对象；不要使用工具、执行命令或更改文件。缺少科学参数时提问，不能假装完成模型。']
    stdout=project/f'zcode-output-{stamp}.json';stderr=project/f'zcode-error-{stamp}.log'
    with stdout.open('wb') as out,stderr.open('wb') as err:
        proc=subprocess.Popen(args,cwd=project,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=err,
                              creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:code=proc.wait(timeout=240)
        except subprocess.TimeoutExpired:
            subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],capture_output=True)
            proc.wait(timeout=10)
            raise ValueError('ZCode 本轮超过 240 秒，已停止；已有方案保留。')
    if code:
        error=stderr.read_text(encoding='utf-8',errors='replace')
        if 'Select a model before' in error:
            raise ValueError('已请求 GLM-5.3，但 ZCode 后台未加载可用模型。请完成 ZCode 命令行 Z.ai 授权，并确认账号包含 GLM-5.3 编程套餐权限；当前需求与上一版模型已保留。')
        raise ValueError('ZCode 调用失败，请查看本项目 '+stderr.name+'；未执行建模。')
    if stdout.stat().st_size>2000000:raise ValueError('ZCode 返回超过 2 MB，未采用。')
    return parse_response(stdout.read_text(encoding='utf-8'),schema)


class Session:
    """No Ollama requests for ZCode; project-local request and result audit."""
    def __init__(self,project):self.project=Path(project)
    def post(self,*args,**kwargs):return None


def chat(messages,schema,project):
    config=Path(__file__).with_name('zcode-transport.json')
    mode=json.loads(config.read_text(encoding='utf-8')).get('transport') if config.exists() else 'cli'
    if mode=='desktop':
        from zcode_desktop_queue import chat as desktop_chat
        return desktop_chat(messages,schema,project)
    return cli_chat(messages,schema,project)
