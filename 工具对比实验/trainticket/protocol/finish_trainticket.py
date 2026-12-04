# coding: utf-8
from pathlib import Path
import sys,json,hashlib,math,collections,difflib,shutil,re
from itertools import combinations
from datetime import datetime
from zoneinfo import ZoneInfo
B=Path('/tmp/trainticket_20261202_01');T=B/'runtime/MonoEmbed-EMSE25-RP/tools';sys.path.insert(0,str(T));from compute_airms_metrics import parse_model,operation_info,code,block
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();read=lambda p:json.loads(p.read_text());write=lambda p,v:p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
model=B/'input/trainticket.remodel';services,entities,contracts,actors,ucs=parse_model(model);opinfo=operation_info(services,entities,contracts);expected={(s,o) for s,ops in services.items() for o in ops};known=expected&set(contracts);unknown=sorted(expected-set(contracts));orphans=sorted(set(contracts)-expected)
methods=['microminer','monoembed','servicecutter'];names={'microminer':'MicroMiner Remodel 适配版','monoembed':'MonoEmbed 百炼 embedding API 变体','servicecutter':'Service Cutter 官方 Engine + 结果适配'};short={'microminer':'MicroMiner','monoembed':'MonoEmbed','servicecutter':'Service Cutter'}
metrics={m:read(B/m/'metrics.json') for m in methods};ds={m:read(B/m/'decomposition.json') for m in methods};coverage={};membership={}
for method in methods:
 d=ds[method];sv=[];en=[];sm={};em={}
 for i,part in enumerate(d['clusters']):
  for v in part['members']:
   if '.service.' in v:
    s=v.rsplit('.',1)[-1];sv.append(s);sm[s]=i
   elif '.domain.' in v:
    e=v.rsplit('.',1)[-1];en.append(e);em[e]=i
 assert set(sv)==set(services) and len(sv)==len(services)
 ops=[(s,o) for s in sv for o in services[s]];assert set(ops)==expected and len(ops)==len(expected)
 assert set(en)<=set(entities) and len(en)==len(set(en))
 missing=sorted(set(entities)-set(en));coverage[method]={'service_count':len(sv),'service_complete_unique':True,'operations':len(ops),'operations_complete_unique':True,'entities_assigned_unique':len(en),'unassigned_entities':missing,'zero_operation_clusters':sum(x['provided_interface']==0 for x in metrics[method]['microservices'])};membership[method]={'services':sm,'entities':em}
 partlines=['# '+names[method]+' 划分','', '| 簇序号 | 业务 Service | 实体 | 声明操作数 |','|---|---|---|---:|']
 for i,part in enumerate(d['clusters']):
  ss=[v.rsplit('.',1)[-1] for v in part['members'] if '.service.' in v];ee=[v.rsplit('.',1)[-1] for v in part['members'] if '.domain.' in v];partlines.append(f'| {i} | '+', '.join(ss)+' | '+', '.join(ee)+' | '+str(sum(len(services[s]) for s in ss))+' |')
 (B/method/'划分结果.md').write_text('\n'.join(partlines)+'\n')
scinput=read(B/'servicecutter/input/servicecutter_model.json');raw=read(B/'servicecutter/solver_result.json');expected_nanos={e['name']+'.'+f for e in scinput['entities'] for f in e['nanoentities']};nanos=[n for part in raw['services'] for n in part['nanoentities']];assert len(nanos)==len(expected_nanos) and set(nanos)==expected_nanos;coverage['servicecutter']['native_nanoentities_complete_unique']=True;coverage['servicecutter']['native_nanoentities']=len(nanos)
 # Exact native result bridge entity projection is audited separately from full native field partition.
# Fresh API usage and retained response identities.
stats=read(B/'monoembed/decomposition.stats.json');assert stats['usage_complete'] and stats['cache_hits']==0 and stats['api_requests']==7;records=read(B/'monoembed/input/typeData.json');settings=read(Path('/Volumes/PPLE/unifyms对比工具/MonoEmbed-EMSE25-RP/.local/embedding_api.json'));out=B/'monoembed/api_response';out.mkdir(exist_ok=True);requests=[];total=0
for start in range(0,len(records),10):
 payload={'model':stats['model'],'input':[r['content'] for r in records[start:start+10]],'dimensions':stats['dimensions'],'encoding_format':'float'};identity={'base_url':settings['base_url'].rstrip('/'),'payload':payload};digest=hashlib.sha256(json.dumps(identity,sort_keys=True,ensure_ascii=False).encode()).hexdigest();cached=B/'runtime/MonoEmbed-EMSE25-RP/data/api_embeddings'/(digest+'.json');response=read(cached);assert len(response['data'])==len(payload['input']);total+=response['usage']['total_tokens'];shutil.copy2(cached,out/cached.name);requests.append(identity)
assert total==stats['total_tokens'];write(out/'requests.json',requests)
# Paper attributes are literal field names, inherited attributes expanded; reference ends excluded.
lines=model.read_text().splitlines();attrs={};parents={};i=0
while i<len(lines):
 m=re.match(r'Entity\s+(\w+)(?:\s+extends\s+(\w+))?\s*\{',code(lines[i]))
 if not m:i+=1;continue
 end,body=block(lines,i);fs=set();ref=False
 for rawline in body:
  s=code(rawline)
  if s.startswith('[Refer]') or s.startswith('[INV]'):ref=True
  q=re.match(r'(\w+)\s*:\s*\w+',s)
  if q and not ref:fs.add(q[1])
 attrs[m[1]]=fs;parents[m[1]]=m[2];i=end+1
for _ in range(len(attrs)):
 for e,parent in parents.items():
  if parent:assert parent in attrs;attrs[e]|=attrs[parent]
assert set(attrs)==set(entities)
paper={'source':'/Users/yuanyaowu/Desktop/实验室材料/UnifyMs/UnifyMs论文/output/pdf/unifyms_ieee_format.pdf','pages':[9,10],'attribute_policy':'Literal case-sensitive attribute names, inherited fields included, reference ends excluded; unordered distinct entity pairs; empty pair-set mean zero.','attributes':{e:sorted(v) for e,v in attrs.items()},'methods':{}}
# Observe all known UC bindings; unknown or conflicting UC ownership prevents full UCM.
related={m[1]:m[2] for m in re.finditer(r'UC::(\w+)[^\n]*?relatedService\((\w+)\)',model.read_text())}
for method in methods:
 sm=membership[method]['services'];em=membership[method]['entities'];uc_bindings={};missing_uc=[];conflicting_uc=[]
 for uc in ucs:
  candidates=set()
  if uc in services:candidates.add(uc)
  if uc in related and related[uc] in services:candidates.add(related[uc])
  candidates.update(s for s,o in expected if o==uc)
  candidates.update(s for s,o in contracts if o==uc and s in services)
  groups={sm[s] for s in candidates}
  uc_bindings[uc]={'candidate_services':sorted(candidates),'candidate_clusters':sorted(groups)}
  if not groups:missing_uc.append(uc)
  elif len(groups)>1:conflicting_uc.append(uc)
 result={k:{'value':None,'status':'not_computable_from_complete_paper_inputs'} for k in ['IFN','CHD','Instability','UCM','CMQ']}
 result['IFN']['reason']='No complete cross-service interface inventory; 27/30 declared operations lack Contract, 21 Contracts are not declared operations. Existing operation-count IFN is not paper interface-count IFN.'
 result['Instability']['reason']='Same missing cross-service provided/required interface inventory; legacy counts use operations/CRUD and the opposite ratio.'
 result['CHD']['reason']='Entity-access sets of 27/30 declared operations are unknown, not proven empty; cannot certify a complete paper CHD by substituting zero.'
 result['UCM'].update(reason='Full assignment of 50 use cases is not uniquely represented by saved service-class partitions; no dropping/guessing unknown use cases.',missing_use_cases=missing_uc,ambiguous_use_cases=conflicting_uc,uc_binding_evidence=uc_bindings)
 assert missing_uc
 if set(em)==set(entities):
  intra=[];inter=[]
  for e1,e2 in combinations(entities,2):
   a,b=attrs[e1],attrs[e2];sim=len(a&b)/len(a|b) if a|b else 0.;(intra if em[e1]==em[e2] else inter).append(sim)
  a=math.fsum(intra)/len(intra) if intra else 0.;b=math.fsum(inter)/len(inter) if inter else 0.;result['CMQ']={'value':a-b,'status':'computed_from_saved_entity_projection','IntraE':a,'InterE':b,'intra_pair_count':len(intra),'inter_pair_count':len(inter),'note':'Service Cutter whole-entity ownership follows its documented majority-field projection. No native field clusters were changed.'};assert len(intra)+len(inter)==math.comb(len(entities),2)
 else:result['CMQ']['reason']='Only17/58 entities assigned; 41 have no saved owner. Do not treat all unassigned pairs as cross-service pairs.'
 paper['methods'][method]=result
write(B/'paper_metrics_check.json',paper)
validation={'input_sha256':sha(model),'counts':{'services':len(services),'entities':len(entities),'use_cases':len(ucs),'declared_operations':len(expected),'contracts':len(contracts),'declared_operations_with_contract':len(known),'declared_operations_without_contract':unknown,'contracts_not_declared_as_operations':orphans},'methods':coverage,'api':{'fresh_requests':7,'cache_hits':0,'total_tokens':total,'response_usage_crosschecked':True},'source_files_unchanged':True}
m=read(B/'manifest.json')
for p,h in m['source_hashes'].items():assert sha(Path(p))==h,p
m['paper_sha256']=sha(Path(paper['source']));m['status']='completed';m['native_solver']={'image':'ghcr.io/servicecutter/engine@sha256:3406a3f55747e7bdb743b2167d2355aac3bf6e7780bedbae71e5e15fb16aa25e','algorithm':'Chinese Whispers','cwNodeWeighting':0,'requested_solve_count':1,'actual_clusters':len(raw['services']),'local_port':18081};write(B/'manifest.json',m);write(B/'validation.json',validation)
# Retain executable adapters and exact textual changes.
for p in T.glob('*.py'):shutil.copy2(p,B/'protocol'/p.name)
for p in (B/'runtime/microservices-decomposition-variability/tools').glob('*.py'):shutil.copy2(p,B/'protocol'/p.name)
for p in (B/'runtime/service cutter/ServiceCutter/tools').glob('*.py'):shutil.copy2(p,B/'protocol'/p.name)
for p in [Path('/tmp/prepare_trainticket.py'),Path('/tmp/run_trainticket.py'),Path('/tmp/trainticket_sc.py'),Path(__file__)]:shutil.copy2(p,B/'protocol'/p.name)
diffs=[]
for p in (B/'protocol/original').glob('*.py'):
 q=B/'protocol'/p.name
 if q.exists():diffs.extend(difflib.unified_diff(p.read_text().splitlines(True),q.read_text().splitlines(True),fromfile='original/'+p.name,tofile='runtime/'+p.name))
(B/'protocol/adapter_changes.patch').write_text(''.join(diffs))
(B/'input/README.md').write_text('# 输入与转换范围\n\n原始trainticket.remodel逐字节复制，未改写。隔离解析器接受UC::name无括号声明。已解析50个UC、7个Service、58个实体、30个声明操作、24个Contract。27个声明操作缺少Contract，21个Contract不在声明操作中。\n\nMicroMiner核心读取转换后的Remodel；生成Java与CSV是结构适配产物，不是恢复业务源码。MonoEmbed发送65段类结构，不含完整Contract业务实现。Service Cutter输入355个真实字段/关联端及15个有已知访问的UC；35个未知或空访问UC不伪造哨兵。\n\n原始工具快照、路径兼容和UC语法修复差异、实际转换及求解脚本见../protocol。\n')
fmt=lambda v:'' if v is None else f'{v:.6f}';link=lambda p,label:'['+label+'](<'+str(p)+'>)'
report=['# trainticket 三工具运行结果','', '生成时间：'+datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(timespec='seconds')+'。','',
'本轮只运行用户指定目录对应的三个工具，各执行一次。主表保留目录现有公共评价器的五指标，另附论文口径复核。没有运行UnifyMS，也没有修改其他案例或汇总Case。','',
'## 输入与实际实现','', '- 原始输入：'+link(Path(m['input_original']),'trainticket.remodel')+'；归档副本：'+link(model,'输入副本')+'。SHA-256：`'+sha(model)+'`。','- 50个用例、7个Service、58个实体、30个声明操作、24个Contract。所有用例声明省略()；本轮只在隔离解析副本兼容该语法，源文件不改。','- 30个声明操作中仅3个有同名同属Service的Contract；另有21个Contract未出现在声明操作中。按保存结构求解不等于对完整TrainTicket实现完成拆分。',
'- MicroMiner：现有Remodel信号适配器，membership threshold=0.70；不是论文Java/KDM、CodeBERT/Louvain全流程。','- MonoEmbed：65段结构类文本（7个Service+58个实体）→百炼 `'+stats['model']+'`，1024维→StandardScaler→AffinityPropagation；不是论文微调编码器。用户已明确授权本批输入外传。','- Service Cutter：使用目录docker-compose声明的官方GHCR Engine镜像，固定digest见manifest；未从本地源码重新构建镜像。Chinese Whispers、cwNodeWeighting=0，不预设簇数，仅求解一次。','- Engine输入58实体、355个真实字段或关联端、15个非空已知访问用例。35个无已知访问用例未虚构实体/哨兵；完整名单在转换清单。整个实体字段聚类完整保留，业务Service通过原目录桥接器映射；无责任信息的Service会按桥接规则回退到最大字段簇。','',
'## 五指标对比（现有评价器原样输出）','', '**这些是现有评价器的数值，不能当作统一论文公式下的方法优劣排名。MicroMiner实体未完整分配，尤其会影响其CMQ解释。**','',
'| 方法 | MS_Num | IFN | CHD | Instability | UCM | CMQ |','|---|---:|---:|---:|---:|---:|---:|']
for method in methods:report.append('| '+names[method]+' | '+' | '.join(fmt(metrics[method][k]) for k in ['MS_Num','IFN','CHD','Instability','UCM','CMQ'])+' |')
report+=['','## 五指标排序','', '按表内六位小数判定并列。旧评价器IFN和Instability按数值升序，CHD、UCM、CMQ降序；这里的Instability方向与论文相反。','', '| 指标 | 数值顺序 | 排序 |','|---|---|---|']
for k in ['IFN','CHD','Instability','UCM','CMQ']:
 desc=k in ['CHD','UCM','CMQ'];groups={}
 for method in methods:groups.setdefault(round(metrics[method][k],6),[]).append(short[method])
 ranking=' → '.join(' = '.join(groups[v])+f'（{v:.6f}）' for v in sorted(groups,reverse=desc));report.append('| '+k+' | '+('降序' if desc else '升序')+' | '+ranking+' |')
report+=['','## 覆盖校验与输入缺口','', '| 工具 | Service归属 | 声明操作归属 | 实体归属 | 无操作簇数 |','|---|---|---|---|---:|']
for method in methods:
 v=coverage[method];report.append(f'| {short[method]} | 7/7，唯一 | 30/30，唯一 | {v["entities_assigned_unique"]}/58 | {v["zero_operation_clusters"]} |')
report+=['','Service Cutter原生输出中的355个字段全部且仅出现一次。将字段投影为整个实体时使用原目录桥接器的多数归属规则；这不是手动调整聚类。','', 'MicroMiner有41个未分配实体：`'+', '.join(coverage['microminer']['unassigned_entities'])+'`。原算法输出原样保留，没有补造归属。公共CMQ对未分配实体对按异簇处理，因此其主表CMQ不能视为完整实体划分的可靠论文CMQ。','',
'## 论文口径复核','', '依据当前UnifyMS论文第9–10页式(5)–(21)。复核严格区分“公式不同”和“缺少完整计算输入”，不把未知访问集替换成已证明的空集，不删除缺失用例来生成分数。','',
'| 指标 | 论文定义 | 当前主表口径 / 复核结论 |','|---|---|---|',
'| IFN | 平均跨服务接口数，排除仅面向外部用户的接口 | 主表实际为30/簇数；缺少完整跨服务接口清单，无法据此给出严格论文IFN。 |',
'| CHD | 操作实体Jaccard；排除自身项，以n_s²归一化，再对服务平均 | 主表包含自身项且只平均有操作簇。27个操作缺少Contract，不能认证完整论文CHD；零操作簇还需明确额外约定。 |',
'| Instability | Provided/(Provided+Required)，无接口时记1，越大越好 | 主表Required/(Provided+Required)，且依赖启发式操作/CRUD计数；并非论文同口径。 |',
'| UCM | 同服务用例对均值减跨服务用例对均值，含actor、include/extend、实体余弦 | 主表只求输入用例对全局相关性均值，完全不使用拆分；三者相等是评价实现导致。50个UC无法全部唯一映射至类/实体划分，严格论文UCM不可计算。 |',
'| CMQ | 属性集合Jaccard的同簇均值减异簇均值 | 主表用名称/字段/类型/引用词特征余弦；下表按字面属性名Jaccard另算。MicroMiner仅17实体有归属，其严格全量CMQ留空。 |','',
'### 可计算的论文CMQ','', '属性集合采用区分大小写的字面属性名，包含可解析的继承属性，排除关联端；实体对不含自身，空配对集合均值记0。Service Cutter采用归档桥接器的多数字段实体投影，与主表使用同一实体归属。该定义是可复核的属性代理，不额外引入类型词、实体自身名或语义相似度。','',
'| 工具 | IntraE | InterE | 论文CMQ | 状态 |','|---|---:|---:|---:|---|']
for method in methods:
 c=paper['methods'][method]['CMQ'];report.append('| '+short[method]+' | '+fmt(c.get('IntraE'))+' | '+fmt(c.get('InterE'))+' | '+fmt(c['value'])+' | '+('已按公式重算' if c['value'] is not None else '41实体无归属，无法全量计算')+' |')
report+=['', '完整论文复核状态、无法归属及冲突用例清单、字面属性集和配对计数见 '+link(B/'paper_metrics_check.json','paper_metrics_check.json')+'。不能只拿两项可计算CMQ与缺失项形成三工具完整排名。','',
'## API与运行记录','', f'MonoEmbed：65段输入，共{sum(len(v["content"]) for v in records)}字符；真实API请求7次，缓存命中0，总token={total}。输出为数值向量，无文本生成输出token。纯API请求合计{stats["api_seconds"]:.6f}秒，程序内部耗时{stats["total_seconds"]:.6f}秒；转换耗时此前未单独记录，不补填总转换时间。向量和usage来自本轮新请求，并与保存的7份响应逐份核对。',
'API归档保留provider的data/usage；请求身份由实际输入和设置重构并校验响应缓存文件SHA，不包含Authorization。不是原始HTTP报文和响应头的完整录制。',
'Service Cutter求解请求耗时 '+fmt(read(B/'logs/servicecutter_solver.json')['seconds'])+' 秒；镜像拉取、启动和人工分析不计入该请求时间。各阶段命令日志单独保留，不跨不同工作量直接比较运行效率。','',
'## 各程序输入输出索引','', '| 工具 | 输入 | 原始输出 | 指标 | 可读划分 |','|---|---|---|---|---|']
for method in methods:report.append('| '+short[method]+' | '+link(B/method/'input','输入目录')+' | '+link(B/method/'decomposition.json','decomposition.json')+' | '+link(B/method/'metrics.json','metrics.json')+' | '+link(B/method/'划分结果.md','划分结果')+' |')
report+=['','- '+link(B/'servicecutter/solver_result.json','Service Cutter原生字段簇、责任和关系输出'),'- '+link(B/'servicecutter/input/conversion_manifest.json','字段转换、15个使用用例和35个遗漏访问用例名单'),'- '+link(B/'monoembed/api_response','API请求身份、数值向量与usage'),'- '+link(B/'validation.json','Service/操作/实体覆盖和原生字段唯一性校验'),'- '+link(B/'protocol','原始脚本、隔离适配脚本、修改补丁与公式依据'),'- '+link(B/'logs','实际命令、原始日志与阶段耗时'),'- '+link(B/'manifest.json','输入和源码哈希、授权、镜像digest及执行身份'),'']
(B/'trainticket工具运行结果.md').write_text('\n'.join(report))
(B/'README.md').write_text('# trainticket 三工具运行归档\n\n[工具运行报告](trainticket工具运行结果.md)包含现有五指标对比、数值排序和论文公式复核。\n\n输入副本见input，各程序输入输出分别位于microminer、monoembed、servicecutter；实际命令和耗时见logs，原始及适配代码见protocol。未修改源输入、三个工具目录或任何其他案例。\n\n注意：模型50个UC的实现映射不完整，MicroMiner只分配17/58实体；主表仅为现有评价器输出，不能冒充统一论文定义的完整比较。\n')
print(json.dumps({'metrics':{k:{q:v[q] for q in ['MS_Num','IFN','CHD','Instability','UCM','CMQ']} for k,v in metrics.items()},'paper_CMQ':{k:v['CMQ']['value'] for k,v in paper['methods'].items()},'report':str(B/'trainticket工具运行结果.md')},ensure_ascii=False))
