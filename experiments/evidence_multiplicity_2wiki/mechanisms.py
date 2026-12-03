"""Small, pure numerical/provenance operations used by the offline experiment."""
import hashlib
import unicodedata
from collections import defaultdict
import numpy as np


def normalized_body(text):
    body = text.split('\n', 1)[1]
    return unicodedata.normalize('NFC', body.replace('\r\n', '\n').replace('\r', '\n')).strip()


def body_hash(text):
    return hashlib.sha256(normalized_body(text).encode()).hexdigest()


def duplicate_groups(texts, provenance):
    buckets = defaultdict(list)
    for key, text in texts.items():
        buckets[body_hash(text)].append(key)
    groups = []
    for digest, members in sorted(buckets.items()):
        if len(members) < 2:
            continue
        sources = {provenance.get(key) for key in members}
        verified = None not in sources and len(sources) == 1
        groups.append({'body_sha256': digest, 'members': members,
                       'eligible': verified, 'source_id': next(iter(sources)) if verified else None,
                       'reason': 'exact normalized body + frozen same-source replication record' if verified
                       else 'body match alone does not establish common provenance'})
    return groups


def normalize_sources(reset, groups, lookup):
    modified = np.asarray(reset, dtype=float).copy()
    for group in groups:
        if not group['eligible']:
            continue
        indices = [lookup[key] for key in group['members']]
        weights = modified[indices]
        total = float(weights.sum())
        if total > 0:
            modified[indices] *= float(weights.max()) / total
    return modified


def corrected_mixture(components, dangling, damping=0.5):
    """Exact killed-walk mixture for igraph's reset-dependent dangling restart.

    Each component supplies raw reset mass m and its unit-sum PPR x.
    K r = m*x/a, where a=(1-d)+d*sum(x[dangling]). Thus the final
    distribution is sum(K r) / sum(sum(K r)), including dangling behavior.
    """
    z = sum(mass / ((1-damping) + damping * scores[dangling].sum())
            for mass, scores in components.values())
    if z <= 0:
        raise ValueError('Positive reset required')
    contributions = {}
    weights = {}
    rates = {}
    for name, (mass, scores) in components.items():
        rate = float((1-damping) + damping * scores[dangling].sum())
        weights[name] = float(mass / rate / z)
        rates[name] = rate
        contributions[name] = scores * weights[name]
    return sum(contributions.values()), contributions, weights, rates, float(z)
