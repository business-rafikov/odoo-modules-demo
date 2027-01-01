import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
from urllib.parse import parse_qsl, urlsplit

API_URL = 'odoo.addons.krafikov_account_bill_agent_nowpayments.lib.nowpayments.API_URL'


class FakeNowPayments:
    """A local server that behaves like the payout part of NOWPayments, as its reference describes it.

    ``answers`` replaces single answers: {(method, path): (status, body)}. The body "drop" closes the connection.
    """
    code = '123456'

    def __init__(self, **answers):
        self.answers = {}
        self.requests = []
        self.payouts = {}
        self.balance = {'usdttrc20': {'amount': 5000, 'pendingAmount': 0}}
        self.rate = 1
        self.echo = {}

    def paths(self, method='POST'):
        return [path for used, path, *_rest in self.requests if used == method]

    def set_status(self, status, **values):
        for payout in self.payouts.values():
            payout['withdrawals'][0].update(status=status, **values)

    def answer(self, method, path, query, body):
        if (method, path) in self.answers:
            return self.answers[method, path]
        name, *rest = path.strip('/').split('/')
        if name == 'auth':
            return 200, {'token': 'secret-token'}
        if name == 'balance':
            return 200, self.balance
        if name == 'estimate':
            return 200, {'estimated_amount': round(float(query['amount']) * self.rate, 6)}
        if name == 'payout-withdrawal':
            return 200, {'success': True, 'result': 10}
        if path == '/payout/fee':
            return 200, {'currency': query['currency'], 'fee': 1.5}
        if path == '/payout/validate-address':
            return 200, b'OK'
        if path == '/payout' and method == 'POST':
            batch = str(5000 + len(self.payouts))
            request = body['withdrawals'][0]
            self.payouts[batch] = {'id': batch, 'withdrawals': [{
                'id': f'{batch}1', 'batch_withdrawal_id': batch, 'status': 'CREATING', 'hash': None, 'error': None,
                'extra_id': None, **request, 'amount': str(request['amount']), **self.echo,
            }]}
            return 200, self.payouts[batch]
        if path == '/payout':
            return 200, {'payouts': [p['withdrawals'][0] for p in self.payouts.values()] if query['page'] == '0' else []}
        if rest[1:] == ['verify']:
            if body['verification_code'] != self.code:
                return 400, {'message': "Invalid verification code"}
            self.set_status('PROCESSING')
            return 200, b'OK'
        return 200, self.payouts[rest[0]]

    def start(self):
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def handle_request(self):
                size = int(self.headers.get('Content-Length') or 0)
                body = json.loads(self.rfile.read(size)) if size else None
                url = urlsplit(self.path)
                fake.requests.append((self.command, url.path, body, {k.lower(): v for k, v in self.headers.items()}))
                status, answer = fake.answer(self.command, url.path, dict(parse_qsl(url.query)), body)
                if answer == 'drop':
                    self.close_connection = True
                    return
                data = answer if isinstance(answer, bytes) else json.dumps(answer).encode()
                self.send_response(status)
                if 300 <= status < 400:
                    self.send_header('Location', '/balance')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = handle_request

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True)
        self.thread.start()
        self.patch = patch(API_URL, f'http://127.0.0.1:{self.server.server_port}')
        self.patch.start()
        return self

    def stop(self):
        self.patch.stop()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
