"""Altair charts for the presenter. Charts draw prepared rows; they never read or compute evidence."""
import altair as alt
import pandas as pd

from app.presenter_data import day_label
from app.presenter_style import AMBER_WASH, BLUE, FONT, INK, INK_SOFT, MUTED, PURPLE

UP, DOWN = '#11998E', '#D9544D'          # colour-blind-checked pair (CVD delta E 10.8)
SUPPORT, OPPOSE = BLUE, '#E0702A'        # diverging pair for signed contributions
GOOD, BAD = '#2F8A3E', '#C8424A'         # status: condition met / not met
GRID, AXIS = '#EEE9E3', '#CFC8C0'
QUIET = '#9AABBE'


def finish(chart):
    """One chart theme for every view: transparent surface, quiet axes, the page font.

    Width fits the container; the height given to each chart is its plot height.
    """
    chart = chart.properties(autosize=alt.AutoSizeParams(type='fit-x', contains='padding'))
    return (chart.configure(font=FONT, background='transparent', padding={'left': 4, 'right': 12, 'top': 6, 'bottom': 4})
            .configure_view(stroke=None)
            .configure_axis(labelColor=MUTED, titleColor=INK_SOFT, labelFontSize=12, titleFontSize=12,
                            titleFontWeight=600, gridColor=GRID, domainColor=AXIS, tickColor=AXIS, labelFont=FONT, titleFont=FONT)
            .configure_legend(labelColor=INK_SOFT, labelFontSize=12, titleFontSize=12, symbolSize=110, labelFont=FONT,
                              orient='top', direction='horizontal', titleColor=INK_SOFT)
            .configure_text(font=FONT))


def _ticks(first):
    ticks = [offset for offset in range(0, first - 1, -10) if offset >= first]
    return sorted(ticks)


def candlestick(window, *, bollinger=False, average=False, price_height=260, volume_height=64):
    """Daily candles and volume up to the decision day, with the label's look-ahead window shaded.

    Returns (price, volume): two charts with the same x domain and a fixed y-axis width, so they
    line up when stacked. No bar after the decision day exists in the window to be drawn.
    """
    bars = window.bars.copy()
    bars['left'] = bars['offset'] - .34
    bars['right'] = bars['offset'] + .34
    bars['direction'] = ['Close at or above open' if rising else 'Close below open' for rising in bars['rising']]
    bars['day'] = [day_label(value) for value in bars['date']]
    bars['when'] = ['Decision day' if offset == 0 else f'{-offset} sessions before the decision' for offset in bars['offset']]
    first, horizon = int(bars['offset'].min()), window.horizon
    domain = [first - .8, horizon + .8]
    labels = dict(zip(bars['offset'], (day_label(value, year=False) for value in bars['date'])))
    ticks = _ticks(first)
    expr = ' : '.join(f"datum.value == {tick} ? '{labels[tick]}'" for tick in ticks) + " : ''"
    x_scale = alt.Scale(domain=domain, nice=False, zero=False)
    dated = alt.Axis(values=ticks, labelExpr=expr, title=None, grid=False, labelPadding=6, tickSize=4)
    quiet = alt.Axis(values=ticks, labels=False, ticks=False, title=None, grid=True, domain=False)
    low_values = [bars['low'].min()] + ([bars['lower'].min()] if bollinger else []) + ([bars['sma200'].min()] if average else [])
    high_values = [bars['high'].max()] + ([bars['upper'].max()] if bollinger else []) + ([bars['sma200'].max()] if average else [])
    low = min(v for v in low_values if pd.notna(v))
    high = max(v for v in high_values if pd.notna(v))
    pad = (high - low) * .06
    y_scale = alt.Scale(domain=[low - pad, high + pad], zero=False, nice=False)
    colour = alt.Color('direction:N', legend=None,
                       scale=alt.Scale(domain=['Close at or above open', 'Close below open'], range=[UP, DOWN]))
    tooltip = [alt.Tooltip('day:N', title='Session'), alt.Tooltip('when:N', title='Position'),
               alt.Tooltip('open:Q', format='$.2f', title='Open'), alt.Tooltip('high:Q', format='$.2f', title='High'),
               alt.Tooltip('low:Q', format='$.2f', title='Low'), alt.Tooltip('close:Q', format='$.2f', title='Close'),
               alt.Tooltip('volume:Q', format=',.0f', title='Volume')]
    if bollinger:
        tooltip += [alt.Tooltip('lower:Q', format='$.2f', title='Lower band'), alt.Tooltip('upper:Q', format='$.2f', title='Upper band')]
    if average:
        tooltip.append(alt.Tooltip('sma200:Q', format='$.2f', title='200-day average'))

    def bands():
        spans = pd.DataFrame({'x0': [.5, -.5], 'x1': [horizon + .5, .5], 'kind': ['window', 'decision']})
        return [alt.Chart(spans[spans.kind == 'window']).mark_rect(color=AMBER_WASH, opacity=.95).encode(
                    x=alt.X('x0:Q', scale=x_scale), x2='x1:Q'),
                alt.Chart(spans[spans.kind == 'decision']).mark_rect(color=INK, opacity=.08).encode(
                    x=alt.X('x0:Q', scale=x_scale), x2='x1:Q')]

    base = alt.Chart(bars)
    x = alt.X('offset:Q', scale=x_scale, axis=quiet)
    note = pd.DataFrame({'x': [(horizon + 1) / 2], 'text': ['label\nwindow']})
    layers = bands() + [alt.Chart(note).mark_text(lineBreak='\n', fontSize=11, color='#7A5A00', fontWeight=600, baseline='top').encode(
        x=alt.X('x:Q', scale=x_scale), y=alt.value(8), text='text:N')]
    if bollinger:
        layers += [base.mark_area(color=BLUE, opacity=.10).encode(x=x, y=alt.Y('lower:Q', scale=y_scale), y2='upper:Q'),
                   base.mark_line(color=BLUE, opacity=.55, strokeWidth=1).encode(x=x, y=alt.Y('upper:Q', scale=y_scale)),
                   base.mark_line(color=BLUE, opacity=.55, strokeWidth=1).encode(x=x, y=alt.Y('lower:Q', scale=y_scale)),
                   base.mark_line(color=BLUE, opacity=.85, strokeWidth=1.5).encode(x=x, y=alt.Y('sma20:Q', scale=y_scale))]
    if average:
        layers.append(base.mark_line(color=PURPLE, strokeWidth=2).encode(x=x, y=alt.Y('sma200:Q', scale=y_scale)))
    price_axis = alt.Axis(format='$,.0f', tickCount=5, minExtent=46, maxExtent=46, title='Price (USD, split-adjusted)')
    layers += [base.mark_rule(strokeWidth=1.3).encode(x=x, y=alt.Y('low:Q', scale=y_scale, axis=price_axis), y2='high:Q',
                                                       color=colour, tooltip=tooltip),
               base.mark_rect(cornerRadius=1).encode(x=alt.X('left:Q', scale=x_scale, axis=quiet), x2='right:Q',
                                                      y=alt.Y('open:Q', scale=y_scale), y2='close:Q', color=colour, tooltip=tooltip)]
    price = finish(alt.layer(*layers).properties(height=price_height, width='container'))
    volume_axis = alt.Axis(tickCount=2, minExtent=46, maxExtent=46, title='Volume',
                           labelExpr="datum.value >= 1e9 ? format(datum.value / 1e9, '.1~f') + 'B' : "
                                     "datum.value > 0 ? format(datum.value / 1e6, ',.0f') + 'M' : '0'")
    volume_scale = alt.Scale(domain=[0, float(bars['volume'].max()) * 1.08], nice=False)
    volume = finish(alt.layer(
        *bands(),
        base.mark_rect(opacity=.55).encode(x=alt.X('left:Q', scale=x_scale, axis=dated), x2='right:Q',
                                           y=alt.Y('volume:Q', axis=volume_axis, scale=volume_scale), color=colour, tooltip=tooltip),
    ).properties(height=volume_height, width='container'))
    return price, volume


def contributions(rows, decision):
    """Signed TreeSHAP contributions, largest first. rows: label, shap, value."""
    frame = pd.DataFrame(rows)
    supports, opposes = f'Supports {decision}', f'Opposes {decision}'
    frame['effect'] = [supports if value > 0 else opposes for value in frame['shap']]
    frame['shap_text'] = [f'{value:+.4f}'.replace('-', '\u2212') for value in frame['shap']]
    order = frame.reindex(frame['shap'].abs().sort_values(ascending=False).index)['label'].tolist()
    extent = max(frame['shap'].abs().max() * 1.45, .01)
    y = alt.Y('label:N', sort=order, title=None, axis=alt.Axis(labelLimit=260, ticks=False, domain=False, labelPadding=10,
                                                              labelColor=INK, labelFontSize=12.5))
    x = alt.X('shap:Q', scale=alt.Scale(domain=[-extent, extent], nice=False),
              axis=alt.Axis(format='+.2f', title='Contribution to the raw model score (TreeSHAP)', tickCount=5))
    colour = alt.Color('effect:N', scale=alt.Scale(domain=[supports, opposes], range=[SUPPORT, OPPOSE]), title=None)
    tooltip = [alt.Tooltip('label:N', title='Input'), alt.Tooltip('value:N', title='Recorded value'),
               alt.Tooltip('shap_text:N', title='Contribution'), alt.Tooltip('effect:N', title='Effect')]
    base = alt.Chart(frame)
    positive = base.transform_filter('datum.shap > 0')
    negative = base.transform_filter('datum.shap < 0')
    chart = alt.layer(
        alt.Chart(pd.DataFrame({'x': [0]})).mark_rule(color=INK, strokeWidth=1).encode(x='x:Q'),
        positive.mark_bar(size=16, cornerRadiusTopRight=4, cornerRadiusBottomRight=4).encode(x=x, y=y, color=colour, tooltip=tooltip),
        negative.mark_bar(size=16, cornerRadiusTopLeft=4, cornerRadiusBottomLeft=4).encode(x=x, y=y, color=colour, tooltip=tooltip),
        positive.mark_text(align='left', dx=6, fontSize=12, color=INK_SOFT).encode(x=x, y=y, text='shap_text:N'),
        negative.mark_text(align='right', dx=-6, fontSize=12, color=INK_SOFT).encode(x=x, y=y, text='shap_text:N'),
    ).properties(height=30 * len(frame) + 10, width='container')
    return finish(chart)


def intervals(rows, *, x_title, domain, tones, value_format='+.4f', axis_format='+.2f', axis_values=None, band=None,
              band_label=None):
    """Dot-and-interval rows. rows: label (lines split by '|'), value, lo, hi, tone, detail."""
    frame = pd.DataFrame(rows)
    frame['value_text'] = [format(value, value_format).replace('-', '\u2212') if pd.notna(lo) else ''
                           for value, lo in zip(frame['value'], frame['lo'])]
    order = frame['label'].tolist()
    y = alt.Y('label:N', sort=order, title=None,
              axis=alt.Axis(labelExpr="split(datum.label, '|')", labelLimit=240, ticks=False, domain=False,
                            labelPadding=12, labelColor=INK, labelFontSize=12.5, labelLineHeight=16))
    scale = alt.Scale(domain=domain, nice=False, zero=False)
    axis = alt.Axis(format=axis_format, title=x_title, tickCount=6, grid=True)
    if axis_values is not None:
        axis = alt.Axis(format=axis_format, title=x_title, values=list(axis_values), grid=True)
    x = alt.X('value:Q', scale=scale, axis=axis)
    colour = alt.Color('tone:N', scale=alt.Scale(domain=list(tones), range=list(tones.values())), title=None)
    tooltip = [alt.Tooltip('detail:N', title='Value [95% interval]'), alt.Tooltip('tone:N', title='Reading')]
    layers = []
    if band is not None:
        layers.append(alt.Chart(pd.DataFrame({'x0': [band[0]], 'x1': [band[1]], 'name': [band_label or '']}))
                      .mark_rect(color='#E9E4DE', opacity=.75).encode(x=alt.X('x0:Q', scale=scale), x2='x1:Q',
                                                                       tooltip=alt.Tooltip('name:N', title='Band')))
    layers.append(alt.Chart(pd.DataFrame({'x': [0.0]})).mark_rule(color=INK, strokeWidth=1.2).encode(x=alt.X('x:Q', scale=scale)))
    ranged = frame.dropna(subset=['lo', 'hi'])
    if not ranged.empty:
        layers.append(alt.Chart(ranged).mark_rule(strokeWidth=3.5, strokeCap='round').encode(
            y=y, x=alt.X('lo:Q', scale=scale), x2='hi:Q', color=colour, tooltip=tooltip))
    layers.append(alt.Chart(frame).mark_point(filled=True, size=120, stroke='white', strokeWidth=2, opacity=1).encode(
        y=y, x=x, color=colour, tooltip=tooltip))
    layers.append(alt.Chart(frame).mark_text(dy=-14, fontSize=11.5, color=INK_SOFT, fontWeight=600).encode(
        y=y, x=x, text='value_text:N'))
    return finish(alt.layer(*layers).properties(height=52 * len(frame), width='container'))


def fold_lines(folds):
    """Per-test-block macro-F1 for XGBoost, the linear rule and the stratified random guesser."""
    names = {'xgboost': 'XGBoost engine', 'linear': 'Linear rule', 'random': 'Stratified random guesser'}
    rows = []
    for fold in folds:
        block = f"{day_label(fold['start'])} to|{day_label(fold['end'])}"
        rows += [{'block': block, 'series': names[key], 'value': fold[key], 'rows': fold['rows']} for key in names]
    frame = pd.DataFrame(rows)
    order = list(dict.fromkeys(frame['block']))
    values = frame['value']
    colour = alt.Color('series:N', scale=alt.Scale(domain=list(names.values()), range=[BLUE, '#E0702A', '#7C8794']), title=None)
    chart = alt.Chart(frame).mark_line(strokeWidth=2.2, point=alt.OverlayMarkDef(filled=True, size=70, stroke='white', strokeWidth=2)).encode(
        x=alt.X('block:N', sort=order, title='Test block (each about nine months, all seven companies)',
                axis=alt.Axis(labelExpr="split(datum.label, '|')", labelAngle=0, labelColor=INK_SOFT, labelLineHeight=15,
                              labelOverlap='greedy')),
        y=alt.Y('value:Q', title='Macro-F1', scale=alt.Scale(domain=[round(values.min() - .02, 2), round(values.max() + .015, 2)], nice=False),
                axis=alt.Axis(format='.2f', tickCount=5)),
        color=colour,
        tooltip=[alt.Tooltip('series:N', title='Arm'), alt.Tooltip('value:Q', format='.4f', title='Macro-F1'),
                 alt.Tooltip('rows:Q', title='Test rows')])
    return finish(chart.properties(height=230, width='container'))


def coverage_heatmap(companies):
    """Share of sessions with at least one kept headline, per company and year."""
    years = sorted({year for company in companies for year in company['yearly']})
    rows = []
    for company in companies:
        for year in years:
            value = company['yearly'].get(year)
            rows.append({'ticker': company['ticker'], 'year': year, 'coverage': value,
                         'text': f'{value:.0%}' if value is not None else 'not listed',
                         'lowest': value is not None and year == company['lowest_year']})
    frame = pd.DataFrame(rows)
    order = [company['ticker'] for company in companies]
    x = alt.X('year:O', title=None, axis=alt.Axis(orient='top', labelAngle=0, labelColor=INK_SOFT, ticks=False, domain=False,
                                                  labelFontSize=12.5, labelPadding=6))
    y = alt.Y('ticker:N', sort=order, title=None, axis=alt.Axis(ticks=False, domain=False, labelColor=INK, labelFontSize=12.5, labelFontWeight=700))
    listed = frame[frame['coverage'].notna()]
    unlisted = frame[frame['coverage'].isna()]
    tooltip = [alt.Tooltip('ticker:N', title='Company'), alt.Tooltip('year:O', title='Year'),
               alt.Tooltip('coverage:Q', format='.1%', title='Sessions with news')]
    layers = [alt.Chart(listed).mark_rect(cornerRadius=6, stroke='white', strokeWidth=3).encode(
                  x=x, y=y, tooltip=tooltip,
                  color=alt.Color('coverage:Q', scale=alt.Scale(domain=[.5, 1], range=['#E2EDF8', '#1E4F86']),
                                  legend=alt.Legend(format='.0%', title='Sessions with news', gradientLength=160, orient='right',
                                                    direction='vertical'))),
              alt.Chart(listed).mark_text(fontSize=12.5, fontWeight=600).encode(
                  x=x, y=y, text='text:N',
                  color=alt.when(alt.datum.coverage >= 0.8).then(alt.value('white')).otherwise(alt.value(INK)))]
    if not unlisted.empty:
        layers += [alt.Chart(unlisted).mark_rect(cornerRadius=6, stroke='white', strokeWidth=3, color='#F1EDE8').encode(x=x, y=y),
                   alt.Chart(unlisted).mark_text(fontSize=11, color=MUTED).encode(x=x, y=y, text='text:N')]
    lowest = listed[listed['lowest']]
    layers.append(alt.Chart(lowest).mark_rect(cornerRadius=6, filled=False, stroke=INK, strokeWidth=1.6, opacity=.8).encode(x=x, y=y))
    return finish(alt.layer(*layers).properties(height=38 * len(order), width='container'))
