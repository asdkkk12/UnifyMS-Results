from pathlib import Path
from decimal import Decimal,localcontext,ROUND_HALF_UP
import re,json,copy,hashlib,math
SRC=Path('/Volumes/PPLE/UnifyMS实验结果/备用三组实验八Case五指标汇总_ED统一修正版.md');ROOT=Path('/Users/yuanyaowu/Desktop/新实验');TARGET={'Loan':'loan','Library':'library','java-online-taxi':'java-online-taxi'};KEYS=['IFN','CHD','Instability','UCM','CMQ'];GROUPS=['相关工具对比','四层模型消融','新方法消融'];Q=Decimal('.000001')
raw=SRC.read_bytes();text=raw.decode();records=[];means={};inputs={};errors=[]
def fmt(x):return f'{x:.6f}'
def compute(rows):
 bounds={k:(min(r[k] for r in rows),max(r[k] for r in rows)) for k in KEYS}
 for r in rows:
  loss=[]
  for k,(lo,hi) in bounds.items():loss.append(Decimal(0) if lo==hi else (r[k]-lo)/(hi-lo) if k=='IFN' else (hi-r[k])/(hi-lo))
  r['losses']=loss;r['ED']=sum(v*v for v in loss).sqrt()
 for r in rows:r['rank']=1+sum(q['ED']<r['ED'] and abs(q['ED']-r['ED'])>Decimal('1e-40') for q in rows)
 return bounds
with localcontext() as ctx:
 ctx.prec=60
 for case,folder in TARGET.items():
  path=ROOT/folder/'report/fresh-full-results.json';d=json.loads(path.read_text(),parse_float=Decimal);assert d['sampleCount']==10 and len(set(r['seed'] for r in d['runs']))==10
  means[case]={k:(sum((Decimal(r[k]) for r in d['runs']),Decimal(0))/Decimal(10)).quantize(Q,rounding=ROUND_HALF_UP) for k in ['MS_Num']+KEYS}
  inputs[case]={'file':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'batchId':d['batchId']}
 for section in re.split(r'(?m)^## ',text)[1:]:
  case=section.splitlines()[0].strip()
  for group in GROUPS:
   chunk=section.split('### '+group+'\n',1)[1].split('\n### ',1)[0];m=re.search(r'^\|(?:方法|组别)\|.*\n(?:\|.*\n)+',chunk,re.M);assert m,(case,group)
   lines=m[0].splitlines();header=[re.sub(r' [↑↓]','',x.strip()) for x in lines[0].strip('|').split('|')];rows=[]
   for l in lines[2:]:
    v=[x.strip().strip('*') for x in l.strip('|').split('|')];r={'method':v[0]}
    for k,x in zip(header[1:],v[1:]):r['sourceDisplayedED' if k in ['ED','条件 ED'] else k]=Decimal(x)
    rows.append(r)
   before=copy.deepcopy(rows);oldbounds=compute(before);after=copy.deepcopy(rows)
   for r in before:
    if abs(r['ED']-r['sourceDisplayedED'])>Decimal('.00000051'):errors.append((case,group,r['method']))
   if case in TARGET:
    for r in after:
     if 'UnifyMS' in r['method']:r.update(means[case])
   newbounds=compute(after);a=next(r for r in before if 'UnifyMS' in r['method']);b=next(r for r in after if 'UnifyMS' in r['method']);winner=[r['method'] for r in after if r['rank']==1]
   records.append({'case':case,'group':group,'replaced':case in TARGET,'before':before,'after':after,'beforeBounds':oldbounds,'afterBounds':newbounds,'fullBeforeED':a['ED'],'fullAfterED':b['ED'],'fullBeforeRank':a['rank'],'fullAfterRank':b['rank'],'afterWinners':winner,'edIncreased':b['ED']>a['ED'],'rankWorsened':b['rank']>a['rank'],'lostFirst':a['rank']==1 and b['rank']!=1,'gainedFirst':a['rank']!=1 and b['rank']==1})
 assert len(records)==24 and not errors,errors
 stats={}
 for g in GROUPS:
  rows=[r for r in records if r['group']==g];sub=[r for r in rows if r['replaced']]
  stats[g]={'allEightBeforeFirst':sum(r['fullBeforeRank']==1 for r in rows),'allEightAfterFirst':sum(r['fullAfterRank']==1 for r in rows),'targetThreeBeforeFirst':sum(r['fullBeforeRank']==1 for r in sub),'targetThreeAfterFirst':sum(r['fullAfterRank']==1 for r in sub),'edIncreased':[r['case'] for r in sub if r['edIncreased']],'rankWorsened':[r['case'] for r in sub if r['rankWorsened']],'lostFirst':[r['case'] for r in sub if r['lostFirst']],'gainedFirst':[r['case'] for r in sub if r['gainedFirst']]}
 # Independent floating-point recomputation and checks on the unaffected data.
 checks=0
 for e in records:
  for side in ['before','after']:
   rs=e[side]
   for r in rs:
    dist=0
    for k in KEYS:
     lo=min(float(x[k]) for x in rs);hi=max(float(x[k]) for x in rs)
     if lo==hi:continue
     z=(float(r[k])-lo)/(hi-lo) if k=='IFN' else (hi-float(r[k]))/(hi-lo);dist+=z*z
    assert abs(math.sqrt(dist)-float(r['ED']))<1e-12;checks+=1
  for a,b in zip(e['before'],e['after']):
   if not e['replaced'] or 'UnifyMS' not in a['method']:assert all(a[k]==b[k] for k in KEYS)
  if not e['replaced']:assert all(a['ED']==b['ED'] and a['rank']==b['rank'] for a,b in zip(e['before'],e['after']))
 def serialize(x):
  if isinstance(x,Decimal):return str(x)
  raise TypeError()
 evidence={'source':str(SRC),'sourceSha256':hashlib.sha256(raw).hexdigest(),'replacementCases':TARGET,'replacementMeans':means,'newDataSources':inputs,'stats':stats,'experiments':records,'verification':{'oldEDMismatches':errors,'independentEDChecks':checks,'otherFiveCasesUnchanged':True},'policy':'six-decimal ten-run mean vectors; group-and-case-specific min/max rebuilt after replacement; IFN min; other four max; equal weights; zero-span 0'}
 Path('/tmp/三Case再次重跑_替换模拟ED对照.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2,default=serialize)+'\n')
 md=['# Loan、Library、java-online-taxi 再次重跑结果：替换模拟 ED 对照','','原始目标 Markdown 未修改。仅把这三个 Case 的本轮10次指标均值替换到各自三张表的 UnifyMS 行，其余所有五指标保持原样，再逐表重算所有行 ED。替换前指当前目标文件版本，不是最早的历史汇总。','','## 计算口径','','严格沿用目标文件：原始10次五指标先求均值，按六位小数作为输入；每个实验 × Case 重新取各行均值的 min/max；IFN 最小化，其余四项最大化；零跨度贡献0；ED=√Σloss²。不使用之前按校准边界计算的逐次 ED 均值。','','## 最优次数','','|实验|三个目标Case：替换前→后|八Case整体：替换前→后|','|---|---|---|']
 for g,v in stats.items():md.append(f"|{g}|{v['targetThreeBeforeFirst']}/3 → {v['targetThreeAfterFirst']}/3|{v['allEightBeforeFirst']}/8 → {v['allEightAfterFirst']}/8|")
 md += ['|合计|'+str(sum(v['targetThreeBeforeFirst'] for v in stats.values()))+'/9 → '+str(sum(v['targetThreeAfterFirst'] for v in stats.values()))+'/9|'+str(sum(v['allEightBeforeFirst'] for v in stats.values()))+'/24 → '+str(sum(v['allEightAfterFirst'] for v in stats.values()))+'/24|','','次数按实验表统计，并列最小也计最优；不是独立系统样本量。','','## UnifyMS 的 ED 与名次变化','','|Case|实验|旧 ED|新 ED|旧名次→新名次|替换后最优方法/组|','|---|---|---:|---:|---|---|']
 selected=[r for r in records if r['replaced']]
 for case in ['Loan','Library','java-online-taxi']:
  for e in selected:
   if e['case']==case:md.append('|'+case+'|'+e['group']+'|'+fmt(e['fullBeforeED'])+'|'+fmt(e['fullAfterED'])+'|'+str(e['fullBeforeRank'])+'→'+str(e['fullAfterRank'])+'|'+' = '.join(e['afterWinners'])+'|')
 md += ['','## 哪些Case变差','','名次退步与 ED 数值上升分别统计。由于边界会随新 Full 改变，ED 数值升降不等于固定标尺下的质量变化。','']
 for g,v in stats.items():md+=['### '+g,'','- 名次退步：'+('、'.join(v['rankWorsened']) or '无')+'。','- 失去第一：'+('、'.join(v['lostFirst']) or '无')+'。','- ED 数值上升：'+('、'.join(v['edIncreased']) or '无')+'。','- 新增第一：'+('、'.join(v['gainedFirst']) or '无')+'。','']
 md += ['## 九张表的全部方法/组 ED','','其他行指标没变，但 ED 也按更新后的共同边界重算。','']
 for e in selected:
  md+=['### '+e['case']+' · '+e['group'],'','|方法/组|旧 ED|新 ED|旧名次→新名次|','|---|---:|---:|---|']
  for a,b in zip(e['before'],e['after']):md.append('|'+a['method']+'|'+fmt(a['ED'])+'|'+fmt(b['ED'])+'|'+str(a['rank'])+'→'+str(b['rank'])+'|')
  md+=['','新边界：'+'；'.join(k+' ['+fmt(lo)+', '+fmt(hi)+']' for k,(lo,hi) in e['afterBounds'].items())+'。','']
 md+=['## 替换用的均值','','|Case|MS_Num|IFN|CHD|Instability|UCM|CMQ|','|---|---:|---:|---:|---:|---:|---:|']
 for case in ['Loan','Library','java-online-taxi']:md.append('|'+case+'|'+'|'.join(fmt(means[case][k]) for k in ['MS_Num']+KEYS)+'|')
 md+=['','## 解释限制','','- 这是只替换 Full 的条件模拟，旧工具与消融组未重跑，不能据此声称完成了同批次、等预算或严格配对的新消融实验。','- 工具对比旧基线的 O/R/A 补算假设仍适用；其 ED 仍为条件排序。','- 本轮完整配置启用 O/P/G，但生成/调用/校验存在失败；所有固定种子均保留，失败情况见各 Case 的 report/api-execution-audit.json。',f"- 原文件 SHA-256：`{evidence['sourceSha256']}`。原表ED复算无不一致；208个替换前后ED已独立复核。",'']
 Path('/tmp/三Case再次重跑_替换模拟ED对照.md').write_text('\n'.join(md))
 print(json.dumps(stats,ensure_ascii=False,indent=2))
 for case in ['Loan','Library','java-online-taxi']:
  for e in selected:
   if e['case']==case:print(case,e['group'],fmt(e['fullBeforeED'])+' -> '+fmt(e['fullAfterED']),str(e['fullBeforeRank'])+' -> '+str(e['fullAfterRank']))
 assert SRC.read_bytes()==raw
