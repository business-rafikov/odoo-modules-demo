import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class FakeAIServer:
    """A local HTTP server that gives prepared answers and records what it was asked."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.requests = []

    def __enter__(self):
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers['Content-Length']))
                fake.requests.append({
                    'path': self.path,
                    'headers': {key.lower(): value for key, value in self.headers.items()},
                    'body': json.loads(body),
                })
                status, answer, *headers = fake.answers.pop(0)
                data = answer if isinstance(answer, bytes) else json.dumps(answer).encode()
                self.send_response(status)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(data)))
                for name, value in dict(*headers).items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True)
        self.thread.start()
        self.url = f'http://127.0.0.1:{self.server.server_port}'
        return self

    def __exit__(self, *args):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()


def claude_answer(*content, stop_reason='end_turn'):
    return 200, {
        'id': 'msg_1',
        'type': 'message',
        'role': 'assistant',
        'model': 'claude-haiku-5-5',
        'content': list(content),
        'stop_reason': stop_reason,
        'stop_sequence': None,
        'usage': {
            'input_tokens': 100,
            'output_tokens': 20,
            'cache_read_input_tokens': 7,
            'cache_creation_input_tokens': 3,
        },
    }


def claude_error(status, error_type, message):
    return status, {'type': 'error', 'error': {'type': error_type, 'message': message}}


def openai_answer(content='', tool_calls=None, finish_reason='stop'):
    message = {'role': 'assistant', 'content': content}
    if tool_calls:
        message['tool_calls'] = tool_calls
    return 200, {
        'choices': [{'index': 0, 'message': message, 'finish_reason': finish_reason}],
        'usage': {'prompt_tokens': 50, 'completion_tokens': 5},
    }
