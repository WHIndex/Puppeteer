"""Describe saved observations without rerunning or changing their semantics."""
from .contracts import ValidationIssue, boolean_flag


def observed_flag(value):
    try:
        return boolean_flag(value)
    except ValidationIssue:
        return None


def observation_summary(values, denominator):
    """Fixed-denominator counts and identification bounds, not imputed outcomes."""
    values = list(values)
    if type(denominator) is not int or denominator <= 0 or len(values) != denominator:
        raise ValueError('OBSERVATION_DENOMINATOR_MISMATCH')
    if any(value is not None and type(value) is not bool for value in values):
        raise ValueError('OBSERVATION_MUST_BE_BOOLEAN_OR_UNKNOWN')
    success = sum(value is True for value in values)
    failure = sum(value is False for value in values)
    observed = success + failure
    unknown = denominator - observed
    return {
        'confirmed_count': success, 'observed_count': observed,
        'negative_count': failure, 'unknown_count': unknown,
        'itt_point': success / denominator if unknown == 0 else None,
        'observed_rate': success / observed if observed else None,
        'itt_lower': success / denominator,
        'itt_upper': (success + unknown) / denominator,
    }


def ir_observation(status, parsing=False):
    if status == 'COMPLETE':
        return True
    if status == 'PARTIAL':
        return parsing
    if status == 'UNSUPPORTED':
        return False
    return None


def saved_objects(prediction):
    """Tolerate absent/malformed saved objects while retaining explicit issues."""
    issues = []
    if not isinstance(prediction, dict):
        issues.append('MISSING_PREDICTION' if prediction is None else 'INVALID_PREDICTION_OBJECT')
        prediction = {}
    result = {}
    for name in ('selected_ir', 'chain_audit', 'semantic_audit'):
        value = prediction.get(name)
        if not isinstance(value, dict):
            issues.append(('MISSING_' if value is None else 'INVALID_') + name.upper())
            result[name] = {}
        else:
            result[name] = value
    ir = prediction.get('selected_ir')
    fields = ('anchors', 'variables', 'relation_atoms', 'joins', 'filters',
              'comparisons', 'aggregations', 'dependency_edges')
    # This is only a container-shape check. It never grants COMPLETE status.
    result['ir_shape_valid'] = (
        None if ir is None else isinstance(ir, dict) and bool(ir)
        and all(isinstance(ir.get(key), list) for key in fields)
    )
    if result['ir_shape_valid'] is False:
        issues.append('INVALID_IR_CONTAINER_SHAPE')
    result['issues'] = issues
    return result
