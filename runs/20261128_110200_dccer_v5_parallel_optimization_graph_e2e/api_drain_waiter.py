import os,time,subprocess,json
rows=[{'unit': 'hippoattack-dccer-v5plus-v5-api-20261128.service', 'pid': 109755, 'signal': 'SIGINT', 'purpose': 'main stops submitting, ThreadPoolExecutor awaits inflight and durable ledger flush', 'time': 1795836858.7898202}, {'unit': 'hippoattack-dccer-v5plus-best-api-20261128.service', 'pid': 147302, 'signal': 'SIGINT', 'purpose': 'main stops submitting, ThreadPoolExecutor awaits inflight and durable ledger flush', 'time': 1795836858.7995121}]
while rows:
 for r in list(rows):
  if not os.path.exists("/proc/"+str(r["pid"])):
   subprocess.run(["systemctl","--user","stop",r["unit"]]);rows.remove(r)
 time.sleep(1)
