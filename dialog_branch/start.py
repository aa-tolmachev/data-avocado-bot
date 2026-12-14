from methods import psql_methods
from methods.emoji import emoji

from dicts import meta_info



#первое знакомство с пользователем
def welcome(chat_id = None , json_update = None):
    r = psql_methods.new_user(chat_id , json_update)
    #повторный /start у старого пользователя тоже ведет на кнопку "Записать дело" - ставим состояние старта
    r = psql_methods.last_state(chat_id, '/start')
    text = emoji('колокольчик') + ' Привет! Я помогу не забывать о делах.\n\n'
    text += 'Запишите задачу и выберите дату - утром в этот день я пришлю список дел. '
    text += 'Не успели сделать - сам перенесу на следующий день.\n\n'
    text += 'Как это выглядит:\n\n'
    text += emoji('человек') + ' Оплатить интернет\n'
    text += emoji('календарь') + ' Дата: 20 декабря\n\n'
    text += 'Утром 20 декабря:\n'
    text += emoji('робот') + ' Сегодня есть запланированные дела:\n'
    text += '1: Оплатить интернет\n\n'
    text += 'Попробуйте - нажмите «Записать дело» ' + emoji('палец вниз')
    reply_markup = {'keyboard': [['Записать дело']], 'resize_keyboard': True, 'one_time_keyboard': True}

    return text , reply_markup


#первое дело сразу после старта: заводим все нужное (кошелек) и переходим в сценарий записи дела
def first_task(chat_id = None , command = None):
    r = psql_methods.make_wallet(chat_id)
    #дальше ведет обычный сценарий Дела -> Записать дело (dialog_branch/task.py 4->1->1)
    r = psql_methods.last_state(chat_id, 'Дела')
    r = psql_methods.insert_state_info(chat_id = chat_id , state_info = 'Записать дело' , state_id = 1)
    text = 'Напишите, что нужно сделать. Например: Оплатить интернет\n\n'
    text += 'Если дело очень важное - поставьте "!" в начале.'
    reply_markup = {'keyboard': [['меню']], 'resize_keyboard': True, 'one_time_keyboard': True}

    return text , reply_markup


#справочная информация
def start_help(chat_id = None, command = None):
    r = psql_methods.last_state(chat_id, '/help')
    text = 'Привет!' +  emoji('фанфары') + '\n'
    text += 'Что я понимаю: \n'
    text += 'Кошелек - работа с кошельком, формирование фактических и плановых трат \n'
    text += 'Дела - запланированный перечень задач, планы, напоминание и тому подобное \n'
    text += 'Отчеты - различные отчеты с интересной информацией \n'
    text += "Если что-то пошло не так - напиши 'меню' и ты вернешься на главное меню\n"

    return text

#создание кошелька для пользователя
def wallet_create(chat_id = None , command = None):
    r = psql_methods.last_state(chat_id, 'Создать кошелек')
    r = psql_methods.make_wallet(chat_id)
    text = r['text']

    return text

#возврат в главное меню
def menu(chat_id=None , command=None):
    r = psql_methods.last_state(chat_id, 'меню')
    r = psql_methods.clear_state(chat_id = chat_id)
    text = 'Окей!' + emoji('thumbs_up') + ' Что хотим сделать?'

    return text


#основная функция определения нужных движений далее
def main(command = None , chat_id = None , json_update = None, dict_user_data = None):


    #список стартовых команд 
    if 'start' in command:
        text , reply_markup = welcome(chat_id = chat_id , json_update = json_update)

    elif command == 'Записать дело':
        text , reply_markup = first_task(chat_id = chat_id , command = command)

    elif 'Создать кошелек' in command:
        text = wallet_create(chat_id = chat_id , command = command)
        reply_markup = meta_info.reply_markup_main


    return text , reply_markup


