"""Select the same final nominal coordinate region for text and plots."""


def final_region_intervals(result):
    return {name: {**group, 'intervals': [item for item in group['intervals']
                                        if item['contains_nominal']]}
            for name, group in result['verified_intervals'].items()}
