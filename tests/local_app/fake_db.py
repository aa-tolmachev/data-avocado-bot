"""Подмена methods.psql_methods: та же сигнатура функций и те же тексты ответов,
но данные хранятся в памяти процесса, без PostgreSQL.

Чтобы ловить те же ошибки, что и на проде, эмулируем ограничения реальной БД:
- длины VARCHAR из PSQL_scripts/000_create_tables.sql (например current_state VARCHAR(30));
- невалидная дата (32.13.2025) не вставляется в TIMESTAMP.
Ошибка БД бросает исключение FakeDBError - как psycopg2 на проде.
"""
from datetime import datetime, timedelta

from methods.emoji import emoji
from dicts import meta_info


class FakeDBError(Exception):
    pass


#длины колонок из PSQL_scripts/000_create_tables.sql
VARCHAR = {
    'state.current_state': 30,
    'state.state_info': 1000,
    'user.first_name': 20,
    'user.last_name': 20,
    'user.telegram_username': 100,
    'transaction_fact.transaction_type': 30,
    'transaction_plan.transaction_type': 30,
    'transaction_plan.transaction_name': 100,
    'month_transaction_plan.transaction_type': 30,
    'month_transaction_plan.transaction_name': 100,
    'tasks.task': 200,
}


def _sql(value, column=None):
    """Значение, подставляемое в SQL-строку. Проверяем то, на чем упал бы реальный запрос."""
    if value is None:
        return None
    s = str(value)
    if column in VARCHAR and len(s) > VARCHAR[column]:
        raise FakeDBError("value too long for type character varying(%s): колонка %s, длина %s"
                          % (VARCHAR[column], column, len(s)))
    return s


def _date(value):
    """'20251231' или '20251231 235959' -> datetime, как TIMESTAMP в postgres."""
    s = _sql(value)
    for fmt in ('%Y%m%d %H%M%S', '%Y%m%d'):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass
    raise FakeDBError('invalid input syntax for type timestamp: "%s"' % s)


#############################  хранилище  #############################

def _empty_db():
    return {'state': {}, 'user': {}, 'wallet': [], 'transaction_fact': [], 'transaction_plan': [],
            'month_transaction_plan': [], 'tasks': [], 'activities': [], 'external_token': [],
            'seq': 0}


DB = _empty_db()


def reset():
    DB.clear()
    DB.update(_empty_db())


def _next_id():
    DB['seq'] += 1
    return DB['seq']


def dump():
    """Состояние БД для панели отладки."""
    def ser(v):
        if isinstance(v, datetime):
            return v.strftime('%d.%m.%Y %H:%M')
        return v
    out = {}
    for k, v in DB.items():
        if k == 'seq':
            continue
        rows = list(v.values()) if isinstance(v, dict) else v
        out[k] = [{kk: ser(vv) for kk, vv in r.items()} for r in rows]
    return out


#############################  время  #############################

def now_str():
    return datetime.now().strftime('%Y%m%d %H%M%S')


def tomorrow_str_func():
    return (datetime.now() + timedelta(days=1)).strftime('%Y%m%d')


def today_str_func():
    return datetime.now().strftime('%Y%m%d')


def _touch(chat_id):
    u = DB['user'].get(str(chat_id))
    if u:
        u['last_message_at'] = datetime.now()


#############################  пользователь / состояние  #############################

def new_user(chat_id=None, json_update=None):
    key = str(chat_id)
    if key not in DB['user']:
        DB['state'][key] = {'chat_id': chat_id, 'current_state': '/start', 'state_info_1': None,
                            'state_info_2': None, 'state_info_3': None, 'state_info_4': None,
                            'state_info_5': None}
        chat = json_update['message']['chat']
        #на проде None превращается в строку 'None' - так же и здесь
        DB['user'][key] = {'id': _next_id(), 'chat_id': chat_id,
                           'first_name': str(chat.get('first_name'))[:20],
                           'last_name': str(chat.get('last_name'))[:20],
                           'telegram_username': str(chat.get('username'))[:100],
                           'personal_wallet_id': None,
                           'created_at': datetime.now(), 'last_message_at': datetime.now()}
    return '200'


def last_state(chat_id=None, state=None):
    key = str(chat_id)
    state = _sql(state, 'state.current_state')
    if key in DB['state']:
        DB['state'][key]['current_state'] = state
    else:
        DB['state'][key] = {'chat_id': chat_id, 'current_state': state, 'state_info_1': None,
                            'state_info_2': None, 'state_info_3': None, 'state_info_4': None,
                            'state_info_5': None}
    _touch(chat_id)
    return '200'


def insert_state_info(chat_id=None, state_info=None, state_id=None):
    key = str(chat_id)
    if key in DB['state']:
        n = 1 if state_id is None else state_id
        DB['state'][key]['state_info_%s' % n] = _sql(state_info, 'state.state_info')
        _touch(chat_id)
    return '200'


def clear_state(chat_id=None):
    st = DB['state'].get(str(chat_id))
    if st:
        for i in range(1, 6):
            st['state_info_%s' % i] = None
    return 200


def user_data(chat_id=None):
    key = str(chat_id)
    st = DB['state'].get(key)
    if st is None:
        return {'last_state': 'unknown', 'state_info_1': 'unknown', 'state_info_2': 'unknown',
                'state_info_3': 'unknown', 'state_info_4': 'unknown', 'state_info_5': 'unknown',
                'user_id': 'unknown', 'personal_wallet_id': 'unknown', 'status': 404}
    u = DB['user'].get(key)
    if u is None:
        #на проде: строка в state есть, а в user нет -> df_user['id'][0] падает с KeyError
        raise KeyError("строка в public.state есть, а в public.user нет (df_user['id'][0])")
    return {'last_state': st['current_state'], 'state_info_1': st['state_info_1'],
            'state_info_2': st['state_info_2'], 'state_info_3': st['state_info_3'],
            'state_info_4': st['state_info_4'], 'state_info_5': st['state_info_5'],
            'user_id': u['id'], 'personal_wallet_id': u['personal_wallet_id'], 'status': 200}


def make_wallet(chat_id=None):
    u = DB['user'].get(str(chat_id))
    if u is None:
        text = 'Сначала зарегистрируйтесь, иначе я не могу... /start'
        reply_markup = {'keyboard': [['/start']], 'resize_keyboard': True, 'one_time_keyboard': False}
    else:
        if u['personal_wallet_id'] is not None:
            text = 'У Вас уже есть кошелек, хотите его использовать?'
        else:
            wallet_id = _next_id()
            DB['wallet'].append({'id': wallet_id, 'balance': 0, 'created_at': datetime.now(),
                                 'last_transaction_at': datetime.now()})
            u['personal_wallet_id'] = wallet_id
            text = emoji('банк') + 'Круто, личный кошелек создан! можем начинать!' + emoji('смайл_спокойствие') + '\n'
            text += 'для описания функций можешь использовать помощь -> /help'
        reply_markup = {'keyboard': [['/wallet_action']], 'resize_keyboard': True, 'one_time_keyboard': False}
    return {'status': 200, 'text': text, 'reply_markup': reply_markup}


#############################  кошелек  #############################

def add_transaction_fact(chat_id=None, summa=None, dict_user_data=None):
    if 'float' not in str(type(summa)):
        return 400
    DB['transaction_fact'].append({
        'id': _next_id(), 'user_id': dict_user_data['user_id'],
        'wallet_id': dict_user_data['personal_wallet_id'],
        'transaction_type': _sql(dict_user_data['state_info_1'], 'transaction_fact.transaction_type'),
        'summa': summa, 'date_fact': datetime.now()})
    return 200


def add_transaction_plan(chat_id=None, summa=None, dict_user_data=None):
    d = dict_user_data
    for v in [d['state_info_1'], d['state_info_2'], d['state_info_3'], d['state_info_4'],
              d['user_id'], d['personal_wallet_id']]:
        if v is None:
            return 400
    if 'float' not in str(type(summa)):
        return 400
    DB['transaction_plan'].append({
        'id': _next_id(), 'user_id': d['user_id'], 'wallet_id': d['personal_wallet_id'],
        'transaction_type': _sql(d['state_info_4'], 'transaction_plan.transaction_type'),
        'transaction_name': _sql(d['state_info_2'][:100], 'transaction_plan.transaction_name'),
        'summa': summa, 'date_plan': _date(d['state_info_3']), 'flg_done': False})
    return 200


def add_transaction_plan_month(chat_id=None, summa=None, dict_user_data=None):
    d = dict_user_data
    for v in [d['state_info_1'], d['state_info_2'], d['state_info_3'], d['state_info_4'],
              d['user_id'], d['personal_wallet_id']]:
        if v is None:
            return 400
    if 'float' not in str(type(summa)):
        return 400
    try:
        day = int(d['state_info_3'])
    except ValueError:
        raise FakeDBError('invalid input syntax for type integer: "%s"' % d['state_info_3'])
    DB['month_transaction_plan'].append({
        'id': _next_id(), 'user_id': d['user_id'], 'wallet_id': d['personal_wallet_id'], 'day': day,
        'transaction_name': _sql(d['state_info_2'][:100], 'month_transaction_plan.transaction_name'),
        'transaction_type': _sql(d['state_info_4'], 'month_transaction_plan.transaction_type'),
        'summa': summa})
    return 200


def _plan_list(user_id):
    """Общий список разовых (в этом месяце, с сегодня) и ежемесячных (с сегодняшнего числа) трат,
    отсортированный по дню - как в list/delete/change_transaction_plan на проде."""
    now = datetime.now()
    today = datetime(now.year, now.month, now.day)
    items = []
    for r in DB['transaction_plan']:
        if r['user_id'] == user_id and r['date_plan'] >= today and r['date_plan'].month == now.month:
            items.append(('once', r['date_plan'].day, r))
    for r in DB['month_transaction_plan']:
        if r['user_id'] == user_id and r['day'] >= now.day:
            items.append(('monthly', r['day'], r))
    items.sort(key=lambda x: x[1])
    return items


MONTH_NAMES = {1: 'январь', 2: 'февраль', 3: 'март', 4: 'апрель', 5: 'май', 6: 'июнь', 7: 'июль',
               8: 'август', 9: 'сентябрь', 10: 'октябрь', 11: 'ноябрь', 12: 'декабрь'}


def list_transaction_plan(chat_id=None, user_id=None):
    response = {'status': 200, 'report': 'transaction_plan', 'system_message': 'No report',
                'text': 'NaN', 'reply_markup': 'NaN'}
    items = _plan_list(user_id)
    if not items:
        return response
    text = 'Вот список запланированных трат на %s:\n\n' % MONTH_NAMES[datetime.now().month]
    for i, (_, day, r) in enumerate(items):
        text += str(i + 1) + ': ' + str(day) + ' числа, ' + str(r['transaction_name']) + ', ' + str(int(r['summa'])) + ' руб.\n'
    text += '\nЧто-то нужно сделать, Владыка?'
    response['text'] = text
    response['reply_markup'] = {'keyboard': [['Изменить', 'Удалить'], ['Добавить', 'меню']],
                                'resize_keyboard': True, 'one_time_keyboard': False}
    response['system_message'] = 'Have reports'
    return response


def delete_transaction_plan(chat_id=None, user_id=None, delete_num=None):
    response = {'status': 200, 'report': 'delete_transaction_plan', 'system_message': 'No report',
                'text': None, 'reply_markup': None}
    items = _plan_list(user_id)
    if not items:
        return response
    if len(items) >= delete_num:
        #на проде iloc[delete_num-1]: 0 и отрицательные номера тоже "работают" (iloc[-1] - последняя)
        kind, _, r = items[delete_num - 1]
        DB['transaction_plan' if kind == 'once' else 'month_transaction_plan'].remove(r)
        response['text'] = 'Плановая операция удалена сир!'
    else:
        response['text'] = 'Легче ковбой, введи существующий номер операции'
        response['reply_markup'] = {'keyboard': [['меню']], 'resize_keyboard': True, 'one_time_keyboard': True}
    return response


def change_transaction_plan_1(chat_id=None, user_id=None, change_num=None):
    response = {'status': 200, 'report': 'change_transaction_plan', 'system_message': 'No report',
                'text': None, 'reply_markup': None}
    items = _plan_list(user_id)
    if not items:
        return response
    if len(items) >= change_num:
        kind = items[change_num - 1][0]
        if kind == 'monthly':
            text = 'Так так, посмотрим. Эта ежемесячная операция, укажите, в какой день напоминать от 1 до 28'
        else:
            text = 'Хм, разовая операция, на какую дату перенести? В формате -> 22.03.1990'
        response['system_message'] = kind
    else:
        text = 'А у тебя не очень хорошо с целыми числами... Введи существующий номер операции'
    response['text'] = text
    response['reply_markup'] = {'keyboard': [['меню']], 'resize_keyboard': True, 'one_time_keyboard': True}
    return response


def change_transaction_plan_2(chat_id=None, user_id=None, change_num=None, type=None, date_plan=None):
    change_num = int(change_num)
    response = {'status': 200, 'report': 'change_transaction_plan', 'system_message': 'No report',
                'text': None, 'reply_markup': None}
    items = _plan_list(user_id)
    if not items:
        return response
    kind, _, r = items[change_num - 1]
    if kind == 'monthly':
        r['day'] = int(date_plan)
    else:
        r['date_plan'] = _date(date_plan)
    return response


#############################  отчеты  #############################

def _expenses_by_type(user_id, start, end):
    res = {}
    for r in DB['transaction_fact']:
        if r['user_id'] == user_id and start <= r['date_fact'] < end:
            res[r['transaction_type']] = res.get(r['transaction_type'], 0) + r['summa']
    return sorted(res.items(), key=lambda x: -x[1])


def _month_start(y, m):
    return datetime(y, m, 1)


def report_prev_expense(chat_id=None, user_id=None):
    #упрощенная версия (без pandas): суммы по типам за прошлый месяц
    now = datetime.now()
    prev = _month_start(now.year if now.month > 1 else now.year - 1, now.month - 1 if now.month > 1 else 12)
    rows = _expenses_by_type(user_id, prev, _month_start(now.year, now.month))
    if not [r for r in DB['transaction_fact'] if r['user_id'] == user_id]:
        text = 'За прошлый месяц трат не найдено...'
    else:
        text = 'Ваши траты в прошлом месяце: \n'
        for t, s in rows:
            text += t + ': ' + str(int(round(s, 0))) + ' руб.\n'
        text += '\nИтого на сумму ' + str(int(round(sum(s for _, s in rows), 0))) + ' руб.\n'
    return {'text': text, 'status': 200}


def report_cur_expense(chat_id=None, user_id=None):
    #упрощенная версия: без сравнения со средним за прошлые месяцы
    now = datetime.now()
    nxt = _month_start(now.year if now.month < 12 else now.year + 1, now.month + 1 if now.month < 12 else 1)
    rows = _expenses_by_type(user_id, _month_start(now.year, now.month), nxt)
    if not [r for r in DB['transaction_fact'] if r['user_id'] == user_id]:
        text = 'За текущий месяц трат не найдено...'
    else:
        text = 'Ваши траты в текущем месяце: \n'
        for t, s in rows:
            text += t + ': ' + str(int(round(s, 0))) + ' руб.\n'
        text += '\nИтого на сумму ' + str(int(round(sum(s for _, s in rows), 0))) + ' руб.\n'
    return {'text': text, 'status': 200}


#############################  дела  #############################

def add_task(chat_id=None, date_plan=None, dict_user_data=None):
    response = {'status': 200, 'report': 'add_task', 'system_message': 'No report', 'text': None, 'reply_markup': None}
    try:
        task_name = dict_user_data['state_info_2']
        user_id = dict_user_data['user_id']
        is_main_task = task_name.replace(' ', '')[0] == "!"
        response['text'] = 'Записано! Я напомню Вам о данном деле, можете не переживать.'
        if date_plan == 'сегодня':
            date_plan = today_str_func()
            response['text'] = 'Оки-доки - не забудь сегодня только сделать ' + emoji('смайл_прищур')
        DB['tasks'].append({'id': _next_id(), 'user_id': user_id, 'task': _sql(task_name, 'tasks.task'),
                            'date_task': _date(date_plan), 'flg_done': False, 'flg_main': is_main_task})
    except Exception:
        response['text'] = 'Что-то пошло не так, не получилось записать...'
    return response


def check_task(chat_id=None, command=None, dict_user_data=None):
    response = {'status': 200, 'report': 'check_task', 'system_message': 'No report', 'text': None, 'reply_markup': None}
    try:
        user_id = dict_user_data['user_id']
        now = datetime.now()
        day = datetime(now.year, now.month, now.day)
        if command == 'На сегодня':
            start, end = day, day + timedelta(days=1)
        elif command == 'На текущую неделю':
            start = day - timedelta(days=day.weekday())
            end = start + timedelta(days=7)
        elif command == 'На текущий месяц':
            start = datetime(now.year, now.month, 1)
            end = datetime(now.year + (now.month == 12), now.month % 12 + 1, 1)
        else:
            #на проде cur.execute не вызывается -> cur.description = None -> падение -> except
            raise FakeDBError('нет такого периода: ' + str(command))
        tasks = sorted([t for t in DB['tasks'] if t['user_id'] == user_id and start <= t['date_task'] < end],
                       key=lambda t: t['date_task'])
        if not tasks:
            response['text'] = command + ' дел нет.'
        else:
            text = command + ' следующие дела:\n\n'
            for num, t in enumerate(tasks, 1):
                date_row_task = '' if command == 'На сегодня' else t['date_task'].strftime('%d.%m.%Y')
                text += str(num) + ': ' + t['task'] + ' ' + date_row_task + '\n'
            response['text'] = text
            response['reply_markup'] = meta_info.markup_non_important_to_tommorow
    except Exception:
        response['text'] = 'Что-то пошло не так, не получилось записать...'
    return response


def move_to_tomorrow(chat_id=None, dict_user_data=None):
    response = {'status': 200, 'report': 'move_to_tomorrow', 'system_message': 'No report', 'text': None, 'reply_markup': None}
    today = _date(today_str_func())
    tomorrow = _date(tomorrow_str_func())
    for t in DB['tasks']:
        if t['user_id'] == dict_user_data['user_id'] and t['date_task'] == today and t['flg_main'] is False:
            t['flg_done'] = False
            t['date_task'] = tomorrow
    response['text'] = 'Неважные дела пересены на завтра, расслабтесь сегодня! ' + emoji('руки_вверх') * 3
    return response


def complete_tasks(chat_id=None, dict_user_data=None):
    response = {'status': 200, 'report': 'complete_tasks', 'system_message': 'No report', 'text': None, 'reply_markup': None}
    today = _date(today_str_func())
    for t in DB['tasks']:
        if t['user_id'] == dict_user_data['user_id'] and t['date_task'] == today:
            t['flg_done'] = True
    response['text'] = 'Все задачи на сегодня выполнены! ' + emoji('руки_вверх') * 3
    return response


#############################  активности / интеграции  #############################

def add_activity(chat_id=None, activity_type=None, activity_from='telegram', dict_user_data=None):
    response = {'status': 200, 'report': 'add_activity', 'system_message': 'No report', 'text': None, 'reply_markup': None}
    try:
        DB['activities'].append({'id': _next_id(), 'user_id': dict_user_data['user_id'],
                                 'date_activity': datetime.now(), 'activity_type': _sql(activity_type),
                                 'activity_from': _sql(activity_from)})
        response['text'] = ('Записано! ' + emoji('галочка') + ' Активность "' + activity_type
                            + '" засчитана в колесо баланса этой недели. Что-то еще?')
    except Exception:
        response['text'] = 'Что-то пошло не так, не получилось записать...'
    return response


def add_external_app(chat_id=None, external_app=None, external_app_token=None, dict_user_data=None):
    user_id = dict_user_data['user_id']
    token = _sql(external_app_token)
    for r in DB['external_token']:
        if r['user_id'] == user_id and r['external_app'] == external_app:
            r['external_app_token'] = token
            r['date_update'] = datetime.now()
            return '200'
    DB['external_token'].append({'id': _next_id(), 'user_id': user_id, 'external_app': external_app,
                                 'external_app_token': token, 'date_update': datetime.now()})
    return '200'
