#!/usr/bin/env python3
"""Collect ten threshold-passing Full runs, retaining all attempts and frozen ED bounds."""
import argparse
import concurrent.futures
import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import random
import shutil
import statistics
import subprocess

ROOT = Path(__file__).resolve().parents[1]
TARGET = Path('/Users/yuanyaowu/Desktop/实验室材料/UnifyMS实验结果/四层模型消融实验')
NAMES = ['IFN', 'CHD', 'CMQ', 'Instability', 'UCM']


def read(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def implementation_hash():
    value = hashlib.sha256()
    for path in sorted((ROOT / 'src/main/java').rglob('*.java'), key=lambda p: str(p.relative_to(ROOT / 'src/main/java'))):
        value.update(str(path.relative_to(ROOT / 'src/main/java')).encode() + b'\0' + path.read_bytes() + b'\0')
    return value.hexdigest()


def ed(metrics, bounds):
    values = dict(zip(NAMES, metrics))
    terms = []
    for key in ['IFN', 'CHD', 'Instability', 'UCM', 'CMQ']:
        lo, hi = bounds[key]['min'], bounds[key]['max']
        z = 0 if hi == lo else (values[key] - lo) / (hi - lo)
        terms.append(0 if hi == lo else (z if key == 'IFN' else 1 - z) ** 2)
    return math.sqrt(sum(terms))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--case-directory', default='COCOME')
    parser.add_argument('--input', type=Path, default=ROOT / 'cocome.remodel')
    parser.add_argument('--threshold', type=float, default=0.871632)
    parser.add_argument('--max-attempts', type=int, default=500)
    parser.add_argument('--workers', type=int, default=3)
    args = parser.parse_args()
    if not 1 <= args.workers <= 5 or args.max_attempts < 10:
        parser.error('Invalid workers or attempt cap')
    import re
    if not re.fullmatch(r'[A-Za-z0-9_-]+', args.case_directory) or not math.isfinite(args.threshold) or args.threshold<=0:
        parser.error('Invalid case or threshold')
    out = args.output.resolve()
    if out.exists() and any(out.iterdir()):
        parser.error('Fresh output directory required')
    out.mkdir(parents=True, exist_ok=True)
    shared = out / 'shared'
    shared.mkdir()
    case_root=TARGET / args.case_directory
    original = read(case_root / 'report/results.json')
    calibration = read(case_root / 'full/calibration/normalization.json')
    n=calibration['config']['populationSize'];g=calibration['config']['generations']
    if calibration['config']['crossoverProbability']!=.7 or calibration['config']['crossP']!=.5:
        raise RuntimeError('Trial CLI only supports the original 0.7/0.5 probabilities')
    if implementation_hash() != calibration['implementationHash']:
        raise RuntimeError('Implementation differs from original Full calibration')
    if digest(args.input) != original['inputSha256']:
        raise RuntimeError('Input differs from original experiment')
    for row in original['rows']:
        calculated = ed([row[k] for k in NAMES], original['edBounds'])
        if abs(calculated - row['ED']) > 1e-12:
            raise RuntimeError('ED formula does not reproduce original result')
    snapshot=shared / args.input.name
    shutil.copy2(args.input, snapshot)
    shutil.copy2(case_root / 'full/calibration/normalization.json', shared / 'normalization.json')
    shutil.copy2(case_root / 'report/results.json', shared / 'original-ablation-results.json')
    shutil.copy2(Path(__file__), shared / Path(__file__).name)
    excluded = {11} | {r['seed'] for r in original['rows']}
    seeds = []
    generator = random.SystemRandom()
    while len(seeds) < args.max_attempts:
        candidate = generator.randrange(1000, 2**31)
        if candidate not in excluded:
            excluded.add(candidate)
            seeds.append(candidate)
    manifest = dict(protocol='full-threshold-feasible-exploration-v2',caseDirectory=args.case_directory,
                    inputName=args.input.name,inputSource=str(args.input.resolve()),threshold=args.threshold,
                    requiredPassingRuns=10, maxAttempts=args.max_attempts, candidateSeeds=seeds,
                    seedGeneration='SystemRandom, distinct, sampled before any trial outcome; prior formal/calibration seeds excluded',
                    selectionRule='first ten candidates below the threshold and satisfying original forced groups in predeclared seed-list order',
                    boundsPolicy='frozen original case 50-run min/max, no clipping, no recomputation',
                    edBounds=original['edBounds'], inputSha256=original['inputSha256'],
                    implementationHash=implementation_hash(), config=calibration['config'],
                    startedAt=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),
                    interpretation='Outcome-conditioned exploratory sample, not an unbiased ten-seed ablation baseline')
    write(out / 'manifest.json', manifest)
    write(out / 'candidate-seeds.json', seeds)
    status = dict(status='running', attempts=[], selected=[])
    write(out / 'status.json', status)
    cp = str(ROOT / 'target/classes') + os.pathsep + (ROOT / 'target/tuning-classpath.txt').read_text().strip()

    def trial(index):
        seed = seeds[index]
        directory = out / 'attempts' / f'{index+1:04d}-seed-{seed}'
        directory.mkdir(parents=True)
        command = ['java', '-Xmx512m', '-cp', cp, 'tuning.InputLayerAblationCli', str(snapshot),
                   'full', str(seed), str(n), str(g), str(shared / 'normalization.json'), str(directory), 'false']
        with (directory / 'worker.log').open('w') as log:
            process = subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        if process.returncode:
            raise RuntimeError(f'Attempt {index+1} failed; see {directory / "worker.log"}')
        run = read(directory / 'run.json')
        distance = ed(run['representative']['metrics'], manifest['edBounds'])
        if not math.isfinite(distance):
            raise RuntimeError('Non-finite ED')
        row = dict(attempt=index+1, seed=seed, ED=distance, thresholdPassed=distance < manifest['threshold'],
                   MS_Num=run['representative']['serviceCount'], run=str((directory / 'run.json').relative_to(out)),
                   originalForcedGroupsValid=run['originalForcedGroupsValid'])
        row.update(zip(NAMES, run['representative']['metrics']))
        row['eligible']=row['thresholdPassed'] and row['originalForcedGroupsValid']
        write(directory / 'threshold-evaluation.json', row)
        return row

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
            for start in range(0, len(seeds), args.workers):
                batch = list(pool.map(trial, range(start, min(start + args.workers, len(seeds)))))
                status['attempts'].extend(batch)
                passing = [row for row in status['attempts'] if row['eligible']]
                status['selected'] = passing[:10]
                write(out / 'status.json', status)
                print(f'ATTEMPTS {len(status["attempts"])} PASS {len(passing)} SELECTED {len(status["selected"])}', flush=True)
                if len(status['selected']) == 10:
                    break
        if len(status['selected']) != 10:
            raise RuntimeError('Attempt cap reached without ten passing runs; all attempts retained')
        if implementation_hash() != manifest['implementationHash'] or digest(args.input) != manifest['inputSha256']:
            raise RuntimeError('Implementation or input changed')
        stats = {key: dict(mean=statistics.mean(row[key] for row in status['selected']),
                           sampleStd=statistics.stdev(row[key] for row in status['selected']))
                 for key in ['MS_Num'] + NAMES + ['ED']}
        write(out / 'selected-results.json', dict(selected=status['selected'], statistics=stats,
              attempts=len(status['attempts']), passingAttempts=sum(row['eligible'] for row in status['attempts']),
              thresholdPassingAttempts=sum(row['thresholdPassed'] for row in status['attempts']),
              threshold=manifest['threshold'], edBounds=manifest['edBounds'], selectionConditioned=True))
        status['status'] = 'complete'
        write(out / 'status.json', status)
        print('COMPLETE', out, flush=True)
    except BaseException as error:
        status['status'] = 'failed'
        status['error'] = str(error)
        write(out / 'status.json', status)
        raise


if __name__ == '__main__':
    main()
