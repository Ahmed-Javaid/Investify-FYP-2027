"""Recorded evidence for the presenter UI. No training, downloads or file writes."""
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from types import SimpleNamespace
from investify.decision_record import DecisionRecord
from investify.explain.context import build_context
from investify.risk_comparator import build_comparator
from investify.risk_profile_gl import VERSION as PROFILE_VERSION, apply_risk_policy

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / 'artifacts'
EVIDENCE = ROOT.parent / 'evidence'
FRESH = ARTIFACTS / 'scientific_runs/alpaca_revision_conservative_20261012_run01/recovery01'
TEMPERATURE = ARTIFACTS / 'scientific_runs/temperature_calibration_20261013_run01'
# Split-adjusted daily bars that the 12 October Alpaca run read; tracked in Git.
PRICE_STORE = ARTIFACTS / 'scientific_runs/alpaca_revision_conservative_20261012_run01/inputs/store/prices'
PRICE_COLUMNS = ('date', 'open', 'high', 'low', 'close', 'volume')
CHART_SESSIONS = 60
AUDIT_RECEIPT = EVIDENCE / 'company_audit_20261115.json'
GATE_B_RECEIPT = EVIDENCE / 'panel_gate_b_20261115_run01.json'
GATE_B_RUN = ARTIFACTS / 'scientific_runs/panel7_actualclose_divadj_20261115_run01'
C3_RECEIPT = EVIDENCE / 'c3_divergence_20261129_run01.json'
C3_RESULTS = ARTIFACTS / 'scientific_runs/c3_reddit3_20261129_run01/c3_results.json'
SOURCES = {
    'temperature_frozen': ('Alpaca, multiclass calibration (frozen)', TEMPERATURE / 'frozen/decision_records.json'),
    'temperature_refit': ('Alpaca, multiclass calibration (refit)', TEMPERATURE / 'refit/decision_records.json'),
    'fresh_frozen': ('Fresh Alpaca, frozen classifier', FRESH / 'engine_frozen_alpaca/decision_records.json'),
    'fresh_refit': ('Fresh Alpaca, refit classifier', FRESH / 'engine_refit_alpaca/decision_records.json'),
    'alpaca': ('Archived Alpaca', ARTIFACTS / 'decision_records_alpaca.json'),
    'fnspid': ('Archived FNSPID', ARTIFACTS / 'decision_records.json'),
}


def temperature_diagnosis(collection):
    if collection.source not in ('temperature_frozen', 'temperature_refit'):
        raise ValueError('No temperature experiment for this case')
    mode = 'frozen' if collection.source == 'temperature_frozen' else 'refit'
    path = TEMPERATURE / mode / 'experiment.json'
    bindings = read_json(ROOT.parent / 'evidence/temperature_record_bindings_20261014.json')['modes'][mode]
    if sha256(path.read_bytes()).hexdigest() != bindings['experiment_sha256'] or collection.sha256 != bindings['records_sha256']:
        raise ValueError('Temperature diagnosis does not match verified record/experiment bytes')
    result = read_json(path)
    trace = FRESH / ('engine_frozen_alpaca' if mode == 'frozen' else 'engine_refit_alpaca') / 'scientific_trace.json'
    if result['original_trace_sha256'] != sha256(trace.read_bytes()).hexdigest():
        raise ValueError('Temperature diagnosis differs from its original source')
    if result['argmax_preserved_rows'] != len(collection.records):
        raise ValueError('Temperature diagnosis row count differs')
    return result

@dataclass(frozen=True)
class CaseCollection:
    source: str
    sha256: str
    provenance: dict
    records: dict

    def identity(self, session):
        if session not in self.records:
            raise ValueError('Unknown recorded session')
        return f'{self.source}:{session}:{self.sha256}'

def read_json(path):
    data = Path(path).read_bytes()
    if len(data) > 10 * 1024 * 1024:
        raise ValueError('Recorded evidence exceeds the viewer size limit')
    def refuse(value):
        raise ValueError('Non-finite JSON evidence: ' + value)
    return json.loads(data, parse_constant=refuse)

def load_cases(source):
    if source not in SOURCES:
        raise ValueError('Unknown experiment source')
    path = SOURCES[source][1]
    raw = path.read_bytes()
    if source.startswith('temperature_'):
        mode = 'frozen' if source == 'temperature_frozen' else 'refit'
        bindings = read_json(ROOT.parent / 'evidence/temperature_record_bindings_20261014.json')['modes'][mode]
        if sha256(raw).hexdigest() != bindings['records_sha256']:
            raise ValueError('Corrected calibration records differ from their verified identity')
    payload = read_json(path)
    rows = payload['decision_records']
    if not rows:
        raise ValueError('The selected experiment has no recorded decisions')
    records = {}
    for row in rows:
        record = DecisionRecord.from_dict(row)
        build_context(record, corpus=source)
        if record.session_date in records:
            raise ValueError('Duplicate session in a recorded experiment')
        records[record.session_date] = record
    if len({(r.ticker, r.horizon_days, r.model_version) for r in records.values()}) != 1:
        raise ValueError('A case collection must have one ticker, horizon and model')
    if path.read_bytes() != raw:
        raise ValueError('The evidence changed while it was being loaded')
    return CaseCollection(source, sha256(raw).hexdigest(), payload['provenance'], records)

def comparator_for(collection):
    result = build_comparator(SOURCES[collection.source][1], corpus=collection.source)
    if result.manifest['artifact_sha256'] != collection.sha256:
        raise ValueError('Comparator evidence differs from the selected record')
    return result

def social_comparison():
    from app.tabs.social_study import read_json, recorded_receipt_comparison, STUDY
    from investify.sentiment_selection import validate_benchmark
    benchmark = read_json(STUDY / 'social_benchmark.json')
    usable = validate_benchmark(benchmark)
    parent = read_json(STUDY / 'social_selection_plan.json')
    pointer = read_json(STUDY / 'social_latest_study.json')
    comparison = recorded_receipt_comparison(benchmark, parent, pointer)
    return benchmark, usable, comparison

def leakage_results():
    payload = read_json(FRESH / 'harness_alpaca/results_alpaca.json')
    primary = {r['arm']: r for r in payload['results'] if r['horizon_days'] == 5}
    if set(primary) != {'A_CLEAN','B_SHUFFLED','C_NOPURGE','D_CENTRED','D_CENTRED_SMA200','E_SAMEBAR_TEXT'}:
        raise ValueError('The recorded harness comparison is incomplete')
    return payload, primary


def calibration_diagnosis(collection):
    """Bind the fresh-map diagnostic to the selected source's actual trace bytes."""
    if collection.source not in ("fresh_frozen", "fresh_refit"):
        raise ValueError("No fresh-map diagnosis is established for this historical source")
    key = "engine_frozen_alpaca" if collection.source == "fresh_frozen" else "engine_refit_alpaca"
    receipt = read_json(ROOT.parent / "evidence/calibration_global_bounds_20261013.json")
    result = receipt["results"][key]
    trace_path = SOURCES[collection.source][1].parent / "scientific_trace.json"
    trace_bytes = trace_path.read_bytes()
    if sha256(trace_bytes).hexdigest() != result["trace_sha256"]:
        raise ValueError("The diagnostic does not match this experiment's calibration trace")
    trace = json.loads(trace_bytes)
    sample = next(iter(collection.records.values()))
    if (trace["provenance"]["model_version"] != sample.model_version
            or result["calibrated_evaluation_rows"] != len(collection.records)
            or result["unconditionally_dominant_class"] != "Buy"):
        raise ValueError("Calibration diagnostic identity does not match the selected records")
    return result


# Price context ---------------------------------------------------------------

MONTHS = ('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')


def day_label(iso, *, year=True):
    """'21 Dec 2023' from an ISO date, independent of the process locale."""
    value = date.fromisoformat(iso)
    return f'{value.day} {MONTHS[value.month - 1]}' + (f' {value.year}' if year else '')


@dataclass(frozen=True)
class PriceWindow:
    """Daily bars that end on the decision day. Offset 0 is the decision day itself."""
    ticker: str
    decision_date: str
    horizon: int
    bars: object
    requested: int
    dropped: int

    @property
    def short_by(self):
        return self.requested - len(self.bars)

    def label_window_text(self):
        return (f'Next {self.horizon} sessions: the window the label looks ahead to. '
                f'No price after {day_label(self.decision_date)} is shown.')


def price_files(ticker):
    if not isinstance(ticker, str) or not ticker.isalnum():
        raise ValueError('Unknown ticker')
    files = tuple(sorted((PRICE_STORE / f'ticker={ticker}').glob('year=*/*.parquet')))
    if not files:
        raise ValueError(f'No recorded price history for {ticker}')
    return files


@lru_cache(maxsize=8)
def _read_price_files(files, stamps):
    import pandas as pd
    return pd.concat([pd.read_parquet(path, columns=list(PRICE_COLUMNS)) for path in files], ignore_index=True)


def load_prices(ticker):
    files = price_files(ticker)
    stamps = tuple((path.stat().st_size, path.stat().st_mtime_ns) for path in files)
    return _read_price_files(files, stamps).copy()


def _iso_day(value):
    try:
        text = value.isoformat() if hasattr(value, 'isoformat') else str(value)
        return date.fromisoformat(text[:10]).isoformat()
    except (TypeError, ValueError):
        return None


def price_window(ticker, session_date, *, sessions=CHART_SESSIONS, horizon=5, prices=None):
    """The `sessions` bars up to and including the decision day, with causal overlays.

    Nothing dated after the decision day is kept: the 20-session Bollinger band and the
    200-session average use only those bars, and the label's look-ahead window is described
    by session offsets, never by later dates or prices. Bars with a missing or impossible
    value are dropped and counted.
    """
    import pandas as pd
    day = date.fromisoformat(session_date).isoformat()
    if type(sessions) is not int or sessions < 1 or type(horizon) is not int or horizon < 1:
        raise ValueError('The price window needs positive session counts')
    frame = load_prices(ticker) if prices is None else prices
    absent = [name for name in PRICE_COLUMNS if name not in frame.columns]
    if absent:
        raise ValueError('Recorded prices lack ' + ', '.join(absent))
    days = [_iso_day(value) for value in frame['date']]
    numbers = frame.loc[:, list(PRICE_COLUMNS[1:])].apply(pd.to_numeric, errors='coerce').astype(float)
    earlier = pd.Series([value is not None and value <= day for value in days], index=frame.index)
    undated = pd.Series([value is None for value in days], index=frame.index)
    finite = numbers.apply(lambda column: column.map(isfinite)).all(axis=1)
    positive = numbers[['open', 'high', 'low', 'close']].gt(0).all(axis=1) & numbers['volume'].ge(0)
    shaped = (numbers['high'].ge(numbers[['open', 'close', 'low']].max(axis=1))
              & numbers['low'].le(numbers[['open', 'close', 'high']].min(axis=1)))
    valid = finite & positive & shaped
    dropped = int(((earlier | undated) & ~valid).sum())
    history = numbers.assign(date=days)[earlier & valid].sort_values('date')
    if history['date'].duplicated().any():
        raise ValueError('The recorded prices repeat a session')
    if history.empty or history['date'].iloc[-1] != day:
        raise ValueError(f'No recorded {ticker} bar for {day}')
    close = history['close']
    middle = close.rolling(20, min_periods=20).mean()
    spread = close.rolling(20, min_periods=20).std()
    history = history.assign(sma20=middle, upper=middle + 2 * spread, lower=middle - 2 * spread,
                             sma200=close.rolling(200, min_periods=200).mean())
    window = history.tail(sessions).reset_index(drop=True)
    window.insert(0, 'offset', range(1 - len(window), 1))
    window['rising'] = window['close'] >= window['open']
    columns = ['offset', 'date', *PRICE_COLUMNS[1:], 'rising', 'sma20', 'upper', 'lower', 'sma200']
    return PriceWindow(ticker, day, horizon, window[columns], sessions, dropped)


# Confidence policy and the decision helper ----------------------------------

HELPER_KEYS = ('why', 'inputs', 'sure', 'change', 'now')


def profile_ready(profile):
    return getattr(profile, 'version', '') == PROFILE_VERSION


def required_confidence(record, allowance):
    """The requirement tau(R) exactly as apply_risk_policy computes it."""
    return apply_risk_policy(record, SimpleNamespace(score=allowance, to_dict=dict),
                             eligible_model=True)['minimum_confidence']


def policy_view(record, source, profile=None):
    """What the walkthrough's confidence policy shows for this record and profile."""
    eligible = source.startswith('temperature_')
    view = {'eligible': eligible, 'confidence': record.confidence, 'decision': record.decision,
            'band': (required_confidence(record, 1.0), required_confidence(record, 0.0)),
            'profile': False, 'threshold': None, 'allowance': None, 'action': 'Observe',
            'reason': 'No risk profile is applied, so the walkthrough shows Observe.'}
    if profile_ready(profile):
        result = apply_risk_policy(record, profile, eligible_model=eligible)
        view.update(profile=True, threshold=result['minimum_confidence'], allowance=profile.score,
                    action=result['profile_action'], reason=result['reason'])
    return view


def pct(value):
    return f'{value * 100:.2f}%'


def points(value):
    return f'{value * 100:.2f} percentage points'


def signed(value, digits=4):
    return f'{value:+.{digits}f}'.replace('-', '−')


def plain_number(value):
    if value is None:
        return 'missing'
    if abs(value) >= 10000:
        text = f'{value:,.0f}'
    elif abs(value) >= 100:
        text = f'{value:,.1f}'
    else:
        text = f'{value:.4g}'
    return text.replace('-', '−')


def helper_question(key, action='Observe'):
    return {'why': f'Why is it {action}?', 'inputs': 'Which inputs mattered most?',
            'sure': 'How sure is the model?', 'change': 'What would have to change for a direction to show?',
            'now': 'What should I do now?'}[key]


@dataclass(frozen=True)
class HelperAnswer:
    question: str
    paragraphs: tuple
    items: tuple = ()

    @property
    def text(self):
        return '\n'.join(self.paragraphs[:1] + self.items + self.paragraphs[1:])


def helper_answer(key, record, *, source, profile=None):
    """A fixed-rule answer built only from the record's fields and the confidence policy."""
    if key not in HELPER_KEYS:
        raise ValueError('Unknown helper question')
    view = policy_view(record, source, profile)
    action, conf, decision = view['action'], view['confidence'], view['decision']
    low, high = view['band']
    allowance, threshold = view['allowance'], view['threshold']
    ranked = sorted(record.probabilities.items(), key=lambda item: item[1], reverse=True)
    odds = ', '.join(f'{name} {pct(value)}' for name, value in ranked)
    formula = f'τ = {high:.2f} − {high - low:.2f} × R'
    archived = 'This archived calibration is a diagnosed failure, so the policy permits no directional suggestion for it.'
    items = ()
    if key == 'why':
        if not view['eligible']:
            text = (archived, f'Its model class is {decision} at {pct(conf)}, but no profile and no confidence level '
                    'can show a direction for this experiment. The multiclass calibration experiments are the ones '
                    'the policy can act on.')
        elif action == 'Hold':
            text = (f"The model's own class is Hold at {pct(conf)}. Hold is not a direction, so the policy shows Hold.",
                    f'Calibrated probabilities: {odds}.')
        elif action in ('Buy', 'Sell'):
            text = (f'The calibrated confidence {pct(conf)} reaches the {pct(threshold)} that this profile '
                    f'(R = {allowance:.3f}) requires, so the policy shows the model class, {action}.',
                    'This is a research label from a historical record, not a recommendation.')
        elif not view['profile']:
            text = ('No risk profile is applied, and without one the walkthrough never shows a direction.',
                    f"The model's largest calibrated probability is {decision} at {pct(conf)}; in full: {odds}. "
                    f'One in three is {pct(1 / 3)}.',
                    f'Even the most tolerant profile (R = 1.000) would require {pct(low)}, so the outcome would stay Observe.')
        elif allowance == 0:
            text = (f"Your profile's risk allowance is R = 0.000. At R = 0 the policy never shows a direction; "
                    f'it would also require {pct(threshold)}.',
                    f"The model's largest calibrated probability is {decision} at {pct(conf)}.")
        else:
            text = (f'Your profile (R = {allowance:.3f}) requires a calibrated confidence of at least {pct(threshold)}: {formula}.',
                    f"The model's largest calibrated probability is {decision} at {pct(conf)}, "
                    f'{points(threshold - conf)} short, so the policy withholds a direction and shows Observe.')
    elif key == 'inputs':
        context = build_context(record, corpus=source)
        labels = {row['feature']: row['label'] for row in context['features']}
        items = tuple(f'{labels.get(c.name, c.name)} = {plain_number(c.value)}: {signed(c.shap_value)}, {c.direction} {decision}'
                      for c in record.top_k)
        families = '; '.join(f'{name.lower()} inputs {signed(total)}'
                             for name, total in sorted(context['family_contributions'].items()))
        text = ((f"The {len(items)} largest recorded contributions to the model's raw score for {decision}:"
                 if items else 'This record has no recorded nonzero contribution.'),
                f'Summed by family: {families}.',
                'TreeSHAP describes the raw model score. It is not the calibrated probability and does not '
                'establish an economic cause.')
    elif key == 'sure':
        lead = ranked[0][1] - ranked[1][1]
        above = conf - 1 / 3
        text = [f'Calibrated probabilities for {day_label(record.session_date)}: {odds}.',
                f'The top class leads the next one by {points(lead)}.',
                f'With three classes, a model with no information gives each one {pct(1 / 3)}; this record is '
                f'{points(above)} above that' + (', about as uncertain as a three-way coin toss.' if above < .02 else '.')]
        if not view['eligible']:
            text.append('This archived calibration is a diagnosed failure: the policy does not use its confidence.')
        text.append(f'These are model outputs for a {record.horizon_days}-session label, not expected returns.')
        text = tuple(text)
    elif key == 'change':
        if not view['eligible']:
            text = ('No change on this screen can show a direction for this record. ' + archived,
                    'The multiclass calibration experiments are the ones the confidence policy can act on.')
        elif decision == 'Hold':
            text = ('The model class is Hold, which carries no direction.',
                    f'A direction would need Buy or Sell to have the largest probability and to reach the profile '
                    f'requirement, between {pct(low)} (R = 1) and {pct(high)} (R = 0).')
        else:
            text = [f'A direction is shown only when a complete profile with R above 0 is applied and the calibrated '
                    f'confidence reaches the requirement {formula}.']
            if conf >= low:
                text.append(f"This record's confidence, {pct(conf)}, already reaches the lowest requirement "
                            f'({pct(low)} at R = 1).')
            else:
                text.append(f"This record's confidence is {pct(conf)}. Even the lowest requirement, {pct(low)} at "
                            f'R = 1, is {points(low - conf)} higher.')
            if view['profile'] and allowance > 0:
                text.append(f'With your profile (R = {allowance:.3f}) the requirement is {pct(threshold)}'
                            + (f': {points(threshold - conf)} more.' if conf < threshold else ', which this record reaches.'))
            elif view['profile']:
                text.append('Your profile has R = 0.000, at which the policy never shows a direction.')
            else:
                text.append('No profile is applied yet; the Risk profile step sets one.')
            text.append('The profile only decides whether a direction is shown. It never turns Buy into Sell or Sell into Buy.')
            text = tuple(text)
    else:
        text = ('Investify is an educational research tool. It gives no buy or sell advice and places no trades, '
                'so it cannot tell you what to do with money.',
                'What you can do here: open Evidence to see the inputs behind this record, try both example profiles '
                'in Risk profile, and check an explanation against the record.',
                f'Keep the limits in view: this is a historical record from {day_label(record.session_date)}, no useful '
                'predictive signal has been established, and the Findings view shows what Iteration 2 measured.',
                'Decisions about your own money belong with a licensed financial adviser.')
    return HelperAnswer(helper_question(key, action), tuple(text), items)


# Iteration 2 findings, read from the committed receipts ----------------------

def _digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def company_audit():
    """The seven-company timestamp and coverage audit (evidence/company_audit_20261115.json)."""
    payload = read_json(AUDIT_RECEIPT)
    if payload.get('schema') != 'investify-company-audit-v1':
        raise ValueError('Unexpected company audit receipt')
    rows = []
    for ticker, company in payload['companies'].items():
        checks, effects = company['checks'], company['data_rule_effects']
        yearly = {str(year): float(value) for year, value in checks['C1_yearly_coverage']['value'].items()}
        lowest = min(yearly, key=yearly.get)
        labels = effects['labels_changed_by_the_dividend_adjustment']
        rows.append({'ticker': ticker, 'admitted': company['admitted'], 'failed_checks': list(company['failed_checks']),
                     'start': company['window']['start'], 'end': company['window']['end'],
                     'sessions': company['window']['sessions'], 'headlines': company['news_counts']['kept_rows'],
                     'sessions_with_news': company['sessions_with_news'], 'yearly': yearly,
                     'lowest_year': lowest, 'lowest_coverage': yearly[lowest],
                     'longest_gap': checks['C2_longest_gap']['value'],
                     'moved_by_cutoff': effects['rows_moved_by_the_actual_close_cutoff'],
                     'labels_changed_1': labels['1_session']['changed'], 'labels_changed_5': labels['5_session']['changed'],
                     'labelled_rows_5': labels['5_session']['labelled_rows'],
                     'split_dates': [split['date'] for split in checks['P2_split_sanity']['value']]})
    if sorted(payload['admitted']) != sorted(row['ticker'] for row in rows if row['admitted']):
        raise ValueError('The audit receipt disagrees with itself about admitted companies')
    return {'thresholds': payload['thresholds'], 'admitted': list(payload['admitted']),
            'excluded': payload['excluded'], 'companies': rows, 'rule_commit': payload['rule_file']['commit'],
            'sha256': _digest(AUDIT_RECEIPT)}


def _interval(value):
    return {'value': value['mean_difference'], 'lo': value['ci_lo'], 'hi': value['ci_hi'], 'above_zero': value['above_zero']}


def gate_b():
    """Gate B on the seven-company panel, bound to its receipt by SHA-256."""
    receipt = read_json(GATE_B_RECEIPT)
    if receipt.get('schema') != 'investify-panel-gate-b-v1':
        raise ValueError('Unexpected Gate B receipt')
    if (_digest(GATE_B_RUN / 'gate_b.json') != receipt['gate_b_sha256']
            or _digest(GATE_B_RUN / 'results.json') != receipt['results_sha256']):
        raise ValueError('The Gate B run files differ from their receipt')
    if _digest(AUDIT_RECEIPT) != receipt['provenance']['audit_receipt']['sha256']:
        raise ValueError('The Gate B receipt names a different company audit')
    gate = read_json(GATE_B_RUN / 'gate_b.json')
    results = read_json(GATE_B_RUN / 'results.json')
    if (gate['status'] != receipt['gate_b_status'] or gate['conditions'] != receipt['conditions']
            or gate['controls'] != receipt['controls']):
        raise ValueError('The Gate B receipt and its run disagree')
    primary, flags = gate['primary_5_session'], receipt['conditions']
    conditions = [
        {'key': 'B1', 'name': 'Beats the linear rule', 'measure': 'XGBoost minus linear rule, macro-F1',
         **_interval(primary['xgboost_minus_linear']), 'met': flags['B1_beats_linear']},
        {'key': 'B2', 'name': 'Beats chance', 'measure': 'XGBoost minus stratified random guesser, macro-F1',
         **_interval(primary['xgboost_minus_random']), 'met': flags['B2_beats_chance']},
        {'key': 'B3', 'name': 'Better calibrated', 'measure': 'Class-frequency Brier minus calibrated Brier, folds 1 to 5',
         **_interval(primary['class_frequency_minus_calibrated_brier']), 'met': flags['B3_better_calibrated']},
    ]
    if any(row['met'] != row['above_zero'] for row in conditions):
        raise ValueError('A Gate B condition disagrees with its interval')
    names = {'permuted_1_session': ('Permuted labels, 1 session', 'PASS'),
             'permuted_5_session': ('Permuted labels, 5 sessions', 'PASS'),
             'canary_5_session': ('Deliberate leak (canary), 5 sessions', 'LEAK')}
    controls = [{'key': key, 'name': names[key][0], 'required': names[key][1], 'verdict': value['verdict'],
                 'value': value['lift'], 'lo': value['ci_lo'], 'hi': value['ci_hi']}
                for key, value in receipt['controls'].items()]
    clean = next(row for row in results['results'] if row['arm'] == 'A_CLEAN' and row['horizon_days'] == 5)
    folds = []
    for index, fold in enumerate(clean['folds']):
        if abs(fold['macro_f1'] - primary['per_fold']['xgboost'][index]) > 1e-12:
            raise ValueError('The per-fold scores disagree between the run files')
        folds.append({'block': index + 1, 'start': fold['test_start'], 'end': fold['test_end'], 'rows': fold['test_rows'],
                      'xgboost': primary['per_fold']['xgboost'][index], 'linear': primary['per_fold']['linear'][index],
                      'random': primary['per_fold']['random'][index], 'scaling_fallback': list(fold['scaling_fallback']),
                      'predicted': fold['predicted_counts'], 'true': fold['true_counts']})
    arms = [{'arm': row['arm'], 'horizon': row['horizon_days'], 'macro_f1': row['macro_f1'], 'chance': row['chance'],
             'lift': row['lift'], 'lo': row['ci_lo'], 'hi': row['ci_hi'], 'verdict': row['verdict']}
            for row in results['results']]
    return {'status': receipt['gate_b_status'], 'conditions': conditions, 'controls': controls,
            'b4_met': flags['B4_controls'], 'headline': receipt['headline'], 'folds': folds, 'arms': arms,
            'calibration': primary['calibration'], 'one_session': gate['reported_1_session'],
            'rows': receipt['provenance']['rows'], 'companies': receipt['provenance']['companies'],
            'run_id': receipt['provenance']['run_id'], 'sha256': _digest(GATE_B_RECEIPT)}


C3_ARMS = {
    'N': 'News and technical inputs: the 11 Gate B features',
    'NS': 'N plus Reddit sentiment: polarity, volume and 3-day momentum',
    'NSD': 'NS plus the news-minus-Reddit divergence',
    'NDT': 'N plus the news-minus-technical divergence',
}


def c3_divergence():
    """The C3 news-versus-social ablation (evidence/c3_divergence_20261129_run01.json)."""
    receipt = read_json(C3_RECEIPT)
    if receipt.get('schema') != 'investify-c3-divergence-v1':
        raise ValueError('Unexpected C3 receipt')
    if _digest(C3_RESULTS) != receipt['results_sha256']:
        raise ValueError('The C3 run file differs from its receipt')
    if _digest(GATE_B_RECEIPT) != receipt['provenance']['gate_b_receipt']['sha256']:
        raise ValueError('The C3 receipt names a different Gate B receipt')
    tests = [receipt['primary_test'], *receipt['secondary_tests']]
    lookup = {(row['comparison'], row['horizon_days']): row for row in tests}
    primary = receipt['primary_test']
    if (primary['comparison'], primary['horizon_days']) != ('NSD - N', 5):
        raise ValueError('The C3 primary test is not NSD minus N at five sessions')
    arms = []
    for arm, meaning in C3_ARMS.items():
        row = {'arm': arm, 'meaning': meaning, 'macro_f1': receipt['macro_f1'][f'{arm}_5'],
               'brier': receipt['calibrated_brier'][f'{arm}_5'], 'value': 0.0, 'lo': None, 'hi': None,
               'primary': arm == 'NSD'}
        if arm != 'N':
            test = lookup[(f'{arm} - N', 5)]
            row.update(value=test['mean_difference'], lo=test['ci_lo'], hi=test['ci_hi'])
        arms.append(row)
    social = receipt['social']
    return {'outcome': receipt['outcome'], 'primary': primary, 'tests': tests, 'arms': arms,
            'macro_f1': receipt['macro_f1'], 'controls': receipt['controls_from_gate_b_run'],
            'mentions': social['company_mentions'], 'coverage': social['test_row_coverage_by_horizon'],
            'posts_by_subreddit': social['posts_by_subreddit'], 'mentions_by_subreddit': social['mentions_by_subreddit'],
            'mentions_by_company': social['mentions_by_company'], 'left_out': social['posts_left_out_by_the_rule'],
            'rule_file': receipt['provenance']['rule_files']['c3_divergence']['path'],
            'run_id': receipt['provenance']['run_id'], 'sha256': _digest(C3_RECEIPT)}
