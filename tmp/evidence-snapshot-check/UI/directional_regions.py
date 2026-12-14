"""Show independently certified side regions separately from the final box."""
import streamlit as st
from UI.region_display import format_region


def render_directional_regions(result):
    states = result.get('directional_regions', {})
    if not states:
        return
    st.subheader('Independent left and right regions')
    st.caption('Each side expands independently, with Interval Newton boundary analysis at every increment. '
               'Side certificates are retained separately; the final box requires its own complete certificate.')
    for label in ('left', 'right'):
        state = states.get(label)
        if state is None or not state.get('certified'):
            continue
        with st.container(border=True):
            st.markdown(f'**{label.capitalize()} region — certified**')
            equation, rounded = format_region(state['region'])
            st.latex(equation)
            for name, detail in state.get('per_face', {}).items():
                st.caption(f"{name}: {detail.get('stop_reason', 'EXPLORING')}; "
                           f"last certified side bound = {detail.get('bound', state['region'][name][0 if label == 'left' else 1])}")
            if not state.get('search_complete', False):
                st.caption('Side certificate retained; exploration incomplete.')
            if rounded:
                st.caption('Decimal bounds are rounded inward.')
    if result.get('combination_status') in ('PARTIAL', 'INCOMPLETE'):
        st.warning('The complete combination of independent side bounds was not certified. '
                   'The final region below is the last jointly certified box.')
