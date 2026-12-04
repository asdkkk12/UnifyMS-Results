# coding: utf-8
from pathlib import Path
import sys,json,re,time,urllib.request
B=Path('/tmp/trainticket_20261202_01');sys.path.insert(0,str(B/'runtime/MonoEmbed-EMSE25-RP/tools'));sys.path.insert(0,'/tmp')
from compute_airms_metrics import parse_model,operation_info,code,block
from run_trainticket import run,evaluate
p=B/'input/trainticket.remodel';services,entities,contracts,actors,ucs=parse_model(p);ops=operation_info(services,entities,contracts);lines=p.read_text().splitlines();fields={};relations=[];i=0
while i<len(lines):
 m=re.match(r'Entity\s+(\w+)(?:\s+extends\s+(\w+))?\s*\{',code(lines[i]))
 if not m:i+=1;continue
 end,body=block(lines,i);names=[]
 for raw in body:
  s=code(raw);q=re.match(r'(\w+)\s*:\s*(\w+)',s)
  if q:names.append(q[1])
  ref=re.search(r':\s*(\w+)\s*\**\s*!?\s*Association',s)
  if ref and ref[1] in entities:relations.append({'origin':m[1],'destination':ref[1],'type':'AGGREGATION'})
 assert names,('No real fields',m[1]);fields[m[1]]=sorted(set(names));i=end+1
assert set(fields)==set(entities)
uses=[];omitted=[];uc_refs={}
for uc in ucs:
 matches=[v['entities'] for (service,op),v in ops.items() if op==uc];refs=sorted(set().union(*matches)) if matches else [];uc_refs[uc]=refs
 if not refs:omitted.append(uc);continue
 uses.append({'name':uc,'nanoentitiesRead':[e+'.'+f for e in refs for f in fields[e]],'nanoentitiesWritten':[]})
model={'name':'TRAINTICKET','entities':[{'name':e,'nanoentities':fs} for e,fs in fields.items()],'relations':relations};reps={'useCases':uses,'compatibilities':{},'sharedOwnerGroups':[]};cfg={'algorithm':'Chinese Whispers','algorithmParams':{'cwNodeWeighting':0},'priorities':{'Identity & Lifecycle Commonality':1.0,'Semantic Proximity':1.0,'Shared Owner':1.0}}
out=B/'servicecutter/input';out.mkdir(parents=True,exist_ok=True)
def write(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
write(out/'servicecutter_model.json',model);write(out/'servicecutter_user_representations.json',reps);write(out/'solver_config.json',cfg);write(out/'conversion_manifest.json',{'entities':len(fields),'real_fields':sum(map(len,fields.values())),'all_use_cases':len(ucs),'nonempty_contract_access_use_cases':len(uses),'omitted_unknown_or_empty_entity_access_use_cases':omitted,'uc_entities':uc_refs,'policy':'Real declared fields/association end names; exact UC-to-contract operation name; conservative entity-level access expanded to all actual fields; no fake id/sentinel, no typo aliases, no guessed CRUD methods. Native CW solver selected before seeing results.'})
if '--prepare-only' in sys.argv:print(json.dumps({'fields':sum(map(len,fields.values())),'native_usecases':len(uses),'omitted':len(omitted)}));raise SystemExit(0)
def post(label,url,payload):
 start=time.perf_counter();req=urllib.request.Request(url,data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'},method='POST')
 with urllib.request.urlopen(req,timeout=900) as response:result=json.load(response)
 write(B/'logs'/(label+'.json'),{'status':'success','seconds':time.perf_counter()-start,'url':url,'response':result});return result
base='http://127.0.0.1:18081';system=post('servicecutter_import',base+'/engine/import',model);sid=system['id'];post('servicecutter_representations',f'{base}/engine/import/{sid}/userrepresentations/',reps);r=post('servicecutter_solver',f'{base}/engine/solver/{sid}',cfg);assert r.get('services');write(B/'servicecutter/solver_result.json',r)
run('servicecutter_bridge',['python3',B/'runtime/service cutter/ServiceCutter/tools/servicecutter_result_to_metrics_input.py','--model',p,'--solver-result',B/'servicecutter/solver_result.json','--output',B/'servicecutter/decomposition.json']);evaluate('servicecutter')
print('Service Cutter complete',len(r['services']))
