"""Audit HTTP API requests for this isolated experiment; never record headers."""
import os
if os.environ.get('EVAL_RUN'):
    import api_audit
    api_audit.install()
