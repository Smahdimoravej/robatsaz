# handlers.txt
import config
from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import (
    ContextTypes,
    ConversationHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
)  # Add necessary imports
from database import (
    insert_seller,
    insert_buyer,
    fetch_latest_sellers,
    fetch_latest_buyers,
    find_sellers_by_quantity,
    find_buyers_by_quantity,
    find_sellers_within_buyer_price,
    find_buyers_willing_to_pay,
    # --- توابع جدید دیتابیس ---
    get_seller_requests_by_user,
    get_buyer_requests_by_user,
    delete_seller_request,
    delete_buyer_request,
    get_seller_request_by_id,
    get_buyer_request_by_id,
    update_seller_request,
    update_buyer_request,
)
import logging
import sqlite3  # ممکن است برای بررسی خطاها لازم باشد
import re  # برای الگوهای پیچیده‌تر callback_data

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

# تعریف state های قبلی
(
    SELLER_ASK_QUANTITY,
    SELLER_ASK_PRICE,
    SELLER_ASK_TELEGRAM,
    SELLER_ASK_DESCRIPTION,
    SELLER_HANDLE_CUSTOM_QUANTITY,
    SELLER_HANDLE_CUSTOM_PRICE,
) = map(str, range(6))

(
    BUYER_ASK_QUANTITY,
    BUYER_ASK_PRICE,
    BUYER_ASK_TELEGRAM,
    BUYER_ASK_DESCRIPTION,
    BUYER_HANDLE_CUSTOM_QUANTITY,
    BUYER_HANDLE_CUSTOM_PRICE,
) = map(str, range(6, 12))

# --- تعریف State های جدید برای مشاهده و ویرایش سوابق ---
(
    VIEWING_HISTORY,  # State برای نمایش لیست سوابق
    EDIT_CHOOSE_FIELD,  # State برای انتخاب فیلد جهت ویرایش
    EDIT_GET_NEW_VALUE,  # State عمومی برای دریافت مقدار جدید (می‌تواند خاص‌تر شود)
    EDIT_GET_QUANTITY,
    EDIT_GET_PRICE,
    EDIT_GET_TELEGRAM,
    EDIT_GET_DESCRIPTION,
    EDIT_CONFIRM,  # State برای تایید نهایی ویرایش
) = map(
    str, range(12, 20)
)  # ادامه شماره‌گذاری


# --- تابع start به‌روز شده ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> str | None:
    user_id = update.effective_user.id
    logging.info(f"start called by user_id: {user_id}, context: {context.user_data}")

    # بررسی وجود سوابق برای کاربر
    seller_requests = get_seller_requests_by_user(user_id)
    buyer_requests = get_buyer_requests_by_user(user_id)
    has_history = bool(seller_requests or buyer_requests)

    keyboard_buttons = [
        [
            InlineKeyboardButton(
                config.texts["seller_start_register"],
                callback_data="seller_start_register",
            )
        ],
        [
            InlineKeyboardButton(
                config.texts["buyer_start_register"],
                callback_data="buyer_start_register",
            )
        ],
    ]

    # اضافه کردن دکمه سوابق در صورت وجود
    if has_history:
        keyboard_buttons.append(
            [
                InlineKeyboardButton(
                    "📜 مشاهده/ویرایش/حذف سوابق", callback_data="view_edit_history"
                )
            ]
        )

    reply_markup = InlineKeyboardMarkup(keyboard_buttons)
    await update.message.reply_text(
        "سلام! به ربات بازارچه مرغ خوش آمدید.\n"
        "لطفاً یکی از گزینه‌های زیر را انتخاب کنید:",
        reply_markup=reply_markup,
    )
    # چون start نقطه ورود اصلی است و مکالمه‌ای را شروع نمی‌کند، None برمی‌گردانیم
    # یا اگر می‌خواهید مستقیماً وارد مکالمه‌ای شود، State مربوطه را برگردانید.
    return None


# --- هندلرهای جدید برای مشاهده، ویرایش و حذف سوابق ---


# نمایش لیست سوابق کاربر
async def view_edit_history_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> str | None:
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id
    logging.info(f"view_edit_history_callback called by user_id: {user_id}")

    seller_requests = get_seller_requests_by_user(user_id)
    buyer_requests = get_buyer_requests_by_user(user_id)

    if not seller_requests and not buyer_requests:
        await query.edit_message_text("شما هیچ سابقه ثبت شده‌ای ندارید.")
        return None  # یا ConversationHandler.END اگر در مکالمه بودید

    response_text = "📜 **سوابق ثبت شده شما:**\n\n"
    keyboard = []

    if seller_requests:
        response_text += "--- **فروش‌ها** ---\n"
        for req in seller_requests:
            req_id = req["id"]
            response_text += (
                f"🔹 **شناسه:** {req_id}\n"
                f"   تعداد: {req.get('quantity', 'N/A')}\n"
                f"   قیمت هر عدد: {req.get('price', 'N/A')} تومان\n"
                f"   تماس: {req.get('contact', 'N/A')}\n"
                f"   توضیحات: {req.get('description', 'ندارد')}\n\n"
            )
            keyboard.append(
                [
                    InlineKeyboardButton(
                        f"✏️ ویرایش فروش #{req_id}",
                        callback_data=f"edit_seller_{req_id}",
                    ),
                    InlineKeyboardButton(
                        f"❌ حذف فروش #{req_id}",
                        callback_data=f"delete_seller_{req_id}",
                    ),
                ]
            )

    if buyer_requests:
        response_text += "--- **خریدها** ---\n"
        for req in buyer_requests:
            req_id = req["id"]
            response_text += (
                f"🔸 **شناسه:** {req_id}\n"
                f"   تعداد مورد نیاز: {req.get('quantity', 'N/A')}\n"
                f"   حداکثر قیمت پیشنهادی: {req.get('price', 'N/A')} تومان\n"
                f"   تماس: {req.get('contact', 'N/A')}\n"
                f"   توضیحات: {req.get('description', 'ندارد')}\n\n"
            )
            keyboard.append(
                [
                    InlineKeyboardButton(
                        f"✏️ ویرایش خرید #{req_id}", callback_data=f"edit_buyer_{req_id}"
                    ),
                    InlineKeyboardButton(
                        f"❌ حذف خرید #{req_id}", callback_data=f"delete_buyer_{req_id}"
                    ),
                ]
            )

    # دکمه بازگشت به منوی اصلی
    keyboard.append(
        [InlineKeyboardButton("🔙 بازگشت به منوی اصلی", callback_data="start_menu")]
    )

    reply_markup = InlineKeyboardMarkup(keyboard)
    await query.edit_message_text(
        response_text, reply_markup=reply_markup, parse_mode="Markdown"
    )

    # می‌توان یک State برای ماندن در صفحه سوابق تعریف کرد یا None برگرداند
    # return VIEWING_HISTORY
    return None


# هندلر برای دکمه بازگشت به منوی اصلی از صفحه سوابق
async def back_to_start_menu(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    await query.answer()
    # کافیست پیام را ویرایش کنیم تا دکمه‌های اولیه start نمایش داده شوند
    # یا می‌توانیم تابع start را مجدداً فراخوانی کنیم (اما edit_message_text بهینه‌تر است)

    user_id = update.effective_user.id
    seller_requests = get_seller_requests_by_user(user_id)
    buyer_requests = get_buyer_requests_by_user(user_id)
    has_history = bool(seller_requests or buyer_requests)

    keyboard_buttons = [
        [
            InlineKeyboardButton(
                "ثبت به عنوان فروشنده", callback_data="seller_start_register"
            )
        ],
        [
            InlineKeyboardButton(
                "ثبت به عنوان خریدار", callback_data="buyer_start_register"
            )
        ],
    ]
    if has_history:
        keyboard_buttons.append(
            [
                InlineKeyboardButton(
                    "📜 مشاهده/ویرایش/حذف سوابق", callback_data="view_edit_history"
                )
            ]
        )

    reply_markup = InlineKeyboardMarkup(keyboard_buttons)
    await query.edit_message_text(
        "سلام! به ربات بازارچه مرغ خوش آمدید.\n"
        "لطفاً یکی از گزینه‌های زیر را انتخاب کنید:",
        reply_markup=reply_markup,
    )
    # چون به منوی اصلی برگشتیم، مکالمه‌ای در جریان نیست
    return None


# حذف یک درخواست (فروش یا خرید)
async def delete_request_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> str | None:
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id
    callback_data = query.data

    match = re.match(r"delete_(seller|buyer)_(\d+)", callback_data)
    if not match:
        await query.message.reply_text("خطای داخلی: الگوی حذف نامعتبر است.")
        return None

    req_type = match.group(1)  # 'seller' or 'buyer'
    req_id = int(match.group(2))

    logging.info(
        f"Attempting to delete {req_type} request id: {req_id} for user_id: {user_id}"
    )

    success = False
    if req_type == "seller":
        success = delete_seller_request(req_id, user_id)
    elif req_type == "buyer":
        success = delete_buyer_request(req_id, user_id)

    if success:
        await query.message.reply_text(
            f"✅ درخواست {req_type} با شناسه {req_id} با موفقیت حذف شد."
        )
        # نمایش مجدد لیست به‌روز شده سوابق
        await view_edit_history_callback(
            update, context
        )  # فراخوانی مجدد برای نمایش لیست آپدیت شده
        return None  # یا VIEWING_HISTORY
    else:
        await query.message.reply_text(
            f"❌ خطا در حذف درخواست {req_type} با شناسه {req_id}. ممکن است این درخواست متعلق به شما نباشد یا قبلاً حذف شده باشد."
        )
        return None  # یا VIEWING_HISTORY


# --- مکالمه ویرایش (Edit Conversation) ---


# نقطه ورود: کاربر دکمه "ویرایش" را می‌زند
async def start_edit_request(update: Update, context: ContextTypes.DEFAULT_TYPE) -> str:
    query = update.callback_query
    await query.answer()
    user_id = update.effective_user.id
    callback_data = query.data

    match = re.match(r"edit_(seller|buyer)_(\d+)", callback_data)
    if not match:
        await query.message.reply_text("خطای داخلی: الگوی ویرایش نامعتبر است.")
        return ConversationHandler.END

    req_type = match.group(1)
    req_id = int(match.group(2))

    logging.info(
        f"Starting edit for {req_type} request id: {req_id} for user_id: {user_id}"
    )

    # دریافت اطلاعات فعلی درخواست و بررسی مالکیت
    current_request = None
    if req_type == "seller":
        current_request = get_seller_request_by_id(req_id, user_id)
        context.user_data["edit_request_type"] = "seller"
    elif req_type == "buyer":
        current_request = get_buyer_request_by_id(req_id, user_id)
        context.user_data["edit_request_type"] = "buyer"

    if not current_request:
        await query.edit_message_text(
            "❌ خطا: درخواست مورد نظر یافت نشد یا متعلق به شما نیست."
        )
        return ConversationHandler.END

    context.user_data["edit_request_id"] = req_id
    context.user_data["current_edit_data"] = current_request  # ذخیره داده‌های فعلی
    context.user_data["new_edit_data"] = {}  # برای جمع‌آوری داده‌های جدید

    # نمایش اطلاعات فعلی و پرسیدن اینکه کدام فیلد ویرایش شود
    current_text = f"ویرایش درخواست {req_type} با شناسه {req_id}:\n"
    current_text += f" - تعداد فعلی: {current_request.get('quantity', 'N/A')}\n"
    current_text += f" - قیمت فعلی: {current_request.get('price', 'N/A')} تومان\n"
    current_text += f" - تماس فعلی: {current_request.get('contact', 'N/A')}\n"
    current_text += (
        f" - توضیحات فعلی: {current_request.get('description', 'ندارد')}\n\n"
    )
    current_text += "کدام مورد را می‌خواهید ویرایش کنید؟"

    keyboard = [
        [InlineKeyboardButton("تعداد", callback_data="edit_field_quantity")],
        [InlineKeyboardButton("قیمت", callback_data="edit_field_price")],
        [InlineKeyboardButton("شماره تماس", callback_data="edit_field_telegram")],
        [InlineKeyboardButton("توضیحات", callback_data="edit_field_description")],
        [InlineKeyboardButton("لغو ویرایش", callback_data="edit_cancel")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await query.edit_message_text(current_text, reply_markup=reply_markup)

    return EDIT_CHOOSE_FIELD


# کاربر فیلد مورد نظر برای ویرایش را انتخاب کرده است
async def edit_choose_field_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> str:
    query = update.callback_query
    await query.answer()
    chosen_field = query.data  # e.g., "edit_field_quantity"
    context.user_data["editing_field"] = chosen_field.split("_")[
        -1
    ]  # "quantity", "price", etc.

    field_name_fa = {
        "quantity": "تعداد",
        "price": "قیمت (به تومان)",
        "telegram": "شماره تماس (یا ۱ برای رد شدن)",
        "description": "توضیحات (یا 'ندارد' برای حذف)",
    }
    prompt_text = f"لطفاً مقدار جدید برای **{field_name_fa.get(context.user_data['editing_field'], 'فیلد نامشخص')}** را وارد کنید:"

    await query.edit_message_text(prompt_text, parse_mode="Markdown")

    # بر اساس فیلد انتخاب شده، به State مناسب می‌رویم
    field_to_state = {
        "quantity": EDIT_GET_QUANTITY,
        "price": EDIT_GET_PRICE,
        "telegram": EDIT_GET_TELEGRAM,
        "description": EDIT_GET_DESCRIPTION,
    }
    return field_to_state.get(
        context.user_data["editing_field"], ConversationHandler.END
    )  # بازگشت امن


# دریافت مقدار جدید برای فیلدها (مثال برای تعداد)
async def edit_get_quantity(update: Update, context: ContextTypes.DEFAULT_TYPE) -> str:
    new_value_text = update.message.text.strip()
    field = "quantity"
    editing_field_fa = "تعداد"

    if not new_value_text.isdigit() or int(new_value_text) <= 0:
        await update.message.reply_text(
            f"❌ لطفاً {editing_field_fa} را به صورت عدد صحیح مثبت وارد کنید."
        )
        return EDIT_GET_QUANTITY  # ماندن در همین State

    context.user_data["new_edit_data"][field] = int(new_value_text)
    logging.info(
        f"New value received for {field}: {new_value_text}. New data: {context.user_data['new_edit_data']}"
    )
    # پس از دریافت مقدار، می‌توانیم مستقیماً به تایید برویم یا اجازه ویرایش فیلد دیگر را بدهیم
    # فعلاً به تایید می‌رویم:
    return await ask_edit_confirmation(update, context)


# دریافت مقدار جدید برای قیمت
async def edit_get_price(update: Update, context: ContextTypes.DEFAULT_TYPE) -> str:
    new_value_text = update.message.text.strip()
    field = (
        "price"  # کلید در دیتابیس ممکن است متفاوت باشد (seller_price.., buyer_price..)
    )
    editing_field_fa = "قیمت"
    req_type = context.user_data.get("edit_request_type")

    if not new_value_text.isdigit() or int(new_value_text) <= 0:
        await update.message.reply_text(
            f"❌ لطفاً {editing_field_fa} را به صورت عدد صحیح مثبت (تومان) وارد کنید."
        )
        return EDIT_GET_PRICE

    # تعیین نام ستون صحیح بر اساس نوع درخواست
    db_field_name = (
        "seller_price_per_chicken"
        if req_type == "seller"
        else "buyer_price_per_chicken"
    )
    context.user_data["new_edit_data"][db_field_name] = int(new_value_text)
    logging.info(
        f"New value received for {db_field_name}: {new_value_text}. New data: {context.user_data['new_edit_data']}"
    )

    return await ask_edit_confirmation(update, context)


# دریافت مقدار جدید برای شماره تماس
async def edit_get_telegram(update: Update, context: ContextTypes.DEFAULT_TYPE) -> str:
    new_value_text = update.message.text.strip()
    field = "telegram_id"
    editing_field_fa = "شماره تماس"

    if new_value_text == "1":
        context.user_data["new_edit_data"][field] = "ندارد"
    elif (
        not new_value_text.startswith("09")
        or len(new_value_text) != 11
        or not new_value_text.isdigit()
    ):
        await update.message.reply_text(
            "❌ شماره موبایل نامعتبر است. باید با 09 شروع شده و 11 رقم باشد یا عدد 1 را ارسال کنید."
        )
        return EDIT_GET_TELEGRAM
    else:
        context.user_data["new_edit_data"][field] = new_value_text

    logging.info(
        f"New value received for {field}: {context.user_data['new_edit_data'][field]}. New data: {context.user_data['new_edit_data']}"
    )
    return await ask_edit_confirmation(update, context)


# دریافت مقدار جدید برای توضیحات
async def edit_get_description(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> str:
    new_value_text = update.message.text.strip()
    field = "description"
    editing_field_fa = "توضیحات"

    if not new_value_text:  # اگر کاربر متن خالی ارسال کرد
        await update.message.reply_text(
            f"❌ لطفاً {editing_field_fa} را وارد کنید یا بنویسید 'ندارد'."
        )
        return EDIT_GET_DESCRIPTION

    context.user_data["new_edit_data"][field] = new_value_text
    logging.info(
        f"New value received for {field}: {new_value_text}. New data: {context.user_data['new_edit_data']}"
    )
    return await ask_edit_confirmation(update, context)


# نمایش پیام تایید نهایی ویرایش
async def ask_edit_confirmation(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> str:
    current_data = context.user_data.get("current_edit_data", {})
    new_data = context.user_data.get("new_edit_data", {})
    req_type = context.user_data.get("edit_request_type")
    req_id = context.user_data.get("edit_request_id")

    confirm_text = (
        f"لطفاً تغییرات زیر را برای درخواست {req_type} با شناسه {req_id} تایید کنید:\n\n"
    )

    # مقایسه و نمایش تغییرات
    quantity_key = "quantity" if req_type == "seller" else "interested_quantity"
    price_key = (
        "seller_price_per_chicken"
        if req_type == "seller"
        else "buyer_price_per_chicken"
    )
    contact_key = "telegram_id"
    desc_key = "description"

    # نام فیلدها در داده‌های current_edit_data که از توابع get_*_by_id می‌آیند
    current_quantity_key = "quantity"
    current_price_key = "price"
    current_contact_key = "contact"
    current_desc_key = "description"

    if quantity_key in new_data and new_data[quantity_key] != current_data.get(
        current_quantity_key
    ):
        confirm_text += f"تعداد: {current_data.get(current_quantity_key)} ⬅️ {new_data[quantity_key]}\n"
    else:
        confirm_text += (
            f"تعداد: {current_data.get(current_quantity_key)} (بدون تغییر)\n"
        )

    if price_key in new_data and new_data[price_key] != current_data.get(
        current_price_key
    ):
        confirm_text += (
            f"قیمت: {current_data.get(current_price_key)} ⬅️ {new_data[price_key]}\n"
        )
    else:
        confirm_text += f"قیمت: {current_data.get(current_price_key)} (بدون تغییر)\n"

    if contact_key in new_data and new_data[contact_key] != current_data.get(
        current_contact_key
    ):
        confirm_text += (
            f"تماس: {current_data.get(current_contact_key)} ⬅️ {new_data[contact_key]}\n"
        )
    else:
        confirm_text += f"تماس: {current_data.get(current_contact_key)} (بدون تغییر)\n"

    if desc_key in new_data and new_data[desc_key] != current_data.get(
        current_desc_key
    ):
        confirm_text += f"توضیحات: {current_data.get(current_desc_key, 'ندارد')} ⬅️ {new_data[desc_key]}\n"
    else:
        confirm_text += (
            f"توضیحات: {current_data.get(current_desc_key, 'ندارد')} (بدون تغییر)\n"
        )

    keyboard = [
        [
            InlineKeyboardButton(
                "✅ تایید و ذخیره تغییرات", callback_data="edit_confirm_save"
            )
        ],
        [
            InlineKeyboardButton(
                "✏️ ویرایش فیلد دیگر", callback_data="edit_another_field"
            )
        ],  # اجازه ویرایش فیلد دیگر
        [InlineKeyboardButton("❌ لغو کامل ویرایش", callback_data="edit_cancel")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    # پیام قبلی را ویرایش می‌کنیم یا پیام جدید می‌فرستیم
    if update.message:  # اگر آخرین ورودی پیام بود
        await update.message.reply_text(confirm_text, reply_markup=reply_markup)
    elif update.callback_query:  # اگر آخرین ورودی دکمه بود
        await update.callback_query.edit_message_text(
            confirm_text, reply_markup=reply_markup
        )

    return EDIT_CONFIRM


# مدیریت دکمه‌های صفحه تایید (ذخیره، ویرایش مجدد، لغو)
async def edit_confirm_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> str | int:
    query = update.callback_query
    await query.answer()
    action = query.data  # "edit_confirm_save", "edit_another_field", "edit_cancel"

    if action == "edit_confirm_save":
        user_id = update.effective_user.id
        req_id = context.user_data.get("edit_request_id")
        req_type = context.user_data.get("edit_request_type")
        new_data = context.user_data.get("new_edit_data", {})

        if not req_id or not req_type or not new_data:
            await query.edit_message_text(
                "❌ خطای داخلی: اطلاعات ویرایش یافت نشد. لطفاً دوباره تلاش کنید."
            )
            # پاک کردن داده‌های احتمالی ناقص
            context.user_data.pop("edit_request_id", None)
            context.user_data.pop("edit_request_type", None)
            context.user_data.pop("current_edit_data", None)
            context.user_data.pop("new_edit_data", None)
            context.user_data.pop("editing_field", None)
            return ConversationHandler.END

        success = False
        if req_type == "seller":
            success = update_seller_request(req_id, user_id, new_data)
        elif req_type == "buyer":
            # نیاز به مپ کردن کلیدها به نام ستون‌های جدول buyers
            buyer_update_data = {}
            if "quantity" in new_data:
                buyer_update_data["interested_quantity"] = new_data["quantity"]
            if "seller_price_per_chicken" in new_data:
                buyer_update_data["buyer_price_per_chicken"] = new_data[
                    "seller_price_per_chicken"
                ]  # قیمت
            if "telegram_id" in new_data:
                buyer_update_data["telegram_id"] = new_data["telegram_id"]
            if "description" in new_data:
                buyer_update_data["description"] = new_data["description"]
            success = update_buyer_request(req_id, user_id, buyer_update_data)

        if success:
            await query.edit_message_text(
                f"✅ درخواست {req_type} با شناسه {req_id} با موفقیت به‌روزرسانی شد."
            )
        else:
            await query.edit_message_text(
                "❌ خطا در ذخیره تغییرات. لطفاً دوباره تلاش کنید."
            )

        # پاک کردن داده‌های ویرایش از context
        context.user_data.pop("edit_request_id", None)
        context.user_data.pop("edit_request_type", None)
        context.user_data.pop("current_edit_data", None)
        context.user_data.pop("new_edit_data", None)
        context.user_data.pop("editing_field", None)
        return ConversationHandler.END

    elif action == "edit_another_field":
        # برگرداندن کاربر به مرحله انتخاب فیلد
        current_request = context.user_data.get("current_edit_data", {})
        req_type = context.user_data.get("edit_request_type")
        req_id = context.user_data.get("edit_request_id")

        # نمایش مجدد اطلاعات (با در نظر گرفتن تغییرات قبلی در new_edit_data)
        # این بخش کمی پیچیده است، ساده‌تر است که فقط به انتخاب فیلد برگردیم
        current_text = f"ویرایش درخواست {req_type} با شناسه {req_id}:\n"
        # (می‌توانید اطلاعات به‌روز شده را نمایش دهید)
        current_text += "\nکدام مورد دیگر را می‌خواهید ویرایش کنید؟"

        keyboard = [
            [InlineKeyboardButton("تعداد", callback_data="edit_field_quantity")],
            [InlineKeyboardButton("قیمت", callback_data="edit_field_price")],
            [InlineKeyboardButton("شماره تماس", callback_data="edit_field_telegram")],
            [InlineKeyboardButton("توضیحات", callback_data="edit_field_description")],
            [InlineKeyboardButton("لغو ویرایش", callback_data="edit_cancel")],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(current_text, reply_markup=reply_markup)
        return EDIT_CHOOSE_FIELD  # برگشت به state انتخاب فیلد

    elif action == "edit_cancel":
        return await edit_cancel(update, context)  # فراخوانی تابع لغو

    else:
        # حالت نامعتبر
        return ConversationHandler.END


# لغو فرآیند ویرایش
async def edit_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    logging.info(f"Edit cancelled by user: {update.effective_user.id}")
    # پاک کردن داده‌های ویرایش از context
    context.user_data.pop("edit_request_id", None)
    context.user_data.pop("edit_request_type", None)
    context.user_data.pop("current_edit_data", None)
    context.user_data.pop("new_edit_data", None)
    context.user_data.pop("editing_field", None)

    message_text = "عملیات ویرایش لغو شد."
    if update.callback_query:
        await update.callback_query.answer()
        try:
            # تلاش برای ویرایش پیام قبلی برای جلوگیری از پیام جدید
            await update.callback_query.edit_message_text(message_text)
        except Exception:  # اگر ویرایش ممکن نبود (مثلاً پیام خیلی قدیمی است)
            if update.effective_message:
                await update.effective_message.reply_text(message_text)
            elif update.effective_chat:
                await context.bot.send_message(
                    chat_id=update.effective_chat.id, text=message_text
                )

    elif update.message:
        await update.message.reply_text(message_text)

    return ConversationHandler.END


# --- به‌روزرسانی توابع ذخیره‌سازی نهایی برای ارسال user_id ---
async def seller_start_register(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> str:
    logging.info(
        f"seller_start_register called with update: {update} and context: {context.user_data}"
    )
    query = update.callback_query
    await query.answer()
    keyboard = [
        [
            InlineKeyboardButton(str(i), callback_data=f"quantity_{i}")
            for i in range(1, 6)
        ],
        [InlineKeyboardButton("سایر موارد", callback_data="custom_quantity")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await query.edit_message_text(
        "تعداد مرغ‌های خود را برای فروش انتخاب کنید:", reply_markup=reply_markup
    )
    return SELLER_ASK_QUANTITY  # بازگرداندن state اولیه برای فروشندگان


# دریافت تعداد از دکمه
async def seller_get_quantity(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> str:
    logger.info(
        f"seller_get_quantity called with update: {update} and context: {context.user_data}"
    )
    query = update.callback_query
    await query.answer()
    logger.info(
        f"Callback data received in seller_get_quantity: {query.data}"
    )  # لاگ اطلاعات دکمه
    if query.data == "custom_quantity":
        await query.edit_message_text("لطفاً تعداد مورد نظر خود را وارد کنید:")
        return SELLER_HANDLE_CUSTOM_QUANTITY
    quantity_str = query.data.split("_")[1]
    if quantity_str.isdigit():
        quantity = int(quantity_str)
        context.user_data["quantity"] = quantity
        logger.info(
            f"Quantity selected: {quantity}, context.user_data: {context.user_data}"
        )  # لاگ تعداد ذخیره شده
        keyboard = [
            [
                InlineKeyboardButton(str(i * 10000), callback_data=f"price_{i * 10000}")
                for i in range(5, 11)
            ],
            [InlineKeyboardButton("سایر موارد", callback_data="custom_price")],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            f"تعداد انتخاب شده: {quantity}\nقیمت هر مرغ را انتخاب کنید (به تومان):",
            reply_markup=reply_markup,
        )
        return SELLER_ASK_PRICE
    else:
        logger.warning(
            f"Invalid quantity data received: {query.data}"
        )  # لاگ داده نامعتبر
        await query.edit_message_text(
            "❌ مقدار وارد شده نامعتبر است. لطفاً دوباره تلاش کنید."
        )
        return SELLER_ASK_QUANTITY


# دریافت تعداد به صورت متن
async def seller_handle_custom_quantity(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> str:
    text = update.message.text.strip()
    if not text.isdigit():
        await update.message.reply_text("❌ لطفاً فقط عدد وارد کنید.")
        return SELLER_HANDLE_CUSTOM_QUANTITY
    context.user_data["quantity"] = int(text)
    keyboard = [
        [
            InlineKeyboardButton(str(i * 10000), callback_data=f"price_{i * 10000}")
            for i in range(5, 11)
        ],
        [InlineKeyboardButton("سایر موارد", callback_data="custom_price")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        f"تعداد وارد شده: {text}\nقیمت هر مرغ را انتخاب کنید (به تومان):",
        reply_markup=reply_markup,
    )
    return SELLER_ASK_PRICE


# دریافت قیمت از دکمه
async def seller_get_price(update: Update, context: ContextTypes.DEFAULT_TYPE) -> str:
    logger.info(
        f"seller_get_price called with update: {update} and context: {context.user_data}"
    )
    query = update.callback_query
    await query.answer()
    logger.info(
        f"Callback data received in seller_get_price: {query.data}"
    )  # لاگ اطلاعات دکمه

    if query.data == "custom_price":
        if update.message:
            await update.message.reply_text("لطفاً قیمت مورد نظر خود را وارد کنید:")
        elif update.callback_query:
            await update.callback_query.message.reply_text(
                "لطفاً قیمت مورد نظر خود را وارد کنید:"
            )
        return SELLER_HANDLE_CUSTOM_PRICE
    price_str = query.data.split("_")[1]
    if price_str.isdigit():
        price = int(price_str)
        context.user_data["seller_price_per_chicken"] = price  # دقت کنید به نام کلید
        logger.info(
            f"Price selected: {price}, context.user_data: {context.user_data}"
        )  # لاگ قیمت ذخیره شده
        keyboard = [
            [InlineKeyboardButton("ندارم", callback_data="seller_skip_telegram")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            f"تعداد انتخاب شده: {price} تومان\nشماره تماس خود را وارد کنید و در غیر این این صورت عدد 1 را ارسال کنید:  یا برای رد شدن دکمه زیر را بزنید",
            reply_markup=reply_markup,
        )
        return SELLER_ASK_TELEGRAM
    else:
        logger.warning(f"Invalid price data received: {query.data}")
        await query.edit_message_text(
            "❌ مقدار وارد شده نامعتبر است.\nلطفاً دوباره تلاش کنید."
        )
        return SELLER_ASK_PRICE


# دریافت قیمت به صورت متن
async def seller_handle_custom_price(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> str:
    logging.info(
        f"seller_handle_custom_price called with update: {update} and context: {context.user_data}"
    )
    text = update.message.text.strip()
    if not text.isdigit() or int(text) <= 0:
        await update.message.reply_text("❌ لطفاً قیمت را فقط با عدد وارد کنید.")
        return SELLER_HANDLE_CUSTOM_PRICE
    context.user_data["seller_price_per_chicken"] = int(text)

    keyboard = [[InlineKeyboardButton("ندارم", callback_data="seller_skip_telegram")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        f"قیمت وارد شده: {text} تومان\nشماره تماس خود را وارد کنید و در غیر این این صورت عدد 1 را ارسال کنید:  یا برای رد شدن دکمه زیر را بزنید",
        reply_markup=reply_markup,
    )
    return SELLER_ASK_TELEGRAM


# درخواست آیدی تلگرام به صورت متن
async def seller_ask_telegram(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> str:
    logger.info(
        f"seller_ask_telegram called with update: {update} and context: {context.user_data}"
    )
    keyboard = [[InlineKeyboardButton("ندارم", callback_data="seller_skip_telegram")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        "لطفاً شماره تماس خود را وارد کنید و در غیر این این صورت عدد 1 را ارسال کنید: یا برای رد شدن دکمه زیر را بزنید",
        reply_markup=reply_markup,
    )
    return SELLER_ASK_TELEGRAM


# دریافت آیدی تلگرام
async def seller_get_telegram(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> str:
    logger.info(
        f"seller_get_telegram called with update: {update} and context: {context.user_data}"
    )
    if update.message:
        telegram_id = update.message.text.strip()
        if telegram_id == "ندارد":
            context.user_data["telegram_id"] = "ندارد"
            await update.message.reply_text(
                "توضیحات اضافی را وارد کنید:",
                reply_markup=InlineKeyboardMarkup(
                    [
                        [
                            InlineKeyboardButton(
                                "توضیحاتی ندارم", callback_data="enter_description"
                            )
                        ]
                    ]
                ),
            )
            return SELLER_ASK_DESCRIPTION
        elif (
            not telegram_id.startswith("09") or len(telegram_id) != 11
        ):  # اعتبارسنجی شماره
            await update.message.reply_text(
                "❌ شماره موبایل باید با 09 شروع شده و 11 رقم باشد.\nلطفاً دوباره وارد کنید:"
            )
            return SELLER_ASK_TELEGRAM
        context.user_data["telegram_id"] = telegram_id
        logger.info(
            f"Telegram ID entered: {telegram_id}, context.user_data: {context.user_data}"
        )  # لاگ آیدی تلگرام
        await update.message.reply_text(
            "توضیحات اضافی را وارد کنید:",
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "توضیحاتی ندارم", callback_data="enter_description"
                        )
                    ]
                ]
            ),
        )
        return SELLER_ASK_DESCRIPTION


# هندلر جداگانه برای دکمه "ندارم" فروشنده
async def seller_skip_telegram(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> str:
    await update.callback_query.answer()
    context.user_data["telegram_id"] = "ندارد"
    await update.callback_query.message.edit_text(
        "توضیحات اضافی را وارد کنید:",
        reply_markup=InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        "توضیحاتی ندارم", callback_data="enter_description"
                    )
                ]
            ]
        ),
    )
    return SELLER_ASK_DESCRIPTION


# درخواست توضیحات به صورت متن
async def seller_ask_description(update: Update, context: ContextTypes.DEFAULT_TYPE):
    logging.info(
        f"seller_ask_description called with update: {update} and context: {context.user_data}"
    )
    await update.message.reply_text("توضیحات اضافی را بنویسید (اختیاری):")
    return SELLER_ASK_DESCRIPTION


# دریافت توضیحات و ذخیره اطلاعات فروشنده (به‌روز شده)
async def seller_get_description(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Gets description from the user and saves the seller data."""
    # --- اضافه کردن لاگ‌ها برای اشکال‌زدایی ---
    logger.info(
        f"seller_get_description called. update type: {'message' if update.message else ('callback_query' if update.callback_query else 'other')}"
    )
    description_text = "ندارد"  # مقدار پیش‌فرض

    if update.callback_query:
        await update.callback_query.answer()
        callback_data = update.callback_query.data
        logger.info(f"seller_get_description received callback data: {callback_data}")
        if callback_data == "enter_description":  # Button 'توضیحاتی ندارم'
            description_text = "ندارد"  # Confirm default description
        # Note: If other callback queries could lead here, handle them. Current flow implies only 'enter_description'.

    elif update.message and update.message.text:
        description_text = update.message.text
        logger.info(f"seller_get_description received message text: {description_text}")
        # No need to set reply_func here, will use update.message.reply_text later

    context.user_data["description"] = description_text  # ذخیره توضیحات در context
    # --- پایان اضافه کردن لاگ‌ها ---

    seller_data = {
        "quantity": context.user_data.get("quantity"),
        "seller_price_per_chicken": context.user_data.get("seller_price_per_chicken"),
        "telegram_id": context.user_data.get("telegram_id"),
        "description": description_text,
    }

    # Get user_id from update
    user_id = update.effective_user.id
    logger.info(
        f"💾 تابع insert_seller فراخوانی شد برای user_id: {user_id} با داده‌ها: {seller_data}"
    )

    # Insert data into the database
    success = insert_seller(user_id, seller_data)  # پاس کردن user_id
    logger.info(
        f"💾 تلاش برای ذخیره داده‌های فروشنده user_id={user_id}: {seller_data}. Success: {success}"
    )

    if success:
        # --- Send Confirmation Message ---
        confirmation_text = "✅ درخواست فروش شما با موفقیت ثبت شد."
        if update.callback_query:
            # Edit the message that contained the keyboard
            await update.effective_message.edit_text(confirmation_text)
        elif update.message:
            # Reply to the user's text message
            await update.message.reply_text(confirmation_text)
        # --- End Send Confirmation Message ---

        # اینجا می‌توانید منطق پیدا کردن خریداران مرتبط و نمایش آن‌ها را اضافه کنید
        # مثال: جستجوی خریدارانی که تعداد مشابه می‌خواهند یا قیمت بالاتری پیشنهاد می‌دهند
        seller_quantity = seller_data.get("quantity")
        seller_price = seller_data.get("seller_price_per_chicken")

        logger.info(
            f"🔍 پیشنهاد خریدار برای: تعداد={seller_quantity}, قیمت={seller_price}"
        )

        # فرض کنید توابع زیر در database.py وجود دارند و لیست خریداران مرتبط را برمی‌گردانند
        # خریدارانی که تعداد مشابه می‌خواهند یا قیمت بالاتری حاضرند بپردازند
        matching_buyers_by_quantity = find_buyers_by_quantity(
            seller_quantity, tolerance=2
        )  # پیاده‌سازی این تابع لازم است
        matching_buyers_by_price = find_buyers_willing_to_pay(
            seller_price
        )  # پیاده‌سازی این تابع لازم است

        suggestions = []
        if matching_buyers_by_quantity:
            suggestions.append(("تعداد نزدیک", matching_buyers_by_quantity))
        if matching_buyers_by_price:
            suggestions.append(("قیمت مناسب یا بالاتر", matching_buyers_by_price))

        if suggestions:
            suggestion_message = (
                "📢 خریداران مرتبط با درخواست شما:\n"  # اضافه کردن خط جدید برای خوانایی
            )

            for category, buyer_list in suggestions:
                suggestion_message += f"<b>{category}:</b>\n"  # استفاده از تگ <b>
                for buyer in buyer_list:
                    # اطمینان حاصل کنید که نام ستون‌ها در تاپل/دیکشنری صحیح است
                    # فرض می‌کنیم توابع find_* تاپل برمی‌گردانند: (interested_quantity, buyer_price_per_chicken, telegram_id)
                    # اگر توابع دیکشنری برمی‌گردانند، دسترسی متفاوت خواهد بود
                    # Log the seller tuple before accessing elements
                    logger.info(
                        f"Processing buyer tuple: {buyer}"
                    )  # اصلاح لاگ برای خریدار
                    try:
                        # توضیحات به جداسازی (unpacking) اضافه شد
                        quantity, price, contact, description = buyer
                        # توضیحات به متن پیام اضافه شد
                        suggestion_message += f"تعداد مورد نیاز: {quantity}, حداکثر قیمت: {price} تومان, تماس: {contact}, توضیحات: {description}\n"
                    except ValueError as e:
                        logger.error(f"❌ Error unpacking buyer tuple {buyer}: {e}")
                        suggestion_message += f"خطا در نمایش اطلاعات خریدار\n"

                suggestion_message += "\n"  # خط جدید بین دسته‌بندی‌ها

            try:
                # Send suggestions as a NEW message, not editing the previous one
                # This should be sent regardless of whether the trigger was a message or callback
                await context.bot.send_message(
                    chat_id=update.effective_chat.id,
                    text=suggestion_message,
                    parse_mode="HTML",  # استفاده از HTML برای bold
                )
            except Exception as e:
                logger.error(f"❌ خطا در ارسال پیام پیشنهادات خریدار: {e}")

        else:
            # Send 'no suggestions' as a NEW message
            await context.bot.send_message(
                chat_id=update.effective_chat.id,
                text="در حال حاضر خریدار مرتبطی با درخواست شما وجود ندارد.",
            )

    else:
        # Handle insertion failure
        error_message = "❌ خطایی در ثبت درخواست فروش رخ داد.\nلطفاً دوباره تلاش کنید یا با ادمین تماس بگیرید."
        if update.callback_query:
            await update.effective_message.edit_text(error_message)
        elif update.message:
            await update.message.reply_text(error_message)

    # پاک کردن داده‌های کاربر بعد از اتمام گفتگو
    context.user_data.clear()
    return ConversationHandler.END


async def seller_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Cancels the seller registration conversation."""
    logger.info("Seller registration canceled.")
    await update.message.reply_text("عملیات ثبت فروشنده لغو شد.")
    context.user_data.clear()  # پاک کردن داده‌های احتمالی
    return ConversationHandler.END


async def buyer_start_register(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> str:
    logging.info(
        f"buyer_start_register called with update: {update} and context: {context.user_data}"
    )
    if update.message:
        await update.message.reply_text(
            "برای شروع ثبت نام خریدار، لطفاً روی دکمه زیر کلیک کنید.",
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "شروع ثبت خریدار", callback_data="buyer_start_register"
                        )
                    ]
                ]
            ),
        )
        return None  # یا ConversationHandler.END
    query = update.callback_query
    await query.answer()
    keyboard = [
        [
            InlineKeyboardButton(str(i), callback_data=f"buyer_quantity_{i}")
            for i in range(1, 6)
        ],
        [InlineKeyboardButton("سایر موارد", callback_data="buyer_custom_quantity")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await query.edit_message_text(
        "چه تعداد مرغ برای خرید مد نظر دارید؟", reply_markup=reply_markup
    )
    return BUYER_ASK_QUANTITY  # بازگرداندن state اولیه برای خریداران


# دریافت تعداد مورد نظر خریدار از دکمه
async def buyer_get_quantity(update: Update, context: ContextTypes.DEFAULT_TYPE) -> str:
    logging.info(
        f"buyer_get_quantity called with update: {update} and context: {context.user_data}"
    )
    query = update.callback_query
    await query.answer()
    if query.data == "buyer_custom_quantity":
        await query.edit_message_text("لطفاً تعداد مورد نظر خود را وارد کنید:")
        return BUYER_HANDLE_CUSTOM_QUANTITY
    quantity_str = query.data.split("_")[2]
    if quantity_str.isdigit():
        quantity = int(quantity_str)
        context.user_data["interested_quantity"] = quantity
        logger.info(
            f"Quantity selected: {quantity}, context.user_data: {context.user_data}"
        )  # لاگ تعداد ذخیره شده
        keyboard = [
            [
                InlineKeyboardButton(
                    str(i * 10000), callback_data=f"buyer_price_{i * 10000}"
                )
                for i in range(5, 11)
            ],
            [InlineKeyboardButton("سایر موارد", callback_data="buyer_custom_price")],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            f"تعداد مورد نظر: {quantity}\nحداکثر قیمتی که برای هر مرغ در نظر دارید را انتخاب کنید (به تومان):",
            reply_markup=reply_markup,
        )
        return BUYER_ASK_PRICE
    else:
        logger.warning(
            f"Invalid quantity data received: {query.data}"
        )  # لاگ داده نامعتبر
        await query.edit_message_text(
            "❌ مقدار وارد شده نامعتبر است. لطفاً دوباره تلاش کنید."
        )
        return BUYER_ASK_QUANTITY


# دریافت تعداد مورد نظر خریدار به صورت متن
async def buyer_handle_custom_quantity(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> str:
    logging.info(
        f"get_quantity called with update: {update} and context: {context.user_data}"
    )
    text = update.message.text.strip()
    if not text.isdigit():
        await update.message.reply_text("❌ لطفاً فقط عدد وارد کنید.")
        return BUYER_HANDLE_CUSTOM_QUANTITY
    context.user_data["interested_quantity"] = int(text)
    keyboard = [
        [
            InlineKeyboardButton(
                str(i * 10000), callback_data=f"buyer_price_{i * 10000}"
            )
            for i in range(5, 11)
        ],
        [InlineKeyboardButton("سایر موارد", callback_data="buyer_custom_price")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        f"تعداد وارد شده: {text}\nحداکثر قیمتی که برای هر مرغ در نظر دارید را انتخاب کنید (به تومان):",
        reply_markup=reply_markup,
    )
    return BUYER_ASK_PRICE


# دریافت حداکثر قیمت خریدار از دکمه
async def buyer_get_price(update: Update, context: ContextTypes.DEFAULT_TYPE) -> str:
    logging.info(
        f"buyer_get_price called with update: {update} and context: {context.user_data}"
    )
    query = update.callback_query
    await query.answer()
    logger.info(
        f"Callback data received in buyer_get_price: {query.data}"
    )  # لاگ اطلاعات دکمه
    if query.data == "buyer_custom_price":
        await query.edit_message_text("لطفاً حداکثر قیمت مورد نظر خود را وارد کنید:")
        return BUYER_HANDLE_CUSTOM_PRICE
    price = int(query.data.split("_")[2])
    context.user_data["buyer_price_per_chicken"] = price
    keyboard = [[InlineKeyboardButton("ندارم", callback_data="buyer_skip_telegram")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await query.edit_message_text(
        f"حداکثر قیمت انتخاب شده: {price} تومان\nشماره تماس خود را وارد کنید و در غیر این این صورت عدد 1 را ارسال کنید:  یا برای رد شدن دکمه زیر را بزنید",
        reply_markup=reply_markup,
    )
    return BUYER_ASK_TELEGRAM


# دریافت حداکثر قیمت خریدار به صورت متن
async def buyer_handle_custom_price(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> str:
    logging.info(
        f"get_quantity called with update: {update} and context: {context.user_data}"
    )
    text = update.message.text.strip()
    if not text.isdigit() or int(text) <= 0:
        await update.message.reply_text("❌ لطفاً قیمت را فقط با عدد وارد کنید.")
        return BUYER_HANDLE_CUSTOM_PRICE
    context.user_data["buyer_price_per_chicken"] = int(text)
    keyboard = [[InlineKeyboardButton("ندارم", callback_data="buyer_skip_telegram")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        f"قیمت وارد شده: {text} تومان\nشماره تماس خود را وارد کنید و در غیر این این صورت عدد 1 را ارسال کنید:  یا برای رد شدن دکمه زیر را بزنید",
        reply_markup=reply_markup,
    )
    return BUYER_ASK_TELEGRAM


# درخواست آیدی تلگرام خریدار به صورت متن
async def buyer_ask_telegram(update: Update, context: ContextTypes.DEFAULT_TYPE) -> str:
    logging.info(
        f"buyer_ask_telegram called with update: {update} and context: {context.user_data}"
    )
    keyboard = [[InlineKeyboardButton("ندارم", callback_data="buyer_skip_telegram")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        "لطفاً شماره تماس خود را وارد کنید (مثال: 09123456789) یا برای رد شدن از این مرحله دکمه زیر را بزنید:",
        reply_markup=reply_markup,
    )
    return BUYER_ASK_TELEGRAM


# دریافت آیدی تلگرام خریدار
async def buyer_get_telegram(update: Update, context: ContextTypes.DEFAULT_TYPE) -> str:
    logging.info(
        f"buyer_get_telegram called with update: {update} and context: {context.user_data}"
    )
    if update.message:
        telegram_id = update.message.text.strip()
        if telegram_id == "ندارد":
            context.user_data["telegram_id"] = "ندارد"
            await update.message.reply_text(
                "توضیحات اضافی را وارد کنید (اختیاری):",
                reply_markup=InlineKeyboardMarkup(
                    [
                        [
                            InlineKeyboardButton(
                                "توضیحاتی ندارم",
                                callback_data="buyer_enter_description",
                            )
                        ]
                    ]
                ),
            )
            return BUYER_ASK_DESCRIPTION
        elif (
            not telegram_id.startswith("09") or len(telegram_id) != 11
        ):  # اعتبارسنجی شماره و تعداد ارقام
            await update.message.reply_text(
                "❌ شماره موبایل باید با 09 شروع شده و 11 رقم باشد.\nلطفاً دوباره وارد کنید:"
            )
            return BUYER_ASK_TELEGRAM
        context.user_data["telegram_id"] = telegram_id
        await update.message.reply_text(
            "توضیحات اضافی را وارد کنید (اختیاری):",
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "توضیحاتی ندارم", callback_data="buyer_enter_description"
                        )
                    ]
                ]
            ),
        )
        return BUYER_ASK_DESCRIPTION


# هندلر جداگانه برای دکمه "ندارم" خریدار
async def buyer_skip_telegram(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> str:
    await update.callback_query.answer()
    context.user_data["telegram_id"] = "ندارد"
    await update.callback_query.message.edit_text(
        "توضیحات اضافی را وارد کنید (اختیاری):",
        reply_markup=InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        "توضیحاتی ندارم", callback_data="buyer_enter_description"
                    )
                ]
            ]
        ),
    )
    return BUYER_ASK_DESCRIPTION


# درخواست توضیحات خریدار به صورت متن
async def buyer_ask_description(update: Update, context: ContextTypes.DEFAULT_TYPE):
    logging.info(
        f"buyer_ask_description called with update: {update} and context: {context.user_data}"
    )
    if update.message:
        await update.message.reply_text("توضیحات اضافی را بنویسید:")
    elif update.callback_query:
        await update.callback_query.message.reply_text("توضیحات اضافی را بنویسید:")
    return BUYER_ASK_DESCRIPTION


# دریافت توضیحات و ذخیره اطلاعات خریدار (به‌روز شده)
async def buyer_get_description(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    """Gets buyer description and saves the buyer data."""
    # --- اضافه کردن لاگ‌ها برای اشکال‌زدایی ---
    logger.info(
        f"buyer_get_description called. update type: {'message' if update.message else ('callback_query' if update.callback_query else 'other')}"
    )
    description_text = "ندارد"  # مقدار پیش‌فرض در صورت عدم ورود توضیحات

    if update.callback_query:
        await update.callback_query.answer()
        callback_data = update.callback_query.data
        logger.info(f"buyer_get_description received callback data: {callback_data}")
        if callback_data == "buyer_enter_description":  # Button 'توضیحاتی ندارم'
            description_text = "ندارد"  # Confirm default description
        # Note: If other callback queries could lead here, handle them. Current flow implies only 'buyer_enter_description'.

    elif update.message and update.message.text:
        description_text = update.message.text
        logger.info(f"buyer_get_description received message text: {description_text}")
        # No need to set reply_func here, will use update.message.reply_text later

    # --- پایان اضافه کردن لاگ‌ها ---

    context.user_data["description"] = description_text  # ذخیره توضیحات در context

    buyer_data = {
        "interested_quantity": context.user_data.get("interested_quantity"),
        "buyer_price_per_chicken": context.user_data.get("buyer_price_per_chicken"),
        "telegram_id": context.user_data.get("buyer_telegram_id"),
        "description": description_text,  # این همان توضیحات است
    }

    # Get user_id from update
    user_id = update.effective_user.id
    logger.info(
        f"💾 تابع insert_buyer فراخوانی شد برای user_id: {user_id} با داده‌ها: {buyer_data}"
    )

    # Insert data into the database
    success = insert_buyer(user_id, buyer_data)  # Call insert_buyer with user_id
    logger.info(
        f"💾 تلاش برای ذخیره اطلاعات خریدار user_id={user_id}: {buyer_data}. Success: {success}"
    )

    if success:
        # --- Send Confirmation Message ---
        confirmation_text = "✅ درخواست خرید شما با موفقیت ثبت شد."
        if update.callback_query:
            # Edit the message that contained the keyboard
            await update.effective_message.edit_text(confirmation_text)
        elif update.message:
            # Reply to the user's text message
            await update.message.reply_text(confirmation_text)
        # --- End Send Confirmation Message ---

        # --- Suggestion Logic (remains largely the same) ---
        logger.info(f"Buyer data for suggestion search: {buyer_data}")
        buyer_quantity = buyer_data.get("interested_quantity")
        buyer_price_per_chicken = buyer_data.get("buyer_price_per_chicken")
        logger.info(
            f"Searching for sellers with quantity: {buyer_quantity}, price: {buyer_price_per_chicken}"
        )

        suggestions = []

        # Find matching sellers based on quantity
        if buyer_quantity:
            matching_sellers_by_quantity = find_sellers_by_quantity(
                buyer_quantity, tolerance=2
            )

            logger.info(
                f"Matching sellers by quantity ({buyer_quantity}): {matching_sellers_by_quantity}"
            )

            if matching_sellers_by_quantity:
                suggestions.append(("تعداد نزدیک", matching_sellers_by_quantity))

        # Find matching sellers based on price
        if buyer_price_per_chicken:
            matching_sellers_by_price = find_sellers_within_buyer_price(
                buyer_price_per_chicken
            )

            logger.info(
                f"Matching sellers by price (max {buyer_price_per_chicken}): {matching_sellers_by_price}"
            )

            if matching_sellers_by_price:
                suggestions.append(("قیمت مناسب", matching_sellers_by_price))

        logger.info(f"Final suggestions list: {suggestions}")

        if suggestions:
            suggestion_message = "📢 فروشندگان مرتبط با درخواست شما:\n"  # اضافه کردن خط جدید برای خوانایی

            for category, seller_list in suggestions:
                suggestion_message += f"<b>{category}:</b>\n"  # استفاده از تگ <b>
                for seller in seller_list:
                    # اطمینان حاصل کنید که نام ستون‌ها صحیح است
                    # فرض می‌کنیم توابع find_* تاپل برمی‌گردانند: (quantity, price, telegram_id)
                    # اگر توابع دیکشنری برمی‌گردانند، دسترسی متفاوت خواهد بود
                    # Log the seller tuple before accessing elements
                    logger.info(f"Processing seller tuple: {seller}")
                    try:
                        # توضیحات به جداسازی (unpacking) اضافه شد
                        quantity, price, contact, description = seller
                        # توضیحات به متن پیام اضافه شد
                        suggestion_message += f"تعداد: {quantity}, قیمت هر مرغ: {price} تومان, تماس: {contact}, توضیحات: {description}\n"
                    except ValueError as e:
                        logger.error(f"❌ Error unpacking seller tuple {seller}: {e}")
                        suggestion_message += f"خطا در نمایش اطلاعات فروشنده\n"

                suggestion_message += "\n"  # خط جدید بین دسته‌بندی‌ها

            try:
                # Send suggestions as a NEW message, not editing the previous one
                # This should be sent regardless of whether the trigger was a message or callback
                await context.bot.send_message(
                    chat_id=update.effective_chat.id,
                    text=suggestion_message,
                    parse_mode="HTML",  # استفاده از HTML برای bold
                )
            except Exception as e:
                logger.error(f"❌ خطا در ارسال پیام پیشنهادات: {e}")

        else:
            # Send 'no suggestions' as a NEW message
            await context.bot.send_message(
                chat_id=update.effective_chat.id,
                text="در حال حاضر فروشنده مرتبطی با درخواست شما وجود ندارد.",
            )
        # --- End Suggestion Logic ---

    else:
        # Handle insertion failure
        error_message = "❌ خطایی در ثبت درخواست خرید رخ داد.\nلطفاً دوباره تلاش کنید یا با ادمین تماس بگیرید."
        if update.callback_query:
            await update.effective_message.edit_text(error_message)
        elif update.message:
            await update.message.reply_text(error_message)

    context.user_data.clear()
    return ConversationHandler.END


async def buyer_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("عملیات ثبت خریدار لغو شد.")
    context.user_data.clear()  # پاک کردن داده‌های احتمالی
    return ConversationHandler.END
