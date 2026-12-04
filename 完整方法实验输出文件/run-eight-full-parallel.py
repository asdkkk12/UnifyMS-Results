from pathlib import Path
import ast,json,os,sys,getpass,subprocess,datetime,statistics,math,hashlib,time,threading,concurrent.futures
ROOT=Path('/Users/yuanyaowu/Desktop/实验室材料/UnifyMs/UnifyMS代码');OUT=Path('/Users/yuanyaowu/Desktop/新实验');METRICS=['IFN','CHD','CMQ','Instability','UCM'];ORDER=['IFN','CHD','Instability','UCM','CMQ','ED'];manifest=json.loads((OUT/'batch-manifest.json').read_text());SEEDS=manifest['seeds']
# Reuse the exact reporting functions, without executing the old sequential runner.
tree=ast.parse((OUT/'run-eight-full.py').read_text());defs=ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef)],type_ignores=[]);exec(compile(defs,'reporting-functions','exec'))
status=json.loads((OUT/'batch-status.json').read_text());status.update(status='running',scheduling='at most three Cases concurrently; four seeds each except Spring two');results={};lock=threading.Lock()
env=os.environ.copy();env['PYTHONDONTWRITEBYTECODE']='1'
for key in ['CHATFIRE_API_KEY','TYPESAFE_API_KEY']:
 if not env.get(key):env[key]=getpass.getpass(key+' (hidden, runtime only): ')
 if not env[key].strip():raise RuntimeError('Missing runtime credential')
def run_case(c):
 folder=c['folder']
 with lock:
  row=next((r for r in status['cases'] if r['case']==folder),None)
  if row is None:
   row={'case':folder,'status':'running','started':datetime.datetime.now().astimezone().isoformat()};status['cases'].append(row)
  row['status']='running';write(OUT/'batch-status.json',status);publish()
 print('START/ADOPT CASE',folder,flush=True)
 try:
  if folder=='cocome':
   # CoCoME's existing study and workers continue; never duplicate its API requests.
   while True:
    d=json.loads((OUT/folder/'study-status.json').read_text())
    if d['status']!='running':break
    time.sleep(5)
   if d['status']!='success':raise RuntimeError('Adopted study ended '+d['status'])
  else:
   log=OUT/'logs'/(folder+'-full-study.log')
   with log.open('a') as stream:
    p=subprocess.run([sys.executable,str(ROOT/'scripts/run-guidance-study.py'),'--config',str(OUT/'configs'/(folder+'.json')),'--output',str(OUT/folder),'--arms','jev','--workers',('2' if folder=='spring' else '4'),'--resume','--skip-build'],cwd=ROOT,env=env,stdout=stream,stderr=subprocess.STDOUT)
   if p.returncode:raise RuntimeError('Study failed; see '+str(log))
  data=summarize(c)
  with lock:results[folder]=data;row['status']='success'
  print('DONE CASE',folder,flush=True)
 except Exception as e:
  with lock:row['status']='failed';row['error']=str(e)
  print('FAILED CASE',folder,str(e),flush=True)
 with lock:
  row['finished']=datetime.datetime.now().astimezone().isoformat();write(OUT/'batch-status.json',status);publish()
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
 futures=[pool.submit(run_case,c) for c in manifest['cases']]
 for f in concurrent.futures.as_completed(futures):f.result()
with lock:
 status['status']='success' if len(results)==8 else 'incomplete';status['finished']=datetime.datetime.now().astimezone().isoformat();write(OUT/'batch-status.json',status);publish()
print('BATCH',status['status'],len(results),'/8 complete',flush=True)
