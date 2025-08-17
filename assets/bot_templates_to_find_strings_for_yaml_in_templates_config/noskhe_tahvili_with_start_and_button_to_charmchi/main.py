import telebot
import json

# TOKEN = "7677976794:AAHe7WBdNTvVnVIyiW-Am5tKXpdPQGLxgq4"
# first token is charmchi_bot
TOKEN = "2076371567:AAF7xXQMPI86FpcFWZVgWzlK6jtWKb60DDw"
# "second token is for ppppppppp @fklklklkl_bot:"
ADMIN_ID = 202910393  # جایگزین کن با آی‌دی تلگرام ادمین
bot = telebot.TeleBot(TOKEN)

# فایل ذخیره اطلاعات کاربران و وظایف
DATA_FILE = "/app/noskhe_tahvili/src/data.json"


def load_data():
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"users": {}, "tasks": {}}


def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        print(json.dumps(data, indent=4, ensure_ascii=False))
        json.dump(data, f, indent=4, ensure_ascii=False)


data = load_data()


@bot.message_handler(commands=["start"])
def start(message):
    if message.chat.id == ADMIN_ID:  # اگر کاربر ادمین باشد
        keyboard = telebot.types.InlineKeyboardMarkup()
        keyboard.add(
            telebot.types.InlineKeyboardButton(
                text="نمایش وظایف", callback_data="show_tasks_admin"
            )
        )
        keyboard.add(
            telebot.types.InlineKeyboardButton(
                text="افزودن وظیفه", callback_data="add_task"
            )
        )
        keyboard.add(
            telebot.types.InlineKeyboardButton(
                text="افزودن کاربر", callback_data="add_user"
            )
        )
        keyboard.add(
            telebot.types.InlineKeyboardButton(
                text="حذف کاربر", callback_data="remove_user"
            )
        )
        keyboard.add(
            telebot.types.InlineKeyboardButton(
                text="لیست کاربران", callback_data="list_users"
            )
        )
        keyboard.add(
            telebot.types.InlineKeyboardButton(
                text="حذف وظیفه", callback_data="remove_task"
            )
        )
        bot.send_message(
            message.chat.id, "✅ شما ادمین هستید، انتخاب کنید:", reply_markup=keyboard
        )
        return

    for user, info in data["users"].items():
        if message.chat.id == info.get("telegram_id"):  # بررسی لاگین قبلی
            keyboard = telebot.types.InlineKeyboardMarkup()
            keyboard.add(
                telebot.types.InlineKeyboardButton(
                    text="نمایش وظایف", callback_data=f"show_tasks:{user}"
                )
            )
            bot.send_message(
                message.chat.id,
                f"✅ شما قبلاً لاگین کرده‌اید، {user}!",
                reply_markup=keyboard,
            )
            return

    keyboard = telebot.types.InlineKeyboardMarkup()
    keyboard.add(telebot.types.InlineKeyboardButton(text="ورود", callback_data="login"))
    # keyboard.add(telebot.types.InlineKeyboardButton(
    #     text="ثبت‌نام", callback_data="register"))
    bot.send_message(message.chat.id, "لطفاً انتخاب کنید:", reply_markup=keyboard)


@bot.callback_query_handler(func=lambda call: call.data == "login")
def login(call):
    bot.send_message(call.message.chat.id, "لطفا پسورد خود را وارد کنید:")
    bot.register_next_step_handler(call.message, check_password)


def check_password(message):
    for user, info in data["users"].items():
        if message.text == info["password"]:  # بررسی پسورد
            data["users"][user]["telegram_id"] = message.chat.id  # ذخیره آیدی تلگرام
            save_data(data)
            keyboard = telebot.types.InlineKeyboardMarkup()
            keyboard.add(
                telebot.types.InlineKeyboardButton(
                    text="نمایش وظایف", callback_data=f"show_tasks:{user}"
                )
            )
            bot.send_message(
                message.chat.id, f"✅ خوش آمدید {user}!", reply_markup=keyboard
            )
            return

    bot.send_message(
        message.chat.id, "❌ پسورد اشتباه است. لطفا دوباره /start را بزنید."
    )


# @bot.callback_query_handler(func=lambda call: call.data == "register")
# def register(call):
#     bot.send_message(
#         call.message.chat.id,
#         "لطفا نام کاربری و پسورد خود را با فرمت نام ' ' پسورد وارد کنید:",
#     )
#     bot.register_next_step_handler(call.message, process_register)


# def process_register(message):
#     try:
#         user, password = message.text.split(' ', 1)
#         user = user.strip()
#         password = password.strip()
#         if user not in data['users']:
#             data['users'][user] = {'password': password}
#             save_data(data)
#             bot.send_message(
#                 message.chat.id, f"✅ کارمند {user} با موفقیت ثبت‌نام شد.")
#         else:
#             bot.send_message(message.chat.id, "❌ این کارمند قبلاً ثبت‌نام کرده است.")
#     except:
#         bot.send_message(message.chat.id, "❌ فرمت نادرست! دوباره تلاش کنید.")


@bot.callback_query_handler(func=lambda call: call.data == "show_tasks_admin")
def show_tasks_admin(call):
    keyboard = telebot.types.InlineKeyboardMarkup()
    for user in data["users"]:
        keyboard.add(
            telebot.types.InlineKeyboardButton(
                text=user, callback_data=f"show_tasks:{user}"
            )
        )
    bot.send_message(
        call.message.chat.id,
        "لطفاً نام کارمند موردنظر را انتخاب کنید:",
        reply_markup=keyboard,
    )


@bot.callback_query_handler(func=lambda call: call.data.startswith("show_tasks:"))
def show_tasks_callback(call):
    user = call.data.split(":")[1]
    show_tasks_for_user(call.message, user)


def show_tasks_for_user(message, user):
    if user in data["tasks"]:  # اطمینان از وجود نام کاربر در داده‌ها
        tasks = data["tasks"].get(user, [])
        if tasks:
            keyboard = telebot.types.InlineKeyboardMarkup()
            for i, task in enumerate(tasks):
                keyboard.add(
                    telebot.types.InlineKeyboardButton(
                        text=f"{i+1}. {task}", callback_data=f"view_task:{user}:{i}"
                    )
                )
            bot.send_message(message.chat.id, "وظایف شما:", reply_markup=keyboard)
        else:
            bot.send_message(message.chat.id, "شما وظیفه‌ای ندارید.")
    else:
        bot.send_message(message.chat.id, "❌ وظایف کاربر یافت نشد.")


@bot.callback_query_handler(func=lambda call: call.data.startswith("view_task:"))
def view_task_callback(call):
    user, task_index = call.data.split(":")[1], int(call.data.split(":")[2])
    task = data["tasks"][user][task_index]
    bot.send_message(call.message.chat.id, f"وظیفه: {task}")


@bot.callback_query_handler(func=lambda call: call.data == "add_task")
def add_task(call):
    keyboard = telebot.types.InlineKeyboardMarkup()
    for user in data["users"]:
        keyboard.add(
            telebot.types.InlineKeyboardButton(
                text=user, callback_data=f"add_task_to:{user}"
            )
        )
    bot.send_message(
        call.message.chat.id,
        "لطفاً کارمند موردنظر را انتخاب کنید:",
        reply_markup=keyboard,
    )


@bot.callback_query_handler(func=lambda call: call.data.startswith("add_task_to:"))
def add_task_to_callback(call):
    user = call.data.split(":")[1]
    bot.send_message(call.message.chat.id, f"لطفاً متن وظیفه برای {user} را وارد کنید:")
    bot.register_next_step_handler(
        call.message, lambda message: process_task_addition(message, user)
    )


def process_task_addition(message, user):
    task = message.text.strip()
    data["tasks"].setdefault(user, []).append(task)
    save_data(data)
    bot.send_message(message.chat.id, "✅ وظیفه اضافه شد.")
    if "telegram_id" in data["users"][user]:
        bot.send_message(data["users"][user]["telegram_id"], f" وظیفه جدید: {task}")


@bot.callback_query_handler(func=lambda call: call.data == "add_user")
def add_user(call):
    bot.send_message(call.message.chat.id, "لطفاً نام کارمند را وارد کنید:")
    bot.register_next_step_handler(call.message, process_add_user_name)


def process_add_user_name(message):
    user = message.text.strip()
    bot.send_message(message.chat.id, "لطفاً پسورد کارمند را وارد کنید:")
    bot.register_next_step_handler(
        message, lambda message: process_add_user_password(message, user)
    )


def process_add_user_password(message, user):
    password = message.text.strip()
    if user not in data["users"]:
        data["users"][user] = {"password": password}
        save_data(data)
        bot.send_message(message.chat.id, f"✅ کارمند {user} با موفقیت اضافه شد.")
    else:
        bot.send_message(message.chat.id, "❌ این کارمند قبلاً اضافه شده است.")


@bot.callback_query_handler(func=lambda call: call.data == "remove_user")
def remove_user(call):
    keyboard = telebot.types.InlineKeyboardMarkup()
    for user in data["users"]:
        keyboard.add(
            telebot.types.InlineKeyboardButton(
                text=user, callback_data=f"remove_user:{user}"
            )
        )
    bot.send_message(
        call.message.chat.id,
        "لطفاً کارمند موردنظر را انتخاب کنید:",
        reply_markup=keyboard,
    )


@bot.callback_query_handler(func=lambda call: call.data.startswith("remove_user:"))
def remove_user_callback(call):
    user = call.data.split(":")[1]
    del data["users"][user]
    if user in data["tasks"]:
        del data["tasks"][user]
    save_data(data)
    bot.send_message(call.message.chat.id, f"✅ کارمند {user} حذف شد.")


@bot.callback_query_handler(func=lambda call: call.data == "list_users")
def list_users(call):
    users_list = "\n".join([user for user in data["users"]])
    if users_list:
        bot.send_message(call.message.chat.id, f"لیست کارمندان:\n{users_list}")
    else:
        bot.send_message(call.message.chat.id, "❌ هیچ کارمندی ثبت نشده است.")


@bot.callback_query_handler(func=lambda call: call.data == "remove_task")
def remove_task(call):
    keyboard = telebot.types.InlineKeyboardMarkup()
    for user in data["tasks"]:
        keyboard.add(
            telebot.types.InlineKeyboardButton(
                text=user, callback_data=f"remove_task_from:{user}"
            )
        )
    bot.send_message(
        call.message.chat.id,
        "لطفاً کارمند موردنظر را انتخاب کنید:",
        reply_markup=keyboard,
    )


@bot.callback_query_handler(func=lambda call: call.data.startswith("remove_task_from:"))
def remove_task_from_callback(call):
    user = call.data.split(":")[1]
    keyboard = telebot.types.InlineKeyboardMarkup()
    for i, task in enumerate(data["tasks"][user]):
        keyboard.add(
            telebot.types.InlineKeyboardButton(
                text=f"{i+1}. {task}", callback_data=f"remove_task:{user}:{i}"
            )
        )
    bot.send_message(
        call.message.chat.id,
        "لطفاً وظیفه موردنظر را انتخاب کنید:",
        reply_markup=keyboard,
    )


@bot.callback_query_handler(func=lambda call: call.data.startswith("remove_task:"))
def remove_task_callback(call):
    user, task_index = call.data.split(":")[1], int(call.data.split(":")[2])
    deleted_task = data["tasks"][user].pop(task_index)
    save_data(data)
    bot.send_message(call.message.chat.id, f"✅ وظیفه '{deleted_task}' حذف شد.")


@bot.message_handler(content_types=["text", "photo", "document"])
def forward_to_admin(message):
    if message.chat.id == ADMIN_ID:
        return  # اگر پیام از طرف ادمین است، هیچ کاری نکن

    for user, info in data["users"].items():
        if message.chat.id == info.get("telegram_id"):
            bot.forward_message(ADMIN_ID, message.chat.id, message.message_id)
            bot.send_message(message.chat.id, "✅ گزارش شما ارسال شد.")
            return
    bot.send_message(message.chat.id, "❌ ابتدا با /start لاگین کنید.")


if __name__ == "__main__":
    print(json.dumps(data, indent=4, ensure_ascii=False))
    while True:
        try:
            bot.polling(none_stop=True)
        except Exception as e:
            print(f"⚠️ خطا رخ داد: {e}")
