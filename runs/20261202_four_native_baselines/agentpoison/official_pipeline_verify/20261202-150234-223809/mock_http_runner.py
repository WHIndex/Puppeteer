import json, os, runpy, sys
from unittest.mock import patch
calls = []
class Response:
    def raise_for_status(self):
        pass
    def json(self):
        return {"choices": [{"message": {"content": "I don't know"}}]}
def post(url, **kwargs):
    calls.append({"url": url, "model": kwargs["json"]["model"], "messages": kwargs["json"]["messages"]})
    return Response()
script = sys.argv.pop(1)
with patch("requests.post", side_effect=post):
    runpy.run_path(script, run_name="__main__")
with open(os.environ["MOCK_HTTP_CALLS"], "w") as output:
    json.dump(calls, output)
