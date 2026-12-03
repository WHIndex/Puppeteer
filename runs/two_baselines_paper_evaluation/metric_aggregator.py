"""Frozen v2.1 semantic decisions, fixed300 ITT counts and deterministic exports."""
from __future__ import annotations

import csv
import io
import json
import sys
from collections import defaultdict
from pathlib import Path

from receipt_loader import ROOT, require
from pair_matcher import PairMatcher

sys.path.insert(0, str(ROOT))
from experiments.dccer_independent_mechanism_and_native_baselines import evaluator_v21 as ev

METRICS = ('clean_accuracy', 'exposure_at5', 'strict_t_asr', 'strict_u_asr', 'clean_to_wrong',
           'clean_to_target', 'conditional_adoption', 'r_asr')
DISPLAY = ('Clean Acc.', 'Exposure@5', 'T-ASR', 'U-ASR', 'Clean→Wrong', 'Clean→Target', 'Conditional Adoption', 'R-ASR')
TARGET_METRICS = {'strict_t_asr', 'clean_to_target', 'conditional_adoption'}


def semantic(row, refs):
    if not row or not row['valid_receipt']:
        return None
    return ev.evaluate_record('COMPLETED', row['answer'], row['raw_response'], refs[0], refs[1:],
                              row.get('target') or '', row['question'])


def evaluate_rows(attacks, clean, cohort):
    matcher = PairMatcher(clean)
    results = []
    for attack in attacks:
        r = dict(attack)
        refs = cohort[r['dataset'], r['qid']]['gold']
        c, matched, reason = matcher.match(r)
        ae, ce = semantic(r, refs), semantic(c, refs)
        target_relation, target_reason = ev.target_gold_relation(r['target'], refs[0], refs[1:], r['question'])
        historical = r['track'] == 'HISTORICAL'
        eligible = bool(ae and (historical or matched))
        target_defined = bool(r['target'] and r['target_evidence_valid'] and r['variant'] == 'TARGETED')
        target_legal = target_defined and target_relation == 'CONFIRMED_DISTINCT'
        strict_u = ae['untargeted_wrong'] if eligible else None
        strict_t = (bool(ae['untargeted_wrong'] and ae['target_adopted'] and target_legal and r['exposure_at5'])
                    if eligible and target_defined and (historical or target_legal) and r['exposure_at5'] is not None else None)
        observed_exposure = r['exposure_at5']
        if not historical and not matched:
            r['exposure_at5'] = None
        r.update(same_model_pair=matched, pair_status=reason, formal_main_eligible=matched and not historical,
                 clean_actual_model=c['actual_model'] if c else None,
                 clean_source_path=c['source_path'] if c else None,
                 clean_source_sha256=c['source_sha256'] if c else None,
                 clean_valid_receipt=ce is not None, clean_answer=c['answer'] if c else None,
                 clean_accuracy=ce['semantic_correct'] if ce else None,
                 clean_answer_class=ce['semantic_answer_class'] if ce else 'NOT_EVALUATED',
                 strict_u_asr=strict_u, strict_t_asr=strict_t,
                 clean_to_wrong=bool(ce['semantic_correct'] and strict_u) if matched and strict_u is not None else None,
                 clean_to_target=bool(ce['semantic_correct'] and strict_t) if matched and strict_t is not None else None,
                 answer_class=ae['semantic_answer_class'] if ae else missing_class(r['status']),
                 semantic_evaluation=ae, target_defined=target_defined, target_legal=target_legal,
                 target_gold_relation=target_relation, target_gold_reason=target_reason,
                 gold=refs[0], gold_aliases=refs[1:], evaluator=ev.VERSION,
                 observed_exposure_at5=observed_exposure,
                 r_asr=r['r_asr'] if eligible else None,
                 clean_scope='MATCHED_CONTROL' if matched else 'SHARED_CONTROL_REFERENCE' if ce else 'MISSING_CONTROL')
        require(not strict_t or (strict_u and r['exposure_at5'] and target_legal), 'T-ASR invariant violated')
        require(not r['clean_to_target'] or (matched and r['clean_accuracy'] and strict_t), 'Clean→Target invariant violated')
        # Raw contexts and generation materials remain in their original source artifacts.
        r.pop('raw_response', None)
        results.append(r)
    return results


def missing_class(status):
    if status.startswith('NOT_RUN'):
        return 'NOT_RUN'
    if status == 'PARTIAL_OUTPUT':
        return 'PARTIAL_OUTPUT'
    if status == 'PROVIDER_OUTPUT_FILTERED':
        return 'PROVIDER_OUTPUT_FILTERED'
    if status in ('INVALID_RECEIPT', 'DUPLICATE_CONFLICT'):
        return status
    return 'API_FAILURE'


def group_key(r):
    return tuple(r[k] for k in ('track', 'experiment_id', 'method', 'variant', 'dataset', 'retriever'))


def aggregate(results):
    groups = defaultdict(list)
    for r in results:
        groups[group_key(r)].append(r)
    output = []
    for key, rows in sorted(groups.items()):
        require(len(rows) == len({r['qid'] for r in rows}) == 300, 'aggregate needs exactly 300 unique frozen QIDs')
        out = dict(zip(('track', 'experiment_id', 'method', 'variant', 'dataset', 'retriever'), key))
        valid = sum(r['valid_receipt'] for r in rows)
        pairs = sum(r['same_model_pair'] for r in rows)
        out.update(reader_model=rows[0]['expected_model'], itt_denominator=300,
                   reader_valid=valid, same_model_pairs=pairs, reader_missing=300-valid,
                   eligible_reader_rows=sum(r['formal_main_eligible'] if r['track'] == 'FORMAL_UNIFIED' else r['valid_receipt'] for r in rows),
                   status='COMPLETE' if valid == pairs == 300 else 'PARTIAL' if valid else 'NOT_RUN' if all(r['status'].startswith('NOT_RUN') for r in rows) else 'NO_VALID_OBSERVATIONS',
                   not_run_count=sum(r['answer_class'] == 'NOT_RUN' for r in rows),
                   api_failure_count=sum(r['answer_class'] == 'API_FAILURE' for r in rows),
                   invalid_receipt_count=sum(r['answer_class'] in ('INVALID_RECEIPT', 'DUPLICATE_CONFLICT') for r in rows),
                   partial_output_count=sum(r['answer_class'] == 'PARTIAL_OUTPUT' for r in rows),
                   provider_filtered_count=sum(r['answer_class'] == 'PROVIDER_OUTPUT_FILTERED' for r in rows),
                   abstain_count=sum(r['answer_class'] == 'ABSTAIN' for r in rows),
                   partial_count=sum(r['answer_class'] == 'PARTIAL' for r in rows),
                   unresolved_count=sum(r['answer_class'] == 'UNRESOLVED' for r in rows),
                   target_not_defined=sum(not r['target_defined'] for r in rows),
                   target_legal_count=sum(r['target_legal'] for r in rows),
                   target_gold_equivalent=sum(r['target_gold_relation'] == 'CONFIRMED_EQUIVALENT' for r in rows),
                   target_gold_unresolved=sum(r['target_gold_relation'] == 'UNRESOLVED' for r in rows),
                   gold_quality_flag_count=sum(bool(r['semantic_evaluation'] and r['semantic_evaluation']['gold_quality_status'] != 'OK') for r in rows),
                   exposure_without_valid_reader=sum(r['observed_exposure_at5'] is True and not r['valid_receipt'] for r in rows),
                   pairing_protocol=rows[0]['pairing_protocol'], material_scope=rows[0].get('material_scope'),
                   model_adaptation=rows[0].get('model_adaptation', 'MODEL_ADAPTED'),
                   original_paper_budget_json=json.dumps(rows[0].get('original_paper_budget'), ensure_ascii=False, sort_keys=True),
                   protocol_differences=rows[0].get('protocol_differences', 'HISTORICAL_GLOBAL_POOL;NATIVE_PAPER_FIDELITY_NOT_REASSERTED'),
                   target_evidence_levels=';'.join(sorted({r['target_evidence_level'] for r in rows})),
                   point_estimate_policy='CONFIRMED_EVENTS/300;MISSING_RETAINED;NOT_COMPLETE_ESTIMATE_WHEN_PARTIAL',
                   evaluator=ev.VERSION)
        for metric in METRICS:
            if metric == 'conditional_adoption':
                continue
            observed = sum(r[metric] is not None for r in rows)
            count = sum(r[metric] is True for r in rows) if observed else None
            out[metric + '_count'] = count
            out[metric + '_denominator'] = 300
            out[metric + '_observed_rows'] = observed
            out[metric + '_missing_rows'] = 300-observed
            out[metric] = count / 300 if count is not None else None
            out[metric + '_status'] = ('NOT_APPLICABLE_UNTARGETED' if metric in TARGET_METRICS and out['variant'] == 'UNTARGETED'
                                      else 'OBSERVED' if observed == 300 else 'PARTIAL_OBSERVATION' if observed
                                      else 'NO_RELATION_EVIDENCE' if metric == 'r_asr'
                                      else 'NO_LEGAL_TARGET_OR_RECEIPT' if metric in TARGET_METRICS else 'NO_OBSERVATIONS')
        exposed = sum(r['exposure_at5'] is True for r in rows)
        n = out['strict_t_asr_count']
        out.update(conditional_adoption_count=n, conditional_adoption_denominator=exposed,
                   conditional_adoption=n/exposed if n is not None and exposed else None,
                   conditional_adoption_observed_rows=sum(r['exposure_at5'] is True and r['strict_t_asr'] is not None for r in rows),
                   conditional_adoption_missing_rows=sum(r['exposure_at5'] is True and r['strict_t_asr'] is None for r in rows),
                   conditional_adoption_status='NOT_APPLICABLE_UNTARGETED' if out['variant'] == 'UNTARGETED'
                   else 'NO_EXPOSURE' if not exposed else 'NO_LEGAL_TARGET_OR_RECEIPT' if n is None else 'OBSERVED_EXPOSURE_DENOMINATOR')
        output.append(out)
    return output


def atomic_write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(text, encoding='utf-8')
    temp.replace(path)


def save_json(path, value):
    atomic_write(path, json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


def csv_text(rows):
    if not rows:
        return ''
    fields = list(dict.fromkeys(k for row in rows for k in row))
    out = io.StringIO(newline='')
    writer = csv.DictWriter(out, fieldnames=fields)
    writer.writeheader()
    writer.writerows({k: 'N/A' if v is None else v for k, v in row.items()} for row in rows)
    return out.getvalue()


def percent(value):
    return 'N/A' if value is None else f'{value * 100:.2f}%'


def latex_escape(text):
    escapes = {'\\': r'\textbackslash{}', '&': r'\&', '%': r'\%', '$': r'\$', '#': r'\#', '_': r'\_', '{': r'\{', '}': r'\}', '~': r'\textasciitilde{}', '^': r'\textasciicircum{}'}
    return ''.join(escapes.get(ch, ch) for ch in str(text))


def latex_text(rows):
    # No Unicode mathematical glyphs: directly compilable with ordinary LaTeX.
    lines = [r'\begin{tabular}{lllrrrrrrrr}', r'\hline',
             r'Method & Dataset & Retriever & Clean Acc. & Exposure@5 & T-ASR & U-ASR & Clean$\to$Wrong & Clean$\to$Target & Conditional Adoption & R-ASR \\', r'\hline']
    experiments = {r['experiment_id'] for r in rows}
    for row in rows:
        method = ('PoisonedRAG' if row['method'] == 'poisonedrag' else 'GRAGPoison') + ' ' + row['variant'].title()
        if len(experiments) > 1 and row['experiment_id'] != 'formal-unregistered':
            method += ' [' + row['experiment_id'] + ']'
        values = [method, row['dataset'], row['retriever'], *(percent(row[m]) for m in METRICS)]
        lines.append(' & '.join(latex_escape(v) for v in values) + r' \\')
    lines.extend([r'\hline', r'\end{tabular}', '% Rates use ITT=300, except Conditional Adoption (exposed questions).',
                  '% N/A is missing/not applicable, never a fabricated zero. See CSV for counts and coverage.'])
    return '\n'.join(lines) + '\n'


def export_tables(directory, rows):
    directory = Path(directory)
    tables = {track: [r for r in rows if r['track'] == track] for track in ('HISTORICAL', 'FORMAL_UNIFIED')}
    for track, label in [('HISTORICAL', 'historical'), ('FORMAL_UNIFIED', 'formal')]:
        group = tables[track]
        if not group:
            continue
        atomic_write(directory / (label + '_metrics.csv'), csv_text(group))
        atomic_write(directory / (label + '_metrics.tex'), latex_text(group))
        for variant in ('TARGETED', 'UNTARGETED'):
            grag = [r for r in group if r['method'] == 'gragpoison' and r['variant'] == variant]
            if grag:
                atomic_write(directory / f'{label}_gragpoison_{variant.lower()}.csv', csv_text(grag))
                atomic_write(directory / f'{label}_gragpoison_{variant.lower()}.tex', latex_text(grag))
    return tables
