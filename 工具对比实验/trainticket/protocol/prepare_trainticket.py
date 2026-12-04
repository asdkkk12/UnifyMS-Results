# coding: utf-8
from pathlib import Path
import shutil,json,hashlib,difflib,re,sys
from datetime import datetime
from zoneinfo import ZoneInfo
root=Path('/Volumes/PPLE/unifyms对比工具');b=Path('/tmp/trainticket_20261202_01');assert not b.exists();b.mkdir();(b/'input').mkdir();(b/'protocol/original').mkdir(parents=True);(b/'logs').mkdir();runtime=b/'runtime';mono=runtime/'MonoEmbed-EMSE25-RP/tools';micro=runtime/'microservices-decomposition-variability/tools';sc=runtime/'service cutter/ServiceCutter/tools'
for p in [mono,micro,sc]:p.mkdir(parents=True)
files={mono:['compute_airms_metrics.py','microminer_remodel_decompose.py','remodel_to_monoembed.py','api_decompose.py'],micro:['remodel_to_microminer_input.py'],sc:['remodel_to_servicecutter.py','servicecutter_result_to_metrics_input.py']}
source_hashes={}
for dst,names in files.items():
 src=root/dst.relative_to(runtime)
 for name in names:
  srcfile=src/name;shutil.copy2(srcfile,dst/name);shutil.copy2(srcfile,b/'protocol/original'/name);source_hashes[str(srcfile)]=hashlib.sha256(srcfile.read_bytes()).hexdigest()
p=mono/'compute_airms_metrics.py';s=p.read_text();old='r"\\s*UC::([A-Za-z_]\\w*)\\s*\\("';new='r"\\s*UC::([A-Za-z_]\\w*)\\b"';assert old in s;s=s.replace(old,new);p.write_text(s)
for name in files[sc]:
 p=sc/name;s=p.read_text();s=s.replace("TOOLS = Path('/Users/yuanyaowu/Desktop/u/MonoEmbed-EMSE25-RP/tools')","TOOLS = Path(__file__).resolve().parents[3] / 'MonoEmbed-EMSE25-RP' / 'tools'")
 p.write_text(s)
source=Path('/Users/yuanyaowu/Desktop/实验室材料/UnifyMs/UnifyMS代码/trainticket.remodel');shutil.copy2(source,b/'input/trainticket.remodel');source_hashes[str(source)]=hashlib.sha256(source.read_bytes()).hexdigest()
sys.path.insert(0,str(mono));from compute_airms_metrics import parse_model,block,code
services,entities,contracts,actors,ucs=parse_model(b/'input/trainticket.remodel');assert len(ucs)==50 and len(set(ucs))==50
counts={'services':len(services),'entities':len(entities),'contracts':len(contracts),'actors':len(actors),'use_cases':len(ucs),'declared_operations':sum(map(len,services.values()))}
meta={'case':'trainticket','created_at':datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),'input_original':str(source),'input_sha256':source_hashes[str(source)],'source_hashes':source_hashes,'counts':counts,'metric_policy':'Existing common evaluator primary metrics plus a separately identified paper-formula check, with missing/ambiguous model data explicitly reported.','status':'prepared'}
(b/'manifest.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n');print(json.dumps(counts));print('stage',b)
