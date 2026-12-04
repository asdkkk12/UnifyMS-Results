import re
from pathlib import Path
from collections import defaultdict

def code(line: str) -> str:
    line = line.split('//', 1)[0].strip()
    return re.sub('^\\s*(?:@\\w+(?:\\s*\\(\\s*"(?:[^"\\\\]|\\\\.)*"\\s*\\))?\\s*)+', '', line).strip()

def block(lines: list[str], start: int) -> tuple[int, list[str]]:
    depth = 0
    body = []
    for i in range(start, len(lines)):
        s = code(lines[i])
        depth += s.count('{') - s.count('}')
        if i > start:
            body.append(lines[i])
        if i > start and depth == 0:
            return (i, body[:-1])
    return (len(lines) - 1, body)

def parse_model(model_path: Path):
    lines = model_path.read_text(encoding='utf-8', errors='replace').splitlines()
    services = {}
    entities = {}
    contracts = {}
    actors = defaultdict(set)
    actor_parents = {}
    use_cases = []
    for line in lines:
        m = re.match('\\s*UC::([A-Za-z_]\\w*)\\b', code(line))
        if m:
            use_cases.append(m.group(1))
    i = 0
    while i < len(lines):
        s = code(lines[i])
        m = re.match('Service\\s+([A-Za-z_]\\w*)\\s*\\{', s)
        if m:
            (end, body) = block(lines, i)
            ops = []
            in_ops = False
            for raw in body:
                x = code(raw)
                if x == '[Operation]':
                    in_ops = True
                elif in_ops:
                    q = re.match('([A-Za-z_]\\w*)\\s*\\(([^)]*)\\)', x)
                    if q:
                        ops.append(q.group(1))
            services[m.group(1)] = ops
            i = end + 1
            continue
        m = re.match('Entity\\s+([A-Za-z_]\\w*)(?:\\s+extends\\s+([A-Za-z_]\\w*))?\\s*\\{', s)
        if m:
            (end, body) = block(lines, i)
            fields = set()
            refs = set()
            if m.group(2):
                refs.add(m.group(2))
            for raw in body:
                x = code(raw)
                q = re.match('([A-Za-z_]\\w*)\\s*:\\s*([A-Za-z_]\\w*)', x)
                if q:
                    fields.update([q.group(1).lower(), q.group(2).lower()])
                    refs.add(q.group(2))
                q = re.search(':\\s*([A-Z][A-Za-z0-9_]*)\\s+(?:\\*\\s*)?!?\\s*Association', x)
                if q:
                    refs.add(q.group(1))
            entities[m.group(1)] = {'features': fields, 'refs': refs, 'parent': m.group(2)}
            i = end + 1
            continue
        m = re.match('Contract\\s+([A-Za-z_]\\w*)::([A-Za-z_]\\w*)\\s*\\(([^)]*)\\)', s)
        if m:
            (end, body) = block(lines, i)
            body_text = '\n'.join((code(x) for x in body))
            contracts[m.group(1), m.group(2)] = body_text
            i = end + 1
            continue
        m = re.match('Actor\\s+([A-Za-z_]\\w*)(?:\\s+extends\\s+([A-Za-z_]\\w*))?\\s*(?:\\([^)]*\\))?\\s*\\{', s)
        if m:
            actors[m.group(1)]
            if m.group(2):
                actor_parents[m.group(1)] = m.group(2)
            (end, body) = block(lines, i)
            for raw in body:
                x = code(raw)
                q = re.match('([A-Za-z_]\\w*)\\s*$', x)
                if q:
                    actors[m.group(1)].add(q.group(1))
                else:
                    for uc in use_cases:
                        if re.search('\\b' + re.escape(uc) + '\\b', x):
                            actors[m.group(1)].add(uc)
            i = end + 1
            continue
        i += 1
    for data in entities.values():
        data['refs'].intersection_update(entities)
    for _ in range(len(actor_parents)):
        for (actor, parent) in actor_parents.items():
            actors[actor].update(actors.get(parent, set()))
    return (services, entities, contracts, actors, use_cases)
