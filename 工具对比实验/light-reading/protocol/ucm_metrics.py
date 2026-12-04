"""Partition-sensitive UCM; unresolved source information is never guessed."""
import math
import re
from itertools import combinations

VERSION = "partition-aware-ucm-v1"
DEFINITION = ("mean(0.2 CorrA + 0.3 CorrF + 0.5 CorrE within services) - "
              "mean(0.2 CorrA + 0.3 CorrF + 0.5 CorrE across services); "
              "distinct unordered pairs; empty pair-set mean=0")


def pair_score(a, b, entity_sets, actors, relations):
    ea, eb = entity_sets[a], entity_sets[b]
    domain = len(ea & eb) / math.sqrt(len(ea) * len(eb)) if ea and eb else 0.0
    return (0.2 * bool(actors[a] & actors[b])
            + 0.3 * (frozenset((a, b)) in relations) + 0.5 * domain)


def aggregate(use_cases, owners, entity_sets, actors, relations):
    inside, outside = [], []
    for a, b in combinations(use_cases, 2):
        score = pair_score(a, b, entity_sets, actors, relations)
        (inside if owners[a] == owners[b] else outside).append(score)
    intra = sum(inside) / len(inside) if inside else 0.0
    inter = sum(outside) / len(outside) if outside else 0.0
    return {"value": intra - inter, "intra_mean": intra, "inter_mean": inter,
            "intra_pair_count": len(inside), "inter_pair_count": len(outside)}


def compute_ucm(model_path, services, contracts, actors, op_info, decomposition):
    text = model_path.read_text(encoding="utf-8", errors="replace")
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    lines = [line.split("//", 1)[0].strip() for line in text.splitlines()]
    declarations = {}
    for line in lines:
        match = re.match(r"UC::([A-Za-z_]\w*)\b", line)
        if match:
            declarations[match[1]] = line
    ucs = list(declarations)
    service_owners, op_owners, explicit_owners = {}, {}, {}
    for index, cluster in enumerate(decomposition["clusters"]):
        for member in cluster["members"]:
            if ".service." in member:
                service_owners.setdefault(member.rsplit(".", 1)[-1], set()).add(index)
        for op in cluster.get("operations", []):
            op_owners.setdefault(op, set()).add(index)
        for uc in cluster.get("use_cases", []):
            explicit_owners.setdefault(uc, set()).add(index)
    for uc, index in decomposition.get("use_case_owners", {}).items():
        if type(index) is not int or not 0 <= index < len(decomposition["clusters"]):
            raise ValueError("Invalid explicit use-case owner: " + uc)
        explicit_owners.setdefault(uc, set()).add(index)

    # Only explicit include/extend declarations count. OCL includes/excludes
    # and Entity/Actor inheritance are not use-case scenario relationships.
    relations, unknown_relations = set(), []
    for uc, line in declarations.items():
        for kind, target in re.findall(
                r"\b(include|extend)s?\s*\(\s*(?:UC::)?([A-Za-z_]\w*)\s*\)",
                line, re.I):
            if target in declarations:
                if target != uc:
                    relations.add(frozenset((uc, target)))
            else:
                unknown_relations.append({"source": uc, "target": target})
    for line in lines:
        if (line.startswith("UC::") or re.match(r"(?:include|extend)\b", line, re.I)) and re.search(r"\b(?:include|extend)s?\b", line, re.I):
            if not (line.startswith("UC::") and re.search(
                    r"\b(?:include|extend)s?\s*\(\s*(?:UC::)?\w+\s*\)", line, re.I)):
                unknown_relations.append({"unsupported_declaration": line})

    owners, entity_sets, bindings, issues = {}, {}, {}, {}
    for uc, line in declarations.items():
        errors = []
        explicit = re.search(r"\brelatedService\(\s*(\w+)\s*\)", line)
        rule = "same_name_operation"
        if explicit:
            candidates = {explicit[1]}
            rule = "explicit_relatedService"
        elif uc in services:
            candidates = {uc}
            rule = "same_name_service"
        else:
            candidates = ({s for s, ops in services.items() if uc in ops}
                          | {s for s, op in contracts if op == uc})
            if not candidates:
                candidates = {s for s in services if s.casefold() == uc.casefold()}
                rule = "unique_case_insensitive_service_name"
        if len(candidates) != 1:
            errors.append("missing_source_binding" if not candidates else "ambiguous_source_binding")
            operations = []
            source = None
        else:
            source = next(iter(candidates))
            if source not in services:
                errors.append("source_service_not_declared")
            # Matching operations define the UC directly; a service-level UC
            # is the union of that source service's declared operations.
            if (source, uc) in contracts or uc in services.get(source, []):
                operations = [(source, uc)]
            else:
                operations = [(source, op) for op in services.get(source, [])]
                if not operations:
                    errors.append("unknown_service_level_entity_access")
            missing = [s + "::" + op for s, op in operations if (s, op) not in op_info]
            if missing:
                errors.append({"missing_operation_access": missing})

        possible = set()
        if uc in explicit_owners:
            possible = explicit_owners[uc]
            ownership_rule = "explicit_saved_use_case_owner"
        elif source is not None:
            ownership_rule = "project_source_operations_or_service"
            authoritative_ops = bool(operations) and any(
                (s + "::" + op) in op_owners for s, op in operations)
            if authoritative_ops:
                for s, op in operations:
                    membership = op_owners.get(s + "::" + op, set())
                    if not membership:
                        errors.append("missing_operation_owner:" + s + "::" + op)
                    possible.update(membership)
            else:
                possible = service_owners.get(source, set())
        else:
            ownership_rule = "unresolved"
        if len(possible) != 1:
            errors.append("missing_uc_owner" if not possible else "ambiguous_uc_owner")
        if not errors:
            owners[uc] = next(iter(possible))
            entity_sets[uc] = set().union(*(op_info[op]["entities"] for op in operations))
        else:
            issues[uc] = errors
        bindings[uc] = {"source_services": sorted(candidates), "source_rule": rule,
                        "ownership_rule": ownership_rule, "candidate_clusters": sorted(possible),
                        "operations": [s + "::" + op for s, op in operations]}

    actor_sets = {uc: {a for a, values in actors.items() if uc in values} for uc in ucs}
    details = {
        "version": VERSION, "definition": DEFINITION,
        "status": "complete_model_projection" if not issues and not unknown_relations else "not_computable",
        "use_case_count": len(ucs), "resolved_use_case_count": len(owners),
        "source_binding_policy": "explicit relatedService > exact service > exact operation > unique case-insensitive service; no fuzzy or largest-cluster fallback",
        "entity_access_policy": "same-name Contract, or union of declared operations for a service-level UC; missing Contract is unknown",
        "actors": {uc: sorted(v) for uc, v in actor_sets.items()},
        "scenario_relations": sorted(sorted(pair) for pair in relations),
        "unsupported_or_unknown_relations": unknown_relations,
        "bindings": bindings, "issues": issues, "owners": owners,
        "entity_access": {uc: sorted(values) for uc, values in entity_sets.items()},
        "pair_count": len(ucs) * (len(ucs) - 1) // 2,
        "intra_mean": None, "inter_mean": None,
        "intra_pair_count": None, "inter_pair_count": None, "value": None,
    }
    if not issues and not unknown_relations:
        details.update(aggregate(ucs, owners, entity_sets, actor_sets, relations))
    return details
