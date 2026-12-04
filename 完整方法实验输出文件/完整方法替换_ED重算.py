from pathlib import Path
from decimal import Decimal,localcontext,ROUND_HALF_UP
import re,json,hashlib,copy
SOURCE=Path('/Volumes/PPLE/UnifyMS实验结果/备用三组实验八Case五指标汇总_ED统一修正版.md');ROOT=Path('/Users/yuanyaowu/Desktop/新实验');KEYS=['IFN','CHD','Instability','UCM','CMQ'];GROUPS=['相关工具对比','四层模型消融','新方法消融']
MAP={'CoCoME':'cocome','Library':'library','Loan':'loan','Trainticket':'trainticket','TrainTicket':'trainticket','PiggyMetrics':'piggy','Spring':'spring','Spring-cloud-shop':'spring','java-online-taxi':'java-online-taxi','light-reading':'light-reading'}
Q=Decimal('0.000001')
def fmt(v):return f'{v:.6f}'
def calculate(rows):
 bounds={k:(min(r[k] for r in rows),max(r[k] for r in rows)) for k in KEYS}
 for r in rows:
  loss={}
  for k,(lo,hi) in bounds.items():loss[k]=Decimal(0) if lo==hi else (r[k]-lo)/(hi-lo) if k=='IFN' else (hi-r[k])/(hi-lo)
  r['losses']=loss;r['ED']=sum(x*x for x in loss.values()).sqrt()
 for r in rows:r['rank']=1+sum(x['ED']<r['ED'] and not abs(x['ED']-r['ED'])<Decimal('1e-40') for x in rows)
 return bounds
with localcontext() as ctx:
 ctx.prec=60
 text=SOURCE.read_text();sourceSha=hashlib.sha256(SOURCE.read_bytes()).hexdigest();records=[];case_inputs={};errors=[]
 for section in re.split(r'(?m)^## ',text)[1:]:
  case=section.splitlines()[0].strip();assert case in MAP,case;folder=MAP[case]
  # Exact ten-run arithmetic means, rounded once to the target document's six-decimal input precision.
  data=json.loads((ROOT/folder/'report/fresh-full-results.json').read_text(),parse_float=Decimal)
  assert data['sampleCount']==10
  new={k:(sum((Decimal(r[k]) for r in data['runs']),Decimal(0))/Decimal(10)).quantize(Q,rounding=ROUND_HALF_UP) for k in ['MS_Num']+KEYS}
  case_inputs[case]=new
  for group in GROUPS:
   part=section.split('### '+group+'\n',1)[1].split('\n### ',1)[0]
   m=re.search(r'^\|(?:方法|组别)\|.*\n(?:\|.*\n)+',part,re.M);assert m,(case,group)
   lines=m[0].splitlines();headers=[re.sub(r' [↑↓]','',x.strip()) for x in lines[0].strip('|').split('|')]
   rows=[]
   for line in lines[2:]:
    cells=[x.strip().strip('*') for x in line.strip('|').split('|')];row={'method':cells[0]}
    for h,v in zip(headers[1:],cells[1:]):row['shownED' if h in ['ED','条件 ED'] else h]=Decimal(v)
    rows.append(row)
   assert len(rows)==(5 if group=='四层模型消融' else 4)
   assert sum('UnifyMS' in r['method'] for r in rows)==1
   before=copy.deepcopy(rows);after=copy.deepcopy(rows);oldbounds=calculate(before)
   for r in before:
    if abs(r['ED']-r['shownED'])>Decimal('.00000051'):errors.append({'case':case,'group':group,'method':r['method'],'shown':r['shownED'],'recomputed':r['ED']})
   for r in after:
    if 'UnifyMS' in r['method']:r.update(new)
   newbounds=calculate(after);oldfull=next(r for r in before if 'UnifyMS' in r['method']);newfull=next(r for r in after if 'UnifyMS' in r['method'])
   records.append({'case':case,'group':group,'before':before,'after':after,'beforeBounds':oldbounds,'afterBounds':newbounds,'fullBeforeED':oldfull['ED'],'fullAfterED':newfull['ED'],'fullBeforeRank':oldfull['rank'],'fullAfterRank':newfull['rank'],'edIncreased':newfull['ED']>oldfull['ED'],'rankWorsened':newfull['rank']>oldfull['rank'],'lostFirst':oldfull['rank']==1 and newfull['rank']!=1,'gainedFirst':oldfull['rank']!=1 and newfull['rank']==1})
 assert len(records)==24
 stats={g:{'beforeFirst':sum(r['fullBeforeRank']==1 for r in records if r['group']==g),'afterFirst':sum(r['fullAfterRank']==1 for r in records if r['group']==g),'edIncreased':[r['case'] for r in records if r['group']==g and r['edIncreased']],'rankWorsened':[r['case'] for r in records if r['group']==g and r['rankWorsened']],'lostFirst':[r['case'] for r in records if r['group']==g and r['lostFirst']],'gainedFirst':[r['case'] for r in records if r['group']==g and r['gainedFirst']]} for g in GROUPS}
 print('Baseline shown ED mismatches:',len(errors));print(json.dumps(stats,ensure_ascii=False,indent=2))
 for r in records:print(r['case'],r['group'],fmt(r['fullBeforeED'])+' -> '+fmt(r['fullAfterED']),str(r['fullBeforeRank'])+' -> '+str(r['fullAfterRank']))
 def serial(o):
  if isinstance(o,Decimal):return str(o)
  raise TypeError(type(o).__name__)
 result={'source':str(SOURCE),'sourceSha256':sourceSha,'policy':'mean-vector ED; six-decimal metric inputs; fresh min/max per experiment x Case; IFN min, other four max; zero-span 0; equal weights','replacementMeans':case_inputs,'stats':stats,'oldTableVerificationMismatches':errors,'experiments':records}
 Path('/tmp/full-replacement-ed-analysis.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,default=serial)+'\n')
 md=['# 完整方法替换模拟：ED 前后对照分析','','这是单行替换的模拟计算，未修改原始汇总文件。新 Full 指标由本轮各 Case 10 个正式种子的原始记录求均值，再按目标文件规则保留六位小数。没有使用新实验中“逐次 ED 的均值”。','','## 计算规则','','每个“实验类型 × Case”分别用当前表各行均值计算共同 Min–Max。IFN 损失为 `(x−L)/(U−L)`，其余四项为 `(U−x)/(U−L)`，零跨度记 0；`ED=√Σloss²`。替换后重新确定全部边界，并重算所有行的 ED 和排名。MS_Num 同步取新均值但不参与 ED。ED 显示六位小数，名次使用未舍入值；并列第一按最优计。','','## UnifyMS 最优次数','','|实验|替换前|替换后|变化|','|---|---:|---:|---:|']
 for g,v in stats.items():md.append(f"|{g}|{v['beforeFirst']}/8|{v['afterFirst']}/8|{v['afterFirst']-v['beforeFirst']:+d}|")
 old=sum(v['beforeFirst'] for v in stats.values());newn=sum(v['afterFirst'] for v in stats.values());md+= [f'|合计（24 个表）|{old}/24|{newn}/24|{newn-old:+d}|','','此处是24个实验表的描述性计数，不是24个独立系统样本。','','## UnifyMS 各 Case 的 ED 与名次变化','','|Case|实验|旧 ED|新 ED|旧名次→新名次|变化说明|','|---|---|---:|---:|---|---|']
 for r in records:
  desc=[]
  if r['gainedFirst']:desc.append('新增第一')
  if r['lostFirst']:desc.append('失去第一')
  if r['rankWorsened']:desc.append('名次退步')
  elif r['fullAfterRank']<r['fullBeforeRank']:desc.append('名次上升')
  else:desc.append('名次不变')
  desc.append('ED数值上升' if r['edIncreased'] else 'ED数值下降' if r['fullAfterED']<r['fullBeforeED'] else 'ED数值不变')
  md.append('|'+r['case']+'|'+r['group']+'|'+fmt(r['fullBeforeED'])+'|'+fmt(r['fullAfterED'])+'|'+str(r['fullBeforeRank'])+'→'+str(r['fullAfterRank'])+'|'+'；'.join(desc)+'|')
 md+=['','## 哪些 Case 变差','','“变差”区分为名次退步、失去第一和 ED 数值上升；由于替换后边界也变化，ED 数值升降不能直接视作固定尺度下的质量改善或退化。','']
 for g,v in stats.items():
  md +=['### '+g,'','- 名次退步：'+('、'.join(v['rankWorsened']) or '无')+'。','- 失去第一：'+('、'.join(v['lostFirst']) or '无')+'。','- ED 数值上升：'+('、'.join(v['edIncreased']) or '无')+'。','- 新增第一：'+('、'.join(v['gainedFirst']) or '无')+'。','']
 md+=['## 全部方法/消融组的 ED 前后值','','其他工具/消融组五指标不变，但归一化边界可能被新 Full 改变，因此它们的 ED 也必须重算。','']
 for r in records:
  md+=['### '+r['case']+' · '+r['group'],'','|方法/组别|替换前 ED|替换后 ED|旧名次→新名次|','|---|---:|---:|---|']
  for a,b in zip(r['before'],r['after']):md.append('|'+a['method']+'|'+fmt(a['ED'])+'|'+fmt(b['ED'])+'|'+str(a['rank'])+'→'+str(b['rank'])+'|')
  md+=['','替换后边界：'+'；'.join(k+' ['+fmt(lo)+', '+fmt(hi)+']' for k,(lo,hi) in r['afterBounds'].items())+'。','']
 md+=['## 替换使用的十次指标均值','','|Case|MS_Num|IFN|CHD|Instability|UCM|CMQ|','|---|---:|---:|---:|---:|---:|---:|']
 for c,values in case_inputs.items():md.append('|'+c+'|'+'|'.join(fmt(values[k]) for k in ['MS_Num']+KEYS)+'|')
 md+=['','## 解释边界','','1. 这是把同一批新 Full 均值放入三类旧对照表的数值模拟，不是重新运行所有基线和消融组。尤其新方法消融与四层消融不能据此声称完成了同批次、同预算或严格配对的模块贡献验证。','2. 原工具对比中的 O/R/A 与补算假设仍适用于未替换的基线；其 ED 仍是条件排序，不因替换 Full 而自动成为全部实测结果。','3. 新 Full 的真实生成调用/响应校验存在失败，已在新实验的 API 审计中公开；本计算不丢弃受影响种子。','4. 各表单独归一化，替换前后边界不同；优先区分名次变化与绝对 ED 数值变化，不能跨实验或跨 Case 直接比较 ED 大小。','',f'原文件 SHA-256：`{sourceSha}`。原表 ED 复算不一致项：{len(errors)}。','']
 Path('/tmp/完整方法替换_ED前后对照分析.md').write_text('\n'.join(md))
