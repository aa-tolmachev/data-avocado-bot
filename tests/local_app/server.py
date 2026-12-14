"""Локальный симулятор чата с ботом.

Запуск из корня репозитория:
    python3 tests/local_app/server.py
и открыть http://localhost:8765

Работает настоящий код бота (router + dialog_branch), подменены только:
- methods.psql_methods        -> fake_db (данные в памяти, сбрасываются кнопкой или перезапуском)
- methods.telegram_bot_methods -> fake_telegram (сообщения уходят на страницу, а не в Telegram)
- methods.crypto              -> fake_telegram.crypto_curse (фиксированные курсы)
"""
import json
import os
import sys
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
#ветки диалога открывают картинки по относительному пути ./images/...
os.chdir(ROOT)

#подменяем модули ДО импорта роутера и веток диалога
import methods  # noqa: E402
import fake_db  # noqa: E402
import fake_telegram  # noqa: E402

for name, module in [('psql_methods', fake_db), ('telegram_bot_methods', fake_telegram), ('crypto', fake_telegram)]:
    sys.modules['methods.' + name] = module
    setattr(methods, name, module)

import router.route  # noqa: E402

PORT = int(os.getenv('LOCAL_APP_PORT', '8765'))
CHAT_ID = 100500
CHAT = {'id': CHAT_ID, 'first_name': 'Тест', 'last_name': 'Тестов', 'username': 'local_tester', 'type': 'private'}
UPDATE_ID = [0]


def handle_message(text):
    """Повторяет app.main(): user_data -> route.meta -> make_dialog_branch -> send_message."""
    fake_telegram.OUTBOX.clear()
    UPDATE_ID[0] += 1
    json_update = {'update_id': UPDATE_ID[0],
                   'message': {'message_id': UPDATE_ID[0], 'chat': dict(CHAT), 'from': dict(CHAT), 'text': text}}
    debug = {'meta_path': None, 'state_before': None, 'error': None}
    try:
        dict_user_data = fake_db.user_data(CHAT_ID)
        debug['state_before'] = {k: str(v) if v is not None else None for k, v in dict_user_data.items()}
        meta_path = router.route.meta(chat_id=CHAT_ID, command=text, dict_user_data=dict_user_data)
        debug['meta_path'] = meta_path
        answer, reply_markup = router.route.make_dialog_branch(meta_path=meta_path, chat_id=CHAT_ID, command=text,
                                                               dict_user_data=dict_user_data, json_update=json_update)
        fake_telegram.send_message(chat_id=CHAT_ID, text=answer, reply_markup=reply_markup)
    except Exception:
        #на проде app.main() глотает исключение - пользователь просто не получает ответа
        debug['error'] = traceback.format_exc()
        print(debug['error'])

    #на проде telegram отклонит пустой текст (400 Bad Request: message text is empty)
    for m in fake_telegram.OUTBOX:
        if m['type'] == 'text' and not str(m['text'] or '').strip():
            m['telegram_error'] = 'Telegram API вернет 400: message text is empty - сообщение не дойдет'

    return {'messages': list(fake_telegram.OUTBOX), 'debug': debug, 'state': current_state()}


def current_state():
    return {'chat_id': CHAT_ID, 'db': fake_db.dump()}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype='application/json; charset=utf-8'):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False, default=str).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split('?')[0]
        if path in ('/', '/index.html'):
            with open(os.path.join(HERE, 'index.html'), 'rb') as f:
                return self._send(200, f.read(), 'text/html; charset=utf-8')
        if path == '/api/state':
            return self._send(200, current_state())
        if path.startswith('/images/'):
            full = os.path.normpath(os.path.join(ROOT, path.lstrip('/')))
            if full.startswith(os.path.join(ROOT, 'images') + os.sep) and os.path.isfile(full):
                with open(full, 'rb') as f:
                    return self._send(200, f.read(), 'image/png')
        self._send(404, {'error': 'not found'})

    def do_POST(self):
        length = int(self.headers.get('Content-Length') or 0)
        data = json.loads(self.rfile.read(length) or b'{}')
        if self.path == '/api/send':
            return self._send(200, handle_message(str(data.get('text', ''))))
        if self.path == '/api/reset':
            fake_db.reset()
            return self._send(200, current_state())
        self._send(404, {'error': 'not found'})

    def log_message(self, fmt, *args):
        pass


if __name__ == '__main__':
    print('Симулятор бота: http://localhost:%s' % PORT)
    HTTPServer(('127.0.0.1', PORT), Handler).serve_forever()
