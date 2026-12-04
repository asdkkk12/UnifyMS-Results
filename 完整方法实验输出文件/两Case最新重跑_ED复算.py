from pathlib import Path
from decimal import Decimal,localcontext,ROUND_HALF_UP
import re,json,copy,hashlib,math
SRC=Path('/Volumes/PPLE/UnifyMS实验结果/备用三组实验八Case五指标汇总_ED统一修正版.md');ROOT=Path('/Users/yuanyaowu/Desktop/新实验');TARGET={'Library':'library','java-online-taxi':'java-online-taxi'};KEYS=['IFN','CHD','Instability','UCM','CMQ'];GROUPS=['相关工具对比','四层模型消融','新方法消融'];Q=Decimal('.000001')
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
 evidence={'source':str(SRC),'sourceSha256':hashlib.sha256(raw).hexdigest(),'replacementMeans':means,'newDataSources':inputs,'stats':stats,'experiments':records,'independentEDChecks':checks}
 dest=Path('/tmp/两Case最新重跑_替换模拟ED对照')
 dest.with_suffix('.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2,default=serialize)+'\n')
 md=['# Library、java-online-taxi 最新完整实验替换模拟','','原汇总 MD 未修改。替换前为当前已更新 Loan 的版本；仅模拟替换 Library 和 java-online-taxi 三组实验中的 UnifyMS 均值，其他方法、消融组及六个 Case 不变。','','## 计算口径','','严格沿用原表：十次指标先求均值，按六位小数输入；每个实验 × Case 内重新拟合 min/max；IFN 最小化，其余四项最大化；零跨度贡献0；ED=√Σloss²。全部行 ED 随边界重算。','','## 最优次数','','|实验|两个目标 Case：前→后|八 Case：前→后|','|---|---|---|']
 for g,s in stats.items():md.append(f"|{g}|{s['targetThreeBeforeFirst']}/2 → {s['targetThreeAfterFirst']}/2|{s['allEightBeforeFirst']}/8 → {s['allEightAfterFirst']}/8|")
 md.append('|合计|'+str(sum(s['targetThreeBeforeFirst'] for s in stats.values()))+'/6 → '+str(sum(s['targetThreeAfterFirst'] for s in stats.values()))+'/6|'+str(sum(s['allEightBeforeFirst'] for s in stats.values()))+'/24 → '+str(sum(s['allEightAfterFirst'] for s in stats.values()))+'/24|')
 md+=['','## UnifyMS ED 与名次','','|Case|实验|旧 ED|新 ED|名次变化|替换后最优组|','|---|---|---:|---:|---|---|']
 for e in records:
  if e['replaced']:md.append('|'+e['case']+'|'+e['group']+'|'+fmt(e['fullBeforeED'])+'|'+fmt(e['fullAfterED'])+'|'+str(e['fullBeforeRank'])+' → '+str(e['fullAfterRank'])+'|'+' = '.join(e['afterWinners'])+'|')
 md+=['','## 六张表全部方法 ED','','其他方法的五指标不变，ED 因共同边界变化而同步重算。','']
 for e in records:
  if not e['replaced']:continue
  md+=['### '+e['case']+' · '+e['group'],'','|方法/组|旧 ED|新 ED|名次变化|','|---|---:|---:|---|']
  for a,b in zip(e['before'],e['after']):md.append('|'+a['method']+'|'+fmt(a['ED'])+'|'+fmt(b['ED'])+'|'+str(a['rank'])+' → '+str(b['rank'])+'|')
  md+=['','新归一化边界：'+'；'.join(k+' ['+fmt(lo)+', '+fmt(hi)+']' for k,(lo,hi) in e['afterBounds'].items())+'。','']
 md+=['## 替换后 UnifyMS 非最优 Case','','|实验|Case|UnifyMS ED|名次|最优方法/组|最优 ED|','|---|---|---:|---:|---|---:|']
 for e in records:
  if e['fullAfterRank']>1:
   w=[r for r in e['after'] if r['rank']==1];md.append('|'+e['group']+'|'+e['case']+'|'+fmt(e['fullAfterED'])+'|'+str(e['fullAfterRank'])+'|'+' = '.join(r['method'] for r in w)+'|'+fmt(w[0]['ED'])+'|')
 md+=['','## 新均值','','|Case|IFN|CHD|Instability|UCM|CMQ|','|---|---:|---:|---:|---:|---:|']
 for c,m in means.items():md.append('|'+c+'|'+'|'.join(fmt(m[k]) for k in KEYS)+'|')
 md+=['','## 解释限制与核验','','- 前后归一化边界不同，ED 升降不等于固定标尺下质量变化，优先结合表内名次判断。','- 仅替换 Full；旧基线与消融组未重跑，不构成同批次、等预算或配对的新消融验证。旧工具 O/R/A 补算假设仍适用。','- 本轮所有固定种子均保留；真实外部调用存在失败，见各 Case 的 report/api-execution-audit.json。',f"- 原 MD SHA-256：`{evidence['sourceSha256']}`。原表104行 ED 均复算一致；前后208行 ED 经独立浮点计算复核；其他六个 Case 未变。",'']
 dest.with_suffix('.md').write_text('\n'.join(md))
 print('\n'.join(md[:24]))
 assert SRC.read_bytes()==raw
