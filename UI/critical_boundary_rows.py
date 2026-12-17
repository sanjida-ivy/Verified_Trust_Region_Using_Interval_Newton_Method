"""One visible row per generated branch, including infeasible combinations."""


def critical_boundary_rows(records):
    rows = []
    for record in records:
        for boundary in record.get('boundaries', []):
            branches = boundary.get('all_branch_combinations', [])
            if not branches:
                rows.append({'Operation': record['operation_expression'],
                    'Boundary equation': boundary.get('original_boundary_equation') or
                                         boundary.get('boundary_equation') or 'Unresolved',
                    'Conditions': boundary.get('branch_expansion_reason') or
                                  boundary.get('resolution_reason') or 'Identify critical operations again.',
                    'Status': 'Expansion unresolved', 'Nominal path': 'Unresolved',
                    'Newton equation': ''})
                continue
            for index, branch in enumerate(branches, 1):
                conditions = branch['condition']
                parameters = list(branch.get('parameters', []))
                if 'k is any' in boundary.get('note', ''):
                    parameters.append('k')
                if parameters:
                    conditions += '; '+', '.join(parameters)+' integer'
                    if 'nonzero integer' in boundary.get('note', ''):
                        conditions += '; k != 0'
                rows.append({'Operation': record['operation_expression'],
                    'Branch': index, 'Boundary equation': branch['equation'],
                    'Conditions': conditions, 'Status': branch['status'],
                    'Nominal path': {True: 'Yes', False: 'No', None: 'Unresolved'}.get(branch.get('on_nominal_path')),
                    'Newton equation': branch.get('nominal_equation', '')})
    return rows
