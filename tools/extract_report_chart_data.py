"""Read the recorded experiment files and write the values the report charts plot.

Nothing is fitted, refitted or modified: every value is read or recomputed from
retained artifacts (class counts, binned reliability, per-fold scores). The
receipt records the SHA-256 of every input so each chart can be traced.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / 'code/artifacts/scientific_runs/alpaca_revision_conservative_20261012_run01/recovery01'
TEMPERATURE = ROOT / 'code/artifacts/scientific_runs/temperature_calibration_20261013_run01'
CLASSES = ('Buy', 'Hold', 'Sell')
INPUTS = {
    'harness_results': RUN / 'harness_alpaca/results_alpaca.json',
    'frozen_records': RUN / 'engine_frozen_alpaca/decision_records.json',
    'frozen_trace': RUN / 'engine_frozen_alpaca/scientific_trace.json',
    'refit_trace': RUN / 'engine_refit_alpaca/scientific_trace.json',
    'temperature_summary': TEMPERATURE / 'summary.json',
    'temperature_frozen_records': TEMPERATURE / 'frozen/decision_records.json',
    'temperature_refit_records': TEMPERATURE / 'refit/decision_records.json',
    'social_review': ROOT / 'evidence/social_study_review_20261013.json',
}


def load(name):
    return json.loads(INPUTS[name].read_text(encoding='utf-8'))


def reliability(rows, truth, bins=8):
    """Same binning as engine.save_reliability_curve: one-vs-rest, classes stacked,
    eight equal-width bins, empty bins dropped."""
    points = [(row[c], 1.0 if label == CLASSES[c] else 0.0)
              for c in range(3) for row, label in zip(rows, truth)]
    result = []
    for b in range(bins):
        low, high = b / bins, (b + 1) / bins
        members = [(p, y) for p, y in points
                   if (low < p <= high) or (b == 0 and p <= high)]
        if members:
            result.append({'bin': [low, high], 'mean_predicted': sum(p for p, _ in members) / len(members),
                           'observed_frequency': sum(y for _, y in members) / len(members),
                           'points': len(members)})
    return result


def counts(labels):
    found = Counter(labels)
    return {name: found.get(name, 0) for name in CLASSES}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.parent != ROOT / 'evidence' or output.exists():
        raise ValueError('Write a new receipt directly under evidence/')
    harness = load('harness_results')
    arms = [{key: row[key] for key in ('arm', 'horizon_days', 'macro_f1', 'chance', 'lift', 'ci_lo', 'ci_hi', 'verdict')}
            for row in harness['results']]
    clean = next(row for row in harness['results'] if row['arm'] == 'A_CLEAN' and row['horizon_days'] == 5)
    metrics = load('frozen_records')['provenance']['metrics']
    if [round(x, 12) for x in metrics['cv_macro_f1_per_fold']] != [round(x, 12) for x in clean['per_fold_f1']]:
        raise ValueError('Engine CV folds and the clean harness arm disagree')
    folds = {'xgboost': metrics['cv_macro_f1_per_fold'], 'linear': metrics['baseline_cv_macro_f1_per_fold'],
             'stratified_random': clean['per_fold_baseline'],
             'means': {'xgboost': metrics['cv_macro_f1_mean'], 'linear': metrics['baseline_cv_macro_f1_mean'],
                       'stratified_random': clean['chance']},
             'fold_sd': {'xgboost': metrics['cv_macro_f1_sd'], 'linear': metrics['baseline_cv_macro_f1_sd']}}
    distributions, curves = {}, {}
    summary = load('temperature_summary')
    for mode in ('frozen', 'refit'):
        trace = load(mode + '_trace')
        evaluation = trace['evaluation']
        truth, dates = evaluation['truth'], evaluation['dates']
        raw, isotonic = evaluation['raw_probabilities'], trace['calibrated_evaluation']
        records = {row['session_date']: row for row in load(f'temperature_{mode}_records')['decision_records']}
        if sorted(records) != sorted(dates):
            raise ValueError('Temperature records do not cover the evaluation dates')
        temperature = [[records[day]['probabilities'][name] for name in CLASSES] for day in dates]
        def argmax(rows):
            return [CLASSES[max(range(3), key=lambda i: row[i])] for row in rows]
        distributions[mode] = {'actual_outcomes': counts(truth), 'raw': counts(argmax(raw)),
                               'isotonic': counts(argmax(isotonic)), 'temperature': counts(argmax(temperature))}
        for name in ('raw', 'isotonic', 'temperature'):
            if distributions[mode][name] != {c: summary[mode][name]['class_counts'].get(c, 0) for c in CLASSES}:
                raise ValueError(f'{mode} {name} class counts differ from the recorded summary')
        curves[mode] = {'raw': reliability(raw, truth), 'isotonic': reliability(isotonic, truth),
                        'temperature': reliability(temperature, truth),
                        'max_temperature_probability': max(max(row) for row in temperature),
                        'min_temperature_probability': min(min(row) for row in temperature)}
    social = {row['model_id']: {'macro_f1': row['quality_metrics']['macro_f1'],
                                'recall': {name: value['recall'] for name, value in row['quality_metrics']['per_class'].items()},
                                'support': {name: value['support'] for name, value in row['quality_metrics']['per_class'].items()}}
              for row in load('social_review')['result']['results']}
    value = {
        'schema': 'investify-report-chart-data-v1',
        'checked_utc': datetime.now(timezone.utc).isoformat(),
        'tool_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'inputs': {name: {'path': path.relative_to(ROOT).as_posix(),
                          'sha256': hashlib.sha256(path.read_bytes()).hexdigest()} for name, path in INPUTS.items()},
        'model_fitting_executed': False, 'existing_artifacts_modified': False,
        'leakage_arms': arms, 'walk_forward_folds': folds,
        'final_evaluation_metrics': {mode: {name: {'macro_f1': summary[mode][name]['macro_f1'], 'brier': summary[mode][name]['brier']}
                                            for name in ('raw', 'isotonic', 'temperature')} for mode in ('frozen', 'refit')},
        'class_distributions_186_cases': distributions,
        'reliability_8_bins_one_vs_rest': curves,
        'social_heldout_24_posts': social,
        'scope': 'Chart values for the Mid-1 report and deck. Read from retained runs; no new prediction or calibration.',
    }
    with output.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')
    print(f'Wrote {output.relative_to(ROOT)}')


if __name__ == '__main__':
    main()
