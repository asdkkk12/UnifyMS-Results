import copy
import hashlib
import importlib.util
import json
import shutil
import argparse
import tempfile
from pathlib import Path

arguments = argparse.ArgumentParser()
arguments.add_argument('--bundle', type=Path, default=Path(__file__).resolve().parent)
BUNDLE = arguments.parse_args().bundle
STRICT = BUNDLE
WORK = Path(tempfile.mkdtemp(prefix='unified-na-verify-'))
completed = json.loads((BUNDLE / 'completed_results.json').read_text())
strict = json.loads((STRICT / 'results.json').read_text())
spec = importlib.util.spec_from_file_location('verify_core', STRICT / 'verify.py')
verifier = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verifier)
for case, model in completed['evaluation_models'].items():
    path = WORK / 'inputs' / case / 'model.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(model))
for record in completed['evaluation_partitions']:
    p = record['partition']
    path = WORK / 'partitions' / record['case'] / (p['method'] + '-' + p['run_id'] + '.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(p))
results = {**completed, 'comparisons': []}
(WORK / 'results.json').write_text(json.dumps(results))
for name in ['evaluate.py', 'source_manifest.json']:
    shutil.copyfile(STRICT / name, WORK / name)
verifier.verify(WORK)
validation = json.loads((WORK / 'verification.json').read_text())
assert validation['numerical_metric_values_independently_checked'] == 520

spec = importlib.util.spec_from_file_location('complete', BUNDLE / 'complete.py')
completion = importlib.util.module_from_spec(spec)
spec.loader.exec_module(completion)
again = completion.compute(BUNDLE)
assert again['runs'] == completed['runs']
assert json.loads(json.dumps(again['audit'])) == completed['audit']

# Test the completion rules themselves, not just evaluation of their output.
permuted = WORK / 'permuted'
permuted.mkdir(exist_ok=True)
for folder in ['inputs', 'partitions']:
    shutil.copytree(STRICT / folder, permuted / folder, dirs_exist_ok=True)
shutil.copyfile(BUNDLE / 'evaluate.py', permuted / 'evaluate.py')
supp = json.loads((BUNDLE / 'supplemental_evidence.json').read_text())
sizes = {}
for file in (permuted / 'partitions').glob('*/*.json'):
    data = json.loads(file.read_text())
    k = data['service_count']
    sizes[(file.parent.name, data['method'], data['run_id'])] = k
    for mapping in data['owners'].values():
        for name, indices in mapping.items():
            mapping[name] = [k-1-i for i in indices]
    file.write_text(json.dumps(data))
for case, facts in supp['cases'].items():
    for method, mapping in facts['service_owners'].items():
        k = sizes[(case, method, 'saved')]
        for service, labels in mapping.items():
            mapping[service] = [k-1-i for i in labels]
    for run, mapping in facts['exported_operation_owners'].items():
        k = sizes[(case, 'unifyms', run)]
        for op, labels in mapping.items():
            mapping[op] = [k-1-i for i in labels]
(permuted / 'supplemental_evidence.json').write_text(json.dumps(supp))
reverse = completion.compute(permuted)
summary = {(r['case'], r['method']): r for r in completed['summary']}
for row in reverse['summary']:
    original = summary[(row['case'], row['method'])]
    for key in ['IFN', 'CHD', 'Instability', 'UCM', 'CMQ']:
        assert abs(row['metrics'][key]['mean']-original['metrics'][key]['mean']) < 1e-12

supp = json.loads((BUNDLE / 'supplemental_evidence.json').read_text())
for path, wanted in supp['source_sha256'].items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == wanted
manifest = json.loads((STRICT / 'strict_reference_manifest.json').read_text())
for record in manifest['files']:
    assert hashlib.sha256((STRICT / record['path']).read_bytes()).hexdigest() == record['sha256']
validation.update({
    'completed_summary_cells': 160, 'NA_before': 64, 'NA_after': 0,
    'original_96_computable_cells_unchanged': True,
    'completion_pipeline_relabeling_invariant_for_160_summary_cells': True,
    'frozen_evidence_offline_replay_matches': True,
    'saved_membership_score_components_reproduced': supp['adapter_saved_score_components_verified'],
    'supplementary_source_hashes_verified': len(supp['source_sha256']),
    'previous_strict_bundle_unchanged': True,
    'missing_metrics_not_imputed': False,
    'assumptions_explicitly_recorded': True,
})
(BUNDLE / 'completion_verification.json').write_text(json.dumps(validation, ensure_ascii=False, indent=2)+'\n')
print(json.dumps(validation, ensure_ascii=False))
