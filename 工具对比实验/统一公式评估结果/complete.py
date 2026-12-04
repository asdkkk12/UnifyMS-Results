"""Reproducible NA completion, with evidence and assumption views separated."""
import copy
import importlib.util
import json
import math
from collections import Counter
from pathlib import Path


def load(path):
    return json.loads(path.read_text())


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def compute(bundle, variant='main', evidence_only=False):
    evaluator = module(bundle / 'evaluate.py', 'na_evaluator')
    evidence = load(bundle / 'supplemental_evidence.json')
    models = {p.parent.name: load(p) for p in (bundle / 'inputs').glob('*/model.json')}
    partitions = {case: [load(p) for p in sorted((bundle / 'partitions' / case).glob('*.json'))]
                  for case in models}
    audit, runs, summaries, evaluated_partitions = [], [], [], []
    for case, model in models.items():
        facts = evidence['cases'][case]
        original = copy.deepcopy(model)
        # Supported by a source extraction inventory tied to the same model hash.
        for uc in facts.get('confirmed_zero_operation_services', []):
            assert not model['use_cases'][uc]['operation_ids']
            model['use_cases'][uc]['entities'] = []
            model['use_cases'][uc]['access_issues'] = []
            audit.append({'case': case, 'object': uc, 'rule': 'confirmed_empty_extracted_service',
                          'level': 'extraction_evidence', 'source': facts['extraction_source']})
        if not evidence_only:
            # Name reconciliation is plausible and recorded, not claimed to be
            # a previously observed mapping in the saved native solution.
            if case == 'Library':
                uc = model['use_cases']['cancelReservation']
                key = 'LibraryManagementSystem::cannelReservation'
                assert key in model['operations']
                uc['operation_ids'] = [key]
                uc['entities'] = model['operations'][key]['entities']
                uc['access_issues'] = []
                audit.append({'case': case, 'object': 'cancelReservation', 'rule': 'documented_cancel_cannel_name_alias',
                              'target': key, 'level': 'name_reconciliation_assumption'})
            for op, data in model['operations'].items():
                if data['entities'] is not None:
                    continue
                candidates = facts['same_name_known_contracts'].get(op, [])
                if len(candidates) == 1:
                    data['entities'] = model['operations'][candidates[0]]['entities']
                    rule = 'same_named_contract_in_other_source_service'
                else:
                    refs = set()
                    if variant == 'missing_data_alternative':
                        for other in original['operations'].values():
                            if other['service'] == data['service'] and other['entities'] is not None:
                                refs.update(other['entities'])
                        for uc in original['use_cases'].values():
                            if uc['related_service'] == data['service']:
                                for key in uc['operation_ids']:
                                    if original['operations'][key]['entities'] is not None:
                                        refs.update(original['operations'][key]['entities'])
                    data['entities'] = sorted(refs)
                    rule = 'related_service_observed_access_proxy' if variant == 'missing_data_alternative' else 'unknown_access_closed_world_empty'
                audit.append({'case': case, 'object': op, 'rule': rule, 'entities': data['entities'],
                              'candidates': candidates, 'level': 'access_assumption'})
            for uc, data in model['use_cases'].items():
                if data['entities'] is None:
                    refs = set()
                    for op in data['operation_ids']:
                        refs.update(model['operations'][op]['entities'])
                    data['entities'] = sorted(refs)
                    data['access_issues'] = []
                    audit.append({'case': case, 'object': uc, 'rule': 'union_observed_links_unknown_links_empty',
                                  'entities': data['entities'], 'level': 'access_assumption'})

        grouped = {}
        for saved in partitions[case]:
            p = copy.deepcopy(saved)
            owners, k = p['owners'], p['service_count']
            ident = {'case': case, 'method': p['method'], 'run_id': p['run_id']}
            def note(obj, rule, owner, level, **extra):
                audit.append({**ident, 'object': obj, 'rule': rule, 'owner': owner, 'level': level, **extra})

            # Exported operations are accepted only when the source hash/seed
            # were checked while freezing the supplementary evidence.
            for op, labels in facts.get('exported_operation_owners', {}).get(p['run_id'], {}).items():
                if len(owners['operations'].get(op, [])) != 1 and len(labels) == 1:
                    owners['operations'][op] = labels
                    note(op, 'saved_req_export_unique_operation_owner', labels[0], 'export_evidence')
            if evidence_only:
                evaluated = evaluator.evaluate(model, p)
                evaluated_partitions.append({'case': case, 'partition': p})
                runs.append(evaluated)
                grouped.setdefault(p['method'], []).append(evaluated)
                continue

            p['provenance'] = {
                'original_strict_projection': copy.deepcopy(saved['provenance']),
                'file': saved['provenance']['file'], 'sha256': saved['provenance']['sha256'],
                'original_experiment_files_unchanged': True,
                'saved_partition_retained': False,
                'role': 'completed_projection_of_saved_partition_not_original_tool_output',
                'completion_variant': variant,
                'existing_unique_entity_and_uc_owners_preserved': True,
                'no_entity_hardening_or_completion': p['method'] != 'microminer',
                'ownership_rules': 'See per-object completion audit; assumptions are not claimed as observed assignments.',
            }

            def signature(i):
                tokens = (["U:" + u for u, labels in owners['use_cases'].items() if i in labels]
                          + ["E:" + e for e, labels in owners['entities'].items() if i in labels]
                          + ["S:" + s for s, labels in facts['service_owners'].get(p['method'], {}).items() if i in labels])
                return tuple(sorted(tokens))

            def choose(votes):
                return min(range(k), key=lambda i: (-votes.get(i, 0), signature(i), i))

            if p['method'] == 'microminer':
                service_owner = facts['service_owners']['microminer']
                for e in model['entities']:
                    existing = owners['entities'].get(e, [])
                    if len(existing) == 1:
                        continue
                    by_cluster = {}
                    names = {}
                    for service, score in facts['adapter_scores'][e].items():
                        for index in service_owner[service]:
                            by_cluster[index] = max(by_cluster.get(index, -math.inf), score)
                            names[index] = service
                    candidates = existing or list(by_cluster)
                    if variant == 'membership_alternative' and existing:
                        winner = min(candidates, key=lambda i: names[i])
                        rule = 'lexicographically_first_existing_fuzzy_membership'
                    else:
                        best = max(by_cluster[i] for i in candidates)
                        tied = [i for i in candidates if abs(by_cluster[i]-best) < 1e-12]
                        winner = (max if variant == 'membership_alternative' else min)(tied, key=lambda i: names[i])
                        rule = 'highest_membership_hardening' if existing else 'below_threshold_entity_top1_completion'
                    owners['entities'][e] = [winner]
                    note(e, rule, winner, 'partition_projection_assumption',
                         original_candidates=existing, candidate_scores={str(i): by_cluster[i] for i in candidates},
                         winning_service=names[winner])

            # New alias links project through the original saved UC owner for
            # native solutions; no saved UC/entity assignment is overwritten.
            if p['method'] == 'unifyms':
                for uc, data in model['use_cases'].items():
                    for op in data['operation_ids']:
                        if len(owners['operations'].get(op, [])) != 1:
                            before = owners['operations'].get(op, [])
                            candidates = sorted(set(before) | set(owners['use_cases'].get(uc, [])))
                            owners['operations'][op] = candidates
                            if len(candidates) == 1 and candidates != before:
                                note(op, 'native_uc_operation_link_projection', candidates[0],
                                     'name_reconciliation_assumption', source_uc=uc)
            else:
                for uc, data in model['use_cases'].items():
                    if len(owners['use_cases'].get(uc, [])) == 1:
                        continue
                    votes = Counter(i for op in data['operation_ids'] for i in owners['operations'].get(op, []))
                    if votes:
                        winner = choose(votes)
                        rule = 'operation_ownership_projection'
                    else:
                        if variant == 'missing_data_alternative':
                            votes = Counter(i for values in owners['entities'].values() for i in values)
                            rule = 'missing_uc_largest_entity_cluster_fallback'
                        else:
                            votes = Counter(i for values in owners['operations'].values() for i in values)
                            rule = 'missing_uc_largest_operation_cluster_fallback'
                        winner = choose(votes)
                    owners['use_cases'][uc] = [winner]
                    note(uc, rule, winner, 'ownership_assumption', votes=dict(votes))
            for op, data in model['operations'].items():
                if len(owners['operations'].get(op, [])) == 1:
                    continue
                explicit = owners['operations'].get(op, [])
                votes = Counter(i for e in data['entities'] for i in owners['entities'].get(e, []))
                rule = 'accessed_entity_owner_projection'
                if not votes:
                    for uc, info in model['use_cases'].items():
                        if uc.casefold() == data['service'].casefold():
                            votes.update(owners['use_cases'].get(uc, []))
                    rule = 'same_named_source_service_uc_projection'
                if not votes:
                    votes = Counter(i for other, meta in model['operations'].items()
                                    if meta['service'] == data['service'] and other != op
                                    for i in owners['operations'].get(other, []) if len(owners['operations'].get(other, [])) == 1)
                    rule = 'source_service_observed_operation_vote'
                if not votes:
                    votes = Counter(i for values in owners['use_cases'].values() for i in values)
                    rule = 'unmapped_operation_largest_uc_cluster_fallback'
                winner = choose(votes)
                owners['operations'][op] = [winner]
                note(op, rule, winner, 'ownership_assumption', original_candidates=explicit, votes=dict(votes))
            evaluated = evaluator.evaluate(model, p)
            evaluated_partitions.append({'case': case, 'partition': p})
            assert all(value['value'] is not None for value in evaluated['metrics'].values())
            runs.append(evaluated)
            grouped.setdefault(p['method'], []).append(evaluated)
        for method in ['microminer', 'monoembed', 'servicecutter', 'unifyms']:
            summaries.append(evaluator.summarize(grouped[method]))
    return {'view': 'evidence_supported' if evidence_only else variant,
            'scope': 'model_evaluation_with_explicit_completion_not_complete_system_measurement',
            'summary': summaries, 'runs': runs, 'audit': audit,
            'evaluation_models': models, 'evaluation_partitions': evaluated_partitions,
            'ED': None, 'ED_reason': 'No formal composite ranking from assumption-dependent completion.'}


def main(bundle):
    strict = load(bundle / 'results.json')
    supported = compute(bundle, evidence_only=True)
    completed = compute(bundle)
    alternative_a = compute(bundle, 'membership_alternative')
    alternative_b = compute(bundle, 'missing_data_alternative')
    key = lambda row: (row['case'], row['method'])
    original = {key(r): r for r in strict['summary']}
    recovered = {key(r): r for r in supported['summary']}
    alternatives = [{key(r): r for r in view['summary']} for view in [alternative_a, alternative_b]]
    counts = Counter()
    cells = []
    for row in completed['summary']:
        for metric, value in row['metrics'].items():
            old = original[key(row)]['metrics'][metric]['mean']
            evidence = recovered[key(row)]['metrics'][metric]['mean']
            if old is not None:
                assert abs(old-value['mean']) < 1e-12, (key(row), metric, old, value['mean'])
                level = 'original_frozen_model_computable'
            elif evidence is not None:
                assert abs(evidence-value['mean']) < 1e-12
                level = 'supplementary_extraction_or_export_evidence'
            else:
                level = 'assumption_dependent'
            value['evidence_level'] = level
            counts[level] += 1
            sensitivity = [value['mean']] + [a[key(row)]['metrics'][metric]['mean'] for a in alternatives]
            cells.append({'case': row['case'], 'method': row['method'], 'metric': metric,
                          'strict_value': old, 'evidence_supported_value': evidence,
                          'completed_value': value['mean'], 'evidence_level': level,
                          'scenario_values': dict(zip(['main', 'membership_alternative', 'missing_data_alternative'], sensitivity)),
                          'scenario_min': min(sensitivity), 'scenario_max': max(sensitivity),
                          'scenario_range_is_not_a_confidence_interval': True})
    assert sum(counts.values()) == 160 and counts['original_frozen_model_computable'] == 96
    dump(bundle / 'evidence_supported_results.json', supported)
    dump(bundle / 'completed_results.json', completed)
    dump(bundle / 'completion_sensitivity.json', {'cells': cells,
        'scenario_definitions': {'main': 'Top-1 fuzzy hardening; unknown bodies empty; missing UC ownership largest operation cluster.',
          'membership_alternative': 'Choose first existing fuzzy member by source Service name; reverse lexical tie for unassigned top scores.',
          'missing_data_alternative': 'Use related-service observed access proxy for missing bodies; missing UC ownership largest entity cluster.'},
        'no_ranking_based_policy_selection': True})
    dump(bundle / 'completion_summary.json', {'counts': dict(counts), 'NA_before': 64, 'NA_after': 0,
                                             'rows': completed['summary']})
    lines = ['NA 补算结果（证据与假设分级）', '',
             '原严格评估及所有原始实验值不变。results.json 仍为严格版，completed_results.json 是本次补算版。',
             '160 个汇总指标项均得到数值：96 项沿用原可计算结果，' + str(counts['supplementary_extraction_or_export_evidence']) + ' 项由补充提取/导出证据支持，' + str(counts['assumption_dependent']) + ' 项依赖明确假设。',
             '假设依赖值不等于恢复出的真实测量值，不用于宣称正式完整系统优劣。未生成正式综合 ED 排名。', '',
             '标记：O=原冻结模型可计算；R=补充证据支持；A=假设依赖。',
             '案例 | 方法 | IFN↓ | CHD↑ | Instability↑ | UCM↑ | CMQ↑']
    for row in completed['summary']:
        values = []
        for metric in ['IFN', 'CHD', 'Instability', 'UCM', 'CMQ']:
            v = row['metrics'][metric]
            tag = {'original_frozen_model_computable': 'O', 'supplementary_extraction_or_export_evidence': 'R', 'assumption_dependent': 'A'}[v['evidence_level']]
            values.append(format(v['mean'], '.6f') + '[' + tag + ']')
        label = 'microminer[硬划分补算]' if row['method'] == 'microminer' else row['method']
        lines.append(' | '.join([row['case'], label] + values))
    changed = [x for x in cells if x['evidence_level'] == 'assumption_dependent' and x['scenario_max']-x['scenario_min'] > 1e-12]
    lines += ['', '补算规则：',
              '1. Spring 七个零操作服务：以相同模型哈希的 extraction.json 清单为证，按提取模型的空访问集合处理。',
              '2. Library：显式记录 cancelReservation -> cannelReservation 别名；三个缺 Contract 的系统层操作借用另一个源 Service 中唯一同名 Contract 的访问集合。这些是名称/契约代理假设。',
              '3. MicroMiner：原重叠实体按最高隶属分数变为唯一归属；阈值以下未分配实体按重演原适配器的最高分补入。平局按源 Service 名称排序，不按得分排名调参。',
              '4. 缺失操作体：主补算把未知访问设为空；这不证明真实系统没有访问。另一情景改用相关服务已观察访问的代理集合。',
              '5. 缺失用例归属：先用可观察操作归属；无证据时以操作数最多的簇作为明确回退。另一情景改用实体数最多的簇。',
              '6. UnifyMS 未导出的操作归属：优先保存的导出/UC关联，其后为实体所有者、同名 Service-UC、同源 Service 操作投票、最后最大 UC 簇。后四种均标为投影假设。',
              '7. 保留保存的服务数、已有唯一实体/用例归属；不重跑搜索、不调用模型 API、不改变既有可计算的96个汇总值。', '',
              '敏感性检验：' + str(len(changed)) + ' 个假设依赖汇总值在两个替代情景下发生变化。具体情景、取值与范围见 completion_sensitivity.json；范围不是统计置信区间。',
              '完整分级结果见 completed_results.json，逐条补齐事件在其 audit 中；证据支持结果单列 evidence_supported_results.json。']
    (bundle / 'NA补算结果.txt').write_text('\n'.join(lines) + '\n')
    print(json.dumps({'counts': dict(counts), 'NA_after': 0, 'sensitivity_changed_cells': len(changed)}, ensure_ascii=False))


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--bundle', type=Path, default=Path(__file__).resolve().parent)
    main(parser.parse_args().bundle)
