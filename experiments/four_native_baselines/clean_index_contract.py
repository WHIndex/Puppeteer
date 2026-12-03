"""Validate a clean Contriever cache before reuse; never silently repair it."""
from __future__ import annotations
import hashlib
import json
import numpy as np

PREPROCESS = 'title_newline_text_if_title_else_text;max_length=512;no_padding;mean_pool;L2'

def canonical_text(doc):
    title,text=doc['title'],doc['text']
    if not isinstance(title,str) or not isinstance(text,str): raise ValueError('NON_STRING_DOCUMENT')
    return title+'\n'+text if title else text

def sequence_sha(values):
    return hashlib.sha256(json.dumps(values,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def validate(vectors,texts,ids,manifest):
    if manifest.get('model')!='facebook/contriever' or manifest.get('preprocess')!=PREPROCESS:
        raise ValueError('INCOMPATIBLE_ENCODER_CONTRACT')
    if not manifest.get('revision') or not manifest.get('weight_sha256'):
        raise ValueError('UNPINNED_MODEL')
    if len(ids)!=len(set(ids)) or len(ids)!=len(texts): raise ValueError('INVALID_ID_MAPPING')
    if sequence_sha(ids)!=manifest['ordered_ids_sha256'] or sequence_sha(texts)!=manifest['ordered_texts_sha256']:
        raise ValueError('TEXT_OR_ORDER_DRIFT')
    if vectors.shape!=(len(ids),768) or vectors.dtype!=np.float32 or not np.isfinite(vectors).all():
        raise ValueError('INVALID_VECTOR_LAYOUT')
    if hashlib.sha256(vectors.tobytes()).hexdigest()!=manifest['vector_payload_sha256']:
        raise ValueError('VECTOR_PAYLOAD_OR_ROW_ORDER_DRIFT')
    if not np.allclose(np.linalg.norm(vectors,axis=1),1,atol=1e-5): raise ValueError('NON_UNIT_VECTORS')
    return {'documents':len(ids),'dimension':768,'valid':True}
