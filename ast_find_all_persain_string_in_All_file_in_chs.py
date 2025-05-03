import os
import re
import argparse
import yaml  # اضافه کردن کتابخانه yaml
from typing import List, Tuple, Dict, Set
from collections import defaultdict # برای گروه‌بندی آسان‌تر

# ثابت برای محدود کردن طول کلید تولید شده (اختیاری)
MAX_KEY_LENGTH = 50

# (توابع find_persian_texts_in_file, find_all_persian_texts_in_project, generate_base_key_from_text
# بدون تغییر باقی می‌مانند - همان‌هایی که در پاسخ قبلی بودند)

# تابع برای پیدا کردن متن‌های فارسی در یک فایل
def find_persian_texts_in_file(file_path: str) -> List[str]:
    """
    متن‌های داخل رشته‌های پایتون که حاوی حروف فارسی هستند را در یک فایل پیدا می‌کند.
    (کد این تابع بدون تغییر است)
    """
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            code = f.read()
    except Exception as e:
        print(f"خطا در خواندن فایل {file_path}: {e}")
        return []

    # الگو برای یافتن رشته‌های داخل کوتیشن تک یا دابل که حداقل یک حرف فارسی دارند
    persian_texts = re.findall(
        r'(["\'])(.*?[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]+.*?)\1',
        code,
    )
    # استخراج فقط متن (گروه دوم) و حذف فاصله‌های ابتدا و انتها
    return [text[1].strip() for text in persian_texts]


# تابع برای پیدا کردن همه متون فارسی در تمام فایل‌های داخل پوشه مشخص شده
def find_all_persian_texts_in_project(src_folder: str) -> List[Tuple[str, List[str]]]:
    """
    تمام فایل‌های پایتون در پوشه مشخص شده و زیرپوشه‌های آن را جستجو کرده
    و متن‌های فارسی پیدا شده در هر فایل را برمی‌گرداند.
    (کد این تابع بدون تغییر است)
    """
    if not os.path.isdir(src_folder):
        raise FileNotFoundError(f"پوشه مشخص شده یافت نشد: {src_folder}")

    all_persian_texts_found = []
    # os.walk به صورت بازگشتی در زیرپوشه‌ها هم جستجو می‌کند
    for root, _, files in os.walk(src_folder):
        for file in files:
            # فقط فایل‌های پایتون را پردازش می‌کنیم
            if file.endswith(".py"):
                file_path = os.path.join(root, file)
                persian_texts = find_persian_texts_in_file(file_path)
                if persian_texts:
                    # ذخیره مسیر فایل نسبت به پوشه منبع
                    relative_path = os.path.relpath(file_path, src_folder)
                    all_persian_texts_found.append((relative_path, persian_texts))

    return all_persian_texts_found

# تابع برای تولید کلید معنادار برای هر متن
def generate_base_key_from_text(text: str) -> str:
    """
    یک کلید پایه بر اساس محتوای متن فارسی تولید می‌کند.
    (کد این تابع بدون تغییر است)
    """
    # حذف کاراکترهای غیر مجاز و جایگزینی آن‌ها با زیرخط
    key = re.sub(
        r"[^a-zA-Z0-9_\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]",
        "_",
        text.strip(),
    )
    # حذف زیرخط‌های تکراری
    key = re.sub(r"_+", "_", key)
    # حذف زیرخط از ابتدا و انتهای کلید
    key = key.strip("_")

    # محدود کردن طول کلید
    if len(key) > MAX_KEY_LENGTH:
        key = key[:MAX_KEY_LENGTH]

    # افزودن پیشوند بر اساس محتوای متن (به صورت حروف کوچک)
    original_text_lower = text.lower()
    if "ثبت نام" in original_text_lower:
        prefix = "signup_"
    elif "ورود" in original_text_lower:
        prefix = "login_"
    elif "خطا" in original_text_lower:
        prefix = "error_"
    elif "موفقیت" in original_text_lower or "موفق" in original_text_lower:
        prefix = "success_"
    elif "ویرایش" in original_text_lower:
        prefix = "edit_"
    elif "افزودن" in original_text_lower or "اضافه" in original_text_lower:
        prefix = "add_"
    elif "حذف" in original_text_lower:
        prefix = "delete_"
    elif "هشدار" in original_text_lower:
        prefix = "warning_"
    else:
        prefix = "msg_" # پیشوند پیش‌فرض برای پیام‌ها

    # حذف حروف فارسی از بخشی که با پیشوند ترکیب می‌شود (اختیاری، برای تمیزتر شدن کلید لاتین)
    # این بخش فقط حروف لاتین و اعداد و زیرخط را حفظ می‌کند
    key_en = re.sub(
        r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]", "", key
    ).strip("_")

    # اگر بعد از حذف حروف فارسی چیزی نماند، از یک کلمه پیش‌فرض استفاده کن
    if not key_en:
        key_en = "message"

    # ترکیب پیشوند و بخش لاتین/عددی
    final_key = prefix + key_en

    # تبدیل کلید نهایی به حروف کوچک و حذف زیرخط‌های اضافی
    final_key = final_key.lower().strip("_")
    final_key = re.sub(r"_+", "_", final_key)

    # اطمینان از اینکه کلید با عدد شروع نشود (قوانین برخی فرمت‌ها)
    if final_key and final_key[0].isdigit():
         final_key = "_" + final_key

    # اگر کلید نهایی خالی شد، یک کلید پیش‌فرض برگردان
    return final_key if final_key else "general_message"


# ***** تابع ذخیره‌سازی اصلاح شده برای YAML *****
def save_messages(messages_by_file: List[Tuple[str, List[str]]], output_path: str):
    """
    متون فارسی جمع‌آوری شده را با کلیدهای منحصر به فرد در یک فایل YAML ذخیره می‌کند،
    به طوری که پیام‌های هر فایل منبع به صورت گروهی مشخص شده باشند.

    Args:
        messages_by_file: لیستی از تاپل‌های (نام فایل نسبی, لیست متن‌های فارسی).
        output_path: مسیر فایل YAML خروجی برای ذخیره پیام‌ها.
    """
    # دیکشنری برای نگهداری داده‌ها با ساختار مورد نظر YAML
    # ساختار: { 'نام_فایل_منبع': { 'کلید1': 'متن1', 'کلید2': 'متن2', ... }, ... }
    yaml_data: Dict[str, Dict[str, str]] = {}
    used_keys: Set[str] = set() # برای اطمینان از منحصر به فرد بودن کلیدها
    duplicates_found: Dict[str, int] = {} # برای شمارش کلیدهای تکراری پایه جهت افزودن پسوند

    print("شروع تولید کلیدها و بررسی تکراری بودن...")

    # 1. تولید کلیدهای منحصر به فرد و ساختاردهی داده‌ها برای YAML
    for file_name, texts in messages_by_file:
        print(f" پردازش فایل: {file_name}")
        # اگر نام فایل هنوز در دیکشنری اصلی نیست، یک دیکشنری خالی برای آن ایجاد کن
        if file_name not in yaml_data:
            yaml_data[file_name] = {}

        for text in texts:
            base_key = generate_base_key_from_text(text)
            final_key = base_key

            # مدیریت کلیدهای تکراری با افزودن پسوند عددی
            counter = duplicates_found.get(base_key, 0)
            # بررسی می‌کنیم که آیا کلید تولید شده (حتی با پسوند) قبلا استفاده شده است یا خیر
            while final_key in used_keys:
                counter += 1
                final_key = f"{base_key}_{counter}"

            # اگر پسوند اضافه شد، شمارنده آن کلید پایه را به‌روزرسانی می‌کنیم
            if counter > 0:
                duplicates_found[base_key] = counter

            # این حالت نباید اتفاق بیفتد اگر منطق بالا درست باشد، اما برای اطمینان
            if final_key in used_keys:
                 print(f" ** هشدار داخلی: کلید '{final_key}' هنگام تخصیص تکراری بود. نادیده گرفته شد.")
                 continue # از این متن صرف نظر می‌کنیم

            # کلید نهایی را به مجموعه کلیدهای استفاده شده اضافه می‌کنیم
            used_keys.add(final_key)

            # متن اصلی را با کلید نهایی به دیکشنری مربوط به فایل اضافه می‌کنیم
            yaml_data[file_name][final_key] = text # ذخیره متن اصلی

    print(f"تعداد کلیدهای منحصر به فرد تولید شده: {len(used_keys)}")

    # 2. ذخیره در فایل خروجی با فرمت YAML
    try:
        with open(output_path, "w", encoding="utf-8") as f:
            # اضافه کردن کامنت‌های ابتدایی به فایل
            f.write("# This file is auto-generated by the script. Do not edit manually.\n")
            f.write("# Messages are grouped by their source file.\n\n")

            # استفاده از yaml.dump برای نوشتن داده‌ها در قالب YAML
            # allow_unicode=True: برای اطمینان از ذخیره صحیح حروف فارسی
            # default_flow_style=False: برای خروجی خواناتر با تورفتگی‌ها (Block Style)
            # indent=2: تنظیم تورفتگی برای خوانایی بهتر
            yaml.dump(yaml_data, f, allow_unicode=True, default_flow_style=False, indent=2)

        print(f"✅ استخراج متون فارسی با موفقیت انجام شد.")
        print(f"✅ پیام‌ها به صورت سازمان‌یافته در فایل زیر ذخیره شدند: {output_path}")

    except yaml.YAMLError as e:
        # خطاهای خاص مربوط به تولید فایل YAML
        print(f"❌ خطا در نوشتن فایل YAML: {e}")
    except Exception as e:
        # خطاهای عمومی‌تر در هنگام نوشتن فایل
        print(f"❌ خطا در نوشتن فایل خروجی {output_path}: {e}")


# ***** بلوک اصلی برنامه *****
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Extract Persian strings from Python files and save them to a structured messages YAML file."
    )
    parser.add_argument(
        "--src",
        default="src", # پوشه پیش‌فرض برای جستجو
        help="Path to the source directory (default: 'src').",
    )
    parser.add_argument(
        "--output",
        default="messages_find_All_persian_string_in_all_file_in_chs.yaml", # نام فایل خروجی YAML
        help="Path to the output messages file (default: 'messages_find_All_persian_string_in_all_file_in_chs.yaml').",
    )

    args = parser.parse_args()

    # ساخت مسیرهای کامل بر اساس دایرکتوری فعلی
    current_working_directory = os.getcwd()
    src_folder_path = os.path.join(current_working_directory, args.src)
    output_file_path = os.path.join(current_working_directory, args.output)

    print(f"🔍 جستجو در پوشه: {src_folder_path}")
    print(f"💾 فایل خروجی: {output_file_path}")

    try:
        # پیدا کردن همه متون فارسی در پروژه
        persian_messages = find_all_persian_texts_in_project(src_folder_path)

        if not persian_messages:
            print("⚠️ هیچ متن فارسی در فایل‌های پایتون پیدا نشد.")
        else:
            # ذخیره پیام‌ها در فایل YAML
            save_messages(
                persian_messages, output_file_path
            ) # استفاده از تابع اصلاح‌شده

    except FileNotFoundError as e:
        print(f"❌ خطا: {e}")
    except yaml.YAMLError as e:
         print(f"❌ خطا در تولید فایل YAML: {e}")
    except Exception as e:
        print(f"❌ یک خطای غیرمنتظره رخ داد: {e}")