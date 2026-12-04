# coding: utf-8
"""Offline diagnostic only: uniform paper equations + explicit completion rules.
Original source and saved partitions are never rewritten. No network or search.
"""
from pathlib import Path
from itertools import combinations
from collections import Counter,defaultdict
import hashlib,json,math,re,statistics,importlib.util,shutil
from datetime import datetime
from zoneinfo import ZoneInfo
BASE=Path('/Users/yuanyaowu/Desktop/trainticket')
NATIVE=Path('/Users/yuanyaowu/Desktop/实验室材料/UnifyMs/UnifyMS代码/output/trainticket-input-layers-20261130-230801/trainticket')
PAPER=Path('/Users/yuanyaowu/Desktop/实验室材料/UnifyMs/UnifyMs论文/output/pdf/unifyms_ieee_format.pdf')
OUT=Path('/tmp/trainticket_unified_ed_20261203_results');assert not OUT.exists();OUT.mkdir()
SEEDS=[101,103,107,109,113,127,131,137,139,149]
METRICS=['IFN','CHD','Instability','UCM','CMQ']
NAMES={'microminer':'MicroMiner Remodel 适配版','monoembed':'MonoEmbed 百炼 embedding API 变体','servicecutter':'Service Cutter Engine + 实体投影','unifyms':'UnifyMS（原十次代表方案）'}
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
sources={}
def read(p):sources[str(p)]=sha(p);return json.loads(p.read_text())
def jacc(a,b):return len(a&b)/len(a|b) if a|b else 0.
def cosine(a,b):return len(a&b)/math.sqrt(len(a)*len(b)) if a and b else 0.
def means(pairs,owners):
 ins=[s for a,b,s in pairs if owners[a]==owners[b]];outs=[s for a,b,s in pairs if owners[a]!=owners[b]]
 x=math.fsum(ins)/len(ins) if ins else 0.;y=math.fsum(outs)/len(outs) if outs else 0.
 return {'intra':x,'inter':y,'value':x-y,'intra_count':len(ins),'inter_count':len(outs)}
# Snapshot all original archived files, not merely the report.
original_hashes={str(p):sha(p) for p in BASE.rglob('*') if p.is_file() and not p.name.startswith('._')}
sources[str(PAPER)]=sha(PAPER)
parser_path=BASE/'protocol/compute_airms_metrics.py';sources[str(parser_path)]=sha(parser_path)
spec=importlib.util.spec_from_file_location('trainticket_archived_parser',parser_path);parser=importlib.util.module_from_spec(spec);spec.loader.exec_module(parser)
model=BASE/'input/trainticket.remodel';sources[str(model)]=sha(model);services,entities,contracts,actors,ucs=parser.parse_model(model)
snap=read(NATIVE/'full/seed-101/search-model.json');native_report=read(NATIVE/'report/results.json');assert native_report['inputSha256']==sha(model)
assert set(snap['useCases'].values())==set(ucs) and set(snap['entities'].values())==set(entities)
entity_names=[snap['entities'][str(i)] for i in range(len(entities))];uc_names=[snap['useCases'][str(i)] for i in range(len(ucs))]
assert len(services)==7 and len(entities)==58 and len(ucs)==50
attrs={e:set(v) for e,v in snap['entityAttributes'].items()}
uc_entities={u:set(v) for u,v in snap['useCaseEntities'].items()}
for i,u in enumerate(uc_names):assert uc_entities[u]=={e for j,e in enumerate(entity_names) if snap['useCaseEntityMatrix'][i][j]}
actor_sets={u:{a for a,vs in snap['actorUseCases'].items() if u in vs} for u in uc_names}
scenario=set(snap['scenarioPairs'])
entity_pairs=[(a,b,jacc(attrs[a],attrs[b])) for a,b in combinations(entity_names,2)]
uc_pairs=[(a,b,.2*int(bool(actor_sets[a]&actor_sets[b]))+.3*int(a+'\x00'+b in scenario or b+'\x00'+a in scenario)+.5*cosine(uc_entities[a],uc_entities[b])) for a,b in combinations(uc_names,2)]
# Use every explicit declared operation AND every Contract-defined operation.
# All entries retain Service::operation identity; no same-name merging.
op_domain=sorted({(s,o) for s,ops in services.items() for o in ops}|set(contracts))
assert len(op_domain)==51
op_entities={p:{e for e in entities if re.search(r'\b'+re.escape(e)+r'\b',contracts[p])} if p in contracts else set() for p in op_domain}
unknown_body=[p for p in op_domain if p not in contracts]
assert len(unknown_body)==27
uc_operation_names={u:set(snap['useCaseOperations'].get(u,[])) for u in ucs}
# Binding evidence is determined from INPUT ONLY and reused for every method.
related={}
for line in model.read_text().splitlines():
 clean=line.split('//',1)[0];m=re.match(r'\s*UC::(\w+)(.*)',clean)
 if m:
  r=re.search(r'\brelatedService\((\w+)\)',m[2])
  if r:assert r[1] in services;related[m[1]]=r[1]
uc_service_bindings={}
for u in ucs:
 candidates=[]
 if u in related:candidates=[related[u]];rule='explicit_relatedService'
 else:
  direct=sorted({s for s,o in contracts if o==u})
  if direct:candidates=direct;rule='same_name_Contract_Service'
  else:
   votes=Counter(s for s,ops in services.items() for o in ops if o in uc_operation_names[u])
   candidates=sorted(s for s,v in votes.items() if v==max(votes.values())) if votes else []
   rule='declared_operation_vote' if candidates else 'no_input_binding'
 selected=candidates[0] if candidates else None
 uc_service_bindings[u]={'service':selected,'rule':rule,'candidates':candidates,'tie_break':'lexicographic Service name' if len(candidates)>1 else None}

def core_metrics(k,uo,eo,oo,isolated=1):
 assert k>0 and set(uo)==set(ucs) and set(eo)==set(entities) and set(oo)==set(op_domain)
 assert all(0<=i<k for m in [uo,eo,oo] for i in m.values())
 req=[set() for _ in range(k)];pro=[set() for _ in range(k)]
 # Same entity-interface convention for all four methods: distinct remote entity
 # interfaces derived from preserved entity/entity and use-case/entity dependencies.
 for i,e in enumerate(entity_names):
  for j,f in enumerate(entity_names):
   if snap['entityEntityMatrix'][i][j] and eo[e]!=eo[f]:req[eo[e]].add(f);pro[eo[f]].add(f)
 for u in ucs:
  for e in uc_entities[u]:
   if uo[u]!=eo[e]:req[uo[u]].add(e);pro[eo[e]].add(e)
 chds=[];op_counts=[]
 for i in range(k):
  ops=[o for o in op_domain if oo[o]==i];n=len(ops);op_counts.append(n)
  chds.append(2*math.fsum(jacc(op_entities[a],op_entities[b]) for a,b in combinations(ops,2))/(n*n) if n else 0.)
 e=means(entity_pairs,eo);u=means(uc_pairs,uo)
 vals={'MS_Num':k,'IFN':sum(len(a)+len(b) for a,b in zip(req,pro))/k,'CHD':math.fsum(chds)/k,'Instability':math.fsum(len(p)/(len(p)+len(r)) if p or r else isolated for p,r in zip(pro,req))/k,'UCM':u['value'],'CMQ':e['value']}
 assert all(math.isfinite(x) for x in vals.values()) and 0<=vals['CHD']<=1 and 0<=vals['Instability']<=1
 assert -1<=vals['UCM']<=1 and -1<=vals['CMQ']<=1
 return {'metrics':vals,'interfaces':[{'service':i,'required':sorted(req[i]),'provided':sorted(pro[i]),'isolated':not req[i] and not pro[i]} for i in range(k)],'operation_counts':op_counts,'per_service_CHD':chds,'entity_pair_means':e,'use_case_pair_means':u}

def choose(votes,default):return min(votes,key=lambda i:(-votes[i],i)) if votes else default
results={};summary=[];native_checks=[]
for method in ['microminer','monoembed','servicecutter']:
 d=read(BASE/method/'decomposition.json');clusters=d['clusters'];k=len(clusters);so={};eo={}
 for i,c in enumerate(clusters):
  for member in c['members']:
   if '.service.' in member:
    sv=member.rsplit('.',1)[-1];assert sv in services and sv not in so;so[sv]=i
   elif '.domain.' in member:
    e=member.rsplit('.',1)[-1];assert e in entities and e not in eo;eo[e]=i
 assert set(so)==set(services)
 declared_counts=Counter()
 for s,ops in services.items():declared_counts[so[s]]+=len(ops)
 default=min(range(k),key=lambda i:(-declared_counts[i],i))
 entity_additions={}
 for e in sorted(set(entities)-set(eo)):
  votes=Counter(so[s] for (s,o),refs in op_entities.items() if e in refs)
  winner=choose(votes,default);eo[e]=winner;entity_additions[e]={'cluster':winner,'votes':dict(votes),'rule':'Contract_access_Service_vote' if votes else 'largest_declared_operation_cluster_fallback'}
 uo={};uc_audit={}
 for u in ucs:
  binding=uc_service_bindings[u];uo[u]=so[binding['service']] if binding['service'] else default
  uc_audit[u]={'cluster':uo[u],**binding,'fallback':binding['service'] is None}
 oo={op:so[op[0]] for op in op_domain}
 result=core_metrics(k,uo,eo,oo)
 result.update(source=str(BASE/method/'decomposition.json'),service_owners=so,use_case_owners=uo,entity_owners=eo,operation_owners={s+'::'+o:i for (s,o),i in oo.items()},uc_assignment_audit=uc_audit,entity_completion_audit=entity_additions,fallback_cluster=default,run_count=1,diagnostic=True)
 results[method]=result;summary.append({'method':method,'name':NAMES[method],'run_count':1,**result['metrics']})
# Native saved run cross-check: independently recompute its actual old 24-operation
# model semantics first, BEFORE projecting it to common 51-operation diagnostics.
for seed in SEEDS:
 p=NATIVE/f'full/seed-{seed}/run.json';d=read(p);assert d['inputHash']==sha(model) and d['seed']==seed
 r=d['representative'];k=r['serviceCount'];uo={};eo={}
 for part in r['services']:
  i=part['id']
  for u in part['useCases']:assert u not in uo;uo[u]=i
  for e in part['entities']:assert e not in eo;eo[e]=i
 assert set(uo)==set(ucs) and set(eo)==set(entities)
 # Uniform 51-operation projection for native output. Preserve native UC and E
 # ownership; derive each source Service owner by UC binding vote.
 fallback=min(range(k),key=lambda i:(-sum(uo[u]==i for u in ucs),i))
 so={};so_audit={}
 for sv in services:
  votes=Counter(uo[u] for u,binding in uc_service_bindings.items() if binding['service']==sv)
  so[sv]=choose(votes,fallback);so_audit[sv]={'cluster':so[sv],'votes':dict(votes),'fallback':not bool(votes)}
 oo={};oo_audit={}
 for op in op_domain:
  matching=[u for u in ucs if op[1] in uc_operation_names[u]]
  votes=Counter(uo[u] for u in matching)
  oo[op]=choose(votes,so[op[0]])
  oo_audit[op[0]+'::'+op[1]]={'cluster':oo[op],'native_use_case_votes':dict(votes),'fallback_source_Service':None if votes else op[0]}
 result=core_metrics(k,uo,eo,oo)
 old_chd=[]
 for i in range(k):
  ops=set(o for u in ucs if uo[u]==i for o in uc_operation_names[u]);n=len(ops)
  old_chd.append(2*math.fsum(jacc(set(snap['operationEntities'].get(a,[])),set(snap['operationEntities'].get(b,[]))) for a,b in combinations(sorted(ops),2))/(n*n) if n else 0)
 raw=dict(result['metrics']);raw['CHD']=math.fsum(old_chd)/k
 raw['Instability']=sum(len(x['provided'])/(len(x['provided'])+len(x['required'])) if x['provided'] or x['required'] else 0 for x in result['interfaces'])/k
 saved=dict(zip(['IFN','CHD','CMQ','Instability','UCM'],r['metrics']))
 for metric in METRICS:assert abs(raw[metric]-saved[metric])<=.00005001,(seed,metric,raw[metric],saved[metric])
 native_checks.append({'seed':seed,'saved':saved,'recomputed_old_model':raw,'all_within_saved_4_decimal_rounding':True})
 result.update(seed=seed,source=str(p),use_case_owners=uo,entity_owners=eo,operation_owners={s+'::'+o:i for (s,o),i in oo.items()},service_projection_audit=so_audit,operation_projection_audit=oo_audit,isolated_service_count=sum(x['isolated'] for x in result['interfaces']),saved_native_metrics=saved,run_count=1,diagnostic=True)
 results.setdefault('unifyms',{'runs':[]})['runs'].append(result)
native_mean={m:statistics.mean(r['metrics'][m] for r in results['unifyms']['runs']) for m in ['MS_Num']+METRICS}
results['unifyms'].update(mean=native_mean,sample_std={m:statistics.stdev(r['metrics'][m] for r in results['unifyms']['runs']) for m in ['MS_Num']+METRICS},run_count=10,diagnostic=True)
summary.append({'method':'unifyms','name':NAMES['unifyms'],'run_count':10,**native_mean})
# Equal weight min-max ED on four method-level summary vectors. No ranking-based
# parameter search, no clipping, no hidden scalar weighting.
bounds={m:{'min':min(r[m] for r in summary),'max':max(r[m] for r in summary)} for m in METRICS}
def ed(values):
 loss={}
 for m in METRICS:
  lo,hi=bounds[m]['min'],bounds[m]['max'];loss[m]=0. if hi==lo else ((values[m]-lo)/(hi-lo) if m=='IFN' else (hi-values[m])/(hi-lo))
 return {'loss':loss,'ED':math.sqrt(math.fsum(v*v for v in loss.values()))}
for row in summary:row.update(ed(row));assert 0<=row['ED']<=math.sqrt(5)+1e-12
for row in summary:row['ED_rank']=1+sum(other['ED']<row['ED']-1e-12 for other in summary)
for r in results['unifyms']['runs']:r['ED_with_method_mean_bounds']=ed(r['metrics'])
results['unifyms']['mean_of_run_ED']=statistics.mean(r['ED_with_method_mean_bounds']['ED'] for r in results['unifyms']['runs'])
results['unifyms']['ED_of_mean_metrics']=next(x['ED'] for x in summary if x['method']=='unifyms')
# Strict check: compute only quantities with enough observed ownership. Reuse no
# made-up UC ownership; do not pass any missing five-metric vector to ED.
strict={}
prior=read(BASE/'paper_metrics_check.json')
for method in ['microminer','monoembed','servicecutter']:
 strict[method]={m:None for m in METRICS};strict[method]['CMQ']=prior['methods'][method]['CMQ'].get('value');strict[method]['ED']=None;strict[method]['reason']='Missing full use-case ownership and unknown operation accesses; MicroMiner also omits 41 entity owners.'
# In the native model, partial Contract/access information was explicitly loaded
# as empty, so strict real-system values are also not certified.
strict['unifyms']={m:None for m in METRICS};strict['unifyms']['CMQ']=statistics.mean(r['metrics']['CMQ'] for r in results['unifyms']['runs']);strict['unifyms']['ED']=None;strict['unifyms']['reason']='Full native UC/entity ownership is saved, but source model access coverage is incomplete; model-closed-world diagnostics are separate.'
for p,h in original_hashes.items():assert sha(Path(p))==h,p
for p,h in sources.items():assert sha(Path(p))==h,p
payload={'kind':'uniform-paper-formula-completed-model-diagnostic','created_at':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),'paper':str(PAPER),'paper_sha256':sha(PAPER),'original_input_sha256':sha(model),'native_source_batch':str(NATIVE),'no_API_calls':True,'no_searches':True,'not_certified_complete_system_measurements':True,'rules':{'metric_directions':{'IFN':'minimize','CHD':'maximize','Instability':'maximize','UCM':'maximize','CMQ':'maximize'},'operation_domain':'51 distinct Service::operation identities: union of 30 declarations and 24 Contracts with 3 intersections. Unknown 27 bodies get empty entity sets ONLY as a closed-world diagnostic assumption.','use_case_source':'Preserved original Full-model 50-UC entity and actor matrices; same matrices for all methods.','uc_ownership':'Explicit relatedService > matching Contract Service > declared-operation vote > largest declared-operation cluster. Input binding ambiguity tie: lexicographic Service name. Cluster vote tie: smallest saved index.','entity_completion':'Keep every saved owner. Missing MicroMiner entities: source Contract access vote via declaring Service owner; no votes: largest declared-operation cluster. Never overwrite a saved owner.','native_operation_projection':'Keep original native UC/entity owners. Use matching native UC-operation votes for each operation; otherwise source Service owner projected by UC-binding votes; no source-Service votes: largest native UC cluster.','interfaces':'Distinct remote-entity required/provided interfaces derived from saved entity/entity and UC/entity dependencies, excluding pure external user entry points. This is one uniform entity-interface proxy, not a complete RPC call graph.','CHD':'Distinct ordered operation pairs only, Jaccard(entity sets), divide by n_s squared, then average ALL saved services. n_s=0 convention is explicitly zero.','Instability':'Mean provided/(provided+required) across ALL saved services; no interfaces contributes ONE per paper. No use of 1-old_aggregate.','CMQ':'Distinct unordered all-58-entity pairs, case-sensitive declared/inherited attribute name Jaccard, no type words, empty-pair-set mean zero.','UCM':'All distinct unordered 50-UC pairs; 0.2 shared-actor + 0.3 direct scenario relation + 0.5 binary-entity-vector cosine; within mean minus across mean; empty means zero.','ED':'Equal-weight Euclidean distance of min-max loss on four method mean vectors; constant column contributes zero; MS_Num excluded. Main UnifyMS ED is distance of its ten-run mean vector, not mean of ten distances.','sampling':'Existing three baseline outputs and ten Full native representatives retained; no re-selection, search or ranking-target adjustment.'},'input_counts':{'services':7,'entities':58,'use_cases':50,'declared_operations':30,'Contracts':24,'common_operation_domain':51,'operations_with_assumed_empty_body_access':27},'uc_service_bindings':uc_service_bindings,'attribute_sets':{e:sorted(a) for e,a in attrs.items()},'common_operation_entities':{s+'::'+o:sorted(v) for (s,o),v in op_entities.items()},'strict_available_metrics':strict,'normalization_bounds':bounds,'summary':summary,'details':results,'original_native_metrics_replay':native_checks,'source_sha256':sources,'original_archive_file_sha256':original_hashes,'original_archive_unchanged':True}
(OUT/'uniform_metrics_ed_diagnostic.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n')
lines=['TrainTicket：统一五指标公式后的ED诊断结果','生成时间：'+payload['created_at'],'','重要：这是明确补全归属和模型闭世界假设后的诊断结果，不是原始输出的严格完整系统测量，不替换原始JSON/报告。补全规则对所有方法固定，不以UnifyMS名次作为调参目标。','',
'方法 | 运行次数 | MS_Num | IFN↓ | CHD↑ | Instability↑ | UCM↑ | CMQ↑ | ED↓ | ED名次','---|---:|---:|---:|---:|---:|---:|---:|---:|---:']
for r in summary:lines.append(r['name']+' | '+str(r['run_count'])+' | '+' | '.join(f'{r[m]:.6f}' for m in ['MS_Num']+METRICS+['ED'])+' | '+str(r['ED_rank']))
lines+=['','公式与范围：','1. IFN：按实体依赖/用例访问生成同一口径跨服务实体接口；平均required+provided，不按操作数/簇数。','2. CHD：操作实体集合Jaccard；排除自身；除以n_s²，再平均全部服务；零操作服务约定为0。','3. Instability：provided/(provided+required)，无接口服务按论文记1；重新计算每个服务后平均。','4. UCM：同簇用例对平均相关值减异簇用例对平均相关值；包括actor、场景关系、实体余弦。','5. CMQ：实体属性名集合Jaccard的同簇均值减异簇均值；含58个实体，不用旧词特征余弦。','6. ED：IFN最小化，其余最大化；四个方法级五指标向量逐列min-max转损失，等权欧氏距离；MS_Num不计入。','7. UnifyMS逐次重算后先平均五指标，再计算主表ED。十次ED均值另存JSON，不与主表ED混称。','',
'补全假设与限制：','- 统一操作域是显式Service声明与Contract定义操作的并集，共51条；27条没有Contract的操作仅在本诊断中假设没有已知实体访问，不能理解为真实实现确实无访问。','- 缺少用例归属：relatedService优先，其次同名Contract的Service，其次操作投票，最后回退到声明操作最多的簇。','- MicroMiner缺少41个实体归属：按已知Contract访问投票；无票时回退至声明操作最多的簇。原有17个实体归属保持不动。','- UnifyMS保留全部原始用例/实体划分；为对齐共同51操作域，操作按其原UC映射投票归属，其余经源Service投影。','- 投票平局按原始簇索引最小者，输入Service候选平局按名称字典序；没有人为选择有利于任何方法的归属。','- 保留全部原生簇，包括无用例、无操作的实体簇。该语义与UnifyMS每簇有UC的约束不同，已在逐簇明细中公开。','- 严格无补全版不能形成四种方法齐全五指标，因此严格完整ED均留空；可确定的全量属性CMQ另见JSON。','- 这些分数不能宣称实际系统指标，也不能证明统计显著性或算法普遍优劣。','',
'复核：独立重演原UnifyMS模型的10次原始指标，全部符合保存的四位小数舍入误差；原始桌面归档逐文件哈希未改变。详细归属、补全票数、接口、分母、逐次指标、归一化分量及来源哈希见JSON。','',
'主表ED排序：'+' → '.join(r['name']+f'({r["ED"]:.6f})' for r in sorted(summary,key=lambda r:r['ED']))]
(OUT/'统一五指标_ED诊断结果.txt').write_text('\n'.join(lines)+'\n')
shutil.copy2(__file__,OUT/Path(__file__).name)
(OUT/'校验清单.json').write_text(json.dumps({'source_files_verified':len(sources),'original_archive_files_unchanged':len(original_hashes),'files':[{'path':p.name,'sha256':sha(p)} for p in sorted(OUT.iterdir()) if p.is_file()]},ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'output':str(OUT),'summary':summary,'native_mean_of_run_ED':results['unifyms']['mean_of_run_ED'],'all_original_files_unchanged':len(original_hashes)},ensure_ascii=False))
