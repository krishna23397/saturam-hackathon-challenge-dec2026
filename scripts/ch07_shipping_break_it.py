"""Offline HTTP integration experiment; synthetic carrier, no external calls."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import urlopen
from urllib.error import URLError
from typing import Literal
from desk.tool_contracts import StrictContract
from desk.tool_gateway import execute_tool
from desk.business_tools import BusinessToolError

class CarrierHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != '/tracking/MS-10001':
            self.send_error(404)
            return
        body = json.dumps({'order_id':'MS-10001','status':'delayed','simulated':True}).encode()
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, *args):
        pass

# BEGIN CUSTOM GLUE
class TrackingArguments(StrictContract):
    order_id: Literal['MS-10001']

def build_adapter(port):
    def track_shipping(order_id):
        try:
            with urlopen(f'http://127.0.0.1:{port}/tracking/{order_id}', timeout=3) as response:
                data = json.loads(response.read(4096))
            if data.get('order_id') != order_id or data.get('simulated') is not True or data.get('status') != 'delayed':
                raise ValueError('Unexpected carrier response')
            return data
        except (URLError, OSError, ValueError) as exc:
            raise BusinessToolError('CARRIER_UNAVAILABLE','Simulated carrier request failed') from exc
    return {'track_shipping': (TrackingArguments, track_shipping, 'Read synthetic carrier status for the demo order.')}
# END CUSTOM GLUE

def main():
    server = ThreadingHTTPServer(('127.0.0.1',0), CarrierHandler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    registry = build_adapter(server.server_port)
    start = time.perf_counter()
    try:
        good = execute_tool('track_shipping',json.dumps({'order_id':'MS-10001'}),registry=registry,challenge='ch07_break_it')
        latency = time.perf_counter()-start
        invalid = execute_tool('track_shipping',json.dumps({'order_id':'MS-99999'}),registry=registry,challenge='ch07_break_it')
    finally:
        server.shutdown(); server.server_close(); worker.join()
    offline = execute_tool('track_shipping',json.dumps({'order_id':'MS-10001'}),registry=registry,challenge='ch07_break_it')
    source = Path(__file__).read_text().split('# BEGIN CUSTOM GLUE\n',1)[1].split('# END CUSTOM GLUE',1)[0]
    report = {'service':'simulated localhost carrier','real_third_party':False,'llm_calls':0,'custom_glue_nonblank_noncomment_lines':sum(bool(x.strip()) and not x.lstrip().startswith('#') for x in source.splitlines()),'line_count_scope':'contract, HTTP adapter, validation, error mapping and registration; excludes fixture and runner','latency_seconds':latency,'success':good,'invalid':invalid,'offline':offline}
    report['passed'] = good['success'] and not invalid['success'] and not offline['success'] and offline['error']['code']=='CARRIER_UNAVAILABLE'
    path=Path('reports/ch07/break_it/shipping.json'); path.parent.mkdir(parents=True,exist_ok=True); path.write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))
    if not report['passed']: raise SystemExit(1)
if __name__=='__main__': main()
