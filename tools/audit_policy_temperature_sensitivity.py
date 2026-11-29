"""Sensitivity of two design choices: the temperature search bound and the policy threshold.

Part A refits only the single calibration temperature, with the same 181 earlier
outcomes and the same golden-section search as multiclass_calibration.fit_temperature,
under several upper bounds. Part B replays the recorded temperature decisions under
other threshold lines tau(R) = a - b*R. No classifier is trained, no recorded file is
changed and evaluation outcomes never choose a parameter.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from math import exp, log
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'code/src'))
from investify.multiclass_calibration import CLASSES, negative_log_likelihood, softmax_temperature  # noqa: E402

RUN = ROOT / 'code/artifacts/scientific_runs/alpaca_revision_conservative_20261012_run01/recovery01'
TEMPERATURE = ROOT / 'code/artifacts/scientific_runs/temperature_calibration_20261013_run01'
BOUNDS = (10.0, 100.0, 1000.0, 10_000.0, 100_000.0, 1_000_000.0)
ALLOWANCES = (0.25, 0.5, 0.75, 1.0)
INTERCEPTS = (0.6, 0.7, 0.8, 0.9)
SLOPES = (0.1, 0.2, 0.3, 0.4, 0.5)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def golden_search(rows, labels, upper):
    """fit_temperature's search with a configurable upper bound (lower bound 0.05, 120 steps)."""
    low, high = log(.05), log(upper)
    ratio = (5 ** .5 - 1) / 2
    a, b = high - ratio * (high - low), low + ratio * (high - low)
    fa, fb = negative_log_likelihood(rows, labels, exp(a)), negative_log_likelihood(rows, labels, exp(b))
    for _ in range(120):
        if fa < fb:
            high, b, fb = b, a, fa
            a = high - ratio * (high - low)
            fa = negative_log_likelihood(rows, labels, exp(a))
        else:
            low, a, fa = a, b, fb
            b = low + ratio * (high - low)
            fb = negative_log_likelihood(rows, labels, exp(b))
    return exp((low + high) / 2)


def brier(probabilities, labels):
    return sum(sum((p - (label == name)) ** 2 for name, p in zip(CLASSES, row))
               for row, label in zip(probabilities, labels)) / len(labels)


def directional(probabilities, threshold):
    shown = 0
    for row in probabilities:
        best = max(range(3), key=lambda i: row[i])
        if CLASSES[best] != 'Hold' and row[best] >= threshold:
            shown += 1
    return shown


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.parent != ROOT / 'evidence' or output.exists():
        raise ValueError('Write a new receipt directly under evidence/')
    inputs, part_a, recorded_conf = {}, {}, []
    for mode in ('frozen', 'refit'):
        trace_path = RUN / f'engine_{mode}_alpaca/scientific_trace.json'
        experiment_path = TEMPERATURE / mode / 'experiment.json'
        records_path = TEMPERATURE / mode / 'decision_records.json'
        for path in (trace_path, experiment_path, records_path):
            inputs[path.relative_to(ROOT).as_posix()] = sha(path)
        trace = json.loads(trace_path.read_text(encoding='utf-8'))
        recorded = json.loads(experiment_path.read_text(encoding='utf-8'))['fit']
        calibration, evaluation = trace['calibration'], trace['evaluation']
        rows, labels = calibration['raw_margins_all_classes'], calibration['truth']
        if (max(calibration['label_end_dates']) >= evaluation['dates'][0]
                or len(rows) != recorded['fit_rows']):
            raise ValueError('Calibration outcomes must precede evaluation and match the recorded fit')
        reproduced = golden_search(rows, labels, 1000.0)
        if abs(reproduced - recorded['temperature']) > 1e-9:
            raise ValueError(f'{mode}: the recorded temperature was not reproduced')
        raw_argmax = [max(range(3), key=lambda i: row[i]) for row in evaluation['raw_margins_all_classes']]
        results = []
        for upper in BOUNDS:
            temperature = golden_search(rows, labels, upper)
            probabilities = [softmax_temperature(row, temperature) for row in evaluation['raw_margins_all_classes']]
            results.append({
                'upper_bound': upper, 'fitted_temperature': temperature,
                'optimum_at_upper_bound': temperature >= 0.99 * upper,
                'calibration_nll': negative_log_likelihood(rows, labels, temperature),
                'evaluation_brier': brier(probabilities, evaluation['truth']),
                'evaluation_max_class_probability': max(max(row) for row in probabilities),
                'raw_argmax_preserved_rows': sum(max(range(3), key=lambda i: row[i]) == best
                                                 for row, best in zip(probabilities, raw_argmax)),
                'directional_suggestions_at_R_1': directional(probabilities, 0.80 - 0.30),
            })
        grid = {str(t): negative_log_likelihood(rows, labels, t) for t in (0.05, 0.5, 1.0, 2.0, 5.0, 10.0, 100.0, 1000.0, 1e4, 1e6)}
        part_a[mode] = {'recorded_temperature_reproduced': reproduced, 'by_upper_bound': results,
                        'calibration_nll_by_temperature': grid, 'uniform_forecast_nll': log(3)}
        records = json.loads(records_path.read_text(encoding='utf-8'))['decision_records']
        recorded_conf.extend([[row['probabilities'][name] for name in CLASSES] for row in records])
    part_b = []
    top = max(max(row) for row in recorded_conf)
    for a in INTERCEPTS:
        for b in SLOPES:
            shown = {str(r): directional(recorded_conf, a - b * r) for r in ALLOWANCES}
            fixture = (a - 0.70) / b
            part_b.append({'intercept': a, 'slope': b, 'lowest_threshold_at_R_1': round(a - b, 4),
                           'real_directional_suggestions_by_R': shown,
                           'controlled_070_fixture_needs_R_at_least': round(fixture, 4) if 0 < fixture <= 1 else ('never' if fixture > 1 else 'any R > 0')})
    value = {
        'schema': 'investify-policy-temperature-sensitivity-v1',
        'checked_utc': datetime.now(timezone.utc).isoformat(),
        'tool_sha256': sha(Path(__file__)), 'calibration_source_sha256': sha(ROOT / 'code/src/investify/multiclass_calibration.py'),
        'inputs_sha256': inputs,
        'classifier_training_executed': False, 'calibration_temperature_refit': True,
        'evaluation_labels_used_for_fit': False, 'existing_artifacts_modified': False,
        'part_a_temperature_upper_bound': part_a,
        'part_b_threshold_line': {'recorded_temperature_decisions': len(recorded_conf),
                                  'largest_recorded_class_probability': top, 'grid': part_b},
        'reading': ('The calibration likelihood keeps improving as the temperature grows, so every bound is reached and '
                    'probabilities move further towards one-third as the bound rises; no bound yields a usable confidence. '
                    'No threshold line whose lowest value exceeds the largest recorded probability can show a direction.'),
        'scope': 'Sensitivity of two fixed design choices on the retained NVDA run. It does not validate the threshold for real users.',
    }
    with output.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')
    print(f'Wrote {output.relative_to(ROOT)}')


if __name__ == '__main__':
    main()
