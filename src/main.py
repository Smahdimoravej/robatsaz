# main.py
# import config
from telegram import Update
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    CallbackQueryHandler,
    ConversationHandler,
    MessageHandler,
    filters,
    ContextTypes,
)
from handlers import (
    start,
    # هندلرهای فروشندگان
    seller_start_register,
    seller_get_quantity,
    seller_handle_custom_quantity,
    seller_get_price,
    seller_handle_custom_price,
    seller_get_telegram,
    seller_get_description,
    seller_ask_telegram,
    seller_ask_description,
    seller_cancel,
    SELLER_ASK_QUANTITY,
    SELLER_ASK_PRICE,
    SELLER_ASK_TELEGRAM,
    SELLER_ASK_DESCRIPTION,
    SELLER_HANDLE_CUSTOM_QUANTITY,
    SELLER_HANDLE_CUSTOM_PRICE,
    # هندلرهای خریداران
    buyer_start_register,
    buyer_get_quantity,
    buyer_handle_custom_quantity,
    buyer_get_price,
    buyer_handle_custom_price,
    buyer_get_telegram,
    buyer_get_description,
    buyer_ask_telegram,
    buyer_ask_description,
    buyer_cancel,
    # stateهای خریداران
    BUYER_ASK_QUANTITY,
    BUYER_ASK_PRICE,
    BUYER_ASK_TELEGRAM,
    BUYER_ASK_DESCRIPTION,
    BUYER_HANDLE_CUSTOM_QUANTITY,
    BUYER_HANDLE_CUSTOM_PRICE,
    # --- هندلرهای جدید برای مشاهده و ویرایش سوابق ---
    view_edit_history_callback,
    back_to_start_menu,
    delete_request_callback,
    start_edit_request,
    edit_choose_field_callback,
    edit_get_quantity,
    edit_get_price,
    edit_get_telegram,
    edit_get_description,
    ask_edit_confirmation,
    edit_confirm_callback,
    edit_cancel,
    seller_skip_telegram,
    buyer_skip_telegram,
    # --- State های جدید برای مشاهده و ویرایش سوابق ---
    VIEWING_HISTORY,
    EDIT_CHOOSE_FIELD,
    EDIT_GET_NEW_VALUE,  # این State ممکن است استفاده نشود اگر برای هر فیلد State جدا داریم
    EDIT_GET_QUANTITY,
    EDIT_GET_PRICE,
    EDIT_GET_TELEGRAM,
    EDIT_GET_DESCRIPTION,
    EDIT_CONFIRM,
)
from database import init_db
import os
import logging
import traceback

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)


# تابع مدیریت خطا
async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Log the error and send a traceback to the developer."""
    logger.error(msg="Exception while handling an update:", exc_info=context.error)
    tb_list = traceback.format_exception(
        None, context.error, context.error.__traceback__
    )
    tb_string = "".join(tb_list)
    error_message = f"An error occurred! Here's the traceback:\n{tb_string}"
    print(error_message)  # چاپ در کنسول برای دیباگ
    # در صورت نیاز، می‌توانید این پیام را به یک گروه تلگرامی یا کاربر خاص ارسال کنید
    # await context.bot.send_message(chat_id=YOUR_DEVELOPER_CHAT_ID, text=error_message)


if __name__ == "__main__":
    logging.info("🚀 ربات در حال راه‌اندازی...")
    init_db()
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    app = ApplicationBuilder().token(token).build()

    # هندلر دستور start
    app.add_handler(CommandHandler("start", start))

    # هندلر دکمه بازگشت به منوی اصلی
    app.add_handler(CallbackQueryHandler(back_to_start_menu, pattern="^start_menu$"))

    # هندلر مشاهده سوابق
    app.add_handler(
        CallbackQueryHandler(view_edit_history_callback, pattern="^view_edit_history$")
    )

    # هندلر حذف درخواست (فروش یا خرید)
    app.add_handler(
        CallbackQueryHandler(
            delete_request_callback, pattern="^delete_(seller|buyer)_\\d+$"
        )
    )

    # ConversationHandler برای مدیریت مراحل ثبت فروشنده
    seller_conversation_handler = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(
                seller_start_register, pattern="^seller_start_register$"
            ),
        ],
        states={
            SELLER_ASK_QUANTITY: [
                CallbackQueryHandler(seller_get_quantity, pattern="^quantity_\\d+$"),
                CallbackQueryHandler(seller_get_quantity, pattern="custom_quantity"),
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND, seller_handle_custom_quantity
                ),
            ],
            SELLER_HANDLE_CUSTOM_QUANTITY: [
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND, seller_handle_custom_quantity
                )
            ],
            SELLER_ASK_PRICE: [
                CallbackQueryHandler(seller_get_price, pattern="^price_\\d+$"),
                CallbackQueryHandler(seller_get_price, pattern="^custom_price$"),
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND, seller_handle_custom_price
                ),
            ],
            SELLER_HANDLE_CUSTOM_PRICE: [
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND, seller_handle_custom_price
                )
            ],
            SELLER_ASK_TELEGRAM: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, seller_get_telegram),
                CallbackQueryHandler(
                    seller_skip_telegram, pattern="^seller_skip_telegram$"
                ),  # هندلر دکمه ندارم
            ],
            SELLER_ASK_DESCRIPTION: [
                CallbackQueryHandler(
                    seller_get_description, pattern="enter_description"
                ),
                MessageHandler(filters.TEXT & ~filters.COMMAND, seller_get_description),
            ],
        },
        fallbacks=[CommandHandler("seller_cancel", seller_cancel)],
    )

    # ConversationHandler برای مدیریت مراحل ثبت خریدار
    buyer_conversation_handler = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(
                buyer_start_register, pattern="^buyer_start_register$"
            ),
        ],
        states={
            BUYER_ASK_QUANTITY: [
                CallbackQueryHandler(
                    buyer_get_quantity, pattern="^buyer_quantity_\\d+$"
                ),
                CallbackQueryHandler(
                    buyer_get_quantity, pattern="buyer_custom_quantity"
                ),
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND, buyer_handle_custom_quantity
                ),
            ],
            BUYER_HANDLE_CUSTOM_QUANTITY: [
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND, buyer_handle_custom_quantity
                )
            ],
            BUYER_ASK_PRICE: [
                CallbackQueryHandler(buyer_get_price, pattern="^buyer_price_\\d+$"),
                CallbackQueryHandler(buyer_get_price, pattern="buyer_custom_price"),
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND, buyer_handle_custom_price
                ),
            ],
            BUYER_HANDLE_CUSTOM_PRICE: [
                MessageHandler(
                    filters.TEXT & ~filters.COMMAND, buyer_handle_custom_price
                )
            ],
            BUYER_ASK_TELEGRAM: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, buyer_get_telegram),
                CallbackQueryHandler(
                    buyer_skip_telegram, pattern="^buyer_skip_telegram$"
                ),  # هندلر دکمه ندارم
            ],
            BUYER_ASK_DESCRIPTION: [
                CallbackQueryHandler(
                    buyer_get_description, pattern="buyer_enter_description"
                ),
                MessageHandler(filters.TEXT & ~filters.COMMAND, buyer_get_description),
            ],
        },
        fallbacks=[CommandHandler("buyer_cancel", buyer_cancel)],
    )

    # --- ConversationHandler برای مدیریت مراحل ویرایش سوابق ---
    edit_conversation_handler = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(
                start_edit_request, pattern="^edit_(seller|buyer)_\\d+$"
            ),
        ],
        states={
            EDIT_CHOOSE_FIELD: [
                CallbackQueryHandler(
                    edit_choose_field_callback,
                    pattern="^edit_field_(quantity|price|telegram|description)$",
                ),
                CallbackQueryHandler(
                    edit_cancel, pattern="^edit_cancel$"
                ),  # اجازه لغو از این مرحله
            ],
            EDIT_GET_QUANTITY: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, edit_get_quantity),
            ],
            EDIT_GET_PRICE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, edit_get_price),
            ],
            EDIT_GET_TELEGRAM: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, edit_get_telegram),
            ],
            EDIT_GET_DESCRIPTION: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, edit_get_description),
            ],
            EDIT_CONFIRM: [
                CallbackQueryHandler(
                    edit_confirm_callback, pattern="^edit_confirm_save$"
                ),
                CallbackQueryHandler(
                    edit_confirm_callback, pattern="^edit_another_field$"
                ),
                CallbackQueryHandler(
                    edit_confirm_callback, pattern="^edit_cancel$"
                ),  # اجازه لغو از مرحله تایید
            ],
        },
        fallbacks=[
            CommandHandler("cancel_edit", edit_cancel),  # دستور لغو جایگزین
            CallbackQueryHandler(
                edit_cancel, pattern="^edit_cancel$"
            ),  # هندلر لغو با دکمه در هر استیت
        ],
    )

    app.add_handler(seller_conversation_handler)
    app.add_handler(buyer_conversation_handler)
    app.add_handler(edit_conversation_handler)  # اضافه کردن هندلر ویرایش
    app.add_error_handler(error_handler)
    app.run_polling()
    logging.info("🛑 ربات متوقف شد.")
