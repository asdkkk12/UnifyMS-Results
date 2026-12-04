from pathlib import Path
import ast,json,datetime,statistics,math,hashlib
ROOT=Path('/Users/yuanyaowu/Desktop/实验室材料/UnifyMs/UnifyMS代码');OUT=Path('/Users/yuanyaowu/Desktop/新实验');METRICS=['IFN','CHD','CMQ','Instability','UCM'];ORDER=['IFN','CHD','Instability','UCM','CMQ','ED'];manifest=json.loads((OUT/'batch-manifest.json').read_text());SEEDS=manifest['seeds']
t=ast.parse((OUT/'run-eight-full.py').read_text());exec(compile(ast.Module(body=[n for n in t.body if isinstance(n,ast.FunctionDef)],type_ignores=[]),'report-functions','exec'))
status=json.loads((OUT/'batch-status.json').read_text());results={}
for c in manifest['cases']:
 p=OUT/c['folder']/'report/fresh-full-results.json'
 if p.exists():
  d=json.loads(p.read_text());assert d['sampleCount']==10;results[c['folder']]=d
  r=next((r for r in status['cases'] if r['case']==c['folder']),None)
  if r:
   r['status']='success'
   if 'error' in r:r['recoveredReportError']=r.pop('error')
publish()
if len(results)==8:
 status['status']='success';status['validatedCases']=8;status['validatedFormalRuns']=80;status['finished']=datetime.datetime.now().astimezone().isoformat();write(OUT/'batch-status.json',status)
print('Summary refreshed for',len(results),'complete Cases')
