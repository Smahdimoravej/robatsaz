# database.py

import sqlite3
import os
import logging

# مسیر دیتابیس را ثابت نگه می‌داریم
DB_PATH = os.environ.get('DB_PATH', os.path.join(os.path.dirname(__file__), "market.db"))
logger = logging.getLogger(__name__)


def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    try:
        # --- ابتدا جداول را در صورت عدم وجود ایجاد می‌کنیم ---
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS sellers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER, -- اضافه شد
                quantity INTEGER,
                telegram_id TEXT, -- این شماره تماس وارد شده توسط کاربر است
                seller_price_per_chicken REAL,
                description TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP -- برای مرتب‌سازی بهتر
            )
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS buyers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER, -- اضافه شد
                interested_quantity INTEGER,
                telegram_id TEXT, -- این شماره تماس وارد شده توسط کاربر است
                buyer_price_per_chicken REAL,
                description TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP -- برای مرتب‌سازی بهتر
            )
            """
        )
        logging.info("✅ جداول پایگاه داده (در صورت لزوم) ایجاد شدند.")

        # --- سپس ستون‌های جدید را در صورت عدم وجود اضافه می‌کنیم ---
        # اضافه کردن ستون user_id به جدول sellers
        try:
            cursor.execute("ALTER TABLE sellers ADD COLUMN user_id INTEGER")
            logging.info("ستون user_id به جدول sellers اضافه شد.")
        except sqlite3.OperationalError as e:
            if "duplicate column name" in str(e):
                logging.warning("ستون user_id قبلاً در جدول sellers وجود داشته است.")
            else:
                # در این حالت، اگر خطا "no such table" باشد، مشکلی نیست چون بالا ایجاد شده.
                # اگر خطای دیگری باشد، آن را مجدداً ایجاد می‌کنیم.
                if "no such table" not in str(e):
                    raise e

        # اضافه کردن ستون created_at به جدول sellers
        try:
            cursor.execute(
                "ALTER TABLE sellers ADD COLUMN created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP"
            )
            logging.info("ستون created_at به جدول sellers اضافه شد.")
        except sqlite3.OperationalError as e:
            if "duplicate column name" in str(e):
                logging.warning("ستون created_at قبلاً در جدول sellers وجود داشته است.")
            else:
                if "no such table" not in str(e):
                    raise e

        # اضافه کردن ستون user_id به جدول buyers
        try:
            cursor.execute("ALTER TABLE buyers ADD COLUMN user_id INTEGER")
            logging.info("ستون user_id به جدول buyers اضافه شد.")
        except sqlite3.OperationalError as e:
            if "duplicate column name" in str(e):
                logging.warning("ستون user_id قبلاً در جدول buyers وجود داشته است.")
            else:
                if "no such table" not in str(e):
                    raise e

        # اضافه کردن ستون created_at به جدول buyers
        try:
            cursor.execute(
                "ALTER TABLE buyers ADD COLUMN created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP"
            )
            logging.info("ستون created_at به جدول buyers اضافه شد.")
        except sqlite3.OperationalError as e:
            if "duplicate column name" in str(e):
                logging.warning("ستون created_at قبلاً در جدول buyers وجود داشته است.")
            else:
                if "no such table" not in str(e):
                    raise e

        conn.commit()
        logging.info("✅ جداول و ستون‌های پایگاه داده بررسی و به‌روزرسانی شدند.")
    except Exception as e:
        logging.error(f"❌ خطا در ایجاد/به‌روزرسانی جداول: {e}")
        conn.rollback()
    finally:
        conn.close()


# --- تابع insert_seller به‌روز شده ---
def insert_seller(user_id, data):  # user_id اضافه شد
    logging.info(
        f"💾 تابع insert_seller فراخوانی شد برای user_id: {user_id} با داده‌ها: {data}"
    )
    conn = None
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO sellers (user_id, quantity, telegram_id, seller_price_per_chicken, description)
            VALUES (?, ?, ?, ?, ?)
        """,
            (
                user_id,  # مقدار user_id
                data.get("quantity"),
                data.get("telegram_id"),
                data.get("seller_price_per_chicken"),
                data.get("description"),
            ),
        )
        conn.commit()
        logging.info(f"✅ داده‌ها برای فروشنده با user_id {user_id} با موفقیت ذخیره شد.")
        return True
    except sqlite3.Error as e:
        logging.error(f"❌ خطای SQLite در ذخیره‌سازی فروشنده (user_id: {user_id}): {e}")
        if conn:
            conn.rollback()
        return False
    except Exception as e:
        logging.error(
            f"❌ خطای غیرمنتظره در ذخیره‌سازی فروشنده (user_id: {user_id}): {e}"
        )
        if conn:
            conn.rollback()
        return False
    finally:
        if conn:
            conn.close()


# --- تابع insert_buyer به‌روز شده ---
def insert_buyer(user_id, data):  # user_id اضافه شد
    logging.info(
        f"💾 تابع insert_buyer فراخوانی شد برای user_id: {user_id} با داده‌ها: {data}"
    )
    conn = None
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        # اصلاح: اضافه کردن telegram_id به لیست ستون‌ها
        cursor.execute(
            """
            INSERT INTO buyers (user_id, interested_quantity, buyer_price_per_chicken, description, telegram_id)
            VALUES (?, ?, ?, ?, ?)
        """,
            (
                user_id,  # مقدار user_id
                data.get("interested_quantity"),
                data.get("buyer_price_per_chicken"),
                data.get("description"),
                data.get("telegram_id"),  # مقدار telegram_id
            ),
        )
        conn.commit()
        logging.info(f"✅ داده‌ها برای خریدار با user_id {user_id} با موفقیت ذخیره شد.")
        return True
    except sqlite3.Error as e:  # گرفتن خطای کلی SQLite
        logging.error(f"❌ خطای SQLite در ذخیره‌سازی خریدار (user_id: {user_id}): {e}")
        if conn:
            conn.rollback()
        return False
    except Exception as e:
        logging.error(
            f"❌ خطای غیرمنتظره در ذخیره‌سازی خریدار (user_id: {user_id}): {e}"
        )
        if conn:
            conn.rollback()
        return False
    finally:
        if conn:
            conn.close()


# --- توابع جدید برای مدیریت سوابق ---


def get_seller_requests_by_user(user_id):
    """دریافت تمام درخواست‌های فروش یک کاربر."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    # انتخاب ستون‌های مورد نیاز + id برای ویرایش/حذف
    cursor.execute(
        "SELECT id, quantity, seller_price_per_chicken, description, telegram_id FROM sellers WHERE user_id = ? ORDER BY created_at DESC",
        (user_id,),
    )
    requests = cursor.fetchall()
    conn.close()
    # تبدیل به دیکشنری برای دسترسی آسان‌تر
    return [
        dict(zip(["id", "quantity", "price", "description", "contact"], req))
        for req in requests
    ]


def get_buyer_requests_by_user(user_id):
    """دریافت تمام درخواست‌های خرید یک کاربر."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    # انتخاب ستون‌های مورد نیاز + id برای ویرایش/حذف
    cursor.execute(
        "SELECT id, interested_quantity, buyer_price_per_chicken, description, telegram_id FROM buyers WHERE user_id = ? ORDER BY created_at DESC",
        (user_id,),
    )
    requests = cursor.fetchall()
    conn.close()
    # تبدیل به دیکشنری برای دسترسی آسان‌تر
    return [
        dict(zip(["id", "quantity", "price", "description", "contact"], req))
        for req in requests
    ]


def get_seller_request_by_id(request_id, user_id):
    """دریافت یک درخواست فروش خاص کاربر برای بررسی مالکیت و ویرایش."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, quantity, seller_price_per_chicken, description, telegram_id FROM sellers WHERE id = ? AND user_id = ?",
        (request_id, user_id),
    )
    request = cursor.fetchone()
    conn.close()
    if request:
        return dict(zip(["id", "quantity", "price", "description", "contact"], request))
    return None


def get_buyer_request_by_id(request_id, user_id):
    """دریافت یک درخواست خرید خاص کاربر برای بررسی مالکیت و ویرایش."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, interested_quantity, buyer_price_per_chicken, description, telegram_id FROM buyers WHERE id = ? AND user_id = ?",
        (request_id, user_id),
    )
    request = cursor.fetchone()
    conn.close()
    if request:
        return dict(zip(["id", "quantity", "price", "description", "contact"], request))
    return None


def delete_seller_request(request_id, user_id):
    """حذف یک درخواست فروش متعلق به کاربر."""
    conn = None
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        # اطمینان از اینکه کاربر فقط درخواست خودش را حذف می‌کند
        cursor.execute(
            "DELETE FROM sellers WHERE id = ? AND user_id = ?", (request_id, user_id)
        )
        conn.commit()
        # بررسی اینکه آیا ردیفی حذف شد یا نه
        return cursor.rowcount > 0
    except sqlite3.Error as e:
        logging.error(
            f"❌ خطای SQLite در حذف درخواست فروش (id: {request_id}, user_id: {user_id}): {e}"
        )
        if conn:
            conn.rollback()
        return False
    finally:
        if conn:
            conn.close()


def delete_buyer_request(request_id, user_id):
    """حذف یک درخواست خرید متعلق به کاربر."""
    conn = None
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        # اطمینان از اینکه کاربر فقط درخواست خودش را حذف می‌کند
        cursor.execute(
            "DELETE FROM buyers WHERE id = ? AND user_id = ?", (request_id, user_id)
        )
        conn.commit()
        # بررسی اینکه آیا ردیفی حذف شد یا نه
        return cursor.rowcount > 0
    except sqlite3.Error as e:
        logging.error(
            f"❌ خطای SQLite در حذف درخواست خرید (id: {request_id}, user_id: {user_id}): {e}"
        )
        if conn:
            conn.rollback()
        return False
    finally:
        if conn:
            conn.close()


def update_seller_request(request_id, user_id, data):
    """به‌روزرسانی یک درخواست فروش متعلق به کاربر."""
    conn = None
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        # فقط ستون‌هایی که در data وجود دارند به‌روز می‌شوند
        updates = []
        params = []
        if "quantity" in data:
            updates.append("quantity = ?")
            params.append(data["quantity"])
        if "seller_price_per_chicken" in data:
            updates.append("seller_price_per_chicken = ?")
            params.append(data["seller_price_per_chicken"])
        if "description" in data:
            updates.append("description = ?")
            params.append(data["description"])
        if "telegram_id" in data:
            updates.append("telegram_id = ?")
            params.append(data["telegram_id"])

        if not updates:  # اگر دیتایی برای آپدیت نبود
            return False

        query = f"UPDATE sellers SET {', '.join(updates)} WHERE id = ? AND user_id = ?"
        params.append(request_id)
        params.append(user_id)

        cursor.execute(query, tuple(params))
        conn.commit()
        return cursor.rowcount > 0  # آیا ردیفی آپدیت شد؟
    except sqlite3.Error as e:
        logging.error(
            f"❌ خطای SQLite در آپدیت درخواست فروش (id: {request_id}, user_id: {user_id}): {e}"
        )
        if conn:
            conn.rollback()
        return False
    finally:
        if conn:
            conn.close()


def update_buyer_request(request_id, user_id, data):
    """به‌روزرسانی یک درخواست خرید متعلق به کاربر."""
    conn = None
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        updates = []
        params = []
        if "interested_quantity" in data:
            updates.append("interested_quantity = ?")
            params.append(data["interested_quantity"])
        if "buyer_price_per_chicken" in data:
            updates.append("buyer_price_per_chicken = ?")
            params.append(data["buyer_price_per_chicken"])
        if "description" in data:
            updates.append("description = ?")
            params.append(data["description"])
        if "telegram_id" in data:
            updates.append("telegram_id = ?")
            params.append(data["telegram_id"])

        if not updates:
            return False

        query = f"UPDATE buyers SET {', '.join(updates)} WHERE id = ? AND user_id = ?"
        params.append(request_id)
        params.append(user_id)

        cursor.execute(query, tuple(params))
        conn.commit()
        return cursor.rowcount > 0
    except sqlite3.Error as e:
        logging.error(
            f"❌ خطای SQLite در آپدیت درخواست خرید (id: {request_id}, user_id: {user_id}): {e}"
        )
        if conn:
            conn.rollback()
        return False
    finally:
        if conn:
            conn.close()


# --- توابع قبلی (fetch_latest, find_*) بدون تغییر باقی می‌مانند ---
# ... (کدهای fetch_latest_sellers, fetch_latest_buyers, find_sellers_by_quantity, ...)
# ... (حتماً مطمئن شوید که نام ستون‌ها در این توابع با جدول جدید همخوانی دارد)
def fetch_latest_sellers(limit=5):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    # ستون description به SELECT اضافه شد
    cursor.execute(
        "SELECT quantity, seller_price_per_chicken, telegram_id, description FROM sellers WHERE quantity BETWEEN ? AND ?",
        (limit,),
    )
    sellers = cursor.fetchall()
    conn.close()
    return sellers


def fetch_latest_buyers(limit=5):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    # ستون description به SELECT اضافه شد
    cursor.execute(
        "SELECT interested_quantity, buyer_price_per_chicken, telegram_id, description FROM buyers WHERE interested_quantity BETWEEN ? AND ?",
        (limit),
    )
    buyers = cursor.fetchall()
    conn.close()
    return buyers


# توابع find_* را هم بررسی کنید که از نام ستون‌های صحیح استفاده کنند.
# مثلاً find_buyers_by_quantity باید از interested_quantity استفاده کند.
# find_sellers_within_buyer_price باید از seller_price_per_chicken استفاده کند.
# find_buyers_willing_to_pay باید از buyer_price_per_chicken استفاده کند.
# این توابع در کد شما از نام‌های صحیح استفاده می‌کردند، پس احتمالاً نیاز به تغییر ندارند.


def find_sellers_by_quantity(quantity, tolerance=2):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    # ستون description به SELECT اضافه شد
    cursor.execute(
        "SELECT quantity, seller_price_per_chicken, telegram_id, description FROM sellers WHERE quantity BETWEEN ? AND ?",
        (quantity - tolerance, quantity + tolerance),
    )
    sellers = cursor.fetchall()
    conn.close()
    return sellers


def find_buyers_by_quantity(quantity, tolerance=2):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    # ستون description به SELECT اضافه شد
    cursor.execute(
        "SELECT interested_quantity, buyer_price_per_chicken, telegram_id, description FROM buyers WHERE interested_quantity BETWEEN ? AND ?",
        (quantity - tolerance, quantity + tolerance),
    )
    buyers = cursor.fetchall()
    conn.close()
    return buyers


def find_sellers_within_buyer_price(buyer_price):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    # ستون description به SELECT اضافه شد
    cursor.execute(
        "SELECT quantity, seller_price_per_chicken, telegram_id, description FROM sellers WHERE seller_price_per_chicken <= ?",
        (buyer_price,),
    )
    sellers = cursor.fetchall()
    conn.close()
    return sellers


def find_buyers_willing_to_pay(seller_price):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    # ستون description به SELECT اضافه شد
    cursor.execute(
        "SELECT interested_quantity, buyer_price_per_chicken, telegram_id, description FROM buyers WHERE buyer_price_per_chicken >= ?",
        (seller_price,),
    )
    buyers = cursor.fetchall()
    buyers = cursor.fetchall()
    conn.close()
    return buyers


# برای اجرای اولیه و ایجاد/به‌روزرسانی جداول
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    init_db()
    print("پایگاه داده مقداردهی اولیه شد.")
