"""Golden tests, independent arithmetic and invariance on every frozen run."""
import argparse
import copy
import hashlib
import importlib.util
import json
import math
from pathlib import Path


def verify(bundle):
    spec = importlib.util.spec_from_file_location('frozen_evaluator', bundle / 'evaluate.py')
    evaluator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(evaluator)
    model = {
        'case': 'golden', 'generation_inputs_identical': True,
        'entities': {'X': {'attributes': ['id'], 'references': []},
                     'Y': {'attributes': ['id'], 'references': []}},
        'use_cases': {'a': {'actors': ['User'], 'entities': ['X']},
                      'b': {'actors': ['User'], 'entities': ['X']},
                      'c': {'actors': ['Other'], 'entities': ['Y']}},
        'operations': {'S::a': {'entities': ['X']}, 'S::b': {'entities': ['X']},
                       'T::c': {'entities': ['Y']}},
        'scenario_relations': [['a', 'b']], 'unsupported_scenario_relations': [],
    }
    partition = {
        'method': 'golden', 'run_id': 'golden', 'service_count': 2, 'provenance': {},
        'owners': {'entities': {'X': [0], 'Y': [1]},
                   'use_cases': {'a': [0], 'b': [0], 'c': [1]},
                   'operations': {'S::a': [0], 'S::b': [0], 'T::c': [1]}},
    }
    golden = evaluator.evaluate(model, partition)
    for key, expected in {'IFN': 0, 'CHD': 0.25, 'Instability': 1, 'UCM': 1, 'CMQ': -1}.items():
        assert abs(golden['metrics'][key]['value'] - expected) < 1e-12, key
    changed = copy.deepcopy(partition)
    changed['owners']['use_cases']['b'] = [1]
    changed['owners']['operations']['S::b'] = [1]
    other = evaluator.evaluate(model, changed)
    for key, expected in {'IFN': 1, 'CHD': 0, 'Instability': 0.5, 'UCM': -0.5, 'CMQ': -1}.items():
        assert abs(other['metrics'][key]['value'] - expected) < 1e-12, key
    overlap = copy.deepcopy(partition)
    overlap['owners']['entities']['X'] = [0, 1]
    result = evaluator.evaluate(model, overlap)
    assert all(result['metrics'][key]['value'] is None for key in ['IFN', 'Instability', 'CMQ'])
    assert all(result['metrics'][key]['value'] is not None for key in ['CHD', 'UCM'])
    unknown = copy.deepcopy(model)
    unknown['operations']['S::a']['entities'] = None
    result = evaluator.evaluate(unknown, partition)
    assert result['metrics']['CHD']['value'] is None
    assert result['metrics']['CMQ']['value'] == -1
    unmapped = copy.deepcopy(partition)
    unmapped['owners']['operations']['S::a'] = []
    assert evaluator.evaluate(model, unmapped)['metrics']['CHD']['value'] is None
    one_missing = [golden, copy.deepcopy(golden)]
    one_missing[1]['metrics']['CHD']['value'] = None
    assert evaluator.summarize(one_missing)['metrics']['CHD']['mean'] is None

    def independent_pairs(names, owner, score):
        same_sum = diff_sum = 0.0
        ns = nd = 0
        for a in names:
            for b in names:
                if a == b:
                    continue
                if owner[a] == owner[b]:
                    same_sum += score(a, b)
                    ns += 1
                else:
                    diff_sum += score(a, b)
                    nd += 1
        return (same_sum/ns if ns else 0) - (diff_sum/nd if nd else 0)

    saved = json.loads((bundle / 'results.json').read_text())
    run_index = {(r['case'], r['method'], r['run_id']): r for r in saved['runs']}
    checked, numeric = 0, 0
    for file in sorted((bundle / 'inputs').glob('*/model.json')):
        m = json.loads(file.read_text())
        for part_file in sorted((bundle / 'partitions' / m['case']).glob('*.json')):
            p = json.loads(part_file.read_text())
            expected = run_index[(m['case'], p['method'], p['run_id'])]
            actual = evaluator.evaluate(m, p)
            assert actual == expected
            reverse = copy.deepcopy(p)
            for mapping in reverse['owners'].values():
                for name, labels in mapping.items():
                    mapping[name] = [p['service_count'] - 1 - label for label in labels]
            reversed_result = evaluator.evaluate(m, reverse)
            for key in evaluator.KEYS:
                a, b = actual['metrics'][key]['value'], reversed_result['metrics'][key]['value']
                assert (a is None and b is None) or abs(a-b) < 1e-12
                numeric += a is not None
            eo = {e: values[0] for e, values in p['owners']['entities'].items() if len(values) == 1}
            uo = {u: values[0] for u, values in p['owners']['use_cases'].items() if len(values) == 1}
            oo = {o: values[0] for o, values in p['owners']['operations'].items() if len(values) == 1}
            if actual['metrics']['CMQ']['value'] is not None:
                attrs = {e: set(d['attributes']) for e, d in m['entities'].items()}
                def sim(a, b):
                    union = attrs[a] | attrs[b]
                    return len(attrs[a] & attrs[b])/len(union) if union else 0
                independent = independent_pairs(m['entities'], eo, sim)
                assert abs(independent-actual['metrics']['CMQ']['value']) < 1e-12
            if actual['metrics']['UCM']['value'] is not None:
                ucs = m['use_cases']
                relations = {frozenset(pair) for pair in m['scenario_relations']}
                def sim(a, b):
                    ea, eb = set(ucs[a]['entities']), set(ucs[b]['entities'])
                    return (0.2*bool(set(ucs[a]['actors']) & set(ucs[b]['actors']))
                            + 0.3*(frozenset((a,b)) in relations)
                            + (0.5*len(ea&eb)/math.sqrt(len(ea)*len(eb)) if ea and eb else 0))
                independent = independent_pairs(ucs, uo, sim)
                assert abs(independent-actual['metrics']['UCM']['value']) < 1e-12
            if actual['metrics']['CHD']['value'] is not None:
                values = []
                for i in range(p['service_count']):
                    ops = [o for o in m['operations'] if oo[o] == i]
                    numerator = 0
                    for a in ops:
                        for b in ops:
                            if a != b:
                                ea, eb = set(m['operations'][a]['entities']), set(m['operations'][b]['entities'])
                                numerator += len(ea&eb)/len(ea|eb) if ea|eb else 0
                    values.append(numerator/(len(ops)**2) if ops else 0)
                assert abs(sum(values)/len(values)-actual['metrics']['CHD']['value']) < 1e-12
            for key in ['IFN', 'Instability']:
                if actual['metrics'][key]['value'] is not None:
                    services = actual['metrics'][key]['details']['services']
                    value = (sum(len(s['required'])+len(s['provided']) for s in services)/len(services)
                             if key == 'IFN' else sum(len(s['provided'])/(len(s['required'])+len(s['provided']))
                             if s['provided'] or s['required'] else 1 for s in services)/len(services))
                    assert abs(value-actual['metrics'][key]['value']) < 1e-12
            checked += 1
    manifest = json.loads((bundle / 'source_manifest.json').read_text())
    verified = 0
    for group in ['source_sha256', 'original_metric_files_sha256']:
        for name, wanted in manifest[group].items():
            assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == wanted, name
            verified += 1
    assert checked == 104 and len(saved['summary']) == 32
    assert all(c['ED'] is None for c in saved['comparisons'])
    verification = {'golden_test_groups_passed': 6, 'saved_partitions_replayed': checked,
                    'numerical_metric_values_independently_checked': numeric,
                    'cluster_relabeling_invariance_checked': checked,
                    'source_and_original_result_hash_checks': verified,
                    'original_metric_files_verified_unchanged': len(manifest['original_metric_files_sha256']),
                    'missing_metrics_not_imputed': True, 'incomplete_ED_not_ranked': True}
    (bundle / 'verification.json').write_text(json.dumps(verification, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(verification, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--bundle', type=Path, default=Path(__file__).resolve().parent)
    verify(parser.parse_args().bundle)
