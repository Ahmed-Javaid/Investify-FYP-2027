"""FYP-1 final presentation workspace. Only the selected page executes."""
import sys
from pathlib import Path
import streamlit as st
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
sys.path.insert(0,str(ROOT))
from app import presenter, presenter_style  # noqa: E402 - local source paths must be installed first.
st.set_page_config(page_title='Investify · FYP-1 Final',page_icon=':material/candlestick_chart:',layout='wide',initial_sidebar_state='collapsed')
presenter_style.inject()
st.markdown(presenter_style.header_html(),unsafe_allow_html=True)
if st.session_state.get('ui_page') not in presenter.PAGES:
    st.session_state['ui_page'] = 'Overview'
page = st.segmented_control('Workspace',presenter.PAGES,default=None,key='ui_page',label_visibility='collapsed',width='stretch',
                            format_func=presenter.PAGE_LABELS.get)
{'Overview':presenter.overview,'Walkthrough':presenter.walkthrough,'Findings':presenter.findings,
 'Experiments':presenter.experiments,'Design':presenter.design}[page or 'Overview']()
st.markdown('<div class="scope-line">Five trading-session horizon. Research and educational output only. No investment advice or order execution. Recorded model results do not establish useful predictive performance.</div>',unsafe_allow_html=True)
