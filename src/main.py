import os
import logging
import tempfile # برای ساخت فایل موقت
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ConversationHandler, MessageHandler, filters, ContextTypes
from jinja2 import Environment, FileSystemLoader # برای قالب‌سازی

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
# اضافه شدن فیلد 'template_file' که مسیر فایل قالب کد را مشخص می‌کند.
TEMPLATES = [
    {
        'id': 'faq_bot_template_v1.py.jinja',
        'name': 'ربات سوالات متداول ساده',
        'description': 'یک ربات ساده برای پاسخ به سوالات پرتکرار با چند دکمه آماده.',
        'username': 'fklklklkl\\_bot', # نام کاربری ربات نمایشی این قالب (با فرار از مارک‌داون)
        'template_file': 'faq_bot_template_v1.py.jinja', # مسیر فایل قالب کد
        'customization_steps': [
            {'key': 'welcome_msg', 'prompt': 'لطفاً متن پیام خوش‌آمدگویی ربات را وارد کنید:'},
            {'key': 'btn_1_caption', 'prompt': 'لطفاً متن دکمه اول (سوال اول) را وارد کنید:'},
            {'key': 'btn_1_answer', 'prompt': 'لطفاً پاسخ سوال اول را وارد کنید:'},
            {'key': 'btn_2_caption', 'prompt': 'لطفاً متن دکمه دوم (سوال دوم) را وارد کنید:'},
            {'key': 'btn_2_answer', 'prompt': 'لطفاً پاسخ سوال دوم را وارد کنید:'},
        ]
    },
    {
        'id': 'shop_lite_template_v1',
        'name': 'ربات فروشگاهی پایه',
        'description': 'مناسب برای معرفی محصولات و دریافت سفارش ساده با منوها و دکمه‌های دسته‌بندی.',
        'username': 'mahdimor01\\_bot', # نام کاربری ربات نمایشی این قالب (با فرار از مارک‌داون)
        'template_file': 'shop_lite_template_v1.py.jinja', # مسیر فایل قالب کد
        'customization_steps': [
            {'key': 'shop_welcome', 'prompt': 'متن پیام خوش‌آمدگویی فروشگاه را وارد کنید:'},
            {'key': 'products_btn_caption', 'prompt': 'متن دکمه "محصولات" را وارد کنید:'},
            {'key': 'contact_btn_caption', 'prompt': 'متن دکمه "تماس با ما" را وارد کنید:'},
            {'key': 'contact_info', 'prompt': 'اطلاعات تماس فروشگاه را وارد کنید:'},
        ]
    },
     {
        'id': 'menu_bot_template_v1', # تغییر نام id برای وضوح بیشتر
        'name': 'ربات منوی شخصی‌سازی‌پذیر',
        'description': 'رباتی ساده با چند دکمه و پیام قابل تنظیم برای معرفی خود یا کسب‌وکار شما.',
        'username': 'Tetris222222222222222222\\_bot', #(با فرار از مارک‌داون)
        'template_file': 'menu_bot_template_v1.py.jinja', # مسیر فایل قالب کد
         'customization_steps': [
            {'key': 'main_menu_text', 'prompt': 'متن اصلی پیام منوی ربات را وارد کنید:'},
            {'key': 'menu_btn_1_caption', 'prompt': 'متن دکمه اول منو را وارد کنید:'},
            {'key': 'menu_btn_2_caption', 'prompt': 'متن دکمه دوم منو را وارد کنید:'},
        ]
    },
    # مطمئن شوید که برای هر قالب، فایل قالب کد متناظر در پوشه bot_templates وجود دارد.
]

# راه‌اندازی محیط Jinja2 برای خواندن فایل‌های قالب از پوشه bot_templates
template_loader = FileSystemLoader('/app/src/bot_templates')
template_env = Environment(loader=template_loader)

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
    """هندل کردن انتخاب اولیه قالب توسط کاربر و نمایش جزئیات."""
    query = update.callback_query
    await query.answer()

    selected_template_id = query.data.replace("select_", "")
    selected_template = next((tpl for tpl in TEMPLATES if tpl['id'] == selected_template_id), None)

    if selected_template:
        context.user_data['selected_template'] = selected_template
        context.user_data['customization_progress'] = {}

        confirmation_keyboard = [
            [
                InlineKeyboardButton("شروع شخصی‌سازی این قالب", callback_data="start_customize"),
            ],
            [
                InlineKeyboardButton("انتخاب قالب دیگر", callback_data="choose_another"),
            ]
        ]
        reply_markup = InlineKeyboardMarkup(confirmation_keyboard)

        details_text = (
            f"شما قالب '{selected_template['name']}' را انتخاب کرده‌اید.\n\n"
            f"**توضیحات:**\n{selected_template['description']}\n\n"
            f"**ربات نمایشی:** @{selected_template['username']}\n"
            f"لینک دمو: t.me/{selected_template['username']}\n\n"
            f"این قالب شامل {len(selected_template.get('customization_steps', []))} مرحله شخصی‌سازی است.\n\n"
            "آیا مایل به شروع فرآیند شخصی‌سازی این قالب هستید؟"
        )

        await query.edit_message_text(
            text=details_text,
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )

        logger.info(f"User {update.effective_user.id} viewing details for template: {selected_template_id}")

        return CONFIRMING_TEMPLATE

    else:
        await query.edit_message_text("خطا در انتخاب قالب. لطفاً دوباره تلاش کنید.")
        logger.warning(f"Invalid template selected callback_data: {query.data} by user {update.effective_user.id}")
        return ConversationHandler.END

async def handle_confirmation(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """هندل کردن تایید کاربر برای شروع شخصی‌سازی یا انتخاب مجدد."""
    query = update.callback_query
    await query.answer()

    choice = query.data
    selected_template = context.user_data.get('selected_template')

    if choice == "start_customize":
        if selected_template and selected_template.get('customization_steps'):
            first_step = selected_template['customization_steps'][0]

            await query.edit_message_text(
                f"بسیار عالی! فرآیند شخصی‌سازی قالب '{selected_template['name']}' آغاز شد.\n\n"
                f"**مرحله ۱ از {len(selected_template['customization_steps'])}:**\n"
                f"{first_step['prompt']}"
            )
            logger.info(f"User {update.effective_user.id} starting customization for template: {selected_template['id']}. Asking first prompt.")

            context.user_data['current_customizing_step_key'] = first_step['key']
            # context.user_data['current_step_index'] = 0 # اگر نیاز شد از این هم استفاده کنید

            return CUSTOMIZING

        elif selected_template and not selected_template.get('customization_steps'):
             await query.edit_message_text(
                f"این قالب '{selected_template['name']}' مرحله شخصی‌سازی متنی ندارد.\n"
                "فرآیند شخصی‌سازی پایان یافت. کد پیش‌فرض قالب آماده ارسال است."
            )
             logger.info(f"User {update.effective_user.id} selected a template with no customization steps: {selected_template.get('id', 'N/A')}")

             # --- اگر قالبی مراحل شخصی‌سازی ندارد، کد پیش‌فرض را اینجا تولید و ارسال کنید ---
             await generate_and_send_code(update, context, selected_template, {}) # ارسال قالب بدون هیچ شخصی‌سازی

             # پاک کردن اطلاعات موقت
             if 'selected_template' in context.user_data: del context.user_data['selected_template']
             if 'customization_progress' in context.user_data: del context.user_data['customization_progress']
             if 'current_customizing_step_key' in context.user_data: del context.user_data['current_customizing_step_key']

             return ConversationHandler.END

        else:
            await query.edit_message_text("خطا در شناسایی قالب انتخاب شده. لطفاً دوباره شروع کنید.")
            logger.error(f"selected_template missing from context.user_data for user {update.effective_user.id} when starting customization.")
            # پاک کردن اطلاعات موقت
            if 'selected_template' in context.user_data: del context.user_data['selected_template']
            if 'customization_progress' in context.user_data: del context.user_data['customization_progress']
            if 'current_customizing_step_key' in context.user_data: del context.user_data['current_customizing_step_key']

            return ConversationHandler.END

    elif choice == "choose_another":
        if 'selected_template' in context.user_data: del context.user_data['selected_template']
        if 'customization_progress' in context.user_data: del context.user_data['customization_progress']
        if 'current_customizing_step_key' in context.user_data: del context.user_data['current_customizing_step_key']


        logger.info(f"User {update.effective_user.id} chose to select another template and re-displaying list.")

        keyboard = [
            [
                InlineKeyboardButton(template['name'], callback_data=f"select_{template['id']}")
            ] for template in TEMPLATES
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await query.edit_message_text(
            text='لطفاً یکی از قالب‌های آماده زیر را انتخاب کنید تا جزئیات آن را ببینید:',
            reply_markup=reply_markup
        )

        return CHOOSING_TEMPLATE

    else:
        await query.edit_message_text("انتخاب نامعتبر.")
        logger.warning(f"Invalid confirmation choice: {choice} by user {update.effective_user.id}")
        if 'selected_template' in context.user_data: del context.user_data['selected_template']
        if 'customization_progress' in context.user_data: del context.user_data['customization_progress']
        if 'current_customizing_step_key' in context.user_data: del context.user_data['current_customizing_step_key']
        return ConversationHandler.END


async def handle_customizing_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """هندل کردن پاسخ کاربر در طول فرآیند شخصی‌سازی."""
    user_input = update.message.text
    selected_template = context.user_data.get('selected_template')
    customization_progress = context.user_data.get('customization_progress', {})
    current_step_key = context.user_data.get('current_customizing_step_key')

    if not selected_template or not current_step_key or not selected_template.get('customization_steps'):
        await update.message.reply_text("خطا در فرآیند شخصی‌سازی. لطفاً دوباره شروع کنید (/start).")
        logger.error(f"Customizing state reached without necessary data for user {update.effective_user.id}")
        # پاک کردن اطلاعات موقت
        if 'selected_template' in context.user_data: del context.user_data['selected_template']
        if 'customization_progress' in context.user_data: del context.user_data['customization_progress']
        if 'current_customizing_step_key' in context.user_data: del context.user_data['current_customizing_step_key']
        return ConversationHandler.END

    all_steps = selected_template['customization_steps']
    current_step_index = next((i for i, step in enumerate(all_steps) if step['key'] == current_step_key), -1)

    if current_step_index == -1:
         await update.message.reply_text("خطا در شناسایی مرحله فعلی شخصی‌سازی. لطفاً دوباره شروع کنید (/start).")
         logger.error(f"Current step key {current_step_key} not found in template steps for user {update.effective_user.id}")
         # پاک کردن اطلاعات موقت
         if 'selected_template' in context.user_data: del context.user_data['selected_template']
         if 'customization_progress' in context.user_data: del context.user_data['customization_progress']
         if 'current_customizing_step_key' in context.user_data: del context.user_data['current_customizing_step_key']
         return ConversationHandler.END

    # ذخیره پاسخ کاربر برای مرحله فعلی
    customization_progress[current_step_key] = user_input
    context.user_data['customization_progress'] = customization_progress

    logger.info(f"User {update.effective_user.id} provided input for step {current_step_key}: {user_input[:50]}...")

    # بررسی آیا مرحله بعدی وجود دارد
    next_step_index = current_step_index + 1

    if next_step_index < len(all_steps):
        # مرحله بعدی وجود دارد، سوال بعدی را بپرسید
        next_step = all_steps[next_step_index]
        context.user_data['current_customizing_step_key'] = next_step['key']

        await update.message.reply_text(
            f"**مرحله {next_step_index + 1} از {len(all_steps)}:**\n"
            f"{next_step['prompt']}"
        )
        return CUSTOMIZING

    else:
        # تمام مراحل شخصی‌سازی به پایان رسید
        await update.message.reply_text(
            "عالی! فرآیند شخصی‌سازی قالب به پایان رسید.\n"
            "اطلاعات وارد شده شما: \n" +
            "\n".join([f"- {key}: {value[:50]}..." for key, value in customization_progress.items()]) # نمایش خلاصه تنظیمات
             + "\n\nکد ربات شما در حال تولید است..."
        )
        logger.info(f"User {update.effective_user.id} completed customization. Data: {customization_progress}")

        # --- شروع فرآیند تولید و ارسال کد ---
        await generate_and_send_code(update, context, selected_template, customization_progress)

        # پاک کردن اطلاعات شخصی‌سازی پس از اتمام و ارسال
        if 'selected_template' in context.user_data: del context.user_data['selected_template']
        if 'customization_progress' in context.user_data: del context.user_data['customization_progress']
        if 'current_customizing_step_key' in context.user_data: del context.user_data['current_customizing_step_key']

        return ConversationHandler.END # پایان مکالمه

async def generate_and_send_code(update: Update, context: ContextTypes.DEFAULT_TYPE, template_info: dict, customization_data: dict):
    """فایل کد ربات را تولید کرده و برای کاربر ارسال می‌کند."""
    template_file_name = template_info.get('template_file')

    if not template_file_name:
        await (update.message or update.callback_query.message).reply_text("خطا: مسیر فایل قالب مشخص نشده است.")
        logger.error(f"Template file path missing for template {template_info.get('id', 'N/A')} for user {update.effective_user.id}")
        return

    try:
        # بارگذاری قالب از محیط Jinja2
        template = template_env.get_template(template_file_name)

        # رندر کردن قالب با داده‌های شخصی‌سازی کاربر
        # Jinja2 از دیکشنری customization_data استفاده می‌کند تا {{ key }} ها را جایگزین کند
        generated_code = template.render(customization_data)

        # ساخت یک فایل موقت برای ذخیره کد تولید شده
        # suffix='.py' باعث می‌شود فایل با پسوند .py ساخته شود
        # mode='w+' اجازه خواندن و نوشتن به ما می‌دهد
        # delete=False به این معنی است که فایل بعد از بسته شدن حذف نمی‌شود (ما خودمان آن را حذف می‌کنیم)
        with tempfile.NamedTemporaryFile(mode='w+', suffix='.py', delete=False, encoding='utf-8') as tmp_file:
            tmp_file.write(generated_code)
            tmp_file_path = tmp_file.name # مسیر فایل موقت را ذخیره می‌کنیم

        # ارسال فایل موقت برای کاربر
        with open(tmp_file_path, 'rb') as file_to_send: # باز کردن فایل در حالت باینری برای ارسال
             await (update.message or update.callback_query.message).reply_document(
                document=file_to_send,
                filename=f"{template_info.get('id', 'custom_bot')}_code_{update.effective_user.id}.py", # نام فایل پیشنهادی
                caption=(
                    f"✅ فایل کد ربات '{template_info['name']}' شما آماده است!\n\n"
                    "لطفاً این فایل را دانلود کنید.\n"
                    "داخل کد، عبارت `YOUR_BOT_TOKEN_HERE` را با توکن ربات **جدیدی** که از BotFather می‌گیرید، جایگزین کنید.\n"
                    "سپس فایل را در یک محیط پایتون (مثل PythonAnywhere یا سرور خودتان) اجرا کنید.\n"
                    "موفق باشید!"
                )
            )

        logger.info(f"Generated and sent code file {tmp_file_path} for user {update.effective_user.id}, template {template_info.get('id')}")

    except Exception as e:
        await (update.message or update.callback_query.message).reply_text("خطا در تولید فایل کد. لطفاً دوباره تلاش کنید.")
        logger.error(f"Error generating or sending code for user {update.effective_user.id}, template {template_info.get('id')}: {e}")
    finally:
        # حذف فایل موقت پس از ارسال یا در صورت بروز خطا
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
    main()