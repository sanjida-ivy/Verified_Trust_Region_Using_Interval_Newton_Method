"""Display per-operation boundary certificates before the joint safe region."""
import streamlit as st
from UI.region_display import format_region


def render_operation_regions(records,bundle):
    st.subheader('Constraint evidence')
    st.caption('Every listed constraint shares the complete whole-box certificate, including all executed operations and path checks.')
    if not records:
        st.info('No critical operations were detected.')
        return
    by_id={item['occurrence_id']:item for item in (bundle or {}).get('operation_regions',[])}
    for index,record in enumerate(records,1):
        item=by_id.get(record['occurrence_id'])
        with st.container(border=True):
            st.markdown(f"**C{index}  |  {record['operation_type']}  |  {record['occurrence_id']}**")
            st.code(record['operation_expression'],language='python')
            boundary=record['b_i']
            boundaries=[boundary] if isinstance(boundary,str) else boundary
            st.caption('Boundary: '+'; '.join(str(value)+' = 0' for value in boundaries))
            if item is not None and item.get('certified') and item.get('region') is not None:
                equation,rounded=format_region(item['region'],item.get('endpoint_open'))
                st.latex(equation)
                if item.get('status')=='UNRESOLVED':
                    st.warning('This individual region is certified; further expansion was inconclusive.')
                st.caption('Status: '+item['status']+'  |  Stop: '+item.get('stop_reason','unspecified'))
                st.caption(item.get('reason','Certified by Interval Newton.'))
                if rounded: st.caption('Decimal bounds are rounded inward.')
            else:
                unavailable=item or bundle or {}
                st.warning('No certified individual region available. '+unavailable.get('reason','Analysis did not return a result.'))
            diagnostic=(item or bundle or {}).get('diagnostic')
            if diagnostic:
                with st.expander(f'Diagnostic for C{index}'):
                    st.json(diagnostic)
