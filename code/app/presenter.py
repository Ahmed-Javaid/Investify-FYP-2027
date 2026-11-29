"""One visible workspace at a time. Interactions reuse the verified core modules."""
import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pandas as pd
import streamlit as st

from app import presenter_charts as charts
from app import presenter_data as data
from app import presenter_style as style
from investify.explain.context import build_context
from investify.explain.template import Explanation, render, render_guided
from investify.explain.pipeline import emit
from investify.risk_profile_gl import CAPACITY_OPTIONS, GL_ITEMS, score_profile, example_answers, apply_risk_policy

PAGES = ('Overview', 'Walkthrough', 'Findings', 'Experiments', 'Design')
PAGE_LABELS = {'Overview': 'Overview', 'Walkthrough': 'Walkthrough', 'Findings': 'Research findings',
               'Experiments': 'Mid-1 studies', 'Design': 'Design'}
STEPS = ('Onboarding', 'Decision', 'Evidence', 'Risk profile', 'Explanation check')
FINDINGS = ('Company audit', 'Gate B', 'C3 divergence')
ASSETS = Path(__file__).parent / 'assets'
LOAD_ERRORS = (OSError, KeyError, TypeError, ValueError, StopIteration)


def html(markup):
    st.markdown(markup, unsafe_allow_html=True)


def chart(figure):
    st.altair_chart(figure, theme=None, width='stretch')


def navigate(page, step=None):
    if page not in PAGES:
        raise ValueError('Unknown workspace')
    st.session_state['ui_page'] = page
    if step is not None:
        if step not in STEPS:
            raise ValueError('Unknown walkthrough step')
        st.session_state['ui_step'] = step

def profile_example(index):
    st.session_state['ui_profile_epoch'] = st.session_state.get('ui_profile_epoch', 0) + 1
    values = {'horizon':'5+ years','buffer':'6+ months','stability':'Salaried and stable','dependants':'0','age':'18-30'}
    for key, value in values.items():
        st.session_state['ui_profile_' + key] = value
    answers = example_answers(index)
    for i, (_, options, _) in enumerate(GL_ITEMS):
        st.session_state[f'ui_tolerance_{i}'] = options[answers[i]]
    st.session_state['ui_profile'] = score_profile(values, answers)
    st.session_state['ui_profile_kind'] = 'Fictional example: cautious' if index == 0 else 'Fictional example: higher tolerance'

def clear_profile():
    st.session_state['ui_profile_epoch'] = st.session_state.get('ui_profile_epoch', 0) + 1
    for name in CAPACITY_OPTIONS:
        st.session_state['ui_profile_' + name] = None
    for i in range(len(GL_ITEMS)):
        st.session_state[f'ui_tolerance_{i}'] = None
    st.session_state.pop('ui_profile', None)
    st.session_state.pop('ui_profile_kind', None)

def choose_case():
    """Source and session pickers. Returns (collection, record, error)."""
    with st.expander('Change the recorded case', expanded=False):
        source = st.selectbox('Recorded experiment', list(data.SOURCES),
            format_func=lambda key:data.SOURCES[key][0], key='ui_source')
        try:
            collection = data.load_cases(source)
        except (OSError,KeyError,TypeError,ValueError) as error:
            return None, None, error
        sessions = sorted(collection.records)
        if st.session_state.get('ui_session') not in sessions:
            st.session_state['ui_session'] = sessions[-1]
        selected = st.selectbox('Session', sessions, key='ui_session')
        st.caption('This selection loads saved model evidence. It does not fetch or train a model.')
    return collection, collection.records[selected], None



def headline_tiles():
    """The three Iteration 2 results as tiles, each read from its receipt."""
    tiles = []
    try:
        audit = data.company_audit()
        low = min(audit['companies'], key=lambda row: row['lowest_coverage'])
        floor = audit['thresholds']['C1_yearly_coverage_at_least']
        passed = not audit['excluded']
        tiles.append(('Company audit', f"{len(audit['admitted'])} of {len(audit['companies'])} admitted",
                      f"Lowest yearly news coverage {low['lowest_coverage']:.1%} ({low['ticker']}, {low['lowest_year']}) "
                      f"against a {floor:.0%} floor.", style.GREEN, style.chip('Passed' if passed else 'Some excluded', 'good' if passed else 'bad')))
    except LOAD_ERRORS:
        tiles.append(('Company audit', 'Unavailable', 'The audit receipt could not be read.', style.MUTED, ''))
    try:
        gate = data.gate_b()
        met = [row['key'] for row in gate['conditions'] if row['met']] + (['B4'] if gate['b4_met'] else [])
        failed = [row['key'] for row in gate['conditions'] if not row['met']] + ([] if gate['b4_met'] else ['B4'])
        verdict = 'Passed' if gate['status'] == 'passed' else 'Not passed'
        tiles.append(('Gate B, seven companies', f'{len(met)} of 4 conditions met',
                      f"Met: {', '.join(met) or 'none'}. Not met: {', '.join(failed) or 'none'}. "
                      f"XGBoost {gate['headline']['xgboost_macro_f1']:.4f} against random {gate['headline']['random_macro_f1']:.4f} macro-F1.",
                      style.RED, style.chip(verdict, 'good' if verdict == 'Passed' else 'bad')))
    except LOAD_ERRORS:
        tiles.append(('Gate B, seven companies', 'Unavailable', 'The Gate B receipt could not be read.', style.MUTED, ''))
    try:
        c3 = data.c3_divergence()
        primary = c3['primary']
        outcome = 'No measurable value' if c3['outcome'] == 'no_measurable_value' else c3['outcome'].replace('_', ' ').capitalize()
        tiles.append(('C3, news versus Reddit', f"{data.signed(primary['mean_difference'])} macro-F1",
                      f"NSD minus N at five sessions, 95% interval {data.signed(primary['ci_lo'])} to {data.signed(primary['ci_hi'])}.",
                      style.PURPLE, style.chip(outcome, 'neutral')))
    except LOAD_ERRORS:
        tiles.append(('C3, news versus Reddit', 'Unavailable', 'The C3 receipt could not be read.', style.MUTED, ''))
    return style.tiles(tiles)


def overview():
    html(style.eyebrow('FYP-1 Final Evaluation · Iteration 2'))
    st.title('A decision you can inspect')
    html('<p class="summary">Explore one recorded NVDA decision: see its price context and evidence, ask why the '
         'policy shows what it shows, set a risk profile, and check whether an explanation matches the facts.</p>')
    actions = st.columns([1.25, 1.25, 2.5], gap='small')
    actions[0].button('Open the decision walkthrough', type='primary', key='ui_begin', on_click=navigate,
                      args=('Walkthrough','Onboarding'), width='stretch')
    actions[1].button('See the research findings', key='ui_open_findings', on_click=navigate, args=('Findings',), width='stretch')
    st.subheader('How a decision is built')
    html(style.flow([
        ('1 · Risk profile', '18 answers set how sure the model must be before a direction is shown.', style.BLUE_WASH, '#1F4E86'),
        ('2 · Stock history', 'Daily prices give five technical inputs.', style.GREEN_WASH, '#2E5E12'),
        ('3 · Sentiment data', 'FinBERT scores headlines into six news inputs.', style.AMBER_WASH, '#6E4A00'),
        ('4 · Prediction engine', 'XGBoost gives calibrated Buy, Hold and Sell probabilities.', style.RED_WASH, '#9B2C31'),
        ('5 · Explainable AI', 'SHAP contributions and an explanation checked against the record.', style.PURPLE_WASH, '#4A3485'),
    ]))
    st.subheader('What Iteration 2 found')
    html(headline_tiles())
    html('<div class="quiet-note">The predictor has no established useful signal. Multiclass calibration preserves varied raw classes, '
         'but nearly uniform probabilities require abstention, so the policy shows Observe.</div>')
    more = st.columns([1, 1, 2], gap='small')
    more[0].button('Mid-1 studies', key='ui_open_experiments', on_click=navigate, args=('Experiments',), width='stretch')
    more[1].button('Architecture and requirements', key='ui_open_design', on_click=navigate, args=('Design',), width='stretch')


def active_policy(collection, record):
    return data.policy_view(record, collection.source, st.session_state.get('ui_profile'))['action']


def step_heading(number, kicker, title):
    html(style.eyebrow(f'Step {number} · {kicker}'))
    st.header(title)


def onboarding_view(collection, record):
    step_heading(1, 'Before you start', 'Purpose and limits')
    left, right = st.columns([3, 2], gap='large')
    with left:
        st.write('Investify is an educational stock research prototype. It does not execute trades or connect to a brokerage.')
        st.warning('These are historical records. No useful predictive signal has been established. You can lose money if you act on a model label.')
        st.write('The profile controls a confidence threshold. The current explanation is a deterministic template checked '
                 'against the record; a prompted language-model explainer comes in Iteration 3 (FYP-2 mid).')
    with right:
        html(style.flow([
            ('Decision', 'The recorded outcome, its price context and answers to common questions.', style.BLUE_WASH, '#1F4E86'),
            ('Evidence', 'The eleven inputs and what pushed the model score.', style.GREEN_WASH, '#2E5E12'),
            ('Risk profile', 'Eighteen answers set the confidence the policy needs.', style.AMBER_WASH, '#6E4A00'),
            ('Explanation check', 'A wrong number is caught and replaced by checked text.', style.RED_WASH, '#9B2C31'),
        ]))
    st.caption('What this means / limits: use this walkthrough to inspect evidence and failures, not to obtain personal financial advice.')


def price_context(record, *, key, overlays=False):
    """Candles for the sessions before the decision, as historical context only."""
    try:
        window = data.price_window(record.ticker, record.session_date, horizon=record.horizon_days)
    except (OSError, ValueError, KeyError, ImportError) as error:
        st.info('Price history is unavailable for this record, so no price chart is drawn.')
        st.caption(str(error))
        return
    with st.container(border=True, key=f'inv_card_price_{key}'):
        html(style.chart_heading(f'{record.ticker} daily price before the decision',
                                 f'{len(window.bars)} trading sessions to {data.day_label(window.decision_date)} · historical context only'))
        bollinger = average = False
        if overlays:
            switches = st.columns([1, 1, 3], gap='small')
            bollinger = switches[0].toggle('20-day Bollinger band', value=True, key='ui_overlay_bollinger')
            average = switches[1].toggle('200-day average', value=True, key='ui_overlay_average')
        items = [('Close at or above open', charts.UP, 'box'), ('Close below open', charts.DOWN, 'box'),
                 ('Decision day', 'rgba(19,32,46,.10)', 'wash'),
                 (f'Next {window.horizon} sessions the label looks ahead to (not shown)', style.AMBER_WASH, 'wash')]
        if bollinger:
            items.append(('20-day Bollinger band', 'rgba(56,116,180,.22)', 'wash'))
        if average:
            items.append(('200-day average', style.PURPLE, 'line'))
        html(style.legend(items))
        price, volume = charts.candlestick(window, bollinger=bollinger, average=average)
        with st.container(gap=None):
            chart(price)
            chart(volume)
        notes =['Historical context only, not a forecast. Split-adjusted daily bars from the recorded 12 October Alpaca input; '
                 "the model used data up to this day's close. " + window.label_window_text()]
        if not record.model_version.startswith(('xgboost-temperature', 'xgboost-alpaca-revision')) and record.feature_vector.get('rsi_14') is not None:
            notes.append('This archived record was built from an earlier price download, so its indicator values can differ slightly from these bars.')
        if window.short_by > 0:
            notes.append(f'Only {len(window.bars)} sessions are recorded up to this date.')
        if window.dropped:
            notes.append(f'{window.dropped} bar(s) with a missing or impossible value were left out.')
        st.caption(' '.join(notes))


def decision_helper(collection, record, view):
    with st.container(border=True, key='inv_card_helper'):
        html('<div class="inv-helper-head"><b>Not sure what to decide?</b>'
             '<span>Pick a question. Each answer is built from this record.</span></div>')
        choice = st.pills('Questions about this record', data.HELPER_KEYS, key='ui_helper', label_visibility='collapsed',
                          format_func=lambda key: data.helper_question(key, view['action']))
        if choice:
            answer = data.helper_answer(choice, record, source=collection.source, profile=st.session_state.get('ui_profile'))
            html(style.answer(answer.question, answer.paragraphs, answer.items))
        st.caption('These answers are built by fixed rules from the selected record: its probabilities, the threshold for '
                   'the chosen profile and its largest SHAP contributions, with the exact numbers. A language-model version '
                   'that answers free questions comes in Iteration 3.')


def contribution_rows(context, names=None):
    rows = []
    for row in context['features']:
        if row['shap_value'] == 0 or (names is not None and row['feature'] not in names):
            continue
        rows.append({'label': row['label'], 'shap': row['shap_value'],
                     'value': data.plain_number(row['value']) if row['value_available'] else 'Missing'})
    return rows


def decision_view(collection, record):
    view = data.policy_view(record, collection.source, st.session_state.get('ui_profile'))
    action = view['action']
    step_heading(2, 'The recorded decision', 'Recorded decision')
    left, right = st.columns([2, 3], gap='medium')
    with left:
        with st.container(border=True, key='inv_card_outcome'):
            st.metric('Policy outcome', 'No recommendation (Observe)' if action == 'Observe' else action)
            st.caption('Diagnostic class: ' + record.decision)
            if collection.source.startswith('temperature_'):
                if record.confidence < .5:
                    st.warning('Insufficient predictive confidence: no directional recommendation. The raw class is shown for diagnosis.')
            else:
                html('<div class="quiet-note">This preserved isotonic experiment emits Buy throughout. It is retained as the diagnosed failure, not the active recommendation path.</div>')
            st.caption('Educational advisory status: historical research only; no trades are executed.')
    with right:
        with st.container(border=True, key='inv_card_gauge'):
            st.metric('Calibrated probability', f'{record.confidence:.1%}')
            html(style.gauge(record.confidence, band=view['band'], threshold=view['threshold'], allowance=view['allowance'],
                             eligible=view['eligible'], action=action, decision=record.decision))
            st.caption('Largest recorded class probability, not an expected return or a suitability guarantee.')
    price_context(record, key='decision')
    decision_helper(collection, record, view)
    context = build_context(record, corpus=collection.source)
    with st.expander('Largest recorded contributions'):
        top = {c.name for c in record.top_k}
        if top:
            chart(charts.contributions(contribution_rows(context, top), record.decision))
        labels = {r['feature']:r['label'] for r in context['features']}
        rows = [{'Feature':labels.get(c.name,c.name),'Raw-score contribution':round(c.shap_value,4),'Effect':c.direction} for c in record.top_k]
        st.dataframe(rows, hide_index=True, width='stretch')
        st.caption('TreeSHAP describes the raw model score. It does not explain an economic cause or the calibrated probability.')
    if collection.source.startswith('temperature_'):
        with st.expander('Multiclass calibration and abstention'):
            diagnosis = data.temperature_diagnosis(collection)
            st.write('One positive temperature scales all three margins, preserving the raw class order. It is fitted only on 181 earlier calibration outcomes.')
            st.json({'temperature': diagnosis['fit']['temperature'], 'class_counts': diagnosis['temperature']['class_counts'],
                     'macro_f1': diagnosis['temperature']['macro_f1'], 'brier': diagnosis['temperature']['brier']})
            st.caption('The fit reaches the configured upper bound and probabilities approach one-third. Calibration does not create predictive information.')
    if collection.source in ('fresh_frozen', 'fresh_refit'):
        with st.expander('Why the fresh calibration always chooses Buy'):
            try:
                diagnosis = data.calibration_diagnosis(collection)
                bounds = diagnosis['calibrator_global_bounds']
                floor = bounds['Buy']['minimum']
                ceiling = max(bounds[c]['maximum'] for c in ('Hold', 'Sell'))
                st.write(f'The saved Buy map never outputs below {floor:.4f}, while Hold and Sell never output above {ceiling:.4f}. Dividing all three outputs by the same positive total preserves their ranking. These fixed maps therefore always rank Buy first.')
                st.caption('These bounds describe map outputs before normalization, not the final class probabilities. The result applies to these fresh maps only. Useful prediction remains unestablished.')
            except (OSError, KeyError, TypeError, ValueError) as error:
                st.info('Calibration diagnosis unavailable for this evidence identity.')
                st.caption(str(error))


def evidence_view(collection, record):
    step_heading(3, 'The inputs behind the record', 'Evidence behind the decision')
    context = build_context(record, corpus=collection.source)
    price_context(record, key='evidence', overlays=True)
    rows = contribution_rows(context)
    if rows:
        with st.container(border=True, key='inv_card_shap'):
            html(style.chart_heading('What pushed the raw model score',
                                     f'{len(rows)} inputs with a nonzero contribution, largest first. Blue supports {record.decision}; orange opposes it.'))
            chart(charts.contributions(rows, record.decision))
            st.caption('TreeSHAP describes the raw model score for the recorded class. It is not the calibrated probability and does not prove an economic cause.')
    st.subheader('Inspect one input')
    family = st.radio('Evidence family', ['Technical analysis','News sentiment'], horizontal=True, key='ui_family')
    rows = [r for r in context['features'] if r['family'].lower() == family.lower()]
    if not rows:
        st.info('This evidence family has no supplied feature values.')
        return
    if st.session_state.get('ui_feature') not in [r['feature'] for r in rows]:
        st.session_state['ui_feature'] = rows[0]['feature']
    selected = st.selectbox('Inspect a feature', [r['feature'] for r in rows], format_func=lambda name:next(r['label'] for r in rows if r['feature']==name), key='ui_feature')
    feature = next(r for r in rows if r['feature']==selected)
    with st.container(border=True, key='inv_card_feature'):
        left, right = st.columns([1,2], gap='large')
        with left:
            st.metric(feature['label'], f"{feature['value']:.4g}" if feature['value_available'] else 'Missing')
            st.metric('Raw-score contribution', f"{feature['shap_value']:+.4f}")
        with right:
            st.subheader('What this input means')
            st.write(feature['meaning'])
            st.caption(feature['effect_on_predicted_class'] + ' the recorded ' + record.decision + ' class.')
    st.caption('News features come from headlines. The separate social study is absent from this classifier.')
    with st.expander('All eleven feature values and definitions'):
        st.dataframe([{'Feature':r['label'],'Family':r['family'],'Value':r['value'] if r['value_available'] else None,'Contribution':r['shap_value']} for r in context['features']], hide_index=True, width='stretch')
        for r in context['features']:
            st.write(r['label'] + ': ' + r['meaning'])
        st.caption(context['data_status'])
    with st.expander('Record provenance and raw evidence'):
        st.json({'artifact_sha256':collection.sha256,'model':record.model_version,'seed':record.seed,'record':record.to_dict()})


def profile_view(collection, record):
    step_heading(4, 'Your capacity and tolerance', 'Risk capacity and tolerance')
    st.write('The profile sets a risk allowance and confidence requirement. It does not reweight news or reverse the model direction.')
    actions = st.columns([1, 1, 1])
    actions[0].button('Cautious example', key='ui_cautious', on_click=profile_example, args=(0,), width='stretch')
    actions[1].button('Higher-tolerance example', key='ui_tolerant', on_click=profile_example, args=(2,), width='stretch')
    actions[2].button('Clear profile', key='ui_clear_profile', on_click=clear_profile, width='stretch')
    if st.session_state.get('ui_profile_kind'):
        st.caption(st.session_state['ui_profile_kind'] + '. Fictional demonstration answers.')
    with st.expander('Complete the five capacity and thirteen tolerance answers'):
        st.caption('Grable-Lytton items are plain-language paraphrases that keep the published choices and scoring. No unanswered choice is defaulted.')
        with st.form('ui_profile_form'):
            columns = st.columns(2)
            labels = {'horizon': 'When will you need this money?', 'buffer': 'Emergency expenses buffer',
                      'stability': 'Income stability', 'dependants': 'Financial dependants', 'age': 'Age band'}
            capacity = {}
            for i, (name, choices) in enumerate(CAPACITY_OPTIONS.items()):
                capacity[name] = columns[i % 2].selectbox(labels[name], list(choices), index=None, key='ui_profile_' + name)
            answers = []
            for i, (question, options, _) in enumerate(GL_ITEMS):
                answer = st.selectbox(str(i + 1) + '. ' + question, list(options), index=None, key=f'ui_tolerance_{i}')
                answers.append(options.index(answer) if answer is not None else None)
            if st.form_submit_button('Apply profile'):
                st.session_state['ui_profile_epoch'] = st.session_state.get('ui_profile_epoch', 0) + 1
                try:
                    st.session_state['ui_profile'] = score_profile(capacity, answers)
                    st.session_state['ui_profile_kind'] = 'User-entered profile'
                except (TypeError, ValueError):
                    st.session_state.pop('ui_profile', None)
                    st.error('Complete all eighteen answers. No defaults are assumed.')
    profile = st.session_state.get('ui_profile')
    if profile is None:
        st.info('Choose an example or complete all eighteen answers.')
        return
    if getattr(profile, 'version', '') != 'grable-lytton-capacity-policy-v2':
        clear_profile()
        st.info('The profile method changed. Enter the eighteen answers again.')
        return
    result = apply_risk_policy(record, profile, eligible_model=collection.source.startswith('temperature_'))
    view = data.policy_view(record, collection.source, profile)
    with st.container(border=True, key='inv_card_profile'):
        left, middle = st.columns([1, 1])
        left.metric('Risk allowance R', f'{profile.score:.3f}')
        middle.metric('Profile outcome', result['profile_action'])
        html(style.gauge(record.confidence, band=view['band'], threshold=view['threshold'], allowance=view['allowance'],
                         eligible=view['eligible'], action=view['action'], decision=record.decision))
        st.caption(f'Grable-Lytton total {profile.tolerance_raw}/47 ({profile.tolerance_band}); capacity {profile.capacity_tier}; reconciled tier {profile.tier}.')
        st.caption(f'Required confidence {result["minimum_confidence"]:.1%}; recorded confidence {record.confidence:.1%}; model class {record.decision}.')
        st.write(result['reason'])
    st.caption('Higher allowance lowers the confidence requirement. It never changes Buy to Sell or Sell to Buy. Weak evidence still abstains.')
    with st.expander('Scoring and policy details'):
        st.write('Tolerance = (published item total - 13)/34. R = min(capacity, tolerance). Required confidence = 0.80 - 0.30*R.')
        st.json(result)
        st.caption('Capacity weights, tier reconciliation and the confidence gate are explicit project policies. Local wording and suitability have not been independently validated.')


def candidate_identity(collection, record, text):
    return collection.identity(record.session_date) + ':' + record.data_hashes.get('profile_digest', 'no-profile') + ':' + record.data_hashes.get('profile_epoch', '0') + ':' + hashlib.sha256(text.encode()).hexdigest()

def set_candidate(collection, record, fail=False):
    base = render(record, policy_action=active_policy(collection, record))
    st.session_state['ui_candidate_text'] = base.text.replace(f'{record.confidence*100:.2f}%','1.00%',1) if fail else base.text
    st.session_state.pop('ui_verification',None)

def explanation_view(collection, record):
    step_heading(5, 'Checked against the record', 'An explanation must match its evidence')
    record = replace(record, data_hashes=dict(record.data_hashes, profile_epoch=str(st.session_state.get('ui_profile_epoch', 0))))
    profile = st.session_state.get('ui_profile')
    if getattr(profile, 'version', '') == 'grable-lytton-capacity-policy-v2':
        policy = apply_risk_policy(record, profile, eligible_model=collection.source.startswith('temperature_'))
        st.caption('Profile outcome: ' + policy['profile_action'] + '. The model class below is diagnostic; its probabilities are unchanged.')
        profile_digest = hashlib.sha256(json.dumps(profile.to_dict(), sort_keys=True).encode()).hexdigest()
        record = replace(record, risk_tier=profile.tier,
                         data_hashes=dict(record.data_hashes, profile_digest=profile_digest))
    else:
        st.caption('No personal profile is attached. The record risk tier is experiment metadata.')
    record_id = collection.identity(record.session_date) + ':' + record.data_hashes.get('profile_digest', 'no-profile') + ':' + record.data_hashes.get('profile_epoch', '0')
    if st.session_state.get('ui_candidate_record') != record_id:
        st.session_state['ui_candidate_record'] = record_id
        set_candidate(collection,record)
    top = st.columns([1,1,2])
    top[0].button('Inject wrong probability',key='ui_inject',on_click=set_candidate,args=(collection,record,True),width='stretch')
    top[1].button('Restore record facts',key='ui_restore',on_click=set_candidate,args=(collection,record,False),width='stretch')
    left,right = st.columns(2,gap='large')
    with left:
        with st.container(border=True, key='inv_card_candidate'):
            st.subheader('Editable candidate')
            text = st.text_area('Explanation to check',height=320,key='ui_candidate_text',label_visibility='collapsed')
            st.caption('The structured payload retains the correct record facts. This makes a displayed-text error observable.')
            if st.button('Check explanation',type='primary',key='ui_verify'):
                try:
                    result = emit(record,candidate=Explanation(text,render(record, policy_action=active_policy(collection, record)).payload),strict_prose=True,
                                  policy_action=active_policy(collection, record))
                    st.session_state['ui_verification'] = (candidate_identity(collection,record,text),result)
                except (TypeError,ValueError,RuntimeError) as error:
                    st.session_state.pop('ui_verification',None)
                    st.error('Checking failed. No verified output is claimed.')
                    st.caption(str(error))
    with right:
        with st.container(border=True, key='inv_card_checked'):
            st.subheader('Checked output')
            cached = st.session_state.get('ui_verification')
            if not cached or cached[0] != candidate_identity(collection,record,text):
                st.info('Check the current text to produce a verified output. Previous results do not apply after an edit.')
            else:
                result = cached[1]
                if result.replaced_by_template:
                    st.error('Candidate rejected')
                    st.success('Verified fallback emitted')
                    st.caption('The displayed candidate conflicts with the record. The deterministic replacement passes its own check.')
                else:st.success('Candidate accepted')
                st.text(result.text)
                with st.expander('What the verifier checked'):
                    report = result.rejected_verification or result.verification
                    st.dataframe([{key: (json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else '' if value is None else str(value)) for key, value in row.items()} for row in report.as_table()],hide_index=True,width='stretch')
                    st.json({'numeric_fidelity':report.numeric_fidelity,'directional_consistency':report.directional_consistency,'claim_recall':report.claim_recall,'unverifiable_rate':report.unverifiable_rate,'failed_metrics':report.failed_metrics,'fallback_passed':result.verification.passed})
    st.caption('Strict checking supports maintained claim patterns and record values. Arbitrary market prose and human usefulness remain unvalidated.')
    with st.expander('Complete deterministic indicator guide'):
        st.text(render_guided(record, policy_action=active_policy(collection, record)).text)
        st.caption('This guide uses the maintained definitions. No local language model is configured or called by opening this view.')
    st.caption('A prompted Phi-3-mini explainer with free-prose claim checking comes in Iteration 3 (FYP-2 mid); the QLoRA comparison in Iteration 4 (FYP-2 final).')

def walkthrough():
    summary, picker = st.columns([5, 2], gap='medium', vertical_alignment='center')
    with picker:
        collection, record, error = choose_case()
    if collection is None:
        st.error('Recorded evidence unavailable. No replacement decision is shown.')
        st.caption(str(error))
        return
    with summary:
        html(style.case_bar(record.ticker, data.day_label(record.session_date), record.horizon_days,
                            data.SOURCES[collection.source][0], active_policy(collection, record)))
    step = st.radio('Walkthrough stage',STEPS,horizontal=True,key='ui_step',label_visibility='collapsed')
    {'Onboarding':onboarding_view,'Decision':decision_view,'Evidence':evidence_view,'Risk profile':profile_view,'Explanation check':explanation_view}[step](collection,record)
    notes = {
        'Decision': 'Read the policy outcome first. The diagnostic class is not advice; confidence does not predict a return.',
        'Evidence': 'Feature values and SHAP describe model inputs and raw-score effects. News tone does not prove news is true or explain a price move.',
        'Risk profile': 'Capacity and tolerance set the confidence threshold. Both profile extremes abstain on these weak real records.',
        'Explanation check': 'The checker supports template sentence patterns. It does not verify arbitrary prose or the wisdom of a market decision.',
    }
    if step in notes:
        st.caption('What this means / limits: ' + notes[step])
    st.caption(f'Historical data date: {record.session_date}; horizon: {record.horizon_days} trading sessions; calibrated confidence: {record.confidence:.2%}; advisory status: educational research; no trades.')
    st.divider()
    index = STEPS.index(step)
    left,middle,right = st.columns([1,2,1],vertical_alignment='center')
    if index:left.button('Previous',key='ui_previous',on_click=navigate,args=('Walkthrough',STEPS[index-1]),width='stretch')
    middle.caption(f'Step {index+1} of {len(STEPS)}')
    if index<len(STEPS)-1:right.button('Next',key='ui_next',type='primary',on_click=navigate,args=('Walkthrough',STEPS[index+1]),width='stretch')
    else:right.button('See the research findings',key='ui_next',type='primary',on_click=navigate,args=('Findings',),width='stretch')


def unavailable(error):
    st.error('Recorded finding unavailable or invalid. No substitute value is shown.')
    st.caption(str(error))


def audit_view():
    try:
        audit = data.company_audit()
    except LOAD_ERRORS as error:
        return unavailable(error)
    companies = audit['companies']
    low = min(companies, key=lambda row: row['lowest_coverage'])
    floor = audit['thresholds']['C1_yearly_coverage_at_least']
    st.subheader(f"Seven-company audit: {len(audit['admitted'])} of {len(companies)} admitted")
    html(f'<p class="inv-lede">Every company passed every check. The lowest yearly news coverage was {low["lowest_coverage"]:.1%} '
         f'({low["ticker"]}, {low["lowest_year"]}), above the {floor:.0%} floor.</p>')
    with st.container(border=True, key='inv_card_audit'):
        html(style.chart_heading('News coverage by company and year',
                                 'Share of trading sessions with at least one kept headline. The outlined cell is each company’s lowest year.'))
        chart(charts.coverage_heatmap(companies))
    with st.expander('Audit details and thresholds'):
        st.dataframe([{'Company': row['ticker'], 'Headlines kept': row['headlines'], 'Sessions in window': row['sessions'],
                       'Sessions with news': row['sessions_with_news'],
                       'Lowest yearly coverage': f"{row['lowest_coverage']:.1%} ({row['lowest_year']})",
                       'Longest gap (sessions)': row['longest_gap'], 'Moved by actual-close cutoff': row['moved_by_cutoff'],
                       'Labels changed by dividend adjustment (1 / 5 session)': f"{row['labels_changed_1']} / {row['labels_changed_5']}",
                       'Split dates': ', '.join(row['split_dates']) or 'none', 'Admitted': 'yes' if row['admitted'] else 'no'}
                      for row in companies], hide_index=True, width='stretch')
        thresholds = audit['thresholds']
        st.write(f"Thresholds fixed before any download (rule commit {audit['rule_commit'][:7]}): under "
                 f"{thresholds['T1_midnight_share_below']:.0%} midnight-only timestamps; {thresholds['T3_tagged_share']:.0%} symbol tags; "
                 f"0 missing and 0 extra sessions; split-date moves under {thresholds['P2_split_move_below']:.0%}; at least "
                 f"{thresholds['C1_yearly_coverage_at_least']:.0%} coverage in every year; longest gap of "
                 f"{thresholds['C2_longest_gap_at_most']} sessions or fewer.")
        st.caption(f"Receipt evidence/company_audit_20261115.json, SHA-256 {audit['sha256'][:12]}.")


def gate_view():
    try:
        gate = data.gate_b()
    except LOAD_ERRORS as error:
        return unavailable(error)
    passed = gate['status'] == 'passed'
    st.subheader('Gate B on the seven-company panel: ' + ('passed' if passed else 'not passed'))
    met = {row['key']: row['met'] for row in gate['conditions']}
    html(f'<p class="inv-lede">{style.chip("Passed" if passed else "Not passed", "good" if passed else "bad")} '
         f'XGBoost {"beat" if met["B1"] else "did not beat"} the linear rule (B1) and the controls '
         f'{"behaved as required" if gate["b4_met"] else "did not behave as required"} (B4), but it '
         f'{"beat" if met["B2"] else "scored below"} the stratified random guesser (B2) and was '
         f'{"better" if met["B3"] else "worse"} calibrated than the class-frequency forecast (B3).</p>')
    tones = {'Met': charts.GOOD, 'Not met': charts.BAD}
    short = {'B1': 'B1 beats linear rule', 'B2': 'B2 beats chance', 'B3': 'B3 better calibrated'}
    rows = [{'label': f"{short.get(row['key'], row['key'])}|{'met' if row['met'] else 'not met'}",
             'value': row['value'], 'lo': row['lo'], 'hi': row['hi'], 'tone': 'Met' if row['met'] else 'Not met',
             'detail': f"{row['measure']}: {data.signed(row['value'])} [{data.signed(row['lo'])}, {data.signed(row['hi'])}]"}
            for row in gate['conditions']]
    brief = {'permuted_1_session': 'Permuted labels, 1 session', 'permuted_5_session': 'Permuted labels, 5 sessions',
             'canary_5_session': 'Leak canary, 5 sessions'}
    controls = [{'label': f"{brief.get(row['key'], row['name'])}|{row['verdict']}, required {row['required']}",
                 'value': row['value'], 'lo': row['lo'], 'hi': row['hi'],
                 'tone': 'As required' if row['verdict'] == row['required'] else 'Not as required',
                 'detail': f"{row['name']}: {data.signed(row['value'])} [{data.signed(row['lo'])}, {data.signed(row['hi'])}]"}
                for row in gate['controls']]
    left, right = st.columns(2, gap='medium')
    with left:
        with st.container(border=True, key='inv_card_gate_conditions'):
            html(style.chart_heading('Conditions B1 to B3, five sessions', 'Met only when the whole 95% interval lies above zero.'))
            spread = max(max(abs(r['lo']), abs(r['hi'])) for r in rows) * 1.3
            chart(charts.intervals(rows, x_title='Difference, 95% interval', domain=[-spread, spread], tones=tones))
            st.caption('B1 compares macro-F1 with the linear rule, B2 with a stratified random guesser; '
                       'B3 compares Brier scores with the class-frequency forecast.')
    with right:
        with st.container(border=True, key='inv_card_gate_controls'):
            html(style.chart_heading('B4: the controls', 'Shuffled labels must stay at chance; the deliberate leak must be caught.'))
            high = max(r['hi'] for r in controls)
            ticks = [step / 10 for step in range(0, int(high * 10) + 1)]
            chart(charts.intervals(controls, x_title='Macro-F1 lift over chance, 95% interval', domain=[-0.06, high * 1.12],
                                   tones={'As required': charts.GOOD, 'Not as required': charts.BAD}, band=(-0.03, 0.03),
                                   band_label='Alert threshold of ±0.03', axis_values=ticks, axis_format='+.1f'))
            st.caption('B4 ' + ('met' if gate['b4_met'] else 'not met') + '. The grey band is the ±0.03 alert threshold.')
    folds = gate['folds']
    below = sum(fold['xgboost'] < fold['random'] for fold in folds)
    headline = gate['headline']
    with st.container(border=True, key='inv_card_gate_folds'):
        html(style.chart_heading('Macro-F1 in each test block',
                                 f"XGBoost scored below the random guesser in {below} of {len(folds)} blocks; the linear rule "
                                 f"({headline['linear_macro_f1']:.4f} on average) is lower still, which is why B1 is met."))
        chart(charts.fold_lines(folds))
        st.caption(f"Averages: XGBoost {headline['xgboost_macro_f1']:.4f}, linear rule {headline['linear_macro_f1']:.4f}, "
                   f"random {headline['random_macro_f1']:.4f}. {gate['rows']['5']:,} rows at five sessions across "
                   f"{len(gate['companies'])} companies.")
    with st.expander('All arms, calibration and per-block detail'):
        st.dataframe([{'Condition': row['key'], 'What is compared': row['measure'], 'Value': round(row['value'], 4),
                       '95% interval': f"[{row['lo']:+.4f}, {row['hi']:+.4f}]", 'Met': 'yes' if row['met'] else 'no'}
                      for row in gate['conditions']]
                     + [{'Condition': 'B4', 'What is compared': row['name'] + ', lift over chance', 'Value': round(row['value'], 4),
                         '95% interval': f"[{row['lo']:+.4f}, {row['hi']:+.4f}]",
                         'Met': f"{row['verdict']} (required {row['required']})"} for row in gate['controls']],
                     hide_index=True, width='stretch')
        st.dataframe([{'Arm': row['arm'], 'Horizon (sessions)': row['horizon'], 'Macro-F1': round(row['macro_f1'], 4),
                       'Chance': round(row['chance'], 4), 'Lift': round(row['lift'], 4), '95% interval': f"[{row['lo']:+.4f}, {row['hi']:+.4f}]",
                       'Verdict': row['verdict']} for row in gate['arms']], hide_index=True, width='stretch')
        st.dataframe([{'Calibration fold': row['fold'], 'Temperature': round(row['temperature'], 2), 'At upper bound': row['at_upper_bound'],
                       'Calibrated Brier': round(row['calibrated_brier'], 4), 'Class-frequency Brier': round(row['class_frequency_brier'], 4),
                       'Mean top probability': round(row['mean_top_probability'], 4)} for row in gate['calibration']],
                     hide_index=True, width='stretch')
        st.dataframe([{'Test block': f"{fold['start']} to {fold['end']}", 'Rows': fold['rows'],
                       'Predicted Buy / Hold / Sell': f"{fold['predicted']['Buy']} / {fold['predicted']['Hold']} / {fold['predicted']['Sell']}",
                       'True Buy / Hold / Sell': f"{fold['true']['Buy']} / {fold['true']['Hold']} / {fold['true']['Sell']}",
                       'Scaler fallback': ', '.join(fold['scaling_fallback']) or 'none'} for fold in folds], hide_index=True, width='stretch')
        one = gate['one_session']
        st.write(f"The one-session horizon is reported and decides nothing: XGBoost {one['xgboost_macro_f1']:.4f}, linear rule "
                 f"{one['linear_macro_f1']:.4f}, random {one['random_macro_f1']:.4f}.")
        st.caption(f"Receipt evidence/panel_gate_b_20261115_run01.json (run {gate['run_id']}), SHA-256 {gate['sha256'][:12]}; "
                   'its run files are checked against the hashes it records.')


def c3_view():
    try:
        c3 = data.c3_divergence()
    except LOAD_ERRORS as error:
        return unavailable(error)
    primary = c3['primary']
    no_value = c3['outcome'] == 'no_measurable_value'
    outcome = 'No measurable value' if no_value else c3['outcome'].replace('_', ' ').capitalize()
    st.subheader('C3, news versus Reddit divergence: ' + outcome.lower())
    html(f'<p class="inv-lede">{style.chip(outcome, "neutral")} Adding Reddit sentiment and its divergence from news changed '
         f"macro-F1 by {data.signed(primary['mean_difference'])} at five sessions (NSD minus N), 95% interval "
         f"{data.signed(primary['ci_lo'])} to {data.signed(primary['ci_hi'])}"
         + (', which includes zero.' if primary['ci_lo'] <= 0 <= primary['ci_hi'] else '.') + '</p>')
    rows = []
    for arm in c3['arms']:
        if arm['lo'] is None:
            label = f"{arm['arm']}, reference|macro-F1 {arm['macro_f1']:.4f}"
            detail = f"{arm['meaning']}: reference arm, macro-F1 {arm['macro_f1']:.4f}"
            tone = 'Reference arm'
        else:
            label = f"{arm['arm']}" + (', primary test' if arm['primary'] else '') + f"|macro-F1 {arm['macro_f1']:.4f}"
            detail = f"{arm['meaning']}: {data.signed(arm['value'])} [{data.signed(arm['lo'])}, {data.signed(arm['hi'])}]"
            tone = 'Primary test' if arm['primary'] else 'Other arms'
        rows.append({'label': label, 'value': arm['value'], 'lo': arm['lo'], 'hi': arm['hi'], 'tone': tone, 'detail': detail})
    spread = max(max(abs(r['lo']), abs(r['hi'])) for r in rows if r['lo'] is not None) * 1.3
    left, right = st.columns([3, 2], gap='medium')
    with left:
        with st.container(border=True, key='inv_card_c3'):
            html(style.chart_heading('Each arm against N, five sessions', 'Difference in macro-F1 from the news-and-technical arm N, with 95% intervals.'))
            chart(charts.intervals(rows, x_title='Macro-F1 difference from N, 95% interval', domain=[-spread, spread], axis_format='+.3f',
                                   tones={'Reference arm': style.MUTED, 'Primary test': style.BLUE, 'Other arms': charts.QUIET}))
            st.caption('N: news and technical inputs. NS adds Reddit sentiment; NSD adds the news-minus-Reddit divergence; '
                       'NDT adds the news-minus-technical divergence. A measurable value needed the NSD interval above zero, '
                       'with the canary LEAK and both permuted controls PASS.')
    with right:
        subreddits = [name for name in c3['mentions_by_subreddit']]
        html(style.tiles([
            ('Company mentions', f"{c3['mentions']:,}", 'Reddit titles matched to the seven companies.', style.PURPLE, ''),
            ('Test rows with a social value', f"{c3['coverage']['5']:.1%}", 'Five-session test rows; the rule needed at least 20%.', style.BLUE, ''),
            ('Subreddits', str(len(subreddits)), 'r/' + ', r/'.join(subreddits) + '.', style.GREEN, ''),
        ]))
    with st.expander('Arms, tests and social data'):
        st.dataframe([{'Arm': arm['arm'], 'Inputs': arm['meaning'], 'Macro-F1, 5 sessions': round(arm['macro_f1'], 4),
                       'Calibrated Brier, 5 sessions': round(arm['brier'], 4)} for arm in c3['arms']], hide_index=True, width='stretch')
        st.dataframe([{'Comparison': row['comparison'], 'Horizon (sessions)': row['horizon_days'],
                       'Mean difference': round(row['mean_difference'], 4), '95% interval': f"[{row['ci_lo']:+.4f}, {row['ci_hi']:+.4f}]"}
                      for row in c3['tests']], hide_index=True, width='stretch')
        posts = ', '.join(f'r/{name} {count:,}' for name, count in c3['posts_by_subreddit'].items())
        st.write(f"Posts in the snapshot by subreddit: {posts}. Rule version 2 ({c3['rule_file']}) leaves out "
                 f"{c3['left_out']:,} r/wallstreetbets posts, because that download stopped before its company searches finished. "
                 'Iteration 3 reruns C3 under rule version 1, with all four subreddits, once that download completes.')
        controls = c3['controls']
        st.write('Controls from the Gate B run: ' + '; '.join(f"{name.replace('_', ' ')} {value['verdict']} ({data.signed(value['lift'])})"
                                                          for name, value in controls.items()) + '.')
        st.caption(f"Receipt evidence/c3_divergence_20261129_run01.json (run {c3['run_id']}), SHA-256 {c3['sha256'][:12]}; "
                   'its run file is checked against the hash it records.')


def findings():
    html(style.eyebrow('Iteration 2 · seven companies · committed receipts'))
    st.title('What Iteration 2 found')
    html('<p class="summary">Three results, each read from its committed receipt. Nothing here is recomputed or retrained.</p>')
    html(headline_tiles())
    choice = st.radio('Finding', FINDINGS, horizontal=True, key='ui_finding', label_visibility='collapsed')
    {'Company audit': audit_view, 'Gate B': gate_view, 'C3 divergence': c3_view}[choice]()
    st.caption('Historical walk-forward study on 2018 to 2023 data. These results describe the research, not market performance, and give no advice.')


def leakage_view():
    html(style.eyebrow('At Mid-1 · NVDA only · 12 October run'))
    st.header('The deliberate leak fires')
    payload,primary = data.leakage_results()
    clean,canary = primary['A_CLEAN'],primary['D_CENTRED']
    cols = st.columns(3)
    cols[0].metric('Clean macro-F1',f"{clean['macro_f1']:.4f}")
    cols[1].metric('Random comparator',f"{clean['chance']:.4f}")
    cols[2].metric('Canary lift',f"{canary['lift']:+.4f}")
    st.write('The centred-window control deliberately looks into the future. The clean five-session arm scores below its random comparator.')
    st.dataframe([{'Arm':'Clean','Lift':clean['lift'],'CI lower':clean['ci_lo'],'CI upper':clean['ci_hi'],'Verdict':clean['verdict']},{'Arm':'Deliberate centred leak','Lift':canary['lift'],'CI lower':canary['ci_lo'],'CI upper':canary['ci_hi'],'Verdict':canary['verdict']}],hide_index=True,width='stretch')
    st.caption('Recorded 12 October experiment, six expanding folds. Revision-conservative timestamps do not prove historical vendor availability. The seven-company result is under Research findings.')
    with st.expander('All arms, both horizons and recorded chart'):
        st.dataframe(payload['results'],hide_index=True,width='stretch')
        st.image(str(data.FRESH/'harness_alpaca/arms_lift_alpaca.png'))
        st.caption('The news-bucket change remains a lag ablation, not proven use before publication.')
    with st.expander('Live labelled feature-level failure check'):
        st.caption('Synthetic fixtures only. This checks causality functions without training a model.')
        if st.button('Run feature boundary checks',key='ui_feature_check'):
            from investify.features.causality_audit import run_audit
            result = run_audit()
            if result['all_checks_passed']:st.success(f"{result['checks_passed']}/{len(result['checks'])} checks passed; {result['deliberate_mutations_detected']} deliberately centred mutations detected.")
            else:st.error('A feature boundary check failed.')
            st.dataframe(result['checks'],hide_index=True,width='stretch')

def social_view():
    html(style.eyebrow('At Mid-1 · MSFT posts · 13 October study'))
    st.header('Original sentiment models on the same posts')
    benchmark,usable,result = data.social_comparison()
    st.caption(f"{len(benchmark['posts'])} acquired MSFT posts, {len(usable)} usable reference labels, {result['heldout_posts']} held out.")
    if not result['comparison_ready']:
        st.warning('Paired comparison unavailable. Failed/missing outputs are not neutral predictions.')
        return
    rows = [{'Candidate':'CryptoBERT' if c['model_id']=='ElKulako/cryptobert' else 'Cardiff','Macro-F1 agreement':c['quality_metrics']['macro_f1'],'Coverage':f"{c['completed_posts']}/{result['heldout_posts']}",'Errors':c['error_posts']} for c in result['results']]
    st.dataframe(rows,hide_index=True,width='stretch')
    st.bar_chart(pd.DataFrame(rows),x='Candidate',y='Macro-F1 agreement',color=style.BLUE,height=230)
    st.warning('Reference-label agreement from a single labeling pass. Independent validation is unmeasured; only two held-out references are negative.')
    st.write('Cardiff leads this exploratory comparison and is the model C3 used for Reddit titles in Iteration 2.')
    with st.expander('Original identities, receipts and limits'):
        st.json(result)
        st.download_button('Download recorded comparison',json.dumps(result,indent=2),file_name='recorded_social_comparison.json',mime='application/json',key='ui_social_download')

def teacher_view():
    from app.tabs.teacher_study import load_study
    html(style.eyebrow('At Mid-1 · explanation dataset pilot'))
    st.header('Teacher construction pilot')
    plan,result,prose,exports = load_study()
    st.write(f"{result['accepted']} accepted examples: four training and two validation. Phi-3-mini remains untrained.")
    selected = st.selectbox('Archived example',[r['record_id'] for r in result['outcomes']],key='ui_teacher_record')
    st.text(prose[selected])
    st.caption('Actual assistant-written controlled prose, checked against archived records. The exact serving revision is unavailable.')
    with st.expander('Verification and training exports'):
        st.dataframe([{'record':r['record_id'],'split':r['split'],'status':r['status']} for r in result['outcomes']],hide_index=True,width='stretch')
        for split in ('train','validation'):
            st.download_button('Download '+split+' examples',exports[split],file_name='teacher_'+split+'.jsonl',key='ui_teacher_'+split)
    st.warning('All source decisions are Buy. Student-training efficacy and human understanding remain unmeasured.')

def experiments():
    choice = st.radio('Research study',['Leakage audit','Sentiment comparison','Teacher pilot'],horizontal=True,key='ui_study',label_visibility='collapsed')
    try:{'Leakage audit':leakage_view,'Sentiment comparison':social_view,'Teacher pilot':teacher_view}[choice]()
    except (OSError,KeyError,TypeError,ValueError,RuntimeError) as error:
        st.error('Recorded study evidence unavailable or invalid. No substitute score is shown.')
        st.caption(str(error))

def design():
    html(style.eyebrow('Architecture · requirements · code'))
    st.header('Design connected to the code')
    st.write('The live UI reads recorded evidence and calls the same context, profile and verification modules used in the tests.')
    if (ASSETS/'components.svg').exists():st.image(str(ASSETS/'components.svg'))
    with st.expander('Domain model'):
        if (ASSETS/'domain.svg').exists():st.image(str(ASSETS/'domain.svg'))
    with st.expander('Core code walkthrough'):
        st.markdown("""- `decision_record.py`: validates probability, feature and attribution invariants.
- `explain/context.py`: exposes maintained feature meanings and missing-data limits.
- `explain/verifier.py`: checks displayed claims and JSON independently.
- `explain/pipeline.py`: retains rejection and verifies fallback.
- `risk_profile_gl.py`: score five capacity and thirteen tolerance answers; apply a separate confidence requirement.
- `multiclass_calibration.py`: fit one temperature on available earlier outcomes.
- `panel/`: Iteration 2 seven-company audit, actual-close news cutoff, panel harness, Gate B and the C3 ablation.
- `service/`: the FastAPI research service with access control, rate limits and security headers.""")
    st.caption('The report explains the architecture decisions and remaining integrations.')
