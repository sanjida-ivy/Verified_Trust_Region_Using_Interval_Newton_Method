"""Load a consistent Newton backend after Streamlit retains older modules."""
import importlib


def load_newton_backend():
    package = importlib.import_module('Apply_Interval_Newton_Method')
    boundaries = importlib.import_module('Apply_Interval_Newton_Method.boundary_equations')
    exception = getattr(boundaries, 'ParameterFamilyLimit', None)
    stale_boundaries = (not isinstance(exception, type) or not issubclass(exception, ValueError)
                        or not hasattr(boundaries, 'MAX_PARAMETER_MEMBERS'))
    if stale_boundaries:
        # Dependencies first: the new solver imports this exception at call time.
        boundaries = importlib.reload(boundaries)
    local = importlib.import_module('Apply_Interval_Newton_Method.local_coverage')
    if (stale_boundaries or local.ParameterFamilyLimit is not boundaries.ParameterFamilyLimit
            or local.boundary_equations is not boundaries.boundary_equations):
        importlib.reload(local)
    solver = importlib.import_module('Apply_Interval_Newton_Method.interval_newton')
    if stale_boundaries or not getattr(solver, 'LOCAL_PARAMETER_COVERAGE', False):
        solver = importlib.reload(solver)
    if package.apply_interval_newton is not solver.apply_interval_newton:
        package = importlib.reload(package)
    return package.apply_interval_newton
