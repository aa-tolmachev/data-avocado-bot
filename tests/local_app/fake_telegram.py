"""Подмена methods.telegram_bot_methods и methods.crypto: вместо запросов в Telegram API
сообщения складываются в OUTBOX, а сервер отдает их странице чата."""
import os

OUTBOX = []


def send_message(chat_id=None, text='/help -> список возможных команд', reply_markup=None):
    OUTBOX.append({'type': 'text', 'text': text, 'reply_markup': reply_markup})
    return '200'


def send_photo(chat_id=None, photo_path=None, photo_delete=True):
    #на проде файл открывается до отправки - если его нет, будет FileNotFoundError
    if not os.path.isfile(photo_path):
        raise FileNotFoundError(photo_path)
    OUTBOX.append({'type': 'photo', 'path': os.path.normpath(photo_path)})
    #файлы из репозитория не удаляем, даже если photo_delete=True
    return '200'


def send_location(chat_id=None, longitude=None, latitude=None):
    OUTBOX.append({'type': 'text', 'text': '[локация] %s, %s' % (latitude, longitude), 'reply_markup': None})
    return '200'


def get_updates():
    return {'result': []}


#methods.crypto - сервис cryptonator больше не работает, отдаем фиксированные курсы
def crypto_curse():
    return {'ETH_USD': 3000.0, 'LTC_USD': 80.0, 'EOS_USD': 0.5}
