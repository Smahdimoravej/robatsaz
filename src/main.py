import os
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ConversationHandler, ContextTypes


    # هندلر دستور sta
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
# CUSTOMIZING = 3 # حالت‌های بعدی برای فرآیند شخصی‌سازی

# تعریف لیست قالب‌های ربات‌های آماده شما
# اضافه شدن فیلد 'username' برای لینک ربات نمایشی
TEMPLATES = [
    {
        'id': 'faq_bot_template_v1',
        'name': 'ربات سوالات متداول ساده',
        'description': 'یک ربات ساده برای پاسخ به سوالات پرتکرار با چند دکمه آماده.',
        'username': 'fklklklkl\\_bot' # (فاصله نبایدد اشته باشه و علامت \\برای جلوگیری از مارک داون است)نام کاربری ربات نمایشی این قالب
    },
    {
        'id': 'shop_lite_template_v1',
        'name': 'ربات فروشگاهی پایه',
        'description': 'مناسب برای معرفی محصولات و دریافت سفارش ساده با منوها و دکمه‌های دسته‌بندی.',
        'username': 'mahdimor01\\_bot' # (فاصله نبایدد اشته باشه و علامت \\برای جلوگیری از مارک داون است)نام کاربری ربات نمایشی این قالب
    },
    {
        'id': 'shop_lite_template_v2',
        'name': 'ربات منوی شخصی‌سازی‌پذیر',
        'description': 'رباتی ساده با چند دکمه و پیام قابل تنظیم برای معرفی خود یا کسب‌وکار شما.',
        'username': 'Tetris222222222222222222\\_bot' #(فاصله نبایدد اشته باشه و علامت \\برای جلوگیری از مارک داون است)نام کاربری ربات نمایشی این قالب
    },
    # می‌توانید هر تعداد قالب دیگر را اینجا اضافه کنید
    # مطمئن شوید که برای هر قالب، یک ربات با نام کاربری واقعی به عنوان دمو اجرا کرده‌اید.
]

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """شروع فرآیند انتخاب قالب و نمایش لیست."""
    keyboard = [
        [
            InlineKeyboardButton(template['name'], callback_data=f"select_{template['id']}") # استفاده از پیشوند برای callback_data
        ] for template in TEMPLATES
    ]

    reply_markup = InlineKeyboardMarkup(keyboard)

    await update.message.reply_text(
        'سلام! به ربات ساز خوش آمدید.\nلطفاً یکی از قالب‌های آماده زیر را انتخاب کنید تا جزئیات آن را ببینید:',
        reply_markup=reply_markup
    )

    return CHOOSING_TEMPLATE # رفتن به حالت انتخاب قالب

async def select_template(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """هندل کردن انتخاب اولیه قالب توسط کاربر و نمایش جزئیات."""
    query = update.callback_query
    await query.answer()

    # استخراج شناسه قالب از callback_data (با حذف پیشوند "select_")
    selected_template_id = query.data.replace("select_", "")
    selected_template = next((tpl for tpl in TEMPLATES if tpl['id'] == selected_template_id), None)

    if selected_template:
        # ذخیره شناسه قالب انتخاب شده در context.user_data برای استفاده در مرحله بعدی
        context.user_data['selected_template_id'] = selected_template_id

        # ساخت دکمه‌های مرحله تایید/شروع شخصی‌سازی
        confirmation_keyboard = [
            [
                InlineKeyboardButton("شروع شخصی‌سازی این قالب", callback_data="start_customize"),
            ],
            [
                InlineKeyboardButton("انتخاب قالب دیگر", callback_data="choose_another"),
            ]
        ]
        reply_markup = InlineKeyboardMarkup(confirmation_keyboard)

        # ارسال پیام حاوی جزئیات قالب و دکمه‌های تایید
        details_text = (
            f"شما قالب '{selected_template['name']}' را انتخاب کرده‌اید.\n\n"
            f"**توضیحات:**\n{selected_template['description']}\n\n"
            f"**ربات نمایشی:**@{selected_template['username']}\n" # نمایش نام کاربری دمو
            f"لینک دمو: t.me/{selected_template['username']}\n\n" # نمایش لینک مستقیم دمو
            "آیا مایل به شخصی‌سازی این قالب هستید؟"
        )

        await query.edit_message_text(
            text=details_text,
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )

        logger.info(f"User {update.effective_user.id} viewing details for template: {selected_template_id}")

        return CONFIRMING_TEMPLATE # رفتن به حالت تایید قالب

    else:
        # اگر شناسه قالب نامعتبر بود (نباید اتفاق بیفتد اگر دکمه‌ها درست ساخته شده باشند)
        await query.edit_message_text("خطا در انتخاب قالب. لطفاً دوباره تلاش کنید.")
        logger.warning(f"Invalid template selected callback_data: {query.data} by user {update.effective_user.id}")
        return ConversationHandler.END # پایان مکالمه در صورت خطا

async def handle_confirmation(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """هندل کردن تایید کاربر برای شروع شخصی‌سازی یا انتخاب مجدد."""
    query = update.callback_query
    await query.answer()

    choice = query.data

    if choice == "start_customize":
        # کاربر تایید کرد، فرآیند شخصی‌سازی آغاز می‌شود
        selected_template_id = context.user_data.get('selected_template_id')
        if selected_template_id:
            await query.edit_message_text("بسیار عالی! فرآیند شخصی‌سازی قالب آغاز می‌شود...")
            logger.info(f"User {update.effective_user.id} starting customization for template: {selected_template_id}")

            # --- اینجا باید منطق شروع فرآیند شخصی‌سازی را بر اساس selected_template_id اضافه کنید ---
            # پاک کردن اطلاعات موقت از context.user_data
            del context.user_data['selected_template_id']

            # TODO: فرآیند گام به گام شخصی‌سازی (سوالات مربوط به متن‌ها، دکمه‌ها و...)
            # TODO: ذخیره پاسخ‌ها در پایگاه داده
            # TODO: مدیریت حالت‌های مختلف فرآیند شخصی‌سازی (مثلاً رفتن به حالت CUSTOMIZING)

            # فعلاً ConversationHandler را پایان می‌دهیم تا شما ادامه را پیاده‌سازی کنید.
            await query.message.reply_text("فرآیند شخصی‌سازی به زودی اینجا پیاده‌سازی خواهد شد. فعلاً مکالمه پایان یافت.")
            return ConversationHandler.END # یا رفتن به حالت CUSTOMIZING

        else:
            # اگر شناسه قالب در context.user_data نبود (خطا)
            await query.edit_message_text("خطا در شناسایی قالب انتخاب شده. لطفاً دوباره شروع کنید.")
            logger.error(f"selected_template_id missing from context.user_data for user {update.effective_user.id}")
            return ConversationHandler.END

    elif choice == "choose_another":
        # کاربر می‌خواهد قالب دیگری انتخاب کند
        # پاک کردن اطلاعات موقت
        if 'selected_template_id' in context.user_data:
             del context.user_data['selected_template_id']

        logger.info(f"User {update.effective_user.id} chose to select another template and re-displaying list.")

        # ایجاد مجدد دکمه‌های لیست قالب‌ها (همانند تابع start)
        keyboard = [
            [
                InlineKeyboardButton(template['name'], callback_data=f"select_{template['id']}")
            ] for template in TEMPLATES
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        # ویرایش پیام فعلی برای نمایش مجدد لیست (به جای ارسال پیام جدید)
        await query.edit_message_text(
            text='لطفاً یکی از قالب‌های آماده زیر را انتخاب کنید تا جزئیات آن را ببینید:',
            reply_markup=reply_markup
        )

        return CHOOSING_TEMPLATE # برگشت به حالت انتخاب قالب

    else:
        # انتخاب نامعتبر (نباید اتفاق بیفتد)
        await query.edit_message_text("انتخاب نامعتبر.")
        logger.warning(f"Invalid confirmation choice: {choice} by user {update.effective_user.id}")
        return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """کاربر فرآیند را با دستور /cancel لغو می‌کند."""
    # پاک کردن اطلاعات موقت در صورت وجود
    if 'selected_template_id' in context.user_data:
         del context.user_data['selected_template_id']

    await update.message.reply_text(
        'فرآیند لغو شد. برای شروع دوباره /start را بفرستید.'
    )
    logger.info(f"User {update.effective_user.id} cancelled the conversation.")
    return ConversationHandler.END

def main() -> None:
    """تابع اصلی برای راه‌اندازی ربات."""
    application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start)],

        states={
            CHOOSING_TEMPLATE: [CallbackQueryHandler(select_template, pattern='^select_')], # فقط CallbackQuery هایی که با 'select_' شروع می‌شوند را هندل می‌کند
            CONFIRMING_TEMPLATE: [CallbackQueryHandler(handle_confirmation, pattern='^start_customize|^choose_another')], # هندل کردن CallbackQuery های تایید/لغو
            # CUSTOMIZING: [...] # اینجا هندلرهای مربوط به گام‌های شخصی‌سازی اضافه می‌شوند
        },

        fallbacks=[CommandHandler("cancel", cancel)],
    )

    application.add_handler(conv_handler)

    logger.info("Bot started polling...")
    application.run_polling(poll_interval=3)

if __name__ == "__main__":
    main()