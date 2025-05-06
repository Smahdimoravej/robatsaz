import os
import logging
import re
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update, InputMediaPhoto
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    filters,
    CallbackContext,
    CallbackQueryHandler,
    ConversationHandler,
)

# تنظیمات لاگین
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO
)
logger = logging.getLogger(__name__)

# خواندن متغیرهای محیطی
token = os.getenv("TELEGRAM_BOT_TOKEN")
INSTAGRAM_LINK = 'https://www.instagram.com/mahdimor01'
CHANNEL_ID = '-1002684364014'
# *** اصلاح شده: خواندن چندین شناسه کاربری ادمین از متغیر محیطی ***
# اصلاح نام متغیر محیطی به ADMIN_USER_ID (singular) و حذف اولیه سازی hardcode شده
ADMIN_USER_IDS_STR = os.getenv('ADMIN_USER_ID') # اصلاح نام متغیر
ADMIN_USER_IDS = [] # <-- اصلاح: لیست خالی شروع می‌شود

if ADMIN_USER_IDS_STR:
    # جدا کردن شناسه‌ها با کاما و حذف فاصله‌های اضافی
    id_strings = [id_str.strip() for id_str in ADMIN_USER_IDS_STR.split(',') if id_str.strip()]
    
    # تلاش برای تبدیل هر شناسه به عدد صحیح و اضافه کردن به لیست
    for id_str in id_strings:
        try:
            admin_id = int(id_str)
            ADMIN_USER_IDS.append(admin_id) # اضافه کردن عدد صحیح به لیست
        except ValueError:
            logger.warning(f"Admin User ID in environment variable is not a valid integer: '{id_str}' will be ignored.")

if ADMIN_USER_IDS:
    logger.info(f"Admin User IDs configured: {ADMIN_USER_IDS}")
else:
    # اگر هیچ شناسه معتبری پیدا نشد
    logger.warning("No valid ADMIN_USER_ID(s) configured from environment variable.")

# بررسی شناسه ادمین (اگر توکن موجود بود)
# اگر ADMIN_USER_ID تنظیم نشده یا عدد معتبری نیست، ربات با محدودیت ادمین فعال نخواهد شد
# بررسی توکن
if not token:
    logger.error("Error: Bot token (TELEGRAM_BOT_TOKEN) not found in environment variables. Bot will not start.")
    # exit(1) # در Production بهتر است این خط فعال شود
    # اگر توکن نباشد، از main خارج می‌شویم

# بررسی شناسه ادمین‌ها (اگر توکن موجود بود و قرار است محدودیت اعمال شود)
# اگر لیست ADMIN_USER_IDS خالی باشد، یعنی هیچ ادمین معتبری تنظیم نشده است
# اگر ربات قرار است فقط برای ادمین کار کند، باید حداقل یک شناسه ادمین معتبر تنظیم شود.
if token and not ADMIN_USER_IDS:
     logger.error("No valid ADMIN_USER_ID(s) configured. Admin-only mode requires at least one valid ADMIN_USER_ID. Bot will not enforce admin restriction.")
     # می‌توانید تصمیم بگیرید که ربات در این حالت اصلا اجرا نشود:
     # return # اگر می‌خواهید ربات بدون ادمین آیدی معتبر اجرا نشود
     # یا با هشدار اجرا شود و به کسی اجازه ندهد (چون لیست ادمین خالیست) - این کد همین کار را می‌کند

# بررسی متغیرهای ضروری دیگر
if not CHANNEL_ID:
     logger.warning("Warning: CHANNEL_ID is not set or hardcoded value is empty.")
if not INSTAGRAM_LINK:
     logger.warning("Warning: INSTAGRAM_LINK is not set or hardcoded value is empty.")


# تعریف حالت‌های مکالمه
# INSTA_POST به تعریف حالت‌ها اضافه شد
ADDRESS, PRICE, SIZE, USAGE_TYPE, PHOTOS, INSTA_POST, ADDITIONAL_DETAILS = range(7)
# تابع کمکی برای بررسی اینکه کاربر ادمین است یا خیر
def is_admin(user_id):
    # اگر لیست ADMIN_USER_IDS خالی باشد، یعنی محدودیت ادمین فعال نیست و False برمی‌گرداند
    # یا اگر شناسه کاربر در لیست ادمین‌ها باشد (حالا لیست فقط شامل عدد صحیح است)
    return user_id in ADMIN_USER_IDS # اصلاح: فقط چک می‌کنیم شناسه در لیست ادمین‌های عددی هست یا نه
# تابع برای شروع ربات با دکمه شیشه‌ای (async) - اضافه شدن بررسی ادمین
async def start(update: Update, context: CallbackContext):
    # *** جدید: بررسی دسترسی ادمین با تابع کمکی ***
    # اگر شناسه کاربر ادمین نباشد
    if not is_admin(update.effective_user.id):
        logger.warning(f"Unauthorized /start attempt by user {update.effective_user.id}")
        await update.message.reply_text("شما اجازه دسترسی به این ربات را ندارید.")
        return # پردازش را متوقف می‌کنیم

    # ادامه اجرای تابع start برای ادمین
    keyboard = [
        [InlineKeyboardButton("ثبت مشخصات ملک", callback_data='start_property_submission')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text('سلام! برای ثبت مشخصات ملک، روی دکمه زیر کلیک کنید:', reply_markup=reply_markup)

# تابع ورودی مکالمه - وقتی دکمه "ثبت مشخصات ملک" کلیک می‌شود (async) - اضافه شدن بررسی ادمین
async def start_property_submission(update: Update, context: CallbackContext):
    # *** جدید: بررسی دسترسی ادمین با تابع کمکی ***
    # این بررسی در Entry Point مکالمه ضروری است
    if not is_admin(update.effective_user.id):
        logger.warning(f"Unauthorized start_property_submission attempt by user {update.effective_user.id}")
        query = update.callback_query
        await query.answer("شما اجازه دسترسی به این ربات را ندارید.", show_alert=True) # نمایش پیغام در قالب هشدار
        return ConversationHandler.END # جلوگیری از شروع مکالمه برای کاربر غیرمجاز

    # ادامه اجرای تابع start_property_submission برای ادمین
    query = update.callback_query
    await query.answer()

    await query.edit_message_text("لطفاً آدرس ملک را وارد کنید:")

    context.user_data['property_details'] = {}
    context.user_data['property_details']['photo_ids'] = [] # اطمینان از اولیه بودن لیست عکس

    logger.info(f"Started property submission for user {update.effective_user.id}")

    return ADDRESS # رفتن به حالت دریافت آدرس

# توابع دیگر مکالمه نیازی به بررسی صریح ادمین در ابتدای خودشان ندارند چون ورود به مکالمه محافظت شده است.

# تابع دریافت آدرس و پرسیدن قیمت (async) - با ولیدیشن خالی نبودن
async def get_address(update: Update, context: CallbackContext):
    address = update.message.text.strip()
    if not address:
        await update.message.reply_text("خطا: آدرس نمی‌تواند خالی باشد. لطفاً آدرس ملک را وارد کنید:")
        return ADDRESS

    context.user_data['property_details']['address'] = address
    logger.info(f"Received address: {address} for user {update.effective_user.id}")

    await update.message.reply_text("آدرس ثبت شد. لطفاً قیمت ملک را (به تومان) وارد کنید:")

    return PRICE # رفتن به حالت دریافت قیمت

# تابع دریافت قیمت و پرسیدن متراژ (async) - با ولیدیشن عدد کامل
async def get_price(update: Update, context: CallbackContext):
    price_text = update.message.text.strip()

    try:
        price_value = float(price_text)

        if price_value < 0:
             await update.message.reply_text("خطا: قیمت نمی‌تواند منفی باشد. لطفاً قیمت صحیح را وارد کنید:")
             return PRICE

        context.user_data['property_details']['price'] = price_text # ذخیره به صورت متن اصلی
        logger.info(f"Received valid price: {price_text} for user {update.effective_user.id}")

        await update.message.reply_text("قیمت ثبت شد. لطفاً متراژ ملک را (به متر مربع) وارد کنید:")

        return SIZE # رفتن به حالت دریافت متراژ

    except ValueError:
        logger.info(f"Received invalid price: {price_text} from user {update.effective_user.id}")
        await update.message.reply_text("خطا: لطفاً قیمت را فقط به صورت عدد وارد کنید:")

        return PRICE

# تابع دریافت متراژ و پرسیدن نوع کاربری با دکمه‌ها (async) - تغییر در ولیدیشن و اضافه شدن دکمه‌ها
async def get_size(update: Update, context: CallbackContext):
    size_text = update.message.text.strip()

    if re.search(r'\d', size_text):
        if not size_text:
             await update.message.reply_text("خطا: متراژ نمی‌تواند خالی باشد. لطفاً متراژ ملک را وارد کنید:")
             return SIZE

        context.user_data['property_details']['size'] = size_text # ذخیره متن کامل
        logger.info(f"Received valid size (contains digit): {size_text} for user {update.effective_user.id}")

        # تعریف دکمه‌های شیشه‌ای برای انتخاب نوع کاربری
        keyboard = [
            [InlineKeyboardButton("مسکونی", callback_data='مسکونی'),
             InlineKeyboardButton("تجاری", callback_data='تجاری'),
             InlineKeyboardButton("اداری", callback_data='اداری'),
             InlineKeyboardButton("غیره", callback_data='غیره')],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await update.message.reply_text(
            "متراژ ثبت شد. لطفاً نوع کاربری ملک را انتخاب کنید:",
            reply_markup=reply_markup
        )

        # بازگرداندن STATE USAGE_TYPE برای انتظار Callback Query نوع کاربری
        return USAGE_TYPE

    else:
        logger.info(f"Received invalid size (no digit): {size_text} from user {update.effective_user.id}")
        await update.message.reply_text("خطا: لطفاً متراژ را به همراه حداقل یک عدد وارد کنید (مثلا 120 متر).")

        return SIZE

# تابع دریافت Callback Query برای نوع کاربری و پرسیدن عکس‌ها (async) - اصلاح بازگشتی
async def get_usage_type(update: Update, context: CallbackContext):
    query = update.callback_query
    await query.answer()

    usage_type = query.data
    context.user_data['property_details']['usage_type'] = usage_type
    logger.info(f"Received usage type via button: {usage_type} for user {update.effective_user.id}")

    await query.edit_message_text(f"نوع کاربری ثبت شد: {usage_type}\n\nحالا لطفاً عکس‌های ملک را ارسال کنید.")

    # تعریف دکمه پایان مرحله ارسال عکس
    keyboard = [
        [InlineKeyboardButton("پایان ارسال عکس", callback_data='finish_photos')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    # ارسال پیام درخواست عکس با دکمه پایان
    await context.bot.send_message(
        chat_id=update.effective_chat.id,
        text="لطفاً عکس‌های ملک را ارسال کنید.",
        reply_markup=reply_markup
    )

    # *** اینجا به حالت PHOTOS می‌رویم ***
    return PHOTOS

# تابع مدیریت ورودی متنی در حالت انتظار برای Callback نوع کاربری (async) - بدون تغییر
async def invalid_usage_type_text(update: Update, context: CallbackContext):
    logger.info(f"Received text in USAGE_TYPE state from user {update.effective_user.id}")
    await update.message.reply_text("لطفاً نوع کاربری ملک را با استفاده از دکمه‌های زیر انتخاب کنید:")
    return USAGE_TYPE


# تابع دریافت هر عکس در حالت PHOTOS (async) - بدون تغییر
async def receive_photo(update: Update, context: CallbackContext):
    if 'property_details' not in context.user_data or 'photo_ids' not in context.user_data['property_details']:
        logger.warning("Initializing missing 'property_details' or 'photo_ids' in receive_photo for user %s", update.effective_user.id)
        if 'property_details' not in context.user_data:
             context.user_data['property_details'] = {}
        if 'photo_ids' not in context.user_data['property_details']:
             context.user_data['property_details']['photo_ids'] = []

    photo_file_id = update.message.photo[-1].file_id
    context.user_data['property_details']['photo_ids'].append(photo_file_id)
    logger.info(f"Received photo with file_id: {photo_file_id} for user {update.effective_user.id}")

    return PHOTOS

# تابع مدیریت ورودی نامعتبر (غیر عکس و غیر دستور) در حالت PHOTOS (async) - بدون تغییر
async def invalid_photo_input(update: Update, context: CallbackContext):
    logger.info(f"Received non-photo/non-command in PHOTOS state from user {update.effective_user.id}")
    await update.message.reply_text("لطفاً فقط عکس ارسال کنید یا برای اتمام روی دکمه 'پایان ارسال عکس' کلیک کنید.")
    return PHOTOS


# تابع پایان دادن به مرحله عکس‌ها و پرسیدن لینک اینستاگرام (async) - اصلاح برای رفتن به INSTA_POST
async def finish_photos(update: Update, context: CallbackContext):
    if update.callback_query:
        query = update.callback_query
        await query.answer()
        reply_func = query.message.reply_text
    else:
         reply_func = update.message.reply_text

    photo_count = len(context.user_data['property_details'].get('photo_ids', []))
    logger.info(f"Finished receiving photos. Total received: {photo_count} for user {update.effective_user.id}")

    if photo_count == 0:
        await reply_func("عکسی دریافت نشد.") # پیام مربوط به عدم دریافت عکس

    # پرسیدن لینک اینستاگرام و رفتن به حالت INSTA_POST
    await reply_func("مرحله ارسال عکس‌ها تمام شد. لطفاً لینک پست اینستاگرام مربوط به این ملک را وارد کنید:")

    # *** اصلاح اینجا: باید به حالت INSTA_POST برویم ***
    return INSTA_POST

# تابع دریافت لینک اینستاگرام و پرسیدن توضیحات تکمیلی (async) - تابع جدید برای حالت INSTA_POST
async def get_insta_post(update: Update, context: CallbackContext):
    insta_post_link = update.message.text.strip()
    # می‌توانید اینجا ولیدیشن روی لینک اینستاگرام هم اضافه کنید (مثلا regex برای فرمت لینک)

    context.user_data['property_details']['insta_post'] = insta_post_link
    logger.info(f"Received insta post link: {insta_post_link} for user {update.effective_user.id}")

    # پرسیدن توضیحات تکمیلی و رفتن به حالت ADDITIONAL_DETAILS
    await update.message.reply_text("لینک پست اینستاگرام ثبت شد. اگر توضیحات تکمیلی دارید وارد کنید، در غیر این صورت روی /skip بزنید:")

    # *** اصلاح اینجا: باید به حالت ADDITIONAL_DETAILS برویم ***
    return ADDITIONAL_DETAILS

# تابع دریافت توضیحات تکمیلی و ارسال نهایی یا نادیده گرفتن (async) - با ولیدیشن خالی نبودن
async def get_additional_details(update: Update, context: CallbackContext):
    additional_details = update.message.text.strip()
    # توضیحات تکمیلی می‌تواند خالی باشد

    context.user_data['property_details']['additional_details'] = additional_details
    logger.info(f"Received additional details for user {update.effective_user.id}")

    await send_final_property_message(context)

    await update.message.reply_text("مشخصات ملک با موفقیت دریافت و برای ادمین ارسال شد.")

    return ConversationHandler.END

# تابعی برای نادیده گرفتن توضیحات تکمیلی و ارسال نهایی (async) - بدون تغییر
async def skip_additional_details(update: Update, context: CallbackContext):
     context.user_data['property_details']['additional_details'] = "ندارد"
     logger.info(f"Skipped additional details for user {update.effective_user.id}")

     await send_final_property_message(context)

     await update.message.reply_text("مشخصات ملک بدون توضیحات تکمیلی دریافت و برای ادمین ارسال شد.")

     return ConversationHandler.END


# تابعی برای ساخت و ارسال پیام نهایی به کانال (async) - اضافه شدن ارجاع به insta_post
async def send_final_property_message(context: CallbackContext):
    details = context.user_data.get('property_details', {})
    photo_ids = details.get('photo_ids', [])
    photo_count = len(photo_ids)

    # ساخت متن پیام نهایی - اضافه شدن خط مربوط به insta_post
    final_message_text = (
        "✨ ثبت ملک جدید ✨\n\n"
        f"🔑 **آدرس:** {details.get('address', 'نامشخص')}\n"
        f"💰 **قیمت:** {details.get('price', 'نامشخص')} تومان\n"
        f"📐 **متراژ:** {details.get('size', 'نامشخص')} متر مربع\n"
        f"🏢 **نوع کاربری:** {details.get('usage_type', 'نامشخص')}\n"
        f"📸 **تعداد عکس‌های ارسالی:** {photo_count} عدد\n"
        # خط مربوط به insta_post اضافه شد
        f"🔗 **لینک پست اینستاگرام:** {details.get('insta_post','نامشخص')}\n"
        f"📝 **توضیحات تکمیلی:** {details.get('additional_details', 'ندارد')}\n\n"
        f"برای اطلاعات بیشتر با ادمین تماس بگیرید: {INSTAGRAM_LINK or 'لینک ادمین تنظیم نشده است.'}"
    )

    # ارسال پیام به کانال (متن و سپس عکس‌ها)
    if CHANNEL_ID:
        try:
            await context.bot.send_message(
                chat_id=CHANNEL_ID,
                text=final_message_text,
                parse_mode='Markdown'
            )
            logger.info(f"Property details text sent to channel {CHANNEL_ID}")

            if photo_ids:
                try:
                    if len(photo_ids) > 1:
                        media_group = [InputMediaPhoto(media=file_id) for file_id in photo_ids]
                        await context.bot.send_media_group(chat_id=CHANNEL_ID, media=media_group)
                        logger.info(f"Photo album ({len(photo_ids)} photos) sent to channel {CHANNEL_ID}")
                    else:
                        await context.bot.send_photo(chat_id=CHANNEL_ID, photo=photo_ids[0])
                        logger.info(f"Single photo sent to channel {CHANNEL_ID}")
                except Exception as e:
                    logger.error(f"Failed to send photos to channel {CHANNEL_ID}: {e}")

        except Exception as e:
             logger.error(f"Failed to send property details text to channel {CHANNEL_ID}: {e}")

    else:
        logger.warning("CHANNEL_ID is not set. Cannot send property details or photos to channel.")

    # پاک کردن اطلاعات کاربر بعد از اتمام مکالمه
    context.user_data.pop('property_details', None)
    logger.info(f"Cleaned up user data after conversation.")


# تابع برای کنسل کردن مکالمه (async) - بدون تغییر
async def cancel(update: Update, context: CallbackContext):
    user = update.effective_user
    logger.info("User %s canceled the conversation.", user.first_name)

    context.user_data.pop('property_details', None)

    await update.message.reply_text(
        'عملیات ثبت ملک لغو شد.',
        # reply_markup=ReplyKeyboardRemove()
    )

    return ConversationHandler.END


# تنظیمات اصلی ربات
def main():
    if not token:
         logger.error("Bot cannot start because TELEGRAM_BOT_TOKEN is not set.")
         return
    # *** جدید: بررسی لیست شناسه‌های ادمین ***
    # این بررسی حالا بعد از تلاش برای پر کردن ADMIN_USER_IDS از محیط انجام می‌شود
    # اگر لیست ADMIN_USER_IDS خالی باشد (یعنی هیچ ادمین معتبری تنظیم نشده)، ربات با محدودیت ادمین فعال نخواهد شد
    if not ADMIN_USER_IDS: # <-- اصلاح: اینجا خالی بودن لیست را چک می‌کند
         logger.error("No valid ADMIN_USER_ID(s) configured. Admin-only mode requires at least one valid ADMIN_USER_ID. Bot will not enforce admin restriction.")
         # اگر می‌خواهید ربات در این حالت اجرا نشود، خط زیر را فعال کنید:
         # exit(1)
         # یا با هشدار اجرا شود و به کسی اجازه ندهد (چون لیست ادمین خالیست و تابع is_admin False برمی‌گرداند) - این کد همین کار را می‌کند

    application = Application.builder().token(token).build()

    application.add_handler(CommandHandler("start", start))

    usage_type_callback_pattern = '^(مسکونی|تجاری|اداری|غیره)$'

    conv_handler = ConversationHandler(
        entry_points=[CallbackQueryHandler(start_property_submission, pattern='^start_property_submission$')],

        states={
            ADDRESS: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_address)],
            PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_price)],
            SIZE: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_size)], # get_size به USAGE_TYPE می‌رود

            USAGE_TYPE: [ # انتظار Callback Query نوع کاربری
                CallbackQueryHandler(get_usage_type, pattern=usage_type_callback_pattern), # get_usage_type Callback Query را مدیریت می‌کند و به PHOTOS می‌رود
                MessageHandler(filters.TEXT & ~filters.COMMAND, invalid_usage_type_text), # ورودی متنی نامعتبر در این حالت
            ],

            PHOTOS: [ # انتظار عکس‌ها یا دکمه پایان عکس
                MessageHandler(filters.PHOTO, receive_photo),
                CallbackQueryHandler(finish_photos, pattern='^finish_photos$'), # finish_photos Callback Query پایان عکس را مدیریت می‌کند و به INSTA_POST می‌رود
                CommandHandler('done_photos', finish_photos),
                MessageHandler(filters.TEXT & ~filters.COMMAND, invalid_photo_input),
            ],

            INSTA_POST: [ # انتظار لینک اینستاگرام
                MessageHandler(filters.TEXT & ~filters.COMMAND, get_insta_post), # get_insta_post لینک را مدیریت می‌کند و به ADDITIONAL_DETAILS می‌رود
                # می‌توانید Handler جداگانه برای ورودی نامعتبر (غیر متنی) اضافه کنید
            ],

            ADDITIONAL_DETAILS: [ # انتظار توضیحات تکمیلی
                MessageHandler(filters.TEXT & ~filters.COMMAND, get_additional_details),
                CommandHandler('skip', skip_additional_details)
            ],
        },

        fallbacks=[CommandHandler('cancel', cancel)],
    )

    application.add_handler(conv_handler)

    logger.info("Bot started polling...")
    application.run_polling(poll_interval=3)


if __name__ == '__main__':
    main()