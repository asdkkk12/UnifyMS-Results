# coding: utf-8
from pathlib import Path
from itertools import combinations
import ast,json,math,statistics,importlib.util,hashlib
b=Path('/tmp/trainticket_unified_ed_20261203_results');d=json.loads((b/'uniform_metrics_ed_diagnostic.json').read_text());modelpath=Path('/Users/yuanyaowu/Desktop/trainticket/input/trainticket.remodel');parserpath=Path('/Users/yuanyaowu/Desktop/trainticket/protocol/compute_airms_metrics.py');sp=importlib.util.spec_from_file_location('parser',parserpath);p=importlib.util.module_from_spec(sp);sp.loader.exec_module(p);services,entities,contracts,actors,ucs=p.parse_model(modelpath)
snap=json.loads(Path(d['details']['unifyms']['runs'][0]['source']).parent.joinpath('search-model.json').read_text());entity_names=[snap['entities'][str(i)] for i in range(len(entities))];uc_entities={u:set(x) for u,x in snap['useCaseEntities'].items()};attrs={e:set(x) for e,x in d['attribute_sets'].items()};METRICS=['IFN','CHD','Instability','UCM','CMQ'];actor_sets={u:{a for a,x in snap['actorUseCases'].items() if u in x} for u in ucs}
code=ast.parse(Path('/tmp/trainticket_unified_ed_20261203.py').read_text());functions=ast.Module(body=[n for n in code.body if isinstance(n,ast.FunctionDef) and n.name in ['jacc','cosine','means','core_metrics']],type_ignores=[]);exec(compile(functions,'own_recalculation_functions','exec'))
entity_pairs=[(a,b,jacc(attrs[a],attrs[b])) for a,b in combinations(entity_names,2)];uc_pairs=[(a,b,.2*int(bool(actor_sets[a]&actor_sets[b]))+.5*cosine(uc_entities[a],uc_entities[b])) for a,b in combinations(ucs,2)];assert not snap['scenarioPairs']
full_entities={tuple(k.split('::')):set(v) for k,v in d['common_operation_entities'].items()}
variants={'declared_only_30':{(s,o) for s,ops in services.items() for o in ops},'contract_only_24':set(contracts)};rows=[]
for variant,domain in variants.items():
 op_domain=sorted(domain);op_entities={p:full_entities[p] for p in op_domain};summary=[]
 for method in ['microminer','monoembed','servicecutter','unifyms']:
  data=d['details'][method];records=data['runs'] if method=='unifyms' else [data];calc=[]
  for r in records:
   owners={tuple(k.split('::')):v for k,v in r['operation_owners'].items() if tuple(k.split('::')) in domain}
   calc.append(core_metrics(r['metrics']['MS_Num'],r['use_case_owners'],r['entity_owners'],owners)['metrics'])
  summary.append({'method':method,**{m:statistics.mean(x[m] for x in calc) for m in ['MS_Num']+METRICS}})
 bounds={m:(min(x[m] for x in summary),max(x[m] for x in summary)) for m in METRICS}
 for r in summary:
  z=[0 if hi==lo else ((r[m]-lo)/(hi-lo) if m=='IFN' else (hi-r[m])/(hi-lo)) for m,(lo,hi) in bounds.items()];r['ED']=math.sqrt(math.fsum(x*x for x in z))
 for r in summary:r['rank']=1+sum(other['ED']<r['ED']-1e-12 for other in summary)
 rows.append({'policy':variant,'operation_count':len(domain),'summary':summary,'ranking':[r['method'] for r in sorted(summary,key=lambda r:r['ED'])]})
(b/'operation_domain_sensitivity.json').write_text(json.dumps({'purpose':'Pre-disclosed alternative operation-domain diagnostics, no best-result selection. Primary remains the explicit 51-operation union. Other completions and formula directions unchanged.','variants':rows},ensure_ascii=False,indent=2)+'\n')
print(json.dumps([{'policy':x['policy'],'ranks':[(r['method'],r['rank'],round(r['ED'],6)) for r in x['summary']]} for x in rows],ensure_ascii=False))
