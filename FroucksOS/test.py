import telebot

from telebot import types  # Импортируем модуль для работы с inline кнопками
import sqlite3
from datetime import datetime, timedelta

# создание бот и подключение токена
bot = telebot.TeleBot('7023063772:AAFFbn8O4wnmyTaCDQnoDimkSC5KDLMeuw4')

# подключение бд и создание курсора

db = sqlite3.connect('database.db', check_same_thread=False)
c = db.cursor()

c.execute('''
          CREATE TABLE IF NOT EXISTS users (
          id INTEGER UNIQUE,
          user_name TEXT,
          text TEXT,
          date DATE,
          moderator INTEGER 
          )
          ''')

c.execute('''
          CREATE TABLE IF NOT EXISTS moderators (
          id INTEGER UNIQUE,
          user_name TEXT,
          score INTEGER
          )
          ''')

def check_user(id):
    all_data = c.execute('SELECT * FROM users WHERE id = ?', (id,)).fetchall()
    return all_data

def check_moderator(id):
    moderator_data = c.execute('SELECT moderator FROM users WHERE id = ?', (id,)).fetchone()
    return moderator_data

@bot.message_handler(commands = ['start'])
def MAIN(message):
    id = message.from_user.id
    user_name = message.from_user.username
    if check_user(id) == False:
        if check_moderator(id) == 1:
            moderation_mode()

def moderation_mode():
    @bot.message_handler(commands = ['moderation'])
    def moderation(message):
        id = message.from_user.id
        user_name = message.from_user.username
        bot.send_message

if __name__ == '__main__':
    print('Бот запущен!')

    bot.infinity_polling()
