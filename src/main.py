import yaml
import os
import logging
import tempfile
import zipfile
import html # Import the html module for escaping
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ConversationHandler, MessageHandler, filters, ContextTypes
from jinja2 import Environment, FileSystemLoader

# --- پیکربندی لاگینگ ---
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logging.getLogger("httpx").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)

# --- تعریف حالت‌ها برای ConversationHandler ---
CHOOSING_TEMPLATE = 1
CONFIRMING_TEMPLATE = 2
CUSTOMIZING = 3

# --- تعریف مسیرهای پوشه‌های پروژه (نسبت به محل قرارگیری اسکریپت src/main.py) ---
SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR) # مسیر ریشه پروژه (مثلاً D:\MyPythonProject\robatsaz)

# پوشه حاوی کدهای پایتون اصلی قالب‌ها (برای پیدا کردن تمام فایل‌های یک قالب)
SOURCE_TEMPLATES_STRUCTURE_DIR = os.path.join(SRC_DIR, 'bot_templates_to_find_strings_for_yaml_in_templates_config')
# پوشه حاوی فایل‌های قالب Jinja تولید شده
JINJA_TEMPLATES_BASE_DIR = os.path.join(SRC_DIR, 'bot_templates_for_user_output(jinja)')
# پوشه حاوی فایل‌های پیکربندی YAML
CONFIG_BASE_DIR = os.path.join(SRC_DIR, 'templates_config')

# --- تابع برای بارگذاری پویای داده‌های قالب‌ها از پوشه‌ها ---
def load_templates_dynamically() -> list[dict]:
    """
    پوشه‌های قالب‌های Jinja و تنظیمات را پیمایش کرده و لیست قالب‌های موجود را می‌سازد.
    فقط قالب‌هایی که هم فایل .py.jinja و هم فایل .yaml متناظر دارند را بارگذاری می‌کند.
    """
    templates_list = [] # لیستی که در نهایت TEMPLATES را پر خواهد کرد
    processed_count = 0 # شمارنده قالب‌های با موفقیت بارگذاری شده
    skipped_count = 0 # شمارنده قالب‌هایی که به دلیل نبود فایل یا خطا نادیده گرفته شدند

    logger.info(f"شروع بارگذاری پویای قالب‌ها از پوشه‌ها...")
    logger.info(f"پیمایش پوشه قالب‌های Jinja در: {JINJA_TEMPLATES_BASE_DIR}")


    # --- بررسی وجود پوشه‌های لازم ---
    if not os.path.isdir(JINJA_TEMPLATES_BASE_DIR):
        logger.error(f"❌ پوشه قالب‌های Jinja پیدا نشد: {JINJA_TEMPLATES_BASE_DIR}")
        print(f"❌ خطا: پوشه قالب‌های Jinja پیدا نشد: {JINJA_TEMPLATES_BASE_DIR}. ربات نمی‌تواند بدون قالب‌ها کار کند.")
        return [] # برگرداندن لیست خالی اگر پوشه اصلی قالب‌ها نیست

    if not os.path.isdir(CONFIG_BASE_DIR):
        logger.error(f"❌ پوشه تنظیمات پیدا نشد: {CONFIG_BASE_DIR}")
        print(f"❌ خطا: پوشه تنظیمات پیدا نشد: {CONFIG_BASE_DIR}. ربات نمی‌تواند بدون فایل‌های تنظیمات کار کند.")
        return [] # برگرداندن لیست خالی اگر پوشه تنظیمات نیست

    # --- پیمایش پوشه قالب‌های Jinja برای یافتن فایل‌های .py.jinja ---
    # هر فایل .py.jinja پیدا شده به عنوان نماینده یک "قالب اصلی" در نظر گرفته می‌شود.
    # ID قالب بر اساس مسیر نسبی این فایل در پوشه JINJA_TEMPLATES_BASE_DIR ساخته می‌شود.
    for dirpath, _, filenames in os.walk(JINJA_TEMPLATES_BASE_DIR):
        for filename in filenames:
            # فقط فایل‌هایی با پسوند .py.jinja را پردازش می‌کنیم
            if filename.endswith('.py.jinja'):
                # مسیر کامل فایل .py.jinja
                jinja_filepath_abs = os.path.join(dirpath, filename)

                # --- محاسبه مسیر فایل YAML پیکربندی متناظر ---
                # مسیر نسبی فایل Jinja از پوشه اصلی قالب‌های Jinja (مثلاً subdir/file.py.jinja)
                relative_jinja_path = os.path.relpath(jinja_filepath_abs, JINJA_TEMPLATES_BASE_DIR)
                # مسیر متناظر در پوشه تنظیمات با تغییر پسوند .py.jinja به .yaml
                relative_config_path = relative_jinja_path.replace('.py.jinja', '.yaml')
                # مسیر کامل فایل YAML پیکربندی
                config_filepath_abs = os.path.join(CONFIG_BASE_DIR, relative_config_path)

                logger.debug(f"یافتن قالب Jinja: {relative_jinja_path}")
                logger.debug(f"جستجوی فایل تنظیمات متناظر: {os.path.relpath(config_filepath_abs, PROJECT_ROOT)}")


                # --- بررسی وجود فایل YAML پیکربندی متناظر ---
                if os.path.isfile(config_filepath_abs):
                    # اگر فایل Jinja و فایل تنظیمات YAML هر دو وجود دارند، اطلاعات قالب را بارگذاری کن.
                    # ID قالب بر اساس مسیر نسبی فایل Jinja در JINJA_TEMPLATES_BASE_DIR ساخته می‌شود.
                    # مثال: bot_templates_for_user_output(jinja)/subdir/main.py.jinja -> ID='subdir_main'
                    template_id = relative_jinja_path.replace(os.sep, '_').replace('.py.jinja', '')

                    # --- بارگذاری داده‌ها از فایل تنظیمات YAML ---
                    config_data = {}
                    try:
                        with open(config_filepath_abs, 'r', encoding='utf-8') as cf:
                            # استفاده از safe_load برای امنیت در خواندن داده‌های YAML
                            config_data = yaml.safe_load(cf) or {}

                        # اطمینان از اینکه customizable_items یک لیست است و بارگذاری آن
                        customizable_items = config_data.get('customizable_items', [])
                        if not isinstance(customizable_items, list):
                            logger.warning(f"⚠️ فایل تنظیمات '{os.path.relpath(config_filepath_abs, PROJECT_ROOT)}' شامل customizable_items معتبر (لیست) نیست. این قالب نادیده گرفته می‌شود.")
                            skipped_count += 1
                            continue # نادیده گرفتن این قالب اگر customizable_items درست نیست

                        # --- ساخت ورودی دیکشنری برای لیست TEMPLATES ---
                        # نکته مهم: name, description, username در فایل‌های YAML فعلی شما وجود ندارند.
                        # در اینجا از مقادیر پیش‌فرض یا مشتق شده از ID استفاده می‌کنیم.
                        # اگر نیاز دارید این اطلاعات را مشخص کنید، باید آن‌ها را به فایل‌های YAML اضافه کنید
                        # یا از یک فایل Metadata جداگانه برای هر قالب بخوانید.
                        template_name = template_id.replace('_', ' ').title() # نام مشتق شده از ID
                        template_description = f"توضیحات برای قالب {template_name}" # توضیحات پیش‌فرض
                        template_username = f"{template_id}_bot" # نام کاربری ربات مشتق شده


                        template_entry = {
                            'id': template_id,
                            'name': template_name, # استفاده از نام مشتق شده (یا نام واقعی اگر از YAML بارگذاری شود)
                            'description': template_description, # استفاده از توضیحات پیش‌فرض (یا واقعی)
                            'username': template_username, # استفاده از نام کاربری مشتق شده (یا واقعی)
                            'template_file': relative_jinja_path, # مسیر فایل Jinja (نسبی به JINJA_TEMPLATES_BASE_DIR) - این فایل فقط برای تعیین ID استفاده می‌شود.
                            'config_file': relative_config_path, # مسیر فایل تنظیمات YAML (نسبی به CONFIG_BASE_DIR) - این فایل اصلی تنظیمات برای این قالب است.
                            'customization_steps': customizable_items # بارگذاری لیست customizable_items
                        }
                        templates_list.append(template_entry) # اضافه کردن قالب به لیست اصلی
                        processed_count += 1
                        logger.info(f"✅ با موفقیت قالب بارگذاری شد: ID='{template_id}', نام='{template_name}'")

                    except FileNotFoundError:
                        # این بخش نباید اجرا شود چون قبلاً با os.path.isfile چک کردیم، اما برای اطمینان.
                        logger.error(f"❌ فایل تنظیمات در حین بارگذاری پیدا نشد: {os.path.relpath(config_filepath_abs, PROJECT_ROOT)}")
                        skipped_count += 1
                    except Exception as e:
                        logger.error(f"❌ خطا در بارگذاری یا پارس فایل تنظیمات '{os.path.relpath(config_filepath_abs, PROJECT_ROOT)}': {e}")
                        skipped_count += 1

                else:
                    # اگر فایل YAML متناظر وجود ندارد، این قالب Jinja را نادیده بگیر.
                    logger.warning(f"⚠️ نادیده گرفتن قالب Jinja '{relative_jinja_path}': فایل تنظیمات متناظر پیدا نشد در '{os.path.relpath(config_filepath_abs, PROJECT_ROOT)}'")
                    skipped_count += 1

    logger.info(f"📄 پایان بارگذاری پویای قالب‌ها. با موفقیت بارگذاری شده: {processed_count}، نادیده گرفته شده: {skipped_count}")
    # نکته: در اینجا، هر entry در TEMPLATES یک قالب "اصلی" را نشان می‌دهد، حتی اگر آن قالب اصلی شامل چندین فایل باشد.
    # ID قالب از یکی از فایل‌های Jinja (احتمالاً main.py.jinja یا مشابه) ساخته شده است.
    # این ID برای پیدا کردن کل مجموعه فایل‌های اصلی آن قالب در SOURCE_TEMPLATES_STRUCTURE_DIR استفاده خواهد شد.
    return templates_list

# --- بارگذاری پویای قالب‌ها در زمان شروع ربات ---
# این تابع یک بار هنگام Import شدن main.py یا اجرای مستقیم آن فراخوانی می‌شود.
TEMPLATES = load_templates_dynamically()

# --- مقداردهی اولیه محیط Jinja2 ---
# Loader باید پوشه‌ای که فایل‌های قالب Jinja در آن قرار دارند را بشناسد.
# ما از JINJA_TEMPLATES_BASE_DIR به عنوان پوشه پایه برای Loader استفاده می‌کنیم.
# مسیر فایل‌های قالب در لیست TEMPLATES باید نسبت به JINJA_TEMPLATES_BASE_DIR باشد.
# تابع load_templates_dynamically قبلاً مسیرها را نسبت به JINJA_TEMPLATES_BASE_DIR ذخیره کرده است.
jinja_env = Environment(loader=FileSystemLoader(JINJA_TEMPLATES_BASE_DIR))


# --- توابع حالت برای ConversationHandler ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """شروع مکالمه با نمایش لیست قالب‌های موجود."""
    keyboard = []
    # استفاده از لیست TEMPLATES که به صورت پویا بارگذاری شده است.
    if not TEMPLATES:
        # استفاده از context.bot.send_message برای ارسال پیام، که در هر دو حالت Message و CallbackQuery کار می‌کند.
        await context.bot.send_message(chat_id=update.effective_chat.id, text="متاسفم، در حال حاضر هیچ قالبی در دسترس نیست.")
        logger.warning("لیست قالب‌ها خالی است. هیچ قالبی برای نمایش وجود ندارد.")
        return ConversationHandler.END # پایان مکالمه اگر قالبی وجود ندارد

    for template in TEMPLATES:
        # callback_data باید به صورت یکتا قالب را مشخص کند (استفاده از ID قالب)
        callback_data = f"select_{template['id']}"
        # استفاده از نام قالب در دکمه
        keyboard.append([InlineKeyboardButton(template['name'], callback_data=callback_data)])

    reply_markup = InlineKeyboardMarkup(keyboard)

    # استفاده از context.bot.send_message به جای update.message.reply_text
    # این تضمین می‌کند که پیام در هر دو حالت (شروع با /start یا برگشت از handle_confirmation) ارسال شود.
    # اگر این تابع از CallbackQueryHandler فراخوانی شود، update.message ممکن است None باشد.
    # ارسال پیام جدید
    await context.bot.send_message(chat_id=update.effective_chat.id, text="لطفاً یکی از قالب‌های ربات آماده را انتخاب کنید:", reply_markup=reply_markup)

    # نکته: اگر این تابع از CallbackQueryHandler فراخوانی شود، پیام قبلی با دکمه‌ها ممکن است همچنان نمایش داده شود.
    # می‌توانیم پیام قبلی را ویرایش یا حذف کنیم. اما برای رفع خطای اصلی کافی است پیام جدید ارسال شود.

    return CHOOSING_TEMPLATE # رفتن به حالت انتخاب قالب


async def select_template(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """مدیریت انتخاب قالب توسط کاربر از طریق دکمه‌های Inline."""
    query = update.callback_query
    await query.answer() # بستن دکمه بارگذاری روی دکمه

    # استخراج ID قالب از callback_data (فرمت select_template_id)
    template_id = query.data.split('_', 1)[1]

    # پیدا کردن دیکشنری قالب متناظر در لیست TEMPLATES
    selected_template = next((tpl for tpl in TEMPLATES if tpl['id'] == template_id), None)

    if not selected_template:
        logger.warning(f"قالب با ID='{template_id}' در لیست TEMPLATES پیدا نشد.")
        # ویرایش پیام قبلی برای نمایش خطا
        await query.edit_message_text("قالب انتخاب شده نامعتبر است. لطفاً دوباره انتخاب کنید.")
        return CHOOSING_TEMPLATE # ماندن در حالت انتخاب قالب


    # ذخیره اطلاعات قالب انتخاب شده و آماده‌سازی برای فرآیند شخصی‌سازی
    context.user_data['selected_template'] = selected_template
    context.user_data['current_customization_index'] = 0 # شروع از اولین آیتم شخصی‌سازی
    context.user_data['user_inputs'] = {} # دیکشنری برای ذخیره ورودی‌های کاربر برای شخصی‌سازی

    # --- اضافه کردن: بارگذاری فایل تنظیمات YAML اصلی اینجا و ذخیره مقادیر پیش‌فرض ---
    config_file_relative_path = selected_template.get('config_file')
    if not config_file_relative_path:
        logger.error(f"مسیر فایل پیکربندی برای قالب '{template_id}' ناقص است در select_template.")
        await query.edit_message_text("مشکلی در اطلاعات قالب وجود دارد. لطفاً با توسعه‌دهنده تماس بگیرید.")
        context.user_data.clear()
        return CHOOSING_TEMPLATE # یا پایان مکالمه ConversationHandler.END

    config_filepath_abs = os.path.join(CONFIG_BASE_DIR, config_file_relative_path) # مسیر کامل فایل تنظیمات
    try:
        with open(config_filepath_abs, 'r', encoding='utf-8') as cf:
            # بارگذاری تمام داده‌های YAML برای دسترسی به مقادیر پیش‌فرض
            full_config_data = yaml.safe_load(cf) or {}
            # اطمینان از اینکه داده‌های بارگذاری شده دیکشنری هستند.
            if not isinstance(full_config_data, dict):
                logger.error(f"فایل تنظیمات '{os.path.relpath(config_filepath_abs, PROJECT_ROOT)}' از نوع دیکشنری نیست در select_template.")
                await query.edit_message_text("مشکلی در فایل پیکربندی قالب وجود دارد. لطفاً با توسعه‌دهنده تماس بگیرید.")
                context.user_data.clear()
                return CHOOSING_TEMPLATE

            # ذخیره مقادیر پیش‌فرض (به جز customizable_items) در user_data
            context.user_data['default_config_values'] = {
                key: value for key, value in full_config_data.items()
                if key != 'customizable_items' # customizable_items خود یک لیست مراحل است، نه یک مقدار پیش‌فرض
            }
            logger.info(f"بارگذاری شد مقادیر پیش‌فرض تنظیمات برای قالب '{template_id}'. کلیدها: {list(context.user_data['default_config_values'].keys())}")

    except Exception as e:
        logger.error(f"❌ خطا در بارگذاری فایل تنظیمات '{os.path.relpath(config_filepath_abs, PROJECT_ROOT)}' در select_template: {e}")
        await query.edit_message_text("خطا در بارگذاری فایل پیکربندی قالب. لطفاً با توسعه‌دهنده تماس بگیرید.")
        context.user_data.clear()
        return CHOOSING_TEMPLATE # یا پایان مکالمه ConversationHandler.END


    # نمایش توضیحات قالب و درخواست تأیید برای شروع شخصی‌سازی
    # استفاده از توضیحات موجود در دیکشنری قالب
    description = selected_template.get('description', 'بدون توضیحات')
    confirmation_text = (
        f"شما قالب '{selected_template['name']}' را انتخاب کردید.\n"
        f"توضیحات: {description}\n\n"
        "آیا مایل به شخصی‌سازی این قالب هستید؟"
    )

    # دکمه‌های تأیید/رد شخصی‌سازی
    keyboard = [
        [
            InlineKeyboardButton("شروع شخصی‌سازی", callback_data="start_customize"),
            InlineKeyboardButton("انتخاب قالب دیگر", callback_data="choose_another")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    # ویرایش پیام قبلی با پیام جدید و دکمه‌ها
    await query.edit_message_text(confirmation_text, reply_markup=reply_markup)

    return CONFIRMING_TEMPLATE # رفتن به حالت تأیید قالب


async def handle_confirmation(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """مدیریت پاسخ کاربر به پیام تأیید شخصی‌سازی."""
    query = update.callback_query
    await query.answer() # بستن دکمه بارگذاری

    if query.data == "start_customize":
        selected_template = context.user_data.get('selected_template')
        customization_steps = selected_template.get('customization_steps')
        # بررسی اینکه اطلاعات قالب و customizable_items وجود دارند و مقادیر پیش‌فرض بارگذاری شده‌اند.
        if not selected_template or not customization_steps or 'default_config_values' not in context.user_data:
            logger.error("اطلاعات قالب، customizable_items یا default_config_values در start_customize پیدا نشد.")
            await query.edit_message_text("مشکلی در بارگذاری اطلاعات شخصی‌سازی قالب وجود دارد. لطفاً قالب دیگری انتخاب کنید.")
            context.user_data.clear()
            return await start(update, context) # برگشت به نمایش لیست قالب‌ها

        # شروع فرآیند شخصی‌سازی
        # ویرایش پیام تأیید برای نشان دادن شروع شخصی‌سازی
        await query.edit_message_text("فرآیند شخصی‌سازی آغاز شد. لطفا ورودی‌های مورد نیاز را وارد کنید:") # پاک کردن پیام تأیید
        return await ask_for_customization_input(update, context) # رفتن به تابع درخواست ورودی

    elif query.data == "choose_another":
        context.user_data.clear() # پاک کردن داده‌های کاربر مربوط به انتخاب قبلی
        # ویرایش پیام تأیید برای نشان دادن در حال بارگذاری بودن لیست قالب‌ها
        await query.edit_message_text("در حال بارگذاری لیست قالب‌ها...") # پاک کردن پیام قبلی
        # فراخوانی start handler برای نمایش لیست قالب‌ها (start با context.bot.send_message اصلاح شده است)
        return await start(update, context) # فراخوانی مجدد start برای نمایش لیست (ارسال پیام جدید)


async def ask_for_customization_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """درخواست ورودی از کاربر برای مرحله فعلی شخصی‌سازی."""
    selected_template = context.user_data.get('selected_template')
    current_index = context.user_data.get('current_customization_index', 0)
    customization_steps = selected_template.get('customization_steps', [])
    default_config_values = context.user_data.get('default_config_values', {}) # گرفتن مقادیر پیش‌فرض از user_data

    # بررسی اینکه آیا هنوز مرحله شخصی‌سازی باقی مانده است.
    if current_index < len(customization_steps):
        current_step = customization_steps[current_index]
        # استفاده از 'prompt' از دیکشنری customizable_item یا متن پیش‌فرض
        original_prompt_text = current_step.get('prompt', f"لطفا برای مورد '{current_step.get('key', 'نامشخص')}' مقداری وارد کنید:")
        key = current_step.get('key') # کلید مربوط به این مرحله شخصی‌سازی
        if not key:
            logger.error(f"کلید 'key' برای مرحله شخصی‌سازی {current_index} در قالب {selected_template.get('id', 'نامشخص')} پیدا نشد.")
            await context.bot.send_message(chat_id=update.effective_chat.id, text="مشکلی در اطلاعات شخصی‌سازی قالب وجود دارد. لطفاً از نو شروع کنید.")
            context.user_data.clear()
            return ConversationHandler.END


        # --- تغییر: اضافه کردن شماره مرحله فعلی، تعداد کل مراحل، مقدار پیش‌فرض و ورودی فعلی کاربر به پیام پرامپت و افزودن دکمه‌ها ---
        current_step_number = current_index + 1
        total_steps = len(customization_steps)

        # گرفتن مقدار پیش‌فرض برای این کلید
        default_value = default_config_values.get(key, "[مقدار پیش‌فرض یافت نشد]")
        # گرفتن ورودی فعلی کاربر برای این کلید (اگر وجود دارد)
        current_user_input = context.user_data['user_inputs'].get(key)

        # نمایش مقدار پیش‌فرض و ورودی فعلی کاربر به صورت خوانا
        default_value_display = default_value if isinstance(default_value, (str, int, float, bool)) else str(default_value) # نمایش انواع ساده
        if isinstance(default_value_display, str) and len(default_value_display) > 50:
            default_value_display = default_value_display[:47] + '...'

        # ساخت متن جدید پرامپت با استفاده از HTML
        formatted_prompt_lines = [
            f"<b>مرحله {current_step_number} از {total_steps}:</b>", # مرحله را بولد می‌کنیم
            html.escape(original_prompt_text), # متن پرامپت اصلی را برای HTML Escape می‌کنیم
        ]

        # اضافه کردن اطلاعات مقدار پیش‌فرض و ورودی فعلی کاربر (اگر وجود دارد)
        formatted_prompt_lines.append(f"مقدار پیش‌فرض: <code>{html.escape(default_value_display)}</code>")
        if current_user_input is not None:
            current_user_input_display = current_user_input if isinstance(current_user_input, (str, int, float, bool)) else str(current_user_input)
            if isinstance(current_user_input_display, str) and len(current_user_input_display) > 50:
                current_user_input_display = current_user_input_display[:47] + '...'
            formatted_prompt_lines.append(f"ورودی فعلی شما: <code>{html.escape(current_user_input_display)}</code>")


        # اضافه کردن دستورالعمل‌ها و دکمه‌ها
        formatted_prompt_lines.append("\nبرای استفاده از مقدار پیش‌فرض، روی دکمه 'نادیده گرفتن این مرحله' کلیک کنید.")

        formatted_prompt = "\n".join(formatted_prompt_lines) # استفاده از \n برای خط جدید در متن پیام تلگرام

        # دکمه‌های Inline: مرحله قبل، نادیده گرفتن
        keyboard_buttons = []

        # افزودن دکمه "مرحله قبل" اگر در مرحله اول نباشیم
        if current_index > 0:
            # callback data شامل اندیس مرحله قبلی
            keyboard_buttons.append(InlineKeyboardButton("← مرحله قبل", callback_data=f"back_step_{current_index - 1}"))

        # افزودن دکمه "نادیده گرفتن این مرحله"
        # callback data شامل اندیس مرحله فعلی
        keyboard_buttons.append(InlineKeyboardButton("نادیده گرفتن این مرحله", callback_data=f"skip_step_{current_index}"))


        # ساخت ردیف دکمه‌ها (می‌توان در یک ردیف یا چند ردیف باشند)
        keyboard = [keyboard_buttons] # قرار دادن همه دکمه‌ها در یک ردیف. می‌توانید به صورت [button1], [button2] هم بگذارید برای چند ردیف.

        reply_markup = InlineKeyboardMarkup(keyboard)
        # --- پایان تغییر ---

        logger.info(f"Requesting input for key '{key}' (Step {current_step_number}/{total_steps}). Default: '{default_value_display}'. Current Input: '{current_user_input}'")

        # ارسال پیام پرامپت با دکمه‌ها و parse_mode=HTML
        await context.bot.send_message(
            chat_id=update.effective_chat.id,
            text=formatted_prompt,
            reply_markup=reply_markup,
            parse_mode='HTML' # استفاده از HTML parse mode
        )

        return CUSTOMIZING # ماندن در حالت CUSTOMIZING برای دریافت ورودی متنی یا Callback Query


    else:
        # تمام مراحل شخصی‌سازی انجام شده‌اند
        logger.info("All customization steps completed. Proceeding to template generation.")
        # پیام "فرآیند شخصی‌سازی به پایان رسید..." قبلاً در handle_confirmation یا handle_customizing_input ارسال شده است.
        # اینجا فقط لاگ می‌کنیم و به تابع generate_and_send_template می‌رویم.
        return await generate_and_send_template(update, context) # رفتن به تابع تولید خروجی


# --- تابع جدید برای مدیریت کلیک روی دکمه بازگشت به مرحله قبل ---
async def handle_back_customization(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """مدیریت کلیک کاربر روی دکمه 'مرحله قبل' در حین شخصی‌سازی."""
    query = update.callback_query
    # ارسال پاسخ به Callback Query
    await query.answer("بازگشت به مرحله قبل.")

    # --- استخراج اندیس مرحله قبلی از callback data (فرمت: back_step_index) ---
    callback_data_parts = query.data.split('_')
    # بررسی فرمت callback data
    if len(callback_data_parts) != 3 or callback_data_parts[0] != 'back' or callback_data_parts[1] != 'step':
        logger.error(f"callback data نامعتبر برای بازگشت به مرحله قبل: {query.data}")
        await query.edit_message_text("<b>خطا در پردازش درخواست بازگشت.</b> لطفاً از نو شروع کنید.", parse_mode='HTML')
        context.user_data.clear()
        return ConversationHandler.END

    try:
        # استخراج اندیس مرحله قبلی و تبدیل آن به عدد صحیح
        prev_index = int(callback_data_parts[2])
    except ValueError:
        logger.error(f"اندیس مرحله نامعتبر در callback data برای بازگشت: {query.data}")
        await query.edit_message_text("<b>خطا در پردازش درخواست بازگشت (اندیس نامعتبر).</b> لطفاً از نو شروع کنید.", parse_mode='HTML')
        context.user_data.clear()
        return ConversationHandler.END
    # --- پایان استخراج اندیس ---


    selected_template = context.user_data.get('selected_template')
    # --- اصلاح: گرفتن customization_steps در ابتدای تابع ---
    customization_steps = selected_template.get('customization_steps', [])
    # --- پایان اصلاح ---

    # اندیس فعلی در user_data باید برابر با اندیس مرحله بعدی (یعنی prev_index + 1) باشد.
    current_expected_index = context.user_data.get('current_customization_index', 0)


    # بررسی اینکه اندیس دریافت شده معتبر است و یک قدم از اندیس فعلی عقب‌تر است.
    if selected_template and 0 <= prev_index < len(customization_steps) and current_expected_index == prev_index + 1:

        # تنظیم اندیس مرحله فعلی به اندیس مرحله قبلی
        context.user_data['current_customization_index'] = prev_index
        logger.info(f"بازگشت به مرحله با اندیس {prev_index}.")

        # نیازی به حذف ورودی قبلی برای این مرحله نیست، چون ask_for_customization_input آن را در پرامپت نمایش می‌دهد.

        # ویرایش پیام قبلی (که دکمه "مرحله قبل" روی آن کلیک شده) یا ارسال پیام جدید
        # می‌توانیم پیام قبلی (که پرامپت مرحله فعلی بود) را حذف کرده و پیام پرامپت مرحله قبلی را ارسال کنیم.
        # یا پیام قبلی را ویرایش کرده و محتوای پرامپت مرحله قبلی را در آن قرار دهیم.
        # ویرایش پیام معمولاً بهتر است.

        try:
            # تلاش برای ویرایش پیام قبلی برای نمایش پرامپت مرحله قبلی
            # محتوای پیام ویرایش شده در ask_for_customization_input تولید خواهد شد.
            # ما فقط نیاز داریم که query را پاس دهیم تا ویرایش انجام شود.
            # await query.edit_message_text(...) # این کار را ask_for_customization_input انجام می‌دهد.
            pass # فقط لاگ می‌کنیم و به ask_for_customization_input می‌رویم.
        except Exception as e:
            logger.warning(f"خطا در ویرایش پیام در handle_back_customization قبل از فراخوانی ask_for_customization_input: {e}")
            # در این حالت، ask_for_customization_input به جای ویرایش، پیام جدیدی ارسال خواهد کرد که مشکلی ندارد.


        # فراخوانی ask_for_customization_input برای نمایش پرامپت مرحله قبلی (که حالا مرحله فعلی است)
        # ask_for_customization_input از context.user_data['current_customization_index'] استفاده می‌کند.
        return await ask_for_customization_input(update, context)

    else:
        # اگر اندیس موجود در callback data با اندیس فعلی در user_data مطابقت نداشت.
        logger.error(f"عدم تطابق یا اندیس نامعتبر در بازگشت به مرحله قبل: Current index = {current_expected_index}, Prev index from callback = {prev_index}. Customization steps length: {len(customization_steps)}")
        await query.edit_message_text("<b>خطا در بازگشت به مرحله قبل.</b> لطفاً از نو شروع کنید.", parse_mode='HTML') # استفاده از HTML
        context.user_data.clear()
        return ConversationHandler.END


# --- تابع جدید برای مدیریت کلیک روی دکمه نادیده گرفتن مرحله شخصی‌سازی ---
# این تابع کمی به‌روز شد تا پیام ویرایش شده را نیز با \n به جای <br/> بفرستد.
async def handle_skip_customization(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """مدیریت کلیک کاربر روی دکمه 'نادیده گرفتن این مرحله' در حین شخصی‌سازی."""
    query = update.callback_query
    # ارسال پاسخ به Callback Query برای برداشتن حالت بارگذاری از روی دکمه
    await query.answer("مرحله نادیده گرفته شد. استفاده از مقدار پیش‌فرض.")

    # --- استخراج اندیس از callback data (فرمت: skip_step_index) ---
    callback_data_parts = query.data.split('_')
    # بررسی فرمت callback data (باید شامل 'skip', 'step', و اندیس باشد)
    if len(callback_data_parts) != 3 or callback_data_parts[0] != 'skip' or callback_data_parts[1] != 'step':
        logger.error(f"callback data نامعتبر برای نادیده گرفتن مرحله: {query.data}")
        # استفاده از HTML برای پیام خطا
        await query.edit_message_text("<b>خطا در پردازش درخواست نادیده گرفتن.</b> لطفاً از نو شروع کنید.", parse_mode='HTML') # ویرایش پیام
        context.user_data.clear()
        return ConversationHandler.END # پایان مکالمه

    try:
        # استخراج اندیس و تبدیل آن به عدد صحیح
        skipped_index = int(callback_data_parts[2])
    except ValueError:
        # اگر بخش آخر callback data عدد نبود.
        logger.error(f"اندیس مرحله نامعتبر در callback data: {query.data}")
        await query.edit_message_text("<b>خطا در پردازش درخواست نادیده گرفتن (اندیس نامعتبر).</b> لطفاً از نو شروع کنید.", parse_mode='HTML')
        context.user_data.clear()
        return ConversationHandler.END
    # --- پایان استخراج اندیس ---


    selected_template = context.user_data.get('selected_template')
    current_index = context.user_data.get('current_customization_index', 0)
    customization_steps = selected_template.get('customization_steps', [])
    default_config_values = context.user_data.get('default_config_values', {}) # گرفتن مقادیر پیش‌فرض

    # --- بررسی اینکه اندیس موجود در callback data با اندیس مرحله فعلی در user_data مطابقت دارد ---
    # این بررسی ایمنی است تا مطمئن شویم کاربر روی دکمه مرحله درست کلیک کرده است.
    if current_index < len(customization_steps) and skipped_index == current_index:
        # گرفتن اطلاعات مرحله فعلی با استفاده از اندیس معتبر
        current_step = customization_steps[current_index]
        key = current_step.get('key') # گرفتن کلید مربوط به این مرحله

        if not key:
            logger.error(f"کلید 'key' برای مرحله شخصی‌سازی با اندیس {current_index} در قالب {selected_template.get('id', 'نامشخص')} پیدا نشد.")
            await query.edit_message_text("<b>خطا در اطلاعات شخصی‌سازی قالب.</b> لطفاً از نو شروع کنید.", parse_mode='HTML')
            context.user_data.clear()
            return ConversationHandler.END

        # گرفتن مقدار پیش‌فرض برای کلید مرحله نادیده گرفته شده
        default_value = default_config_values.get(key, "[مقدار پیش‌فرض یافت نشد]")

        # ذخیره مقدار پیش‌فرض به عنوان ورودی کاربر برای این مرحله
        context.user_data['user_inputs'][key] = default_value # استفاده از کلید به‌دست‌آمده از مرحله
        logger.info(f"ورودی برای کلید '{key}' (مرحله {current_index + 1}) نادیده گرفته شد. مقدار پیش‌فرض ذخیره شد: '{default_value}'")

        # رفتن به مرحله بعدی شخصی‌سازی (افزایش اندیس)
        context.user_data['current_customization_index'] = current_index + 1

        # ویرایش پیام پرامپت قبلی (که دکمه نادیده گرفتن روی آن بود)
        original_prompt_text = current_step.get('prompt', f"لطفا برای مورد '{key}' مقداری وارد کنید:") # استفاده از کلید به‌دست‌آمده
        default_value_display = default_value if isinstance(default_value, (str, int, float, bool)) else str(default_value)
        if isinstance(default_value_display, str) and len(default_value_display) > 50:
            default_value_display = default_value_display[:47] + '...'

        # ساخت متن ویرایش شده با استفاده از HTML و خطوط جدید (\n\n)
        edited_message_text_fixed = f"<b>مرحله {current_index + 1} از {len(customization_steps)}:</b> {html.escape(original_prompt_text)}\n\n<b>نادیده گرفته شد. استفاده از مقدار پیش‌فرض:</b> <code>{html.escape(default_value_display)}</code>"

        try:
            # تلاش برای ویرایش پیام با parse_mode=HTML. اگر موفق نشد، پیام جدید ارسال کن.
            # استفاده از \n\n برای خط جدید در HTML به جای <br/> که پشتیبانی نمی‌شود.
            await query.edit_message_text(text=edited_message_text_fixed, parse_mode='HTML') # استفاده از HTML parse mode

        except Exception as e:
            logger.error(f"خطا در ویرایش پیام پس از نادیده گرفتن مرحله شخصی‌سازی (HTML): {e}")
            # در صورت شکست در ویرایش، پیام جدیدی با متن نادیده گرفتن ارسال کن.
            # استفاده از \n\n برای خط جدید در HTML به جای <br/> در پیام جدید.
            new_message_text_fixed = f"<b>مرحله {current_index + 1} از {len(customization_steps)}:</b> {html.escape(original_prompt_text)}\n\n<b>نادیده گرفته شد. استفاده از مقدار پیش‌فرض:</b> <code>{html.escape(default_value_display)}</code>"
            await context.bot.send_message(chat_id=update.effective_chat.id, text=new_message_text_fixed, parse_mode='HTML')


        # ادامه به مرحله بعدی (یا رفتن به تولید) - این فراخوانی از اندیس جدید استفاده خواهد کرد
        return await ask_for_customization_input(update, context)

    else:
        # اگر اندیس موجود در callback data با اندیس فعلی در user_data مطابقت نداشت.
        logger.error(f"عدم تطابق در نادیده گرفتن مرحله: مرحله فعلی user_data= {current_index}, اندیس callback='{skipped_index}'. Customization steps length: {len(customization_steps)}")
        await query.edit_message_text("<b>خطا در پردازش مرحله نادیده گرفتن.</b> لطفاً از نو شروع کنید.", parse_mode='HTML') # استفاده از HTML
        context.user_data.clear()
        return ConversationHandler.END


async def handle_customizing_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """ذخیره ورودی کاربر برای مرحله فعلی شخصی‌سازی و درخواست ورودی برای مرحله بعدی."""
    user_input = update.message.text # دریافت متن ورودی کاربر
    selected_template = context.user_data.get('selected_template')
    current_index = context.user_data.get('current_customization_index', 0)
    customization_steps = selected_template.get('customization_steps', [])
    # default_config_values از user_data در اینجا نیاز نیست، چون ورودی کاربر مستقیماً ذخیره می‌شود.


    if current_index < len(customization_steps):
        current_step = customization_steps[current_index]
        key = current_step.get('key')

        if key:
            context.user_data['user_inputs'][key] = user_input # ذخیره ورودی کاربر
            logger.info(f"ورودی دریافت شد برای کلید '{key}': '{user_input}'")

            # --- تغییر: ارسال پیام تأیید با استفاده از HTML و Escape کردن ورودی کاربر ---
            # Escape کردن ورودی کاربر برای HTML برای جلوگیری از خطاهای تجزیه
            user_input_escaped_html = html.escape(user_input)

            # پیام تأیید برای ورودی دریافت شده با استفاده از HTML
            await context.bot.send_message(
                chat_id=update.effective_chat.id,
                text=f"✅ ورودی شما برای '{html.escape(key)}' ثبت شد: <code>{user_input_escaped_html}</code>", # Escape key و ورودی کاربر و استفاده از کد بلاک HTML
                parse_mode='HTML' # استفاده از HTML parse mode
            )

            context.user_data['current_customization_index'] = current_index + 1 # رفتن به مرحله بعدی

            # درخواست ورودی برای مرحله بعدی (یا رفتن به تولید اگر تمام شده باشد)
            return await ask_for_customization_input(update, context)

        else:
            logger.error(f"کلید 'key' برای مرحله شخصی‌سازی {current_index} در قالب {selected_template.get('id', 'نامشخص')} پیدا نشد.")
            await update.message.reply_text("مشکلی در اطلاعات شخصی‌سازی این مرحله وجود دارد. لطفاً از نو شروع کنید.")
            context.user_data.clear()
            return ConversationHandler.END

    else:
        # این حالت نباید رخ دهد اگر منطق ask_for_customization_input درست باشد.
        logger.error("handle_customizing_input فراخوانی شد در حالی که مراحل شخصی‌سازی تمام شده‌اند.")
        await update.message.reply_text("خطای داخلی رخ داد. لطفاً از نو شروع کنید.")
        context.user_data.clear()
        return ConversationHandler.END


async def generate_and_send_template(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """تولید اسکریپت نهایی (به صورت فایل ZIP) با استفاده از Jinja2 و ارسال آن به کاربر."""
    selected_template = context.user_data.get('selected_template')
    user_inputs = context.user_data.get('user_inputs', {}) # ورودی‌های جمع‌آوری شده از کاربر

    if not selected_template:
        logger.error("اطلاعات selected_template در generate_and_send_template پیدا نشد.")
        # استفاده از context.bot.send_message برای ارسال پیام در هر دو حالت Message و CallbackQuery.
        await context.bot.send_message(chat_id=update.effective_chat.id, text="اطلاعات قالب پیدا نشد. لطفاً از نو شروع کنید.")
        context.user_data.clear()
        return ConversationHandler.END

    template_id = selected_template.get('id', 'generated_template')
    # مسیر فایل تنظیمات YAML اصلی برای این قالب
    config_file_relative_path = selected_template.get('config_file')

    if not config_file_relative_path:
        logger.error(f"مسیر فایل پیکربندی برای قالب '{template_id}' ناقص است.")
        await context.bot.send_message(chat_id=update.effective_chat.id, text="مسیر فایل پیکربندی ناقص است. لطفاً با توسعه‌دهنده تماس بگیرید.")
        context.user_data.clear()
        return ConversationHandler.END

    # --- بارگذاری فایل تنظیمات YAML نهایی (اصلی) برای گرفتن تمام جفت‌های کلید-مقدار ---
    # مقادیر پیش‌فرض قبلاً در select_template بارگذاری شده‌اند، اما برای اطمینان و دسترسی به همه چیز، دوباره بارگذاری می‌کنیم.
    # یا می‌توانستیم default_config_values را استفاده کنیم و customizable_items را جداگانه می‌گرفتیم.
    # بارگذاری مجدد ساده‌تر است و تضمین می‌کند که همیشه آخرین وضعیت YAML را داریم.
    config_filepath_abs = os.path.join(CONFIG_BASE_DIR, config_file_relative_path) # مسیر مطلق فایل تنظیمات
    final_config_data = {}
    try:
        with open(config_filepath_abs, 'r', encoding='utf-8') as cf:
            final_config_data = yaml.safe_load(cf) or {}
        # اطمینان از اینکه final_config_data یک دیکشنری است.
        if not isinstance(final_config_data, dict):
            logger.error(f"فایل تنظیمات نهایی '{os.path.relpath(config_filepath_abs, PROJECT_ROOT)}' از نوع دیکشنری نیست.")
            raise ValueError("Config data is not a dictionary.") # ایجاد خطا برای رفتن به بخش Exception
    except Exception as e:
        logger.error(f"❌ خطا در بارگذاری فایل تنظیمات نهایی '{os.path.relpath(config_filepath_abs, PROJECT_ROOT)}': {e}")
        await context.bot.send_message(chat_id=update.effective_chat.id, text="خطا در بارگذاری فایل پیکربندی نهایی. لطفاً با توسعه‌دهنده تماس بگیرید.")
        context.user_data.clear()
        return ConversationHandler.END


    # --- ترکیب مقادیر پیش‌فرض از YAML با ورودی‌های کاربر ---
    # ورودی‌های کاربر مقادیر پیش‌فرض موجود در YAML را بازنویسی می‌کنند.
    # به عنوان مبنا، تمام جفت‌های کلید-مقداری که مقدارشان رشته است و کلید 'customizable_items' نیست را از YAML نهایی می‌گیریم.
    final_template_vars = {key: value for key, value in final_config_data.items() if isinstance(value, str) and key != 'customizable_items'}

    # بازنویسی مقادیر با ورودی‌های کاربر در جایی که موجود هستند
    for key, user_value in user_inputs.items():
        # فقط در صورتی بازنویسی کن که کلید در دیکشنری مبنای final_template_vars وجود داشته باشد.
        # یا اگر کلید جدیدی توسط customizable_items معرفی شده و کاربر برای آن ورودی داده است.
        # بیایید صرفاً ورودی‌های کاربر را اضافه/بازنویسی کنیم.
        final_template_vars[key] = user_value


    # --- پیدا کردن پوشه منبع اصلی برای این قالب ---
    # ID قالب مانند 'subdir_filename' است. ما باید پوشه اصلی این قالب را در SOURCE_TEMPLATES_STRUCTURE_DIR پیدا کنیم.
    # مسیر نسبی فایل Jinja که برای ساخت ID استفاده شد، نشان‌دهنده ساختار زیرپوشه است.
    # مثال: template_file در TEMPLATES = 'subdir/main.py.jinja'
    # پوشه اصلی این قالب در SOURCE_TEMPLATES_STRUCTURE_DIR باید متناظر با 'subdir' باشد.
    relative_template_structure_path_from_jinja = os.path.dirname(selected_template['template_file']) # مثال: 'subdir/another_subdir'
    original_source_template_base_dir = os.path.join(SOURCE_TEMPLATES_STRUCTURE_DIR, relative_template_structure_path_from_jinja)


    if not os.path.isdir(original_source_template_base_dir):
        logger.error(f"❌ پوشه منبع اصلی برای قالب '{template_id}' پیدا نشد: {original_source_template_base_dir}")
        await context.bot.send_message(chat_id=update.effective_chat.id, text="خطا در پیدا کردن فایل‌های اصلی قالب. لطفاً با توسعه‌دهنده تماس بگیرید.")
        context.user_data.clear()
        return ConversationHandler.END


    # --- ایجاد یک فایل ZIP موقت برای جمع‌آوری تمام فایل‌های خروجی ---
    temp_zip_filepath = None
    try:
        # ایجاد فایل موقت ZIP در یک پوشه موقت
        with tempfile.NamedTemporaryFile(mode='w+b', prefix=f"{template_id}_", suffix=".zip", delete=False) as tmp_zip_file: # 'wb' for binary write
            temp_zip_filepath = tmp_zip_file.name # گرفتن مسیر فایل قبل از بسته شدن


        # باز کردن فایل ZIP در حالت نوشتن
        with zipfile.ZipFile(temp_zip_filepath, 'w', zipfile.ZIP_DEFLATED) as zipf: # استفاده از ZIP_DEFLATED برای فشرده‌سازی
            # --- پیمایش پوشه منبع اصلی قالب برای پیدا کردن تمام فایل‌های .py ---
            # از مسیر نسبی فایل در پوشه منبع اصلی قالب برای ساختار داخل ZIP استفاده می‌کنیم.
            for dirpath, _, filenames in os.walk(original_source_template_base_dir):
                # محاسبه مسیر نسبی پوشه فعلی در داخل ساختار قالب اصلی
                relative_dir_within_template = os.path.relpath(dirpath, original_source_template_base_dir)

                for filename in filenames:
                    # فقط فایل‌های پایتون را پردازش و اضافه می‌کنیم.
                    if filename.endswith('.py'):
                        original_py_filepath_abs = os.path.join(dirpath, filename)

                        # --- محاسبه مسیر فایل Jinja متناظر (اگر وجود دارد) ---
                        # مسیر نسبی فایل پایتون اصلی از پوشه اصلی قالب‌های منبع
                        relative_path_from_source_base = os.path.relpath(original_py_filepath_abs, SOURCE_TEMPLATES_STRUCTURE_DIR) # مثال: subdir/file.py
                        # مسیر متناظر در پوشه Jinja با تغییر پسوند .py به .py.jinja
                        jinja_filepath_abs = os.path.join(JINJA_TEMPLATES_BASE_DIR, relative_path_from_source_base.replace('.py', '.py.jinja')) # مسیر کامل فایل Jinja متناظر احتمالی


                        file_content = None # محتوایی که در نهایت در ZIP قرار می‌گیرد.
                        # مسیری که فایل در داخل ZIP خواهد داشت (حفظ ساختار پوشه اصلی قالب)
                        output_filename_in_zip = os.path.join(relative_dir_within_template, filename)

                        # --- بررسی اینکه آیا یک قالب Jinja برای این فایل خاص وجود دارد ---
                        # اگر فایل .py.jinja متناظر وجود داشته باشد، آن را رندر می‌کنیم.
                        if os.path.isfile(jinja_filepath_abs):
                                # بارگذاری و رندر کردن قالب Jinja برای این فایل خاص
                                try:
                                    # مسیر فایل Jinja نسبت به پوشه پایه Jinja (برای Loader)
                                    jinja_template_relative_path_for_loader = os.path.relpath(jinja_filepath_abs, JINJA_TEMPLATES_BASE_DIR)
                                    template = jinja_env.get_template(jinja_template_relative_path_for_loader) # استفاده از محیط Jinja2 سراسری

                                    # رندر کردن قالب با متغیرهای ترکیبی (مقادیر YAML اصلی + ورودی کاربر)
                                    file_content = template.render(final_template_vars)
                                    logger.debug(f"رندر شد Jinja برای {os.path.relpath(original_py_filepath_abs, PROJECT_ROOT)}")

                                except Exception as e:
                                    # اگر رندر کردن قالب Jinja شکست خورد، به جای آن محتوای فایل پایتون اصلی خام را قرار بده.
                                    logger.error(f"❌ خطا در رندر کردن قالب Jinja برای فایل '{os.path.relpath(original_py_filepath_abs, PROJECT_ROOT)}': {e}")
                                    try:
                                        with open(original_py_filepath_abs, 'r', encoding='utf-8') as f_orig:
                                            file_content = f_orig.read()
                                        logger.warning(f"محتوای فایل پایتون اصلی خام به دلیل خطای رندر Jinja جایگزین شد.")
                                    except Exception as read_e:
                                        logger.error(f"❌ خطا در خواندن فایل پایتون اصلی '{os.path.relpath(original_py_filepath_abs, PROJECT_ROOT)}' پس از خطای Jinja: {read_e}. این فایل در خروجی Zip نادیده گرفته می‌شود.")
                                        file_content = None # اگر حتی فایل اصلی هم خوانده نشد، این فایل را در ZIP قرار نده.


                        else:
                                # اگر قالب Jinja متناظر وجود ندارد، محتوای فایل پایتون اصلی خام را بخوان و در ZIP قرار بده.
                                try:
                                    with open(original_py_filepath_abs, 'r', encoding='utf-8') as f_orig:
                                        file_content = f_orig.read()
                                    logger.debug(f"اضافه شد فایل پایتون اصلی خام (بدون Jinja) برای {os.path.relpath(original_py_filepath_abs, PROJECT_ROOT)}")
                                except Exception as read_e:
                                    logger.error(f"❌ خطا در خواندن فایل پایتون اصلی '{os.path.relpath(original_py_filepath_abs, PROJECT_ROOT)}' (بدون Jinja): {read_e}. این فایل در خروجی Zip نادیده گرفته می‌شود.")
                                    file_content = None # اگر فایل اصلی خوانده نشد، این فایل را در ZIP قرار نده.


                        # اگر محتوایی برای این فایل به دست آمده است، آن را به فایل ZIP اضافه کن.
                        if file_content is not None:
                            zipf.writestr(output_filename_in_zip, file_content)
                            logger.debug(f"اضافه شد '{output_filename_in_zip}' به فایل ZIP.")

        # --- ارسال فایل ZIP به کاربر ---
        # باز کردن فایل ZIP موقت در حالت باینری برای ارسال
        with open(temp_zip_filepath, 'rb') as f_zip:
            # ارسال فایل ZIP به کاربر در تلگرام
            await context.bot.send_document(chat_id=update.effective_chat.id, document=f_zip, filename=f"{template_id}_generated_template.zip")
        logger.info(f"✅ فایل ZIP قالب '{template_id}' با موفقیت به کاربر ارسال شد.")


    except Exception as e:
        # اگر خطایی در کل فرآیند ZIP یا ارسال آن رخ داد
        logger.error(f"❌ خطایی در ایجاد یا ارسال فایل ZIP برای قالب '{template_id}' رخ داد: {e}")
        await context.bot.send_message(chat_id=update.effective_chat.id, text="❌ خطایی در تولید فایل خروجی (ZIP) رخ داد. لطفاً دوباره امتحان کنید یا با توسعه‌دهنده تماس بگیرید.")

    finally:
        # پاکسازی فایل ZIP موقت در هر صورت (چه موفقیت چه خطا)
        if temp_zip_filepath and os.path.exists(temp_zip_filepath):
            os.remove(temp_zip_filepath)
            logger.debug(f"فایل ZIP موقت حذف شد: {temp_zip_filepath}")


    # پایان مکالمه و پاک کردن داده‌های کاربر
    context.user_data.clear() # پاک کردن داده‌های کاربر
    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """لغو مکالمه و پایان آن."""
    # استفاده از context.bot.send_message برای ارسال پیام در هر دو حالت Message و CallbackQuery.
    await context.bot.send_message(
        chat_id=update.effective_chat.id,
        text='مکالمه لغو شد. هر زمان آماده بودید دوباره با /start شروع کنید.'
    )
    logger.info(f"کاربر {update.effective_user.id} مکالمه را لغو کرد.")
    context.user_data.clear() # پاک کردن داده‌های کاربر
    return ConversationHandler.END

# --- تابع اصلی برای راه‌اندازی ربات ---
def main() -> None:
    """تابع اصلی برای راه‌اندازی ربات."""

    # --- بررسی توکن ربات ---
    TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
    if not TELEGRAM_BOT_TOKEN:
        logger.error("❌ متغیر محیطی TELEGRAM_BOT_TOKEN تنظیم نشده است!")
        print("خطا: متغیر محیطی TELEGRAM_BOT_TOKEN تنظیم نشده است!")
        print("لطفاً متغیر محیطی TELEGRAM_BOT_TOKEN را با توکن ربات اصلی خود تنظیم کنید.")
        return # اگر توکن تنظیم نشده، خارج شو.


    # --- بارگذاری پویای قالب‌ها هنگام شروع ربات ---
    # لیست TEMPLATES در زمان فراخوانی load_templates_dynamically در خارج از main پر شده است.
    # در اینجا فقط چک می‌کنیم که آیا لیست پر شده است.
    if not TEMPLATES:
        logger.warning("⚠️ هیچ قالبی با موفقیت بارگذاری نشد. ربات اجرا می‌شود اما هیچ قالبی برای ارائه نخواهد داشت.")
        print("هشدار: هیچ قالبی با موفقیت بارگذاری نشد. اطمینان حاصل کنید که فایل‌های قالب Jinja و فایل‌های تنظیمات متناظر آن‌ها در مسیرهای صحیح وجود دارند و قابل خواندن هستند.")
        # ربات اجرا می‌شود اما تابع start با لیست خالی TEMPLATES هندل خواهد شد.


    # --- راه‌اندازی Application ربات تلگرام ---
    application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    # --- تنظیم ConversationHandler ---
    # ConversationHandler از لیست TEMPLATES که به صورت پویا بارگذاری شده استفاده می‌کند.
    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start)], # نقطه ورود: دستور /start

        states={
            CHOOSING_TEMPLATE: [CallbackQueryHandler(select_template, pattern='^select_')], # حالت انتخاب قالب
            CONFIRMING_TEMPLATE: [CallbackQueryHandler(handle_confirmation, pattern='^start_customize|^choose_another')], # حالت تأیید شروع شخصی‌سازی
            CUSTOMIZING: [
                # Handler برای ورودی متنی از کاربر
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_customizing_input),
                # Handler برای کلیک روی دکمه نادیده گرفتن مرحله
                CallbackQueryHandler(handle_skip_customization, pattern='^skip_step_'),
                 # --- اضافه شدن: Handler جدید برای کلیک روی دکمه مرحله قبل ---
                CallbackQueryHandler(handle_back_customization, pattern='^back_step_')
                # --- پایان اضافه شدن ---
            ],
        },

        fallbacks=[CommandHandler("cancel", cancel)], # حالت‌های بازگشتی: دستور /cancel
    )

    # اضافه کردن ConversationHandler به Application
    application.add_handler(conv_handler)

    # --- شروع پولینگ ربات ---
    logger.info("🚀 ربات شروع به کار کرد و در حال پولینگ است...")
    application.run_polling(poll_interval=3) # شروع پولینگ با فاصله 3 ثانیه


# ***** بلوک اصلی برنامه (نقطه شروع اجرا) *****
if __name__ == "__main__":
    # فراخوانی تابع اصلی برای راه‌اندازی ربات
    main()