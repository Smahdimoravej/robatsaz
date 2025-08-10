import os
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    CallbackQueryHandler,
    ConversationHandler,
    MessageHandler,
    filters
)
from telegram.error import TelegramError

# پیکربندی لاگ‌گیری
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logging.getLogger("httpx").setLevel(logging.WARNING)

# خواندن توکن ربات از متغیر محیطی
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
if not TOKEN:
    logging.error("متغیر محیطی TELEGRAM_BOT_TOKEN تنظیم نشده است! ربات نمی‌تواند شروع به کار کند.")
    exit(1)

# خواندن شناسه چت ادمین از متغیر محیطی
ADMIN_CHAT_ID = os.environ.get("TELEGRAM_ADMIN_CHAT_ID")
if not ADMIN_CHAT_ID:
    logging.warning("متغیر محیطی TELEGRAM_ADMIN_CHAT_ID تنظیم نشده است! فوروارد عکس پرداخت به ادمین فعال نخواهد بود.")
else:
    logging.info(f"ADMIN_CHAT_ID با مقدار {ADMIN_CHAT_ID} تنظیم شده است.")

# --- تعریف وضعیت‌ها برای ConversationHandler ---
CHOOSING_ITEM_TYPE = 1
CHOOSING_FABRIC = 2
CHOOSING_STYLE = 3
TYPING_SIZE = 4
CHOOSING_COLOR = 5
CHOOSING_LOCATION = 6
CONFIRMING_ORDER = 7
WAITING_FOR_PAYMENT_PHOTO = 8


# --- تعریف ثابت‌های قیمت و گزینه‌ها (تغییرات اصلی اینجا اعمال می‌شود) ---

# قیمت پایه برای هر نوع لباس
ITEM_TYPE_PRICES = {
    "manto": 500000,
    "pirahan": 400000,
    "shalvar": 300000,
    "skirt": 250000,
}

# <--- ساختار جدید برای جنس پارچه و استایل (وابسته به نوع لباس) ---
# جنس پارچه برای هر نوع لباس
FABRIC_OPTIONS_BY_ITEM_TYPE = {
    "manto": {
        "linen": {"name": "لنین", "surcharge": 50000},
        "crepe": {"name": "کرپ", "surcharge": 80000},
        "rayon": {"name": "ریون", "surcharge": 30000},
    },
    "pirahan": {
        "cotton": {"name": "پنبه", "surcharge": 0},
        "silk": {"name": "ابریشم", "surcharge": 150000},
        "viscose": {"name": "ویسکوز", "surcharge": 40000},
    },
    "shalvar": {
        "denim": {"name": "جین", "surcharge": 70000},
        "gabardine": {"name": "گاباردین", "surcharge": 60000},
        "stretch": {"name": "کشی", "surcharge": 20000},
    },
    "skirt": {
        "cotton": {"name": "پنبه", "surcharge": 0},
        "chiffon": {"name": "حریر", "surcharge": 90000},
        "velvet": {"name": "مخمل", "surcharge": 120000},
    },
}

# استایل/مدل برای هر نوع لباس
STYLE_OPTIONS_BY_ITEM_TYPE = {
    "manto": {
        "long_formal": {"name": "بلند رسمی", "surcharge": 100000},
        "short_casual": {"name": "کوتاه کژوال", "surcharge": 30000},
        "sporty": {"name": "اسپرت", "surcharge": 40000},
    },
    "pirahan": {
        "evening": {"name": "شب", "surcharge": 120000},
        "daily": {"name": "روزمره", "surcharge": 20000},
        "cocktail": {"name": "کوکتل", "surcharge": 90000},
    },
    "shalvar": {
        "jeans": {"name": "جین", "surcharge": 0},
        "fabric_formal": {"name": "پارچه‌ای رسمی", "surcharge": 50000},
        "sport_track": {"name": "اسپرت (گرمکن)", "surcharge": 10000},
    },
    "skirt": {
        "pleated": {"name": "پلیسه", "surcharge": 40000},
        "pencil": {"name": "مدادی", "surcharge": 30000},
        "midi": {"name": "میدی", "surcharge": 20000},
    },
}
# --- پایان ساختار جدید ---


VALID_SIZES = ["XS", "S", "M", "L", "XL", "XXL", "36", "38", "40", "42", "44"]

AVAILABLE_COLORS = [
    ("مشکی", "black"), ("سفید", "white"), ("آبی", "blue"),
    ("قرمز", "red"), ("سبز", "green"), ("زرد", "yellow"),
    ("قهوه‌ای", "brown"), ("طوسی", "grey"), ("صورتی", "pink"),
    ("بنفش", "purple"), ("نارنجی", "orange"), ("زرشکی", "crimson")
]

PROVINCES = [
    ("آذربایجان شرقی", "azar_sh"), ("آذربایجان غربی", "azar_gh"), ("اردبیل", "ardebil"),
    ("اصفهان", "esfahan"), ("البرز", "alborz"), ("ایلام", "ilam"),
    ("بوشهر", "bushehr"), ("تهران", "tehran"), ("چهارمحال و بختیاری", "chb"),
    ("خراسان جنوبی", "khorasan_j"), ("خراسان رضوی", "khorasan_r"), ("خراسان شمالی", "khorasan_sh"),
    ("خوزستان", "khuzestan"), ("زنجان", "zanjan"), ("سمنان", "semnan"),
    ("سیستان و بلوچستان", "sb"), ("فارس", "fars"), ("قزوین", "qazvin"),
    ("قم", "qom"), ("کردستان", "kordestan"), ("کرمان", "kerman"),
    ("کرمانشاه", "kermanshah"), ("کهگیلویه و بویراحمد", "kb"), ("گلستان", "golestan"),
    ("گیلان", "gilan"), ("لرستان", "lorestan"), ("مازندران", "mazandaran"),
    ("مرکزی", "markazi"), ("هرمزگان", "hormozgan"), ("همدان", "hamedan"),
    ("یزد", "yazd")
]

PROVINCES_MAP = {id: name for name, id in PROVINCES}

DELIVERY_ESTIMATES = {
    "tehran": "۲ تا ۳ روز کاری",
    "esfahan": "۳ تا ۴ روز کاری",
    "khorasan_r": "۴ تا ۵ روز کاری",
}


# --- توابع Conversation Handler ---

async def start_conversation(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """شروع مکالمه و پرسیدن نوع لباس از کاربر."""
    user = update.effective_user
    logging.info(f"کاربر {user.first_name} مکالمه را شروع کرد.")
    await update.message.reply_text(
        f"سلام {user.first_name}! برای ثبت سفارش لباس، لطفا نوع لباس مورد نظرتون رو انتخاب کنید.\n\n"
        "هر زمان خواستید سفارش را لغو کنید، از دستور /cancel استفاده کنید."
    )

    item_type_buttons = [
        [InlineKeyboardButton("مانتو", callback_data='item_type_manto')],
        [InlineKeyboardButton("پیراهن", callback_data='item_type_pirahan')],
        [InlineKeyboardButton("شلوار", callback_data='item_type_shalvar')],
        [InlineKeyboardButton("دامن", callback_data='item_type_skirt')],
    ]
    reply_markup = InlineKeyboardMarkup(item_type_buttons)

    await update.message.reply_text(
        "لطفا نوع لباس را انتخاب کنید:",
        reply_markup=reply_markup
    )
    return CHOOSING_ITEM_TYPE


async def choose_item_type(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """هندل کردن انتخاب نوع لباس و پرسیدن جنس پارچه."""
    query = update.callback_query
    await query.answer()

    item_type_data = query.data
    item_type_id = item_type_data.replace('item_type_', '')
    chosen_item_type_name = {
        "manto": "مانتو", "pirahan": "پیراهن", "shalvar": "شلوار", "skirt": "دامن"
    }.get(item_type_id, item_type_id.replace('_', ' ').title())

    logging.info(f"کاربر نوع لباس را انتخاب کرد: {chosen_item_type_name}")

    context.user_data['chosen_item_type_id'] = item_type_id
    context.user_data['chosen_item_type_name'] = chosen_item_type_name

    # <--- ساخت دکمه‌های جنس پارچه بر اساس نوع لباس انتخاب شده (تغییر یافته) ---
    fabrics_for_item_type = FABRIC_OPTIONS_BY_ITEM_TYPE.get(item_type_id, {})
    if not fabrics_for_item_type:
        await query.edit_message_text(text="متاسفانه برای این نوع لباس، گزینه جنس پارچه تعریف نشده است. لطفا با پشتیبانی تماس بگیرید یا از /cancel استفاده کنید.")
        return ConversationHandler.END # یا به مرحله قبلی برگردید

    fabric_buttons = []
    for fabric_id, fabric_info in fabrics_for_item_type.items():
        fabric_buttons.append([InlineKeyboardButton(fabric_info["name"], callback_data=f'fabric_{fabric_id}')])
    
    reply_markup_fabrics = InlineKeyboardMarkup(fabric_buttons)

    await query.edit_message_text(
        text=f"✅ نوع لباس '{chosen_item_type_name}' انتخاب شد.\n\nحالا لطفا جنس پارچه مورد نظرتان را انتخاب کنید:",
        reply_markup=reply_markup_fabrics
    )
    return CHOOSING_FABRIC


async def choose_fabric(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """هندل کردن انتخاب جنس پارچه و پرسیدن استایل/مدل."""
    query = update.callback_query
    await query.answer()

    fabric_data = query.data
    fabric_id = fabric_data.replace('fabric_', '')
    
    chosen_item_type_id = context.user_data.get('chosen_item_type_id')
    if not chosen_item_type_id:
        logging.error("chosen_item_type_id در choose_fabric یافت نشد. وضعیت نامعتبر.")
        await query.edit_message_text(text="خطا در بازیابی اطلاعات لباس. لطفا از /start مجددا شروع کنید.")
        return ConversationHandler.END

    # بررسی معتبر بودن جنس انتخاب شده برای نوع لباس فعلی
    fabrics_for_item_type = FABRIC_OPTIONS_BY_ITEM_TYPE.get(chosen_item_type_id, {})
    fabric_info = fabrics_for_item_type.get(fabric_id)

    if not fabric_info:
        logging.warning(f"جنس پارچه نامعتبر برای {chosen_item_type_id}: {fabric_id}")
        await query.edit_message_text(text="جنس پارچه نامعتبر. لطفا دوباره انتخاب کنید.")
        return CHOOSING_FABRIC

    chosen_fabric_name = fabric_info["name"]
    logging.info(f"کاربر جنس پارچه را انتخاب کرد: {chosen_fabric_name}")

    context.user_data['chosen_fabric_id'] = fabric_id
    context.user_data['chosen_fabric_name'] = chosen_fabric_name
    context.user_data['chosen_fabric_surcharge'] = fabric_info["surcharge"] # ذخیره هزینه اضافی

    # <--- ساخت دکمه‌های استایل بر اساس نوع لباس انتخاب شده (تغییر یافته) ---
    styles_for_item_type = STYLE_OPTIONS_BY_ITEM_TYPE.get(chosen_item_type_id, {})
    if not styles_for_item_type:
        await query.edit_message_text(text="متاسفانه برای این نوع لباس، گزینه مدل/استایل تعریف نشده است. لطفا با پشتیبانی تماس بگیرید یا از /cancel استفاده کنید.")
        return ConversationHandler.END

    style_buttons = []
    for style_id, style_info in styles_for_item_type.items():
        style_buttons.append([InlineKeyboardButton(style_info["name"], callback_data=f'style_{style_id}')])
    
    reply_markup_styles = InlineKeyboardMarkup(style_buttons)

    await query.edit_message_text(
        text=f"✅ جنس پارچه '{chosen_fabric_name}' انتخاب شد.\n\nلطفا استایل/مدل لباس را انتخاب کنید:",
        reply_markup=reply_markup_styles
    )
    return CHOOSING_STYLE


async def choose_style_and_ask_size(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """هندل کردن انتخاب استایل/مدل و پرسیدن سایز."""
    query = update.callback_query
    await query.answer()

    style_data = query.data
    style_id = style_data.replace('style_', '')
    
    chosen_item_type_id = context.user_data.get('chosen_item_type_id')
    if not chosen_item_type_id:
        logging.error("chosen_item_type_id در choose_style_and_ask_size یافت نشد. وضعیت نامعتبر.")
        await query.edit_message_text(text="خطا در بازیابی اطلاعات لباس. لطفا از /start مجددا شروع کنید.")
        return ConversationHandler.END

    # بررسی معتبر بودن استایل انتخاب شده برای نوع لباس فعلی
    styles_for_item_type = STYLE_OPTIONS_BY_ITEM_TYPE.get(chosen_item_type_id, {})
    style_info = styles_for_item_type.get(style_id)

    if not style_info:
        logging.warning(f"استایل نامعتبر برای {chosen_item_type_id}: {style_id}")
        await query.edit_message_text(text="استایل نامعتبر. لطفا دوباره انتخاب کنید.")
        return CHOOSING_STYLE

    chosen_style_name = style_info["name"]
    logging.info(f"کاربر استایل/مدل را انتخاب کرد: {chosen_style_name}")

    context.user_data['chosen_style_id'] = style_id
    context.user_data['chosen_style_name'] = chosen_style_name
    context.user_data['chosen_style_surcharge'] = style_info["surcharge"] # ذخیره هزینه اضافی

    await query.edit_message_text(
        text=f"✅ استایل '{chosen_style_name}' انتخاب شد.\n\nلطفا سایز لباس را وارد کنید (مثال: M یا 40):"
    )
    return TYPING_SIZE


async def receive_size_and_ask_color_buttons(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """هندل کردن ورودی سایز و پرسیدن رنگ با دکمه."""
    size_text = update.message.text.strip().upper()

    if size_text not in VALID_SIZES:
        await update.message.reply_text(
            f"سایز وارد شده معتبر نیست. لطفا یکی از سایزهای {', '.join(VALID_SIZES)} را وارد کنید."
        )
        return TYPING_SIZE

    context.user_data['chosen_size'] = size_text
    logging.info(f"کاربر سایز را وارد کرد: {size_text}")

    color_buttons = []
    row = []
    cols = 3
    for i, (name, callback_id) in enumerate(AVAILABLE_COLORS):
        row.append(InlineKeyboardButton(name, callback_data=f"color_{callback_id}"))
        if (i + 1) % cols == 0 or (i + 1) == len(AVAILABLE_COLORS):
            color_buttons.append(row)
            row = []

    reply_markup_colors = InlineKeyboardMarkup(color_buttons)

    await update.message.reply_text(
        text=f"✅ سایز شما ثبت شد.\n\nحالا لطفا رنگ مورد نظرتان را انتخاب کنید:",
        reply_markup=reply_markup_colors
    )
    return CHOOSING_COLOR


async def choose_color_and_ask_location(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """هندل کردن انتخاب رنگ توسط کاربر و پرسیدن استان."""
    query = update.callback_query
    await query.answer()

    data = query.data
    try:
        action, color_id = data.split('_', 1)
        if action != 'color':
            logging.warning(f"عمل callback data غیرمنتظره در وضعیت CHOOSING_COLOR: {action}")
            await query.edit_message_text(text="ورودی نامعتبر. لطفا دوباره رنگ را انتخاب کنید یا /cancel کنید.")
            return CHOOSING_COLOR
        
        chosen_color_name = next((name for name, id in AVAILABLE_COLORS if id == color_id), color_id)

    except (ValueError, KeyError):
        logging.error(f"فرمت callback data نامناسب یا شناسه رنگ نامعلوم در وضعیت CHOOSING_COLOR: {data}")
        await query.edit_message_text(text="مشکلی در انتخاب رنگ پیش آمد. لطفا دوباره تلاش کنید یا /cancel کنید.")
        return CHOOSING_COLOR

    logging.info(f"کاربر رنگ را انتخاب کرد: {chosen_color_name} (شناسه: {color_id})")

    context.user_data['chosen_color_id'] = color_id
    context.user_data['chosen_color_name'] = chosen_color_name

    location_buttons = []
    row = []
    cols = 3
    for i, (name, callback_id) in enumerate(PROVINCES):
        row.append(InlineKeyboardButton(name, callback_data=f"loc_{callback_id}"))
        if (i + 1) % cols == 0 or (i + 1) == len(PROVINCES):
            location_buttons.append(row)
            row = []
    reply_markup_location = InlineKeyboardMarkup(location_buttons)

    await query.edit_message_text(
        text=f"✅ رنگ '{chosen_color_name}' ثبت شد.\n\nلطفا استان خود را از لیست زیر انتخاب کنید:",
        reply_markup=reply_markup_location
    )
    return CHOOSING_LOCATION


async def choose_location_and_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """هندل کردن انتخاب مکان و نمایش خلاصه سفارش."""
    query = update.callback_query
    await query.answer()

    data = query.data
    try:
        parts = data.split('_', 1)
        if len(parts) < 2 or parts[0] != 'loc':
            logging.warning(f"فرمت نامناسب یا عمل callback data غیرمنتظره در وضعیت CHOOSING_LOCATION: {data}")
            await query.edit_message_text(text="ورودی نامعتبر. لطفا دوباره استان را انتخاب کنید یا /cancel کنید.")
            return CHOOSING_LOCATION

        location_id = parts[1]
        chosen_province_name = PROVINCES_MAP.get(location_id, location_id)

    except (ValueError, KeyError):
        logging.error(f"فرمت callback data نامناسب یا شناسه مکان نامعلوم در وضعیت CHOOSING_LOCATION: {data}")
        await query.edit_message_text(text="مشکلی در انتخاب استان پیش آمد. لطفا دوباره تلاش کنید یا /cancel کنید.")
        return ConversationHandler.END

    logging.info(f"کاربر مکان را انتخاب کرد: {chosen_province_name} (شناسه: {location_id})")

    context.user_data['location_id'] = location_id
    context.user_data['location_name'] = chosen_province_name

    approx_delivery_time = DELIVERY_ESTIMATES.get(location_id, "۴ تا ۷ روز کاری")

    # بازیابی اطلاعات ذخیره شده برای محاسبه و نمایش
    chosen_item_type_id = context.user_data.get('chosen_item_type_id', None)
    chosen_item_type_name = context.user_data.get('chosen_item_type_name', 'نامشخص')
    
    chosen_fabric_id = context.user_data.get('chosen_fabric_id', None)
    chosen_fabric_name = context.user_data.get('chosen_fabric_name', 'نامشخص')
    chosen_fabric_surcharge = context.user_data.get('chosen_fabric_surcharge', 0) # <--- بازیابی هزینه اضافی

    chosen_style_id = context.user_data.get('chosen_style_id', None)
    chosen_style_name = context.user_data.get('chosen_style_name', 'نامشخص')
    chosen_style_surcharge = context.user_data.get('chosen_style_surcharge', 0) # <--- بازیابی هزینه اضافی

    chosen_size = context.user_data.get('chosen_size', 'نامشخص')
    chosen_color_name = context.user_data.get('chosen_color_name', 'نامشخص')

    # --- محاسبه قیمت نهایی (تابع جدید) ---
    final_price_value = 0
    price_calculation_details = "جزئیات محاسبه در دسترس نیست."

    if all([chosen_item_type_id, chosen_fabric_id, chosen_style_id]):
        final_price_value, price_calculation_details = calculate_final_price(
            chosen_item_type_id, chosen_fabric_id, chosen_style_id,
            chosen_fabric_surcharge, chosen_style_surcharge # <--- ارسال هزینه‌های اضافی به تابع محاسبه
        )
    else:
        logging.warning("شرط محاسبه قیمت برقرار نیست. مقادیر لازم: item_type, fabric, style.")
    
    final_price_formatted = f"{final_price_value:,} تومان"
    
    context.user_data['final_order_price'] = final_price_value
    context.user_data['final_order_price_formatted'] = final_price_formatted
    context.user_data['price_calculation_details'] = price_calculation_details

    order_summary_text = (
        "✨ **خلاصه سفارش شما:**\n\n"
        f"نوع لباس: **{chosen_item_type_name}**\n"
        f"جنس پارچه: **{chosen_fabric_name}**\n"
        f"مدل/استایل: **{chosen_style_name}**\n"
        f"سایز: **{chosen_size}**\n"
        f"رنگ: **{chosen_color_name}**\n"
        f"استان مقصد: **{chosen_province_name}**\n"
        f"زمان تقریبی ارسال: **{approx_delivery_time}**\n\n"
        f"**قیمت نهایی: {final_price_formatted}**\n\n"
        f"**جزئیات محاسبه قیمت:**\n{price_calculation_details}\n\n"
        "\nآیا اطلاعات فوق را تأیید می‌کنید؟"
    )
    
    confirmation_buttons = [
        [InlineKeyboardButton("✅ تأیید و ثبت سفارش", callback_data='confirm_order_yes')],
        [InlineKeyboardButton("❌ لغو سفارش", callback_data='cancel_order_process')],
    ]
    reply_markup_confirm = InlineKeyboardMarkup(confirmation_buttons)

    await query.edit_message_text(
        order_summary_text,
        reply_markup=reply_markup_confirm,
        parse_mode='Markdown'
    )
    return CONFIRMING_ORDER


# --- تابع محاسبه قیمت برای لباس (تغییر یافته) ---
def calculate_final_price(item_type_id: str, fabric_id: str, style_id: str,
                          chosen_fabric_surcharge: float, chosen_style_surcharge: float) -> tuple[float, str]:
    """
    محاسبه قیمت نهایی لباس بر اساس نوع، جنس پارچه و استایل.
    """
    calculation_details = []

    base_price = ITEM_TYPE_PRICES.get(item_type_id, 0)
    item_type_name_display = {
        "manto": "مانتو", "pirahan": "پیراهن", "shalvar": "شلوار", "skirt": "دامن"
    }.get(item_type_id, item_type_id.replace('_', ' ').title())
    calculation_details.append(f"قیمت پایه ({item_type_name_display}): {base_price:,} تومان")
    
    # استفاده از اطلاعات ذخیره شده در context.user_data
    fabric_surcharge = chosen_fabric_surcharge 
    fabric_name_display = FABRIC_OPTIONS_BY_ITEM_TYPE.get(item_type_id, {}).get(fabric_id, {}).get("name", "نامشخص")
    if fabric_surcharge > 0:
        calculation_details.append(f"هزینه پارچه {fabric_name_display}: +{fabric_surcharge:,} تومان")
    else:
        calculation_details.append(f"پارچه {fabric_name_display}: بدون هزینه اضافی")

    style_surcharge = chosen_style_surcharge
    style_name_display = STYLE_OPTIONS_BY_ITEM_TYPE.get(item_type_id, {}).get(style_id, {}).get("name", "نامشخص")
    if style_surcharge > 0:
        calculation_details.append(f"هزینه استایل {style_name_display}: +{style_surcharge:,} تومان")
    else:
        calculation_details.append(f"استایل {style_name_display}: بدون هزینه اضافی")

    final_price_value = base_price + fabric_surcharge + style_surcharge

    return float(final_price_value), "\n".join(calculation_details)


async def handle_confirmation(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    data = query.data
    logging.info(f"داده Callback در وضعیت CONFIRMING_ORDER دریافت شد: {data}")

    if data == 'confirm_order_yes':
        order_data = context.user_data.copy()
        logging.info(f"سفارش تأیید شد: {order_data}")

        payment_details_text = (
            "✅ سفارش شما با موفقیت تأیید شد! 🙏\n\n"
            "برای نهایی کردن سفارش، لطفاً مبلغ را به اطلاعات زیر واریز کرده و سپس عکس رسید پرداخت را برای ربات ارسال کنید:\n\n"
            "🏦 **اطلاعات حساب بانکی:**\n"
            "شماره کارت: `XXXXXXXXXXXXYYYY`\n"
            "شماره حساب: `ZZZZZZZZ`\n"
            "نام صاحب حساب: `نام و نام خانوادگی`\n"
            "نام بانک: `نام بانک`\n\n"
            "بعد از واریز، **عکس رسید پرداخت** را مستقیماً برای ربات ارسال کنید.\n\n"
            "هر زمان خواستید، می‌توانید با دستور /cancel سفارش را لغو کنید."
        )

        await query.edit_message_text(
            payment_details_text,
            parse_mode='Markdown'
        )
        return WAITING_FOR_PAYMENT_PHOTO

    elif data == 'cancel_order_process':
        return await cancel_conversation(update, context)


async def handle_payment_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        logging.info("تابع handle_payment_photo آغاز شد.")
        user = update.effective_user

        if not update.message or not update.message.photo:
            logging.warning(f"کاربر {user.first_name} پیامی ارسال کرد که عکس نیست یا عکس ندارد. Message ID: {update.message.message_id if update.message else 'N/A'}")
            await update.message.reply_text("لطفاً یک عکس معتبر برای رسید پرداخت ارسال کنید.")
            return WAITING_FOR_PAYMENT_PHOTO
            
        photo_file_id = update.message.photo[-1].file_id
        logging.info(f"کاربر {user.first_name} عکس پرداخت را ارسال کرد. File ID: {photo_file_id}")
        
        if ADMIN_CHAT_ID:
            try:
                await context.bot.forward_message(
                    chat_id=ADMIN_CHAT_ID,
                    from_chat_id=user.id,
                    message_id=update.message.message_id
                )
                
                final_order_price_formatted = context.user_data.get('final_order_price_formatted', 'نامشخص')
                price_calculation_details_for_admin = context.user_data.get('price_calculation_details', 'جزئیات محاسبه در دسترس نیست.')

                order_summary_for_admin = (
                    f"✅ **رسید پرداخت جدید دریافت شد!**\n"
                    f"**از کاربر:** [{user.full_name}](tg://user?id={user.id})\n"
                    f"**نوع لباس:** {context.user_data.get('chosen_item_type_name', 'نامشخص')}\n"
                    f"**جنس پارچه:** {context.user_data.get('chosen_fabric_name', 'نامشخص')}\n"
                    f"**مدل/استایل:** {context.user_data.get('chosen_style_name', 'نامشخص')}\n"
                    f"**سایز:** {context.user_data.get('chosen_size', 'نامشخص')}\n"
                    f"**رنگ:** {context.user_data.get('chosen_color_name', 'نامشخص')}\n"
                    f"**استان:** {context.user_data.get('location_name', 'نامشخص')}\n"
                    f"**قیمت نهایی:** **{final_order_price_formatted}**\n"
                    f"**جزئیات محاسبه:**\n{price_calculation_details_for_admin}\n"
                    f"**اطلاعات کامل:** `{context.user_data}`"
                )
                await context.bot.send_message(
                    chat_id=ADMIN_CHAT_ID,
                    text=order_summary_for_admin,
                    parse_mode='Markdown'
                )

                logging.info(f"عکس پرداخت از کاربر {user.id} به ادمین {ADMIN_CHAT_ID} فوروارد شد و اطلاعات سفارش ارسال گردید.")
            except TelegramError as e:
                logging.error(f"خطای تلگرام در فوروارد کردن عکس یا ارسال اطلاعات به ادمین: {e}", exc_info=True)
                await update.message.reply_text("متاسفانه مشکلی در ارسال رسید به ادمین پیش آمد. لطفا با پشتیبانی تماس بگیرید.")
            except Exception as e:
                logging.error(f"خطای ناشناخته در فوروارد کردن عکس یا ارسال اطلاعات به ادمین: {e}", exc_info=True)
                await update.message.reply_text("متاسفانه مشکلی در ارسال رسید به ادمین پیش آمد. لطفا با پشتیبانی تماس بگیرید.")
        else:
            logging.warning("ADMIN_CHAT_ID تنظیم نشده است، عکس پرداخت به ادمین فوروارد نشد.")

        await update.message.reply_text(
            "✅ عکس رسید پرداخت شما دریافت شد. سپاسگزارم! 🙏\n\n"
            "سفارش شما در حال بررسی است. در اسرع وقت با شما تماس خواهیم گرفت.\n"
            "برای ثبت سفارش جدید، از دستور /start استفاده کنید."
        )

        context.user_data.clear()
        logging.info("داده‌های کاربر پس از دریافت عکس پرداخت پاک شد.")

        return ConversationHandler.END
    except Exception as e:
        logging.critical(f"خطای بحرانی در تابع handle_payment_photo (خارج از بلاک فوروارد): {e}", exc_info=True)
        await update.message.reply_text("متاسفانه مشکلی داخلی پیش آمد. لطفا دوباره تلاش کنید یا با /cancel سفارش را لغو کنید.")
        return ConversationHandler.END


async def handle_unexpected_payment_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    logging.info(f"ورودی غیرمنتظره در وضعیت WAITING_FOR_PAYMENT_PHOTO از کاربر {update.effective_user.id}: {update.message.text if update.message else update}")
    await update.message.reply_text(
        "لطفا عکس رسید پرداخت را برای نهایی کردن سفارش ارسال کنید.\n"
        "اگر می‌خواهید سفارش را لغو کنید، از دستور /cancel استفاده کنید."
    )
    return WAITING_FOR_PAYMENT_PHOTO


async def cancel_conversation(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """لغو و پایان دادن به مکالمه."""
    user = update.effective_user
    logging.info(f"کاربر {user.first_name} مکالمه را لغو کرد.")
    if update.message:
        await update.message.reply_text(
            '❌ گفتگو لغو شد. برای شروع مجدد از دستور /start استفاده کنید.',
            reply_markup=None
        )
    elif update.callback_query:
        query = update.callback_query
        await query.answer("گفتگو لغو شد.")
        if query.message:
            await query.message.edit_text(
                '❌ گفتگو لغو شد. برای شروع مجدد از دستور /start استفاده کنید.',
                reply_markup=None
            )
        else:
            await context.bot.send_message(
                chat_id=query.from_user.id,
                text='❌ گفتگو لغو شد. برای شروع مجدد از دستور /start استفاده کنید.'
            )
    context.user_data.clear()
    logging.info("داده‌های کاربر پاک شد.")
    return ConversationHandler.END


async def handle_any_other_input_in_photo_state(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    logging.warning(f"ورودی ناشناخته در وضعیت WAITING_FOR_PAYMENT_PHOTO از کاربر {update.effective_user.id}. نوع پیام: {update.effective_message.parse_mode if update.effective_message else 'N/A'}. Content: {update.effective_message.text if update.effective_message and update.effective_message.text else update.effective_message.caption if update.effective_message and update.effective_message.caption else 'No text/caption'}")
    await update.message.reply_text(
        "لطفاً فقط عکس رسید پرداخت را ارسال کنید. اگر می‌خواهید سفارش را لغو کنید، از دستور /cancel استفاده کنید."
    )
    return WAITING_FOR_PAYMENT_PHOTO


def main() -> None:
    """شروع ربات."""
    application = Application.builder().token(TOKEN).build()

    states = {
        CHOOSING_ITEM_TYPE: [
            CallbackQueryHandler(choose_item_type, pattern='^item_type_.*$'),
        ],
        CHOOSING_FABRIC: [
            CallbackQueryHandler(choose_fabric, pattern='^fabric_.*$'),
        ],
        CHOOSING_STYLE: [
            CallbackQueryHandler(choose_style_and_ask_size, pattern='^style_.*$'),
        ],
        TYPING_SIZE: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, receive_size_and_ask_color_buttons),
        ],
        CHOOSING_COLOR: [
            CallbackQueryHandler(choose_color_and_ask_location, pattern='^color_.*$'),
        ],
        CHOOSING_LOCATION: [
            CallbackQueryHandler(choose_location_and_confirm, pattern='^loc_.*$'),
        ],
        CONFIRMING_ORDER: [
            CallbackQueryHandler(handle_confirmation, pattern='^confirm_order_yes$'),
            CallbackQueryHandler(cancel_conversation, pattern='^cancel_order_process$'),
        ],
        WAITING_FOR_PAYMENT_PHOTO: [
            MessageHandler(filters.PHOTO, handle_payment_photo),
            MessageHandler(filters.TEXT & ~filters.COMMAND, handle_unexpected_payment_input),
            MessageHandler(filters.ALL & ~filters.PHOTO & ~filters.TEXT & ~filters.COMMAND, handle_any_other_input_in_photo_state)
        ],
    }

    logging.info(f"دیکشنری وضعیت‌های تعریف شده: {states}")

    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start_conversation)],
        states=states,
        fallbacks=[
            CommandHandler("cancel", cancel_conversation),
        ],
    )
    application.add_handler(conv_handler)

    print("ربات در حال اجرا است...")
    application.run_polling(poll_interval=3)
    print("ربات متوقف شد.")


if __name__ == "__main__":
    main()