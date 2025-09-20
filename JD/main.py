import telebot
import sqlite3
from telebot import types
from datetime import datetime

API_TOKEN = "7023063772:AAFFbn8O4wnmyTaCDQnoDimkSC5KDLMeuw4"  # токен бота
bot = telebot.TeleBot(API_TOKEN)

# Соединение с базой данных SQLite
db = sqlite3.connect('database.db', check_same_thread=False)
c = db.cursor()

# Словарь для хранения состояний регистрации пользователей
user_states = {}

def init_db():
    c.executescript("""
        CREATE TABLE IF NOT EXISTS passengers (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          full_name TEXT NOT NULL,
          email TEXT,
          phone TEXT
        );

        CREATE TABLE IF NOT EXISTS trains (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          train_number TEXT NOT NULL UNIQUE,
          model TEXT
        );

        CREATE TABLE IF NOT EXISTS trips (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          train_id INTEGER,
          from_station TEXT,
          to_station TEXT,
          departure DATETIME,
          arrival DATETIME,
          seats_total INTEGER,
          seats_available INTEGER,
          price INTEGER,
          FOREIGN KEY (train_id) REFERENCES trains(id)
        );

        CREATE TABLE IF NOT EXISTS tickets (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          passenger_id INTEGER,
          trip_id INTEGER,
          seat_number TEXT,
          purchase_date DATETIME DEFAULT CURRENT_TIMESTAMP,
          price REAL,
          FOREIGN KEY (passenger_id) REFERENCES passengers(id),
          FOREIGN KEY (trip_id) REFERENCES trips(id)
        );

        DROP TRIGGER IF EXISTS before_ticket_insert;
        CREATE TRIGGER before_ticket_insert
        BEFORE INSERT ON tickets
        FOR EACH ROW
        BEGIN
            SELECT
                CASE
                    WHEN ((SELECT seats_available FROM trips WHERE id = NEW.trip_id) <= 0)
                    THEN RAISE(ABORT, 'Нет свободных мест на выбранном рейсе')
                END;
        END;

        DROP TRIGGER IF EXISTS after_ticket_insert;
        CREATE TRIGGER after_ticket_insert
        AFTER INSERT ON tickets
        FOR EACH ROW
        BEGIN
            UPDATE trips
            SET seats_available = seats_available - 1
            WHERE id = NEW.trip_id;
        END;
    """)
    db.commit()

def get_passenger_id(user):
    """
    Поиск пользователя по его Telegram-имени (username или first_name) в таблице passengers.
    Если пользователь не найден, создается новая запись с пустыми email и phone.
    """
    username = user.username if user.username else user.first_name
    result = c.execute("SELECT id FROM passengers WHERE full_name = ?", (username,)).fetchone()
    if result is None:
        c.execute("INSERT INTO passengers (full_name, email, phone) VALUES (?, ?, ?)", (username, "", ""))
        db.commit()
        return c.lastrowid
    else:
        return result[0]

def get_ticket_price(trip_id):
    """
    Получение цены билета для заданного рейса.
    Цена берется из таблицы trips (поле price) и возвращается как число типа float.
    """
    query = "SELECT price FROM trips WHERE id = ?"
    result = c.execute(query, (trip_id,)).fetchone()
    if result is None:
         raise Exception("Рейс не найден")
    return float(result[0])
    
@bot.message_handler(commands=['start'])
def start_handler(message):
    """
    Обработчик команды /start:
    - Регистрирует пользователя, если он ранее не был зарегистрирован.
    - Запускает процесс ввода контактных данных: почты и телефона.
    """
    passenger_id = get_passenger_id(message.from_user)
    user_states[message.chat.id] = {"state": "await_email", "passenger_id": passenger_id}
    bot.send_message(message.chat.id, f"Привет, {message.from_user.first_name}! Введите, пожалуйста, вашу почту:")

@bot.message_handler(func=lambda message: message.chat.id in user_states)
def registration_handler(message):
    """
    Обработчик сообщений, связанных с вводом контактных данных (email и телефон).
    """
    chat_id = message.chat.id
    state_info = user_states.get(chat_id)
    if not state_info:
        return

    if state_info["state"] == "await_email":
        email = message.text.strip()
        # Обновляем почту пользователя в базе данных
        c.execute("UPDATE passengers SET email = ? WHERE id = ?", (email, state_info["passenger_id"]))
        db.commit()
        user_states[chat_id]["state"] = "await_phone"
        bot.send_message(chat_id, "Введите, пожалуйста, ваш номер телефона:")
    elif state_info["state"] == "await_phone":
        phone = message.text.strip()
        c.execute("UPDATE passengers SET phone = ? WHERE id = ?", (phone, state_info["passenger_id"]))
        db.commit()
        del user_states[chat_id]
        bot.send_message(chat_id, "Регистрация завершена! Для просмотра списка команд отправьте /help")

@bot.message_handler(commands=['help'])
def help_handler(message):
    """
    Обработчик команды /help: выводит список доступных команд бота.
    """
    help_text = (
        "Список команд бота:\n"
        "/start - регистрация и ввод контактных данных\n"
        "/buyticket - купить билет\n"
        "/mytickets - посмотреть купленные билеты\n"
        "/help - список команд"
    )
    bot.send_message(message.chat.id, help_text)

@bot.message_handler(commands=['buyticket'])
def buy_ticket_handler(message):
    """
    Обработчик команды /buyticket:
    - Показывает пользователю список рейсов с доступными местами.
    """
    trips = c.execute(
        "SELECT id, from_station, to_station, departure, seats_available, price FROM trips WHERE seats_available > 0"
    ).fetchall()
    
    if not trips:
        bot.send_message(message.chat.id, "К сожалению, нет доступных рейсов для покупки билета.")
        return
    
    keyboard = types.InlineKeyboardMarkup()
    for trip in trips:
        trip_id, from_station, to_station, departure, seats_available, price = trip
        try:
            dt = datetime.strptime(departure, "%Y-%m-%d %H:%M:%S")
            formatted_departure = dt.strftime("%H:%M %d.%m.%y")
        except Exception:
            formatted_departure = departure
        text = (f"{from_station} -> {to_station} | отправление: {formatted_departure} | "
                f"свободно мест: {seats_available} | цена: {price} руб.")
        button = types.InlineKeyboardButton(text=text, callback_data=f"buy_ticket_{trip_id}")
        keyboard.add(button)
    
    bot.send_message(
        message.chat.id,
        "Выберите рейс для покупки билета:",
        reply_markup=keyboard
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("buy_ticket_"))
def callback_buy_ticket(call):
    """
    Обработчик нажатия кнопки для покупки билета:
    - Получает цену билета из таблицы trips с помощью функции get_ticket_price.
    - Добавляет билет в базу данных.
    - Триггеры в базе данных позаботятся о проверке и обновлении количества мест.
    - Показывает пользователю цену купленного билета.
    """
    trip_id = call.data.split("_")[-1]
    passenger_id = get_passenger_id(call.from_user)
    try:
        price = get_ticket_price(trip_id)
        c.execute(
            "INSERT INTO tickets (passenger_id, trip_id, seat_number, price) VALUES (?, ?, ?, ?)",
            (passenger_id, trip_id, "1", price)
        )
        db.commit()
        bot.answer_callback_query(call.id, "Билет успешно куплен!")
        bot.send_message(call.message.chat.id, f"Поздравляем! Ваш билет на рейс {trip_id} успешно приобретён. Цена билета: {price} руб.")
    except Exception as e:
        bot.answer_callback_query(call.id, f"Ошибка при покупке билета: {e}")
        bot.send_message(call.message.chat.id, f"Ошибка при покупке билета: {e}")

@bot.message_handler(commands=['mytickets'])
def my_tickets_handler(message):
    """
    Обработчик команды /mytickets:
    - Выводит список купленных пользователем билетов.
    """
    passenger_id = get_passenger_id(message.from_user)
    tickets = c.execute("""
        SELECT trips.from_station, trips.to_station, trips.departure, trips.arrival, tickets.seat_number, tickets.price
        FROM tickets 
        JOIN trips ON tickets.trip_id = trips.id 
        WHERE tickets.passenger_id = ?
    """, (passenger_id,)).fetchall()
    
    if not tickets:
        bot.send_message(message.chat.id, "У вас нет купленных билетов.")
        return
    
    response_lines = ["Ваши билеты:"]
    for t in tickets:
        from_station, to_station, departure, arrival, seat_number, price = t
        try:
            dt_dep = datetime.strptime(departure, "%Y-%m-%d %H:%M:%S")
            formatted_dep = dt_dep.strftime("%H:%M %d.%m.%y")
        except Exception:
            formatted_dep = departure
        try:
            dt_arr = datetime.strptime(arrival, "%Y-%m-%d %H:%M:%S")
            formatted_arr = dt_arr.strftime("%H:%M %d.%m.%y")
        except Exception:
            formatted_arr = arrival
        
        line = f"{from_station} -> {to_station} | отправление: {formatted_dep} | прибытие: {formatted_arr} | место: {seat_number} | цена: {price} руб."
        response_lines.append(line)
    
    response_message = "\n\n".join(response_lines)
    bot.send_message(message.chat.id, response_message)

if __name__ == '__main__':
    init_db()
    bot.polling()
    print('Бот запущен.')


