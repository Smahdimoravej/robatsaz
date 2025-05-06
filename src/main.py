import yaml
import os
import logging
import tempfile
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ConversationHandler, MessageHandler, filters, ContextTypes
from jinja2 import Environment, FileSystemLoader
# import yaml # PyYAML دیگر اینجا استفاده نمی‌شود
import os # os برای tempfile و join و getenv لازم است

# توکن ربات اصلی خود را اینجا قرار دهید
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

# پیکربندی لاگینگ
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logging.getLogger("httpx").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)

# تعریف حالت‌ها برای ConversationHandler
CHOOSING_TEMPLATE = 1
CONFIRMING_TEMPLATE = 2
CUSTOMIZING = 3

# تعریف لیست قالب‌های ربات‌های آماده شما
# فیلد 'customization_steps' دوباره به اینجا برگشته است.
TEMPLATES = [
    {
        'id': 'noskhe_tahvili_with_start_and_button_to_charmchi',
        'name': 'ربات سوالات متداول ساده',
        'description': 'یک ربات ساده برای پاسخ به سوالات پرتکرار با چند دکمه آماده.',
        'username': 'fklklklkl\\_bot',
        'template_file': 'main.py.jinja', # مسیر فایل قالب کد Jinja2 در پوشه bot_templates
        'config_file': 'templates_config/noskhe_tahvili_with_start_and_button_to_charmchi_main.yaml', # <--- مسیر فایل کانفیگ YAML
    },
    {
        'id': 'shop_lite_template_v1',
        'name': 'ربات فروشگاهی پایه',
        'description': 'مناسب برای معرفی محصولات و دریافت سفارش ساده با منوها و دکمه‌های دسته‌بندی.',
        'username': 'mahdimor01\\_bot',
        'template_file': 'shop_lite_template_v1.py.jinja',
        'config_file': 'templates_config/shop_lite_template_v1.yaml', # <--- مسیر فایل کانفیگ YAML
    },
     {
        'id': 'menu_bot_template_v1',
        'name': 'ربات منوی شخصی‌سازی‌پذیر',
        'description': 'رباتی ساده با چند دکمه و پیام قابل تنظیم برای معرفی خود یا کسب‌وکار شما.',
        'username': 'Tetris222222222222222222\\_bot',
        'template_file': 'menu_bot_template_v1.py.jinja',
        'config_file': 'templates_config/menu_bot_template_v1.yaml', # <--- مسیر فایل کانفیگ YAML
    },
    # ... برای قالب‌های دیگر هم همین تغییر را اعمال کنید
]
    # می‌توانید هر تعداد قالب دیگر را اینجا اضافه کنید و مراحل شخصی‌سازی آن را در customization_steps تعریف کنید.

# مسیر پوشه bot_templates در داخل کانتینر
#  مسیر پوشه اصلی کد ربات در داخل کانتینر (بر اساس Dockerfile)
# در Dockerfile قبلی شما، WORKDIR /app و COPY . . از './robatsaz' انجام می‌شد.
# پس محتویات './robatsaz/src' به '/app/src' کپی می‌شود.
BASE_CODE_DIR_INSIDE_CONTAINER = '/app/src'

# راه‌اندازی محیط Jinja2 (مطمئن شوید مسیر درست است)
template_loader = FileSystemLoader(os.path.join(BASE_CODE_DIR_INSIDE_CONTAINER, 'bot_templates'))
template_env = Environment(loader=template_loader)
async def load_template_config(config_file_path: str) -> dict | None:
    """فایل کانفیگ YAML قالب را می‌خواند."""
    # ساخت مسیر کامل فایل کانفیگ در داخل کانتینر
    full_config_path = os.path.join(BASE_CODE_DIR_INSIDE_CONTAINER, config_file_path)
    try:
        with open(full_config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)
            return config
    except FileNotFoundError:
        logger.error(f"Config file not found: {full_config_path}")
        return None
    except yaml.YAMLError as e:
        logger.error(f"Error loading YAML config file {full_config_path}: {e}")
        return None

# ... (بقیه کدهای قبلی شامل start, select_template و ...) ...

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """شروع فرآیند انتخاب قالب و نمایش لیست."""
    keyboard = [
        [
            InlineKeyboardButton(template['name'], callback_data=f"select_{template['id']}")
        ] for template in TEMPLATES
    ]

    reply_markup = InlineKeyboardMarkup(keyboard)

    await update.message.reply_text(
        'سلام! به ربات ساز خوش آمدید.\nلطفاً یکی از قالب‌های آماده زیر را انتخاب کنید تا جزئیات آن را ببینید:',
        reply_markup=reply_markup
    )

    return CHOOSING_TEMPLATE

async def select_template(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """هندل کردن انتخاب اولیه قالب توسط کاربر، بارگذاری جزئیات و کانفیگ YAML."""
    query = update.callback_query
    await query.answer() # پاسخ به CallbackQuery برای حذف حالت لودینگ روی دکمه

    # استخراج شناسه قالب از callback data
    selected_template_id = query.data.replace("select_", "")
    # پیدا کردن اطلاعات قالب در لیست TEMPLATES بر اساس شناسه
    selected_template_info = next((tpl for tpl in TEMPLATES if tpl['id'] == selected_template_id), None)

    # اگر قالب با شناسه پیدا شد
    if selected_template_info:
        # --- بارگذاری فایل کانفیگ YAML مربوط به قالب ---
        config_file_path = selected_template_info.get('config_file')
        # اگر مسیر فایل کانفیگ در اطلاعات قالب مشخص نشده بود
        if not config_file_path:
             await query.edit_message_text(
                 f"خطا: مسیر فایل پیکربندی برای قالب '{selected_template_info.get('name', selected_template_id)}' مشخص نشده است."
             )
             logger.error(f"Config file path missing in TEMPLATES for template {selected_template_id} for user {update.effective_user.id}")
             # پاک کردن اطلاعات موقت احتمالی
             if 'selected_template_info' in context.user_data: del context.user_data['selected_template_info']
             if 'selected_template_config' in context.user_data: del context.user_data['selected_template_config']
             if 'customization_progress' in context.user_data: del context.user_data['customization_progress']

             return ConversationHandler.END # پایان مکالمه در صورت خطای پیکربندی

        # فراخوانی تابع برای خواندن فایل YAML
        template_config = await load_template_config(config_file_path)

        # اگر بارگذاری فایل YAML ناموفق بود (تابع load_template_config خطا را لاگ کرده است)
        if not template_config:
             await query.edit_message_text(
                 f"خطا در بارگذاری پیکربندی قالب '{selected_template_info.get('name', selected_template_id)}'. لطفاً به مدیر اطلاع دهید."
             )
             # پاک کردن اطلاعات موقت احتمالی
             if 'selected_template_info' in context.user_data: del context.user_data['selected_template_info']
             if 'selected_template_config' in context.user_data: del context.user_data['selected_template_config']
             if 'customization_progress' in context.user_data: del context.user_data['customization_progress']

             return ConversationHandler.END # پایان مکالمه در صورت خطای بارگذاری

        # --- ذخیره اطلاعات قالب و پیکربندی کامل آن در context.user_data ---
        # این داده ها در State های بعدی (CONFIRMING_TEMPLATE, CUSTOMIZING) مورد نیاز خواهند بود
        context.user_data['selected_template_info'] = selected_template_info # اطلاعات اولیه قالب از لیست TEMPLATES
        context.user_data['selected_template_config'] = template_config # داده های کامل پیکربندی از فایل YAML
        context.user_data['customization_progress'] = {} # دیکشنری خالی برای ذخیره پاسخ های کاربر

        # --- دریافت مراحل شخصی سازی از داده های بارگذاری شده YAML ---
        # لیست 'customizable_items' در ساختار YAML مورد انتظار است
        customization_steps = template_config.get('customizable_items', [])
        # بررسی اینکه 'customizable_items' واقعا یک لیست معتبر است
        if not isinstance(customization_steps, list):
             await query.edit_message_text(
                 f"خطا در ساختار فایل پیکربندی قالب '{selected_template_info.get('name', selected_template_id)}'. لیست 'customizable_items' یافت نشد یا معتبر نیست. لطفاً به مدیر اطلاع دهید."
             )
             logger.error(f"'customizable_items' not found or not a list in config for template {selected_template_id} for user {update.effective_user.id}. Config structure issue.")
             # پاک کردن اطلاعات ذخیره شده در context.user_data
             if 'selected_template_info' in context.user_data: del context.user_data['selected_template_info']
             if 'selected_template_config' in context.user_data: del context.user_data['selected_template_config']
             if 'customization_progress' in context.user_data: del context.user_data['customization_progress']

             return ConversationHandler.END # پایان مکالمه


        # --- ساخت دکمه های مرحله تایید/شروع شخصی سازی ---
        confirmation_keyboard = [
            [
                InlineKeyboardButton("شروع شخصی‌سازی این قالب", callback_data="start_customize"),
            ],
            [
                InlineKeyboardButton("انتخاب قالب دیگر", callback_data="choose_another"),
            ]
        ]
        reply_markup = InlineKeyboardMarkup(confirmation_keyboard)

        # آماده کردن متن جزئیات برای نمایش به کاربر
        details_text = (
            f"شما قالب '{selected_template_info.get('name', selected_template_id)}' را انتخاب کرده‌اید.\n\n" # استفاده از نام از info
            f"**توضیحات:**\n{selected_template_info.get('description', 'بدون توضیحات')}\n\n" # استفاده از توضیحات از info
            f"**ربات نمایشی:** @{selected_template_info.get('username', 'N/A')}\n" # استفاده از یوزرنیم از info
            f"لینک دمو: t.me/{selected_template_info.get('username', 'N/A')}\n\n"
            f"این قالب شامل {len(customization_steps)} مرحله شخصی‌سازی است.\n\n" # نمایش تعداد مراحل از لیست گرفته شده از YAML
            "آیا مایل به شروع فرآیند شخصی‌سازی این قالب هستید؟"
        )

        # ویرایش پیام فعلی برای نمایش جزئیات و دکمه‌های تایید
        await query.edit_message_text(
            text=details_text,
            reply_markup=reply_markup,
            parse_mode='Markdown' # استفاده از Markdown برای متن بولد و @mentions
        )

        logger.info(f"User {update.effective_user.id} viewing details for template: {selected_template_id}")

        # --- انتقال به State بعدی ---
        return CONFIRMING_TEMPLATE # رفتن به State تایید

    else:
        # اگر شناسه قالب از callback data در لیست TEMPLATES پیدا نشد
        await query.edit_message_text("خطا در انتخاب قالب. لطفاً دوباره تلاش کنید.")
        logger.warning(f"Invalid template selected callback_data: {query.data} by user {update.effective_user.id}")
        # نیازی به پاک کردن داده نیست چون چیزی ذخیره نشده است
        return ConversationHandler.END # پایان مکالمه در صورت انتخاب نامعتبر
async def handle_confirmation(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """هندل کردن تایید کاربر برای شروع شخصی‌سازی یا انتخاب مجدد."""
    query = update.callback_query
    await query.answer() # پاسخ به CallbackQuery

    choice = query.data
    # --- اضافه شده: بازیابی اطلاعات قالب و پیکربندی از context.user_data ---
    selected_template_info = context.user_data.get('selected_template_info')
    selected_template_config = context.user_data.get('selected_template_config')

    if choice == "start_customize":
        # اگر کاربر تایید کرد، فرآیند شخصی‌سازی آغاز می‌شود
        # مطمئن می‌شویم که اطلاعات لازم در context.user_data وجود دارند
        if selected_template_info and selected_template_config:
            # --- مراحل شخصی سازی را از داده های پیکربندی YAML می گیریم ---
            customization_steps = selected_template_config.get('customizable_items', [])

            # اگر لیستی از مراحل شخصی‌سازی در YAML وجود داشت و خالی نبود
            if isinstance(customization_steps, list) and customization_steps:
                first_step = customization_steps[0] # گرفتن اولین مرحله

                # ویرایش پیام فعلی برای نمایش اولین سوال
                await query.edit_message_text(
                    f"بسیار عالی! فرآیند شخصی‌سازی قالب '{selected_template_info.get('name', 'انتخابی')}' آغاز شد.\n\n"
                    f"**مرحله ۱ از {len(customization_steps)}:**\n"
                    f"{first_step['prompt']}" # استفاده از prompt از داده YAML
                )
                logger.info(f"User {update.effective_user.id} starting customization for template: {selected_template_info.get('id', 'N/A')}. Asking first prompt.")

                # ذخیره کلید مرحله فعلی برای استفاده در هندلر بعدی
                context.user_data['current_customizing_step_key'] = first_step['key'] # استفاده از key از داده YAML

                return CUSTOMIZING # رفتن به State شخصی‌سازی

            elif isinstance(customization_steps, list) and not customization_steps:
                 # اگر لیست customizable_items وجود داشت اما خالی بود (قالبی بدون مرحله شخصی سازی متنی)
                 await query.edit_message_text(
                    f"این قالب '{selected_template_info.get('name', 'انتخابی')}' مرحله شخصی‌سازی ندارد.\n"
                    "فرآیند شخصی‌سازی پایان یافت. کد پیش‌فرض قالب آماده ارسال است."
                )
                 logger.info(f"User {update.effective_user.id} selected a template with no customization steps defined in YAML: {selected_template_info.get('id', 'N/A')}")

                 # --- اگر قالبی مراحل شخصی‌سازی ندارد، کد پیش‌فرض را اینجا تولید و ارسال کنید ---
                 # داده‌های شخصی‌سازی خالی ارسال می‌کنیم
                 await generate_and_send_code(update, context, selected_template_info, {})

                 # پاک کردن اطلاعات موقت (چون فرآیند اینجا تمام شده)
                 if 'selected_template_info' in context.user_data: del context.user_data['selected_template_info']
                 if 'selected_template_config' in context.user_data: del context.user_data['selected_template_config']
                 if 'customization_progress' in context.user_data: del context.user_data['customization_progress']
                 if 'current_customizing_step_key' in context.user_data: del context.user_data['current_customizing_step_key']

                 return ConversationHandler.END # پایان مکالمه

            else:
                 # اگر 'customizable_items' در YAML وجود نداشت یا لیست نبود (خطا در ساختار YAML)
                 await query.edit_message_text(
                    f"خطا در ساختار فایل پیکربندی قالب '{selected_template_info.get('name', 'انتخابی')}'. لطفا به مدیر اطلاع دهید."
                 )
                 logger.error(f"'customizable_items' missing or not a list in loaded YAML config for user {update.effective_user.id}, template {selected_template_info.get('id', 'N/A')}. Config: {selected_template_config}")
                 # پاک کردن اطلاعات موقت
                 if 'selected_template_info' in context.user_data: del context.user_data['selected_template_info']
                 if 'selected_template_config' in context.user_data: del context.user_data['selected_template_config']
                 if 'customization_progress' in context.user_data: del context.user_data['customization_progress']
                 if 'current_customizing_step_key' in context.user_data: del context.user_data['current_customizing_step_key']

                 return ConversationHandler.END # پایان مکالمه


        else:
            # اگر اطلاعات قالب یا کانفیگ در context.user_data نبود (خطا در جریان مکالمه)
            await query.edit_message_text("خطا در شناسایی قالب انتخاب شده. لطفاً دوباره شروع کنید (/start).")
            logger.error(f"selected_template_info or config missing from context.user_data for user {update.effective_user.id} when starting customization.")
            # پاک کردن اطلاعات موقت (فقط برای اطمینان، چون نباید باشند)
            if 'selected_template_info' in context.user_data: del context.user_data['selected_template_info']
            if 'selected_template_config' in context.user_data: del context.user_data['selected_template_config']
            if 'customization_progress' in context.user_data: del context.user_data['customization_progress']
            if 'current_customizing_step_key' in context.user_data: del context.user_data['current_customizing_step_key']

            return ConversationHandler.END

    elif choice == "choose_another":
        # کاربر می‌خواهد قالب دیگری انتخاب کند
        # پاک کردن اطلاعات موقت ذخیره شده مربوط به قالب و شخصی‌سازی قبلی
        if 'selected_template_info' in context.user_data: del context.user_data['selected_template_info']
        if 'selected_template_config' in context.user_data: del context.user_data['selected_template_config']
        if 'customization_progress' in context.user_data: del context.user_data['customization_progress']
        if 'current_customizing_step_key' in context.user_data: del context.user_data['current_customizing_step_key']


        logger.info(f"User {update.effective_user.id} chose to select another template and re-displaying list.")

        # ایجاد مجدد دکمه‌های لیست قالب‌ها (همانند تابع start)
        keyboard = [
            [
                InlineKeyboardButton(template['name'], callback_data=f"select_{template['id']}")
            ] for template in TEMPLATES
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        # ویرایش پیام فعلی برای نمایش مجدد لیست
        await query.edit_message_text(
            text='لطفاً یکی از قالب‌های آماده زیر را انتخاب کنید تا جزئیات آن را ببینید:',
            reply_markup=reply_markup
        )

        return CHOOSING_TEMPLATE # برگشت به State انتخاب قالب

    else:
        # انتخاب نامعتبر (نباید اتفاق بیفتد)
        await query.edit_message_text("انتخاب نامعتبر.")
        logger.warning(f"Invalid confirmation choice: {choice} by user {update.effective_user.id}")
        # پاک کردن اطلاعات موقت
        if 'selected_template_info' in context.user_data: del context.user_data['selected_template_info']
        if 'selected_template_config' in context.user_data: del context.user_data['selected_template_config']
        if 'customization_progress' in context.user_data: del context.user_data['customization_progress']
        if 'current_customizing_step_key' in context.user_data: del context.user_data['current_customizing_step_key']

        return ConversationHandler.END
async def handle_customizing_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """هندل کردن پاسخ کاربر در طول فرآیند شخصی‌سازی."""
    user_input = update.message.text # ورودی متنی کاربر
    # --- اضافه شده: بازیابی اطلاعات از context.user_data ---
    selected_template_info = context.user_data.get('selected_template_info')
    selected_template_config = context.user_data.get('selected_template_config')
    customization_progress = context.user_data.get('customization_progress', {}) # پاسخ های جمع آوری شده تا الان
    current_step_key = context.user_data.get('current_customizing_step_key') # کلید مرحله ای که سوال آن را پرسیدیم

    # بررسی وجود اطلاعات لازم برای ادامه فرآیند
    if not selected_template_info or not selected_template_config or not current_step_key:
        await update.message.reply_text("خطا در فرآیند شخصی‌سازی. لطفاً دوباره شروع کنید (/start).")
        logger.error(f"Customizing state reached without necessary data for user {update.effective_user.id}")
        # پاک کردن اطلاعات موقت
        if 'selected_template_info' in context.user_data: del context.user_data['selected_template_info']
        if 'selected_template_config' in context.user_data: del context.user_data['selected_template_config']
        if 'customization_progress' in context.user_data: del context.user_data['customization_progress']
        if 'current_customizing_step_key' in context.user_data: del context.user_data['current_customizing_step_key']
        return ConversationHandler.END

    # --- گرفتن لیست تمام مراحل شخصی سازی از داده های پیکربندی YAML ---
    all_steps = selected_template_config.get('customizable_items', [])

    # پیدا کردن شاخص مرحله فعلی بر اساس کلید
    # next() در اینجا اولین عنصری را پیدا می کند که شرط داخل آن درست باشد، enumerate هم شاخص (index) و هم مقدار (step) را می دهد
    current_step_index = next((i for i, step in enumerate(all_steps) if step.get('key') == current_step_key), -1)

    # اگر کلید مرحله فعلی در لیست مراحل پیدا نشد (خطا در منطق یا داده)
    if current_step_index == -1:
         await update.message.reply_text("خطا در شناسایی مرحله فعلی شخصی‌سازی. لطفاً دوباره شروع کنید (/start).")
         logger.error(f"Current step key {current_step_key} not found in template steps from YAML for user {update.effective_user.id}")
         # پاک کردن اطلاعات موقت
         if 'selected_template_info' in context.user_data: del context.user_data['selected_template_info']
         if 'selected_template_config' in context.user_data: del context.user_data['selected_template_config']
         if 'customization_progress' in context.user_data: del context.user_data['customization_progress']
         if 'current_customizing_step_key' in context.user_data: del context.user_data['current_customizing_step_key']
         return ConversationHandler.END

    # --- ذخیره پاسخ کاربر برای مرحله فعلی ---
    # کلید مرحله فعلی را از current_step_key می گیریم و ورودی کاربر را با آن کلید در دیکشنری ذخیره می کنیم
    customization_progress[current_step_key] = user_input
    context.user_data['customization_progress'] = customization_progress # اطمینان از به روزرسانی در context

    logger.info(f"User {update.effective_user.id} provided input for step {current_step_key}: {user_input[:50]}...") # لاگ کردن ورودی کاربر (فقط ۵۰ کاراکتر اول برای خلاصه)

    # --- بررسی آیا مرحله بعدی وجود دارد ---
    next_step_index = current_step_index + 1

    if next_step_index < len(all_steps):
        # --- مرحله بعدی وجود دارد، سوال بعدی را بپرسید ---
        next_step = all_steps[next_step_index] # گرفتن اطلاعات مرحله بعدی از لیست کامل

        # به روزرسانی کلید مرحله فعلی برای سوال بعدی
        context.user_data['current_customizing_step_key'] = next_step['key']

        # ارسال سوال مرحله بعدی به کاربر
        await update.message.reply_text(
            f"**مرحله {next_step_index + 1} از {len(all_steps)}:**\n"
            f"{next_step['prompt']}" # استفاده از prompt مرحله بعدی از داده YAML
        )
        return CUSTOMIZING # ماندن در State شخصی‌سازی

    else:
        # --- تمام مراحل شخصی‌سازی به پایان رسید ---
        await update.message.reply_text(
            "عالی! فرآیند شخصی‌سازی قالب به پایان رسید.\n"
            "اطلاعات وارد شده شما: \n" +
            # نمایش خلاصه تنظیمات: برای هر مرحله، پرامپت را نمایش می دهیم و پاسخ کاربر را از customization_progress می گیریم
            "\n".join([f"- {step.get('prompt', step.get('key', 'مرحله ناشناس'))}: {customization_progress.get(step.get('key'), 'پاسخ داده نشده')[:50]}..." for step in all_steps]) # نمایش خلاصه تنظیمات
             + "\n\nکد ربات شما در حال تولید است..."
        )
        logger.info(f"User {update.effective_user.id} completed customization. Data: {customization_progress}")

        # --- شروع فرآیند تولید و ارسال کد ---
        # فراخوانی تابع تولید و ارسال کد با اطلاعات قالب و پاسخ های کاربر
        # این تابع به selected_template_info (برای نام فایل قالب Jinja) و customization_progress (برای داده های Jinja) نیاز دارد
        await generate_and_send_code(update, context, selected_template_info, customization_progress)

        # --- پاک کردن اطلاعات شخصی‌سازی پس از اتمام و ارسال کد ---
        # این اطلاعات دیگر مورد نیاز نیستند
        if 'selected_template_info' in context.user_data: del context.user_data['selected_template_info']
        if 'selected_template_config' in context.user_data: del context.user_data['selected_template_config']
        if 'customization_progress' in context.user_data: del context.user_data['customization_progress']
        if 'current_customizing_step_key' in context.user_data: del context.user_data['current_customizing_step_key']

        return ConversationHandler.END # پایان مکالمه شخصی‌سازی
async def generate_and_send_code(update: Update, context: ContextTypes.DEFAULT_TYPE, template_info: dict, customization_data: dict):
    """فایل کد ربات را تولید کرده و برای کاربر ارسال می‌کند."""
    template_file_name = template_info.get('template_file')

    if not template_file_name:
        # تعیین آبجکت پیام یا کوئری برای پاسخ دادن در صورت خطا
        reply_obj = update.message or update.callback_query.message
        await reply_obj.reply_text("خطا: مسیر فایل قالب کد مشخص نشده است.")
        logger.error(f"Template code file path missing for template {template_info.get('id', 'N/A')} for user {update.effective_user.id}")
        return

    try:
        # بارگذاری قالب از محیط Jinja2
        template = template_env.get_template(template_file_name)

        # رندر کردن قالب با داده‌های شخصی‌سازی کاربر
        # Jinja2 از دیکشنری customization_data استفاده می‌کند تا {{ key }} ها را جایگزین کند
        # کلیدهای دیکشنری مستقیماً با نام Placeholders در فایل قالب مطابقت دارند (بر اساس طراحی ما)
        generated_code = template.render(customization_data)

        # ساخت یک فایل موقت برای ذخیره کد تولید شده
        with tempfile.NamedTemporaryFile(mode='w+', suffix='.py', delete=False, encoding='utf-8') as tmp_file:
            tmp_file.write(generated_code)
            tmp_file_path = tmp_file.name

        # تعیین آبجکت پیام یا کوئری برای پاسخ دادن
        reply_obj = update.message or update.callback_query.message

        # ارسال فایل موقت برای کاربر
        with open(tmp_file_path, 'rb') as file_to_send: # باز کردن فایل در حالت باینری برای ارسال
             await reply_obj.reply_document(
                document=file_to_send,
                filename=f"{template_info.get('id', 'custom_bot')}_code.py", # نام فایل پیشنهادی
                caption=(
                    f"✅ فایل کد ربات '{template_info.get('name', 'شخصی‌سازی‌شده')}' شما آماده است!\n\n"
                    "لطفاً این فایل را دانلود کنید.\n"
                    "داخل کد، عبارت `YOUR_BOT_TOKEN_HERE` را با توکن ربات **جدیدی** که از BotFather می‌گیرید، جایگزین کنید.\n"
                    "سپس فایل را در یک محیط پایتون (مثل PythonAnywhere یا سرور خودتان) اجرا کنید.\n"
                    "موفق باشید!"
                )
            )

        logger.info(f"Generated and sent code file {tmp_file_path} for user {update.effective_user.id}, template {template_info.get('id')}")

    except Exception as e:
        reply_obj = update.message or update.callback_query.message
        await reply_obj.reply_text("خطا در تولید فایل کد. لطفاً دوباره تلاش کنید.")
        logger.error(f"Error generating or sending code for user {update.effective_user.id}, template {template_info.get('id')}: {e}")
    finally:
        if 'tmp_file_path' in locals() and os.path.exists(tmp_file_path):
            os.remove(tmp_file_path)
            logger.info(f"Temporary file {tmp_file_path} removed.")


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """کاربر فرآیند را با دستور /cancel لغو می‌کند."""
    # پاک کردن اطلاعات موقت در صورت وجود
    if 'selected_template' in context.user_data: del context.user_data['selected_template']
    if 'customization_progress' in context.user_data: del context.user_data['customization_progress']
    if 'current_customizing_step_key' in context.user_data: del context.user_data['current_customizing_step_key']

    await update.message.reply_text(
        'فرآیند شخصی‌سازی لغو شد. برای شروع دوباره /start را بفرستید.'
    )
    logger.info(f"User {update.effective_user.id} cancelled the conversation.")
    return ConversationHandler.END

def main() -> None:
    """تابع اصلی برای راه‌اندازی ربات."""
    if not TELEGRAM_BOT_TOKEN:
        logger.error("TELEGRAM_BOT_TOKEN environment variable not set!")
        print("Error: TELEGRAM_BOT_TOKEN environment variable not set!")
        print("Please set the TELEGRAM_BOT_TOKEN environment variable with your main bot's token.")
        return

    application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start)],

        states={
            CHOOSING_TEMPLATE: [CallbackQueryHandler(select_template, pattern='^select_')],
            CONFIRMING_TEMPLATE: [CallbackQueryHandler(handle_confirmation, pattern='^start_customize|^choose_another')],
            CUSTOMIZING: [MessageHandler(filters.TEXT & ~filters.COMMAND, handle_customizing_input)],
        },

        fallbacks=[CommandHandler("cancel", cancel)],
    )

    application.add_handler(conv_handler)

    logger.info("Bot started polling...")
    application.run_polling(poll_interval=3)

if __name__ == "__main__":
    # ایجاد پوشه‌های لازم اگر وجود ندارند (مفید برای تست محلی بدون داکر)
    # os.makedirs('src/bot_templates', exist_ok=True)
    # os.makedirs('src/templates_config', exist_ok=True) # این پوشه دیگر برای این رویکرد نیازی نیست


    main()