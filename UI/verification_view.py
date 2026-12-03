"""Display coordinate verification results without running analysis."""
import streamlit as st


def render_interval_verification(checked, nominal_inputs=None):
    st.subheader('Interval verification')
    st.caption(checked['scope'])
    st.caption('Nominal path includes explicit branches, loop execution, and the active internal cases of operations such as abs, min, and max.')
    totals = checked['totals']
    st.write(' | '.join(f"{status.title()}: {count}" for status, count in totals.items()))
    rows = []
    for name, group in checked['inputs'].items():
        for item in group['intervals']:
            rows.append({'Input': name, 'Interval': item['interval'],
                         'Contains nominal?': item['contains_nominal'],
                         'Safety': {'CERTIFIED': 'Verified', 'UNSAFE': 'Unsafe', 'UNKNOWN': 'Unknown'}[item['status']],
                         'Nominal path': item['nominal_path'],
                         'Reason': item['reason'],
                         'Nominal path reason': item.get('nominal_path_reason', '')})
        if group['reason']:
            st.info(f"{name}: {group['reason']}")
    if rows:
        st.dataframe(rows, hide_index=True, width='stretch',
                     alt='Safety and nominal path results for every candidate interval')
    for name, group in checked['inputs'].items():
        st.markdown(f"**{name}: verified intervals on the nominal path**")
        matching = [item for item in group['intervals']
                    if item['status'] == 'CERTIFIED' and item['nominal_path'] == 'YES']
        st.caption(f"{len(matching)} of {len(group['intervals'])} candidate intervals: Safety = Verified and Nominal path = Yes.")
        if matching:
            st.markdown('\n'.join(f"- {item['interval']}" for item in matching))
        else:
            st.write('No verified intervals on the nominal path.')
        omitted = len(group['intervals']) - len(matching)
        if omitted:
            st.caption(f"{omitted} other intervals do not meet both conditions; their results are shown in the table.")
