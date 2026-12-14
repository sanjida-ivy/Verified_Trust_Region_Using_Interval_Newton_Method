# Scalar and vector equation graphs

Functions can return a scalar or a nonempty flat tuple of scalar equations:

```python
def F(x, y):
    return x*x + y*y - 1, x - y
```

Both `build_computation_graph(source, {'x': 0, 'y': 1}, 'F')` and
`build_program_graph(source, ['x', 'y'], 'F')` retain ordered scalar output
nodes sharing the same input graph. Nominal values do not remove dependencies.

The additive `equation_system_schema = 1` metadata provides:

- `input_names`: input order for Jacobian columns.
- `equation_systems`: ordered output node IDs, `[equation_count, input_count]`
  shape, `is_square`, and indexed components for Jacobian rows.
- Every node and component has `data_input_dependencies` (data edges only) and
  `input_dependencies` (data plus control dependencies). These are conservative
  structural dependencies, not proof that a partial derivative is nonzero.

Different return statements are alternative systems, not equations to combine.
Script terminal outputs form one system in existing output order. Static loop
dependencies propagate to a fixed point, including loop-carried values.
Static metadata covers retained branches; nominal metadata covers the executed
path only. Existing output IDs, edges, and scalar consumers remain compatible.

Interpreting these outputs as equations means solving each component equal to
zero. Rectangular systems remain representable; `is_square` records only the
dimension check, not Jacobian nonsingularity or suitability for Interval Newton.
This module constructs graphs; it does not implement a vector Newton solver or
certify a multidimensional differentiable region.
