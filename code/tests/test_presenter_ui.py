"""Current rebuilt UI checks using real Streamlit and retained experiment records."""
import json
import sys
from pathlib import Path
from unittest.mock import patch
import unittest
import pandas as pd
from streamlit.testing.v1 import AppTest
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'src'))
from app import presenter_charts as charts, presenter_data as data  # noqa: E402 - local source paths must be installed first.
from investify.explain.context import build_context  # noqa: E402
from investify.risk_profile_gl import apply_risk_policy, example_answers, score_profile  # noqa: E402

CAPACITY = {'horizon':'5+ years','buffer':'6+ months','stability':'Salaried and stable','dependants':'0','age':'18-30'}
ADVICE = ('you should', 'buy now', 'sell now', 'we recommend', 'i recommend', 'recommend buying', 'recommend selling',
          'strong buy', 'strong sell', 'guaranteed', 'go long', 'go short', 'time to buy', 'time to sell', 'should invest')


def example_profile(level):
    return score_profile(CAPACITY, example_answers(level))


def iso_days(prices):
    return [str(value)[:10] for value in prices['date']]

class PresenterUiTests(unittest.TestCase):
    def app(self):
        app = AppTest.from_file(str(ROOT/'app/streamlit_app.py'),default_timeout=30).run()
        self.assertFalse(app.exception)
        return app

    def walkthrough(self,step='Decision'):
        app = self.app()
        app.button(key='ui_begin').click().run()
        if any(r.key == 'ui_step' for r in app.radio):
            app.radio(key='ui_step').set_value(step).run()
        self.assertFalse(app.exception)
        return app

    def test_overview_has_one_primary_route_and_no_hidden_research_widgets(self):
        app = self.app()
        self.assertEqual(app.session_state['ui_page'],'Overview')
        self.assertFalse(app.selectbox)
        self.assertFalse(app.metric)
        self.assertTrue(any('Five trading-session' in m.value for m in app.markdown))

    def test_walkthrough_renders_only_the_selected_step(self):
        app = self.walkthrough()
        self.assertTrue(any(m.label=='Policy outcome' and m.value=='No recommendation (Observe)' for m in app.metric))
        self.assertTrue(any(c.value=='Diagnostic class: Buy' for c in app.caption))
        self.assertFalse(any(b.key=='ui_verify' for b in app.button))
        app.button(key='ui_next').click().run()
        self.assertEqual(app.radio(key='ui_step').value,'Evidence')
        self.assertFalse(any(m.label=='Policy outcome' for m in app.metric))
        self.assertEqual(len(app.selectbox(key='ui_feature').options),5)
        app.button(key='ui_previous').click().run()
        self.assertEqual(app.radio(key='ui_step').value,'Decision')
        self.assertFalse(app.exception)

    def test_both_fresh_and_preserved_experiments_are_selectable(self):
        app = self.walkthrough()
        for source in data.SOURCES:
            app.selectbox(key='ui_source').set_value(source).run()
            self.assertFalse(app.exception)
            expected = data.load_cases(source).records[app.selectbox(key='ui_session').value]
            self.assertTrue(any(m.label=='Calibrated probability' and m.value==f'{expected.confidence:.1%}' for m in app.metric))

    def test_all_feature_families_remain_inspectable(self):
        app = self.walkthrough('Evidence')
        app.radio(key='ui_family').set_value('News sentiment').run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.selectbox(key='ui_feature').options),6)
        self.assertTrue(any('separate social study' in c.value for c in app.caption))
        app.radio(key='ui_family').set_value('Technical analysis').run()
        self.assertFalse(app.exception)

    def test_profiles_are_explicit_unanswered_and_can_be_cleared(self):
        app = self.walkthrough('Risk profile')
        self.assertTrue(all(app.selectbox(key='ui_profile_'+k).value is None for k in ('horizon','buffer','stability','dependants','age')))
        self.assertFalse(any('Profile comparison' in m.label for m in app.metric))
        app.button(key='ui_cautious').click().run()
        self.assertTrue(any(m.label=='Risk allowance R' and m.value=='0.000' for m in app.metric))
        self.assertTrue(any(m.label=='Profile outcome' and m.value=='Observe' for m in app.metric))
        app.button(key='ui_tolerant').click().run()
        self.assertTrue(any(m.label=='Risk allowance R' and m.value=='1.000' for m in app.metric))
        self.assertTrue(any('Required confidence 50.0%' in c.value for c in app.caption))
        self.assertTrue(any('model class Buy' in c.value for c in app.caption))
        app.button(key='ui_clear_profile').click().run()
        self.assertFalse(any('Profile comparison' in m.label for m in app.metric))
        self.assertFalse(app.exception)

    def test_profile_change_invalidates_verified_explanation_context(self):
        app = self.walkthrough('Risk profile')
        app.button(key='ui_cautious').click().run()
        app.radio(key='ui_step').set_value('Explanation check').run()
        app.button(key='ui_verify').click().run()
        self.assertTrue(any(item.value == 'Candidate accepted' for item in app.success))
        app.radio(key='ui_step').set_value('Risk profile').run()
        app.button(key='ui_tolerant').click().run()
        app.radio(key='ui_step').set_value('Explanation check').run()
        self.assertFalse(any(item.value == 'Candidate accepted' for item in app.success))
        self.assertFalse(app.exception)

    def test_profile_policy_is_available_without_fitting_a_new_comparator(self):
        app = self.walkthrough('Risk profile')
        app.button(key='ui_tolerant').click().run()
        widget = app.selectbox(key='ui_session')
        widget.set_value(widget.options[0]).run()
        self.assertFalse(app.exception)
        self.assertTrue(any(m.label == 'Risk allowance R' and m.value == '1.000' for m in app.metric))
        self.assertTrue(any(m.label == 'Profile outcome' for m in app.metric))

    def test_wrong_visible_probability_is_rejected_with_verified_fallback(self):
        app = self.walkthrough('Explanation check')
        app.button(key='ui_inject').click().run()
        self.assertIn('1.00%',app.text_area(key='ui_candidate_text').value)
        app.button(key='ui_verify').click().run()
        self.assertFalse(app.exception)
        self.assertTrue(any(m.value=='Candidate rejected' for m in app.error))
        self.assertTrue(any(m.value=='Verified fallback emitted' for m in app.success))
        self.assertFalse(any('1.00%' in m.value for m in app.text))

    def test_candidate_edits_invalidate_the_visible_verification(self):
        app = self.walkthrough('Explanation check')
        app.button(key='ui_verify').click().run()
        self.assertTrue(any(m.value=='Candidate accepted' for m in app.success))
        app.text_area(key='ui_candidate_text').set_value('Unverified edited text.').run()
        self.assertFalse(any(m.value=='Candidate accepted' for m in app.success))
        self.assertTrue(any('Previous results do not apply' in m.value for m in app.info))

    def test_case_change_resets_candidate_and_cannot_publish_stale_output(self):
        app = self.walkthrough('Explanation check')
        app.button(key='ui_verify').click().run()
        widget=app.selectbox(key='ui_session')
        widget.set_value(widget.options[-2]).run()
        self.assertFalse(app.exception)
        self.assertFalse(any(m.value=='Candidate accepted' for m in app.success))
        self.assertIn(widget.options[-2],app.text_area(key='ui_candidate_text').value)

    def test_invalid_records_are_visible_without_a_fake_decision(self):
        with patch('app.presenter_data.load_cases',side_effect=ValueError('Labelled invalid input')):
            app = self.walkthrough()
            self.assertTrue(any('Recorded evidence unavailable' in m.value for m in app.error))
            self.assertFalse(any(m.label=='Policy outcome' for m in app.metric))

    def test_recorded_experiments_render_scores_without_model_inference(self):
        app = self.app()
        app.button(key='ui_open_experiments').click().run()
        self.assertTrue(any(m.label=='Clean macro-F1' and m.value=='0.2843' for m in app.metric))
        app.radio(key='ui_study').set_value('Sentiment comparison').run()
        self.assertFalse(app.exception)
        self.assertTrue(any('Independent validation is unmeasured' in m.value for m in app.warning))
        table=next(t.value for t in app.dataframe if 'Macro-F1 agreement' in t.value.columns)
        self.assertAlmostEqual(table.iloc[0]['Macro-F1 agreement'],0.25641025641025644)
        self.assertAlmostEqual(table.iloc[1]['Macro-F1 agreement'],0.6015873015873016)
        app.radio(key='ui_study').set_value('Teacher pilot').run()
        self.assertFalse(app.exception)
        self.assertTrue(any('Phi-3-mini remains untrained' in m.value for m in app.markdown))

    def test_failed_study_load_withholds_comparison_scores(self):
        app = self.app();app.button(key='ui_open_experiments').click().run()
        with patch('app.presenter_data.social_comparison',side_effect=ValueError('Labelled invalid bundle')):
            app.radio(key='ui_study').set_value('Sentiment comparison').run()
            self.assertTrue(any('No substitute score' in m.value for m in app.error))
            self.assertFalse(app.dataframe)

    def test_fresh_calibration_diagnosis_has_the_actual_map_bounds(self):
        app = self.walkthrough()
        app.selectbox(key='ui_source').set_value('fresh_frozen').run()
        self.assertTrue(any('0.5345' in m.value and '0.3140' in m.value for m in app.markdown))
        collection = data.load_cases('fresh_refit')
        result = data.calibration_diagnosis(collection)
        self.assertEqual(result['unconditionally_dominant_class'], 'Buy')
        self.assertEqual(result['calibrated_evaluation_rows'], 186)
        with self.assertRaises(ValueError):
            data.calibration_diagnosis(data.load_cases('alpaca'))

    def test_stale_calibration_diagnosis_is_withheld(self):
        import copy
        collection = data.load_cases('fresh_frozen')
        receipt = data.read_json(ROOT.parent / 'evidence/calibration_global_bounds_20261013.json')
        altered = copy.deepcopy(receipt)
        altered['results']['engine_frozen_alpaca']['trace_sha256'] = '0' * 64
        with patch('app.presenter_data.read_json', return_value=altered):
            with self.assertRaisesRegex(ValueError, 'does not match'):
                data.calibration_diagnosis(collection)
        with patch('app.presenter_data.calibration_diagnosis', side_effect=ValueError('Labelled stale trace')):
            app = self.walkthrough()
            app.selectbox(key='ui_source').set_value('fresh_frozen').run()
            self.assertTrue(any('diagnosis unavailable' in m.value for m in app.info))
            self.assertTrue(any(c.value == 'Diagnostic class: Buy' for c in app.caption))

    def test_onboarding_precedes_the_decision_and_discloses_purpose_risks_and_status(self):
        app = self.app()
        app.button(key='ui_begin').click().run()
        self.assertEqual(app.radio(key='ui_step').value, 'Onboarding')
        self.assertTrue(any('does not execute trades' in m.value for m in app.markdown))
        self.assertTrue(any('lose money' in w.value for w in app.warning))
        app.button(key='ui_next').click().run()
        self.assertEqual(app.radio(key='ui_step').value, 'Decision')

    def test_each_walkthrough_step_has_advisory_date_horizon_and_limits(self):
        app = self.walkthrough()
        for step in ('Decision', 'Evidence', 'Risk profile', 'Explanation check'):
            app.radio(key='ui_step').set_value(step).run()
            self.assertFalse(app.exception)
            captions = '\n'.join(c.value for c in app.caption)
            self.assertIn('What this means / limits:', captions)
            self.assertIn('Historical data date:', captions)
            self.assertIn('trading sessions; calibrated confidence:', captions)
            self.assertIn('advisory status: educational research; no trades.', captions)

    def test_abstaining_explanation_and_fallback_keep_policy_outcome(self):
        app = self.walkthrough('Explanation check')
        self.assertIn('Policy outcome: Observe.', app.text_area(key='ui_candidate_text').value)
        self.assertIn('diagnostic class for session', app.text_area(key='ui_candidate_text').value)
        app.button(key='ui_inject').click().run()
        app.button(key='ui_verify').click().run()
        self.assertTrue(any('Policy outcome: Observe.' in t.value for t in app.text))
        self.assertFalse(app.exception)

    def test_design_names_current_profile_file_and_explainer_schedule(self):
        app = self.app()
        app.button(key='ui_open_design').click().run()
        text = '\n'.join(m.value for m in app.markdown)
        self.assertIn('risk_profile_gl.py', text)
        self.assertNotIn('risk_comparator.py', text)
        self.assertFalse(any('student ownership' in c.value for c in app.caption))

    def test_price_window_holds_the_sixty_sessions_up_to_the_decision_day(self):
        record = data.load_cases('temperature_frozen').records['2023-12-21']
        window = data.price_window(record.ticker, record.session_date, horizon=record.horizon_days)
        prices = data.load_prices('NVDA')
        expected = [day for day in sorted(iso_days(prices)) if day <= record.session_date][-60:]
        self.assertEqual(list(window.bars['date']), expected)
        self.assertEqual(list(window.bars['offset']), list(range(-59, 1)))
        self.assertEqual((window.short_by, window.dropped, window.horizon), (0, 0, 5))
        source = prices.assign(day=iso_days(prices)).set_index('day')
        for column in ('open', 'high', 'low', 'close', 'volume'):
            self.assertEqual(list(window.bars[column]), [float(source.loc[day, column]) for day in expected])
        last = window.bars.iloc[-1]
        # The overlays reproduce the record's own technical inputs on the decision day.
        self.assertAlmostEqual((last['close'] - last['lower']) / (last['upper'] - last['lower']), record.feature_vector['bollinger_pos'], places=9)
        self.assertAlmostEqual((last['close'] - last['sma200']) / last['sma200'], record.feature_vector['dist_sma200'], places=9)

    def test_price_window_and_chart_use_no_date_after_the_decision(self):
        record = data.load_cases('temperature_frozen').records['2023-12-21']
        prices = data.load_prices('NVDA')
        days = iso_days(prices)
        later = sorted(day for day in days if day > record.session_date)[:record.horizon_days]
        self.assertEqual(len(later), 5)  # the store holds the label window; the view must not show it
        window = data.price_window('NVDA', record.session_date, horizon=record.horizon_days)
        self.assertTrue(all(day <= record.session_date for day in window.bars['date']))
        price, volume = charts.candlestick(window, bollinger=True, average=True)
        spec = json.dumps([price.to_dict(), volume.to_dict()])
        label = window.label_window_text()
        self.assertIn('Next 5 sessions', label)
        for day in later:
            self.assertNotIn(day, spec)
            self.assertNotIn(day, label)
            self.assertNotIn(data.day_label(day), label)
            self.assertNotIn(data.day_label(day), spec)
        altered = prices.copy()  # Labelled fixture: every later bar is changed.
        altered.loc[[day > record.session_date for day in days], ['open', 'high', 'low', 'close']] = 1e6
        pd.testing.assert_frame_equal(data.price_window('NVDA', record.session_date, prices=altered).bars, window.bars)

    def test_price_window_reports_missing_bars_and_short_history(self):
        prices = data.load_prices('NVDA')
        days = iso_days(prices)
        labelled = prices.copy()  # Labelled fixture: one bar loses its close.
        labelled.loc[days.index('2023-12-01'), 'close'] = float('nan')
        window = data.price_window('NVDA', '2023-12-21', prices=labelled)
        self.assertEqual((window.dropped, len(window.bars)), (1, 60))
        self.assertNotIn('2023-12-01', set(window.bars['date']))
        early = data.price_window('NVDA', '2018-01-10')
        self.assertEqual(len(early.bars), days.index('2018-01-10') + 1)
        self.assertEqual(early.short_by, 60 - len(early.bars))
        self.assertTrue(early.bars['sma200'].isna().all())
        for ticker, day in (('NVDA', '2023-12-23'), ('NVDA', '2024-01-02'), ('MSFT', '2023-12-21'), ('../NVDA', '2023-12-21')):
            with self.subTest(ticker=ticker, day=day), self.assertRaises(ValueError):
                data.price_window(ticker, day)
        with patch('app.presenter_data.price_window', side_effect=ValueError('Labelled missing price fixture')):
            app = self.walkthrough()
            self.assertTrue(any('Price history is unavailable' in item.value for item in app.info))
            self.assertTrue(any(m.label == 'Policy outcome' for m in app.metric))

    def test_evidence_chart_overlays_can_be_switched_off(self):
        app = self.walkthrough('Evidence')
        charts_before = len(app.get('vega_lite_chart'))
        self.assertGreaterEqual(charts_before, 3)
        app.toggle(key='ui_overlay_bollinger').set_value(False).run()
        app.toggle(key='ui_overlay_average').set_value(False).run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.get('vega_lite_chart')), charts_before)
        self.assertTrue(any('historical context only' in m.value for m in app.markdown))

    def test_helper_answers_quote_the_record_and_policy_exactly(self):
        record = data.load_cases('temperature_frozen').records['2023-12-21']
        labels = {row['feature']: row['label'] for row in build_context(record, corpus='temperature_frozen')['features']}
        answers = {key: data.helper_answer(key, record, source='temperature_frozen').text for key in data.HELPER_KEYS}
        for name, value in record.probabilities.items():
            self.assertIn(f'{name} {value:.2%}', answers['why'])
            self.assertIn(f'{name} {value:.2%}', answers['sure'])
        self.assertIn('Buy at 33.34%', answers['why'])
        self.assertIn('would require 50.00%', answers['why'])
        for c in record.top_k:
            self.assertIn(f"{labels[c.name]} = ", answers['inputs'])
            self.assertIn(f'{c.shap_value:+.4f}'.replace('-', '−') + f', {c.direction} Buy', answers['inputs'])
        self.assertIn('MACD histogram = 0.0963: +0.1874, supports Buy', answers['inputs'])
        self.assertIn('Headline count = 10: −0.1312, opposes Buy', answers['inputs'])
        self.assertIn('leads the next one by 0.01 percentage points', answers['sure'])
        self.assertIn('50.00% at R = 1, is 16.66 percentage points higher', answers['change'])
        for level, allowance in ((0, 0.0), (2, 1.0)):
            profile = example_profile(level)
            self.assertEqual(profile.score, allowance)
            policy = apply_risk_policy(record, profile, eligible_model=True)
            answer = data.helper_answer('why', record, source='temperature_frozen', profile=profile)
            self.assertEqual(answer.question, 'Why is it ' + policy['profile_action'] + '?')
            self.assertIn(f"{policy['minimum_confidence']:.2%}", answer.text)
            self.assertIn(f'R = {allowance:.3f}', answer.text)
        fresh = data.load_cases('fresh_frozen').records['2023-12-21']
        self.assertIn('diagnosed failure', data.helper_answer('why', fresh, source='fresh_frozen').text)

    def test_helper_answers_never_give_advice(self):
        profiles = (None, example_profile(0), example_profile(2))
        for source in data.SOURCES:
            collection = data.load_cases(source)
            sessions = sorted(collection.records)
            for session in (sessions[0], sessions[len(sessions) // 2], sessions[-1]):
                for profile in profiles:
                    for key in data.HELPER_KEYS:
                        text = data.helper_answer(key, collection.records[session], source=source, profile=profile).text.lower()
                        for phrase in ADVICE:
                            self.assertNotIn(phrase, text, (source, session, key))
        now = data.helper_answer('now', collection.records[session], source=source).text
        self.assertIn('gives no buy or sell advice', now)
        self.assertIn('open Evidence', now)

    def test_decision_helper_answers_in_the_walkthrough(self):
        app = self.walkthrough()
        helper = app.pills(key='ui_helper')
        self.assertEqual(list(helper.options), [data.helper_question(key) for key in data.HELPER_KEYS])
        helper.set_value('why').run()
        self.assertFalse(app.exception)
        text = '\n'.join(m.value for m in app.markdown)
        self.assertIn('Buy at 33.34%', text)
        self.assertIn('would require 50.00%', text)
        captions = '\n'.join(c.value for c in app.caption)
        self.assertIn('built by fixed rules', captions)
        self.assertIn('Iteration 3', captions)
        app.pills(key='ui_helper').set_value('now').run()
        self.assertTrue(any('gives no buy or sell advice' in m.value for m in app.markdown))

    def test_findings_loaders_equal_the_committed_receipts(self):
        evidence = ROOT.parent / 'evidence'
        audit_receipt = json.loads((evidence / 'company_audit_20261115.json').read_text(encoding='utf-8'))
        audit = data.company_audit()
        self.assertEqual(audit['admitted'], audit_receipt['admitted'])
        self.assertEqual(len(audit['companies']), 7)
        for row in audit['companies']:
            company = audit_receipt['companies'][row['ticker']]
            yearly = company['checks']['C1_yearly_coverage']['value']
            self.assertEqual(row['yearly'], yearly)
            self.assertEqual(row['headlines'], company['news_counts']['kept_rows'])
            self.assertEqual(row['sessions_with_news'], company['sessions_with_news'])
            self.assertEqual(row['lowest_coverage'], min(yearly.values()))
        self.assertEqual(min((row['lowest_coverage'], row['ticker'], row['lowest_year']) for row in audit['companies']), (0.5833, 'NVDA', '2019'))
        gate_receipt = json.loads((evidence / 'panel_gate_b_20261115_run01.json').read_text(encoding='utf-8'))
        primary = json.loads((data.GATE_B_RUN / 'gate_b.json').read_text(encoding='utf-8'))['primary_5_session']
        gate = data.gate_b()
        self.assertEqual(gate['status'], gate_receipt['gate_b_status'])
        self.assertEqual(gate['status'], 'not_passed')
        for row, key in zip(gate['conditions'], ('xgboost_minus_linear', 'xgboost_minus_random', 'class_frequency_minus_calibrated_brier')):
            self.assertEqual((row['value'], row['lo'], row['hi']), (primary[key]['mean_difference'], primary[key]['ci_lo'], primary[key]['ci_hi']))
        self.assertEqual([row['met'] for row in gate['conditions']], [True, False, False])
        self.assertEqual([round(row['value'], 4) for row in gate['conditions']], [0.0269, -0.0156, -0.0342])
        self.assertTrue(gate['b4_met'])
        self.assertEqual({row['key']: (row['value'], row['lo'], row['hi'], row['verdict']) for row in gate['controls']},
                         {key: (v['lift'], v['ci_lo'], v['ci_hi'], v['verdict']) for key, v in gate_receipt['controls'].items()})
        for series in ('xgboost', 'linear', 'random'):
            self.assertEqual([fold[series] for fold in gate['folds']], primary['per_fold'][series])
        self.assertEqual(gate['headline'], gate_receipt['headline'])
        c3_receipt = json.loads((evidence / 'c3_divergence_20261129_run01.json').read_text(encoding='utf-8'))
        c3 = data.c3_divergence()
        self.assertEqual(c3['outcome'], 'no_measurable_value')
        self.assertEqual(c3['primary'], c3_receipt['primary_test'])
        tests = {(t['comparison'], t['horizon_days']): t for t in [c3_receipt['primary_test'], *c3_receipt['secondary_tests']]}
        for arm in c3['arms']:
            self.assertEqual(arm['macro_f1'], c3_receipt['macro_f1'][arm['arm'] + '_5'])
            if arm['arm'] != 'N':
                test = tests[(arm['arm'] + ' - N', 5)]
                self.assertEqual((arm['value'], arm['lo'], arm['hi']), (test['mean_difference'], test['ci_lo'], test['ci_hi']))
        self.assertEqual((c3['mentions'], round(c3['coverage']['5'], 3)), (26812, 0.948))

    def test_findings_view_states_each_verdict_plainly(self):
        app = self.app()
        app.button(key='ui_open_findings').click().run()
        self.assertEqual(app.session_state['ui_page'], 'Findings')
        text = '\n'.join(m.value for m in app.markdown)
        for phrase in ('7 of 7 admitted', 'Not passed', 'No measurable value', '58.3% (NVDA, 2019)'):
            self.assertIn(phrase, text)
        for finding, heading in (('Gate B', 'Gate B on the seven-company panel: not passed'),
                                 ('C3 divergence', 'C3, news versus Reddit divergence: no measurable value')):
            app.radio(key='ui_finding').set_value(finding).run()
            self.assertFalse(app.exception)
            self.assertTrue(any(item.value == heading for item in app.subheader))

    def test_changed_run_files_withhold_the_findings(self):
        original = data._digest
        def altered(path):
            return '0' * 64 if Path(path).name in ('results.json', 'c3_results.json') else original(path)
        with patch('app.presenter_data._digest', side_effect=altered):
            with self.assertRaisesRegex(ValueError, 'differ from their receipt'):
                data.gate_b()
            with self.assertRaisesRegex(ValueError, 'differs from its receipt'):
                data.c3_divergence()
            app = self.app()
            app.button(key='ui_open_findings').click().run()
            app.radio(key='ui_finding').set_value('Gate B').run()
            self.assertTrue(any('Recorded finding unavailable' in item.value for item in app.error))
            self.assertFalse(any('Gate B on the seven-company panel' in item.value for item in app.subheader))

    def test_visible_wording_names_the_final_evaluation(self):
        app = self.app()
        text = '\n'.join(m.value for m in app.markdown)
        self.assertIn('FYP-1 Final', text)
        page = (ROOT / 'app/mideval_demo.html').read_text(encoding='utf-8').split('<script')[0]
        for content in (text, page):
            self.assertNotIn('mid evaluation', content.lower())
            self.assertNotIn('fyp-1 mid', content.lower())

if __name__=='__main__':unittest.main()
