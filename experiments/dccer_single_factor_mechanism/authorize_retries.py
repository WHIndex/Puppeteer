#!/usr/bin/env python3
"""Authorize auditable recovery of DCCER transport UNKNOWN rows only."""
import json,sqlite3
from .common import RUN,atomic_json

db=sqlite3.connect(RUN/'api_requests.sqlite')
rows=db.execute("select task_id,attempts,last_error from tasks where status='UNKNOWN'").fetchall()
changed=0
for task_id,attempts,error in rows:
    if attempts>=30:continue
    # Only no-HTTP/transport ambiguity is recoverable. Semantic/config errors
    # are never changed by this helper.
    if not any(x in (error or '') for x in ('APIConnectionError','RemoteProtocolError','INTERRUPTED_NO_SETTLEMENT','ReadError','Timeout')):continue
    db.execute("update attempts set potential_duplicate_billing=1 where task_id=? and attempt=?",(task_id,attempts))
    db.execute("update tasks set status='PENDING',retry_class='EXPLICIT_USER_AUTHORIZED_UNKNOWN_RETRY_20261126_DCCER',last_error=last_error||';EXPLICIT_RECOVERY_AUTHORIZATION' where task_id=?",(task_id,))
    changed+=1
db.commit();db.close()
atomic_json(RUN/'retry_authorization_status.json',{'authorized_now':changed,'class':'EXPLICIT_USER_AUTHORIZED_UNKNOWN_RETRY_20261126_DCCER','max_attempts_per_hash':30,'original_attempts_preserved':True})
print(json.dumps({'authorized':changed}))
