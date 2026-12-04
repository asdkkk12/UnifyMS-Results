from pathlib import Path
import json,hashlib,collections,math,statistics,datetime
OUT=Path('/Users/yuanyaowu/Desktop/新实验');manifest=json.loads((OUT/'batch-manifest.json').read_text());SEEDS=manifest['seeds'];summaries=[];allrows=[]
for case in manifest['cases']:
 base=OUT/case['folder'];data=json.loads((base/'report/fresh-full-results.json').read_text());assert data['sampleCount']==10 and sorted(r['seed'] for r in data['runs'])==sorted(SEEDS)
 assert hashlib.sha256(Path(case['input']).read_bytes()).hexdigest()==case['inputSha256']
 cfg=json.loads((base/'run-config.json').read_text());assert cfg['guidance']['generator']['maxOutputTokens']==4096
 totals=collections.Counter();windows=0;selected=0;retained=0;runconfigs=[];invalid=collections.Counter();online=collections.Counter()
 for row in data['runs']:
  p=OUT/row['runFile'];assert hashlib.sha256(p.read_bytes()).hexdigest()==row['sha256'];r=json.loads(p.read_text());run=r['run'];assert run['completedGenerations']==run['config']['generations'];assert r['representative']['valid'];assert run['config']['populationSizing']=='input-aware'; n=data['normalization'];z=[(-v-n['min'][j])/(1 if n['zeroSpan'][j] else n['max'][j]-n['min'][j]) for j,v in enumerate(r['representative']['objectives'])];assert math.isclose(math.sqrt(sum(v*v for v in z)),row['ED'],rel_tol=1e-12,abs_tol=1e-12);runconfigs.append({k:run['config'][k] for k in ['populationSize','generations','crossoverProbability','crossP']})
  trial=p.parent/'trials'/run['taskKey'] if 'taskKey' in run else None
  # The saved result itself binds the actual audit directory.
  guide=run.get('guidance',{});audit=Path(guide.get('auditDirectory','')) if guide else None
  if audit and audit.is_dir() and str(audit).startswith(str(base)):
   paths=list(audit.glob('window-*.json'))
  else:
   # Find this seed's request and its associated guidance directory.
   paths=[]
   for request in (base/'experiment'/case['id']/'online-jev/guidance-jev/trials').glob('*/request.json'):
    q=json.loads(request.read_text())
    if q.get('config',{}).get('seed')==row['seed']:paths=list((request.parent/'guidance').glob('window-*.json'));break
  for wp in paths:
   w=json.loads(wp.read_text());windows+=1;selected+=w.get('selectedCount',0);retained+=w.get('retainedCount',0)
   for label,key in [('generation','generationCalls'),('candidateSelection','selectionCalls')]:
    for call in w.get(key,[]):
     totals[label+'Records']+=1
     if call.get('attempted'):totals[label+'Attempted']+=1
     if call.get('status')=='success':totals[label+'Success']+=1
     else:
      totals[label+'Failed']+=1;invalid[(label,str(call.get('httpStatus')),str(call.get('error',''))[:180])]+=1
     if label=='generation' and call.get('request'):assert call['request'].get('max_tokens')==4096
  c=run.get('onlineControl',{})
  for k in ['requestCount','fallbackCount','decisionCount']:online[k]+=c.get(k,0)
  allrows.append({'case':case['folder'],**row})
 summary={'case':case['folder'],'seeds':SEEDS,'sampleCount':10,'configuration':runconfigs[0],'allSeedsSameParameters':all(c==runconfigs[0] for c in runconfigs),'guidanceWindows':windows,'calls':dict(totals),'onlineControl':dict(online),'selected':selected,'retained':retained,'failures':[{'module':a,'httpStatus':b,'error':c,'count':n} for (a,b,c),n in invalid.items()]}
 assert windows>0,'No full-guidance audit windows'
 (base/'report/api-execution-audit.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n');summaries.append(summary)
assert len(allrows)==80
(OUT/'all-80-runs.json').write_text(json.dumps(allrows,ensure_ascii=False,indent=2)+'\n')
(OUT/'api-execution-audit.json').write_text(json.dumps(summaries,ensure_ascii=False,indent=2)+'\n')
p=OUT/'新实验汇总Case.md';s=p.read_text();append=['','## 完整配置与外部调用审计','','完整配置表示 O/P/G 均开启，不表示每次外部调用均成功。下表对所有预先固定的种子如实统计，任何失败窗口都未通过挑选种子或结果筛除。生成失败或未通过检查时，按现有实现跳过该窗口的候选引导并继续正常搜索。','','本轮生成请求固定 `max_tokens=4096`；响应截断仍判失败。无输出上限的尝试及调度中断记录位于 history，未混入本轮80次结果。','','|Case|N|G|生成成功/记录数|候选优选成功/记录数|在线JEV请求/回退|引导入选/留存|','|---|---:|---:|---:|---:|---:|---:|']
for r in summaries:
 c=r['calls'];o=r['onlineControl'];append.append('|'+r['case']+'|'+str(r['configuration']['populationSize'])+'|'+str(r['configuration']['generations'])+'|'+str(c.get('generationSuccess',0))+'/'+str(c.get('generationRecords',0))+'|'+str(c.get('candidateSelectionSuccess',0))+'/'+str(c.get('candidateSelectionRecords',0))+'|'+str(o.get('requestCount',0))+'/'+str(o.get('fallbackCount',0))+'|'+str(r['selected'])+'/'+str(r['retained'])+'|')
append+=['','[逐次80条指标与ED](all-80-runs.json) · [全部API执行审计](api-execution-audit.json)。各 Case 的 report/api-execution-audit.json 包含失败类型与次数。','','注意：API失败属于本批实验的实际执行条件，不能将本批结果表述为“所有LLM/JEV调用均成功”。以上排名为描述性种子排序，未作显著性声明。','']
marker='\n## 完整配置与外部调用审计\n'
if marker in s:s=s.split(marker)[0]
p.write_text(s+'\n'.join(append))
(OUT/'completion-validation.json').write_text(json.dumps({'status':'verified','time':datetime.datetime.now().astimezone().isoformat(),'cases':8,'formalRuns':80,'seedPolicy':'fixed ten per Case; no metric filtering','checks':['input hashes','run hashes','ten unique seeds per Case','nominal generation completion','full guidance audit windows','4096 output bound','per-run ED and aggregate files']},ensure_ascii=False,indent=2)+'\n')
print('VERIFIED 8 Cases / 80 formal runs; audit and summary updated.')
