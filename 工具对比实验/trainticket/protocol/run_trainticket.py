# coding: utf-8
import os,subprocess,json,time,sys
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
B=Path('/tmp/trainticket_20261202_01');T=B/'runtime/MonoEmbed-EMSE25-RP/tools';ROOT=Path('/Volumes/PPLE/unifyms对比工具')
def run(label,cmd):
 start=time.perf_counter();status={'command':[str(c) for c in cmd],'status':'running','started_at':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()};p=B/'logs'/(label+'.json');p.write_text(json.dumps(status,ensure_ascii=False,indent=2)+'\n')
 with (B/'logs'/(label+'.log')).open('w') as f:r=subprocess.run(list(map(str,cmd)),cwd=B,env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',PYTHONHASHSEED='0',PYTHONPATH=str(T)),stdout=f,stderr=subprocess.STDOUT)
 status.update(status='success' if r.returncode==0 else 'failed',returncode=r.returncode,seconds=time.perf_counter()-start);p.write_text(json.dumps(status,ensure_ascii=False,indent=2)+'\n');print(label,r.returncode,flush=True)
 if r.returncode:raise RuntimeError(str(B/'logs'/(label+'.log')))
def evaluate(method):run(method+'_metrics',['python3',T/'compute_airms_metrics.py','--app','trainticket','--model',B/'input/trainticket.remodel','--decomposition',B/method/'decomposition.json','--output',B/method/'metrics.json'])
if __name__=='__main__':
 if sys.argv[1]=='micro':run('microminer_decomposition',['python3',T/'microminer_remodel_decompose.py','--app','trainticket','--model',B/'microminer/input/trainticket.remodel','--output',B/'microminer/decomposition.json','--membership-threshold','0.70']);evaluate('microminer')
 elif sys.argv[1]=='mono':
  run('monoembed_decomposition',[ROOT/'MonoEmbed-EMSE25-RP/.venv-api/bin/python',T/'api_decompose.py','--app','trainticket','--config',ROOT/'MonoEmbed-EMSE25-RP/.local/embedding_api.json','--input-dir',B/'monoembed/input','--output',B/'monoembed/decomposition.json','--refresh']);evaluate('monoembed')
