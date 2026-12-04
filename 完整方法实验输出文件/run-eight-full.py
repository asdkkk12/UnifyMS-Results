from pathlib import Path
import json,os,sys,getpass,subprocess,datetime,statistics,math,hashlib,traceback
ROOT=Path('/Users/yuanyaowu/Desktop/实验室材料/UnifyMs/UnifyMS代码');OUT=Path('/Users/yuanyaowu/Desktop/新实验');METRICS=['IFN','CHD','CMQ','Instability','UCM'];ORDER=['IFN','CHD','Instability','UCM','CMQ','ED'];manifest=json.loads((OUT/'batch-manifest.json').read_text());SEEDS=manifest['seeds']
def write(p,d):
 t=p.with_suffix(p.suffix+'.partial');t.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n');t.replace(p)
status={'status':'running','started':datetime.datetime.now().astimezone().isoformat(),'cases':[]};write(OUT/'batch-status.json',status)
def summarize(case):
 folder=case['folder'];base=OUT/folder;cal=json.loads((base/'experiment'/case['id']/'calibration.json').read_text());norm=cal['normalization'];runs=[]
 for seed in SEEDS:
  p=base/'experiment'/case['id']/'online-jev/guidance-jev'/('run-jev-'+str(seed)+'.json');r=json.loads(p.read_text());rep=r['representative'];run=r['run']
  assert run['config']['seed']==seed and run['completedGenerations']==run['config']['generations']
  row={'seed':seed,'MS_Num':rep['serviceCount'],'HV':r['hv'],'evaluations':run['evaluations'],'runFile':str(p.relative_to(OUT)),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()};row.update(zip(METRICS,rep['metrics']))
  losses=[]
  for j,k in enumerate(METRICS):
   f=row[k] if k=='IFN' else -row[k];den=1 if norm['zeroSpan'][j] else norm['max'][j]-norm['min'][j];losses.append((f-norm['min'][j])/den)
  row['ED']=math.sqrt(sum(z*z for z in losses));row['normalizedLosses']=losses;assert all(math.isfinite(row[k]) for k in ORDER);runs.append(row)
 agg={k:{'mean':statistics.mean(r[k] for r in runs),'sampleSD':statistics.stdev(r[k] for r in runs)} for k in ['MS_Num']+ORDER+['HV']}
 rankings={k:sorted([{'seed':r['seed'],'value':r[k]} for r in runs],key=lambda a:((a['value'] if k in ['IFN','ED'] else -a['value']),a['seed'])) for k in ORDER}
 data={'case':folder,'sampleCount':10,'selectedConfig':json.loads((base/'experiment'/case['id']/'selection-jev.json').read_text())['choice'],'metricVersion':cal['metricVersion'],'normalization':norm,'edPolicy':manifest['edPolicy'],'aggregates':agg,'rankings':rankings,'runs':runs};write(base/'report/fresh-full-results.json',data);return data
results={}
def publish():
 lines=['# 新实验汇总Case','','完整 UnifyMS：离线 JEV 选参、在线概率控制、LLM 短板候选生成和 JEV 优选均开启。每 Case 新校准并固定运行十个种子，保留全部结果，不按指标筛选。','','正式种子：`'+','.join(map(str,SEEDS))+'`；校准种子：`11`。指标版本：`paper-ieee-eq5-21-v2-isolated-zero`。','','ED 使用本 Case 校准后冻结的最小化损失坐标，理想点为 0：`ED=sqrt(sum(loss_j^2))`；IFN 使用正值，其他四项转负值后归一化，不裁剪；零跨度分母按现有 Quality.Normalization 取 1。先逐次计算，再汇总均值和样本标准差（n−1）。各 Case 独立尺度，不将 ED 跨 Case 排名。完整边界写入各 Case 的 report/fresh-full-results.json。','','## 执行状态','','|Case|状态|','|---|---|']
 for c in manifest['cases']:
  entry=next((r for r in status['cases'] if r['case']==c['folder']),None);lines.append('|'+c['folder']+'|'+(entry['status'] if entry else '待运行')+'|')
 for c in manifest['cases']:
  folder=c['folder'];lines+=['','## '+folder,'']
  if folder not in results:lines+=['尚未完成十次，暂不填写结果。'];continue
  d=results[folder];lines+=['### 指标结果（十次均值 ± 样本标准差）','','所选配置：`'+d['selectedConfig']+'`。原始五指标、HV、ED 及哈希：[机器汇总]('+folder+'/report/fresh-full-results.json)。','','|MS_Num|IFN ↓|CHD ↑|Instability ↑|UCM ↑|CMQ ↑|ED ↓|HV ↑|','|---:|---:|---:|---:|---:|---:|---:|---:|','|'+'|'.join(f"{d['aggregates'][k]['mean']:.6f} ± {d['aggregates'][k]['sampleSD']:.6f}" for k in ['MS_Num']+ORDER+['HV'])+'|','','### 十个种子的逐次结果','','|seed|MS_Num|IFN|CHD|Instability|UCM|CMQ|ED ↓|原始输出|','|---|---:|---:|---:|---:|---:|---:|---:|---|']
  for r in sorted(d['runs'],key=lambda a:a['ED']):lines.append('|'+str(r['seed'])+'|'+'|'.join(f'{r[k]:.6f}' for k in ['MS_Num']+ORDER)+'|[JSON]('+r['runFile']+')|')
  lines+=['','### 指标排序（本 Case 十个种子，描述性）','','本轮只有 Full 一种方法，故展示种子间排序，不虚构工具或消融排名。','','|指标|由好到差：种子（数值）|','|---|---|']
  for k in ORDER:lines.append('|'+k+'|'+' → '.join(str(r['seed'])+f"（{r['value']:.6f}）" for r in d['rankings'][k])+'|')
 (OUT/'新实验汇总Case.md').write_text('\n'.join(lines)+'\n')
publish()
env=os.environ.copy();env['PYTHONDONTWRITEBYTECODE']='1'
for key in ['CHATFIRE_API_KEY','TYPESAFE_API_KEY']:
 if not env.get(key):env[key]=getpass.getpass(key+' (hidden, runtime only): ')
 if not env[key].strip():raise RuntimeError('Missing runtime credential')
for c in manifest['cases']:
 row={'case':c['folder'],'status':'running','started':datetime.datetime.now().astimezone().isoformat()};status['cases'].append(row);write(OUT/'batch-status.json',status);publish();print('START CASE',c['folder'],flush=True)
 log=OUT/'logs'/(c['folder']+'-full-study.log')
 try:
  with log.open('a') as stream:
   done=subprocess.run([sys.executable,str(ROOT/'scripts/run-guidance-study.py'),'--config',str(OUT/'configs'/(c['folder']+'.json')),'--output',str(OUT/c['folder']),'--arms','jev','--workers',('2' if c['folder']=='spring' else '4'),'--resume','--skip-build'],cwd=ROOT,env=env,stdout=stream,stderr=subprocess.STDOUT)
  if done.returncode:raise RuntimeError('Study failed; see '+str(log))
  results[c['folder']]=summarize(c);row['status']='success';print('DONE CASE',c['folder'],flush=True)
 except Exception as error:
  row['status']='failed';row['error']=str(error);print('FAILED CASE',c['folder'],str(error),flush=True)
 row['finished']=datetime.datetime.now().astimezone().isoformat();write(OUT/'batch-status.json',status);publish()
status['status']='success' if len(results)==8 else 'incomplete';status['finished']=datetime.datetime.now().astimezone().isoformat();write(OUT/'batch-status.json',status);publish();print('BATCH',status['status'],len(results),'/8 complete',flush=True)
