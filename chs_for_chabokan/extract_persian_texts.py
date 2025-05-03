import os

import re

import argparse

from typing import List, Tuple, Dict, Set

from collections import defaultdict # برای گروه‌بندی آسان‌تر



# ثابت برای محدود کردن طول کلید تولید شده (اختیاری)

MAX_KEY_LENGTH = 50



# (توابع find_persian_texts_in_file, find_all_persian_texts_in_project, generate_base_key_from_text

# بدون تغییر باقی می‌مانند - همان‌هایی که در پاسخ قبلی بودند)

# ... [کد توابع قبلی اینجا قرار می‌گیرد] ...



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

  persian_texts = re.findall(

    r'(["\'])(.*?[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]+.*?)\1',

    code,

  )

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

  for root, _, files in os.walk(src_folder):

    for file in files:

      if file.endswith(".py"):

        file_path = os.path.join(root, file)

        persian_texts = find_persian_texts_in_file(file_path)

        if persian_texts:

          relative_path = os.path.relpath(file_path, src_folder)

          all_persian_texts_found.append(

            (relative_path, persian_texts)

          )

  return all_persian_texts_found





# تابع برای تولید کلید معنادار برای هر متن

def generate_base_key_from_text(text: str) -> str:

  """

  یک کلید پایه بر اساس محتوای متن فارسی تولید می‌کند.

  (کد این تابع بدون تغییر است)

  """

  key = re.sub(r"[^a-zA-Z0-9_\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]", "_", text.strip())

  key = re.sub(r"_+", "_", key)

  key = key.strip('_')

  if len(key) > MAX_KEY_LENGTH:

    key = key[:MAX_KEY_LENGTH]



  original_text_lower = text.lower()

  if "ثبت نام" in original_text_lower: prefix = "signup_"

  elif "ورود" in original_text_lower: prefix = "login_"

  elif "خطا" in original_text_lower: prefix = "error_"

  elif "موفقیت" in original_text_lower or "موفق" in original_text_lower: prefix = "success_"

  elif "ویرایش" in original_text_lower: prefix = "edit_"

  elif "افزودن" in original_text_lower or "اضافه" in original_text_lower: prefix = "add_"

  elif "حذف" in original_text_lower: prefix = "delete_"

  elif "هشدار" in original_text_lower: prefix = "warning_"

  else: prefix = "msg_"



  key_en = re.sub(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]", "", key).strip('_')

  if not key_en: key_en = "message"



  final_key = prefix + key_en

  final_key = final_key.lower().strip('_')

  final_key = re.sub(r"_+", "_", final_key)



  if final_key and final_key[0].isdigit(): final_key = "_" + final_key

  return final_key if final_key else "general_message"





# ***** تابع ذخیره‌سازی اصلاح شده برای نادیده گرفتن محتوای خاص *****
def save_messages(messages_by_file: List[Tuple[str, List[str]]], output_path: str):
    """
    متون فارسی جمع‌آوری شده را با کلیدهای منحصر به فرد در یک فایل پایتون ذخیره می‌کند،
    به طوری که پیام‌های هر فایل منبع با کامنت جدا شده باشند.
    رشته‌هایی با محتوای خاص در مجموعه ignored_texts را نادیده می‌گیرد.

    Args:
        messages_by_file: لیستی از تاپل‌های (نام فایل نسبی, لیست متن‌های فارسی).
        output_path: مسیر فایل پایتون خروجی برای ذخیره دیکشنری پیام‌ها.
    """
    # *** مجموعه ای از متن‌هایی که باید نادیده گرفته شوند (اینجا مقادیر مورد نظر خود را قرار دهید) ***
    ignored_texts = {
        "این پیام تست است",
        "لطفا صبر کنید...",
        "در حال بارگذاری",
        "موفق", # اگر صرفاً کلمه "موفق" را نمی‌خواهید استخراج شود
        # می توانید رشته های دقیق دیگری را اینجا اضافه کنید
    }
    # ******************************************************************

    # دیکشنری برای نگهداری کلید نهایی -> (متن با repr, نام فایل منبع)
    final_messages_data: Dict[str, Tuple[str, str]] = {}
    used_keys: Set[str] = set()
    duplicates_found: Dict[str, int] = {} # برای شمارش کلیدهای تکراری پایه

    print("شروع تولید کلیدها و بررسی تکراری بودن...")

    # 1. تولید کلیدهای منحصر به فرد و ذخیره اطلاعات منبع
    for file_name, texts in messages_by_file:
        print(f" پردازش فایل: {file_name}")
        for text in texts:
            # *** اضافه کردن شرط نادیده گرفتن بر اساس محتوا ***
            if text in ignored_texts:
                print(f"  نادیده گرفته شد (محتوا در لیست نادیده گرفته‌ها): \"{text}\"")
                continue # این متن را پردازش و ذخیره نکن و به متن بعدی برو
            # **************************************************

            base_key = generate_base_key_from_text(text)
            final_key = base_key
            repr_text = repr(text) # گرفتن repr متن برای ذخیره‌سازی امن

            # مدیریت کلیدهای تکراری
            counter = duplicates_found.get(base_key, 0)
            while final_key in used_keys:
                counter += 1
                final_key = f"{base_key}_{counter}"

            if counter > 0:
                duplicates_found[base_key] = counter # آپدیت شمارنده

            if final_key in used_keys:
                # این حالت نباید اتفاق بیفتد اگر منطق بالا درست باشد، اما برای اطمینان
                print(f"  ** هشدار داخلی: کلید '{final_key}' هنگام تخصیص تکراری بود.")
                continue # از این متن صرف نظر می‌کنیم تا باعث خرابی نشود

            used_keys.add(final_key)
            final_messages_data[final_key] = (repr_text, file_name) # ذخیره متن و نام فایل

    print(f"تعداد کلیدهای منحصر به فرد تولید شده: {len(final_messages_data)}")

    # 2. گروه‌بندی کلیدها بر اساس فایل منبع برای نوشتن سازمان‌یافته
    keys_by_source_file = defaultdict(list)
    for key, (_, source_file) in final_messages_data.items():
        keys_by_source_file[source_file].append(key)

    # 3. ذخیره در فایل خروجی با ساختار دسته‌بندی شده
    try:
        with open(output_path, "w", encoding="utf-8") as f:
            f.write("# -*- coding: utf-8 -*-\n")
            f.write("# This file is auto-generated by the script. Do not edit manually.\n")
            f.write("# Messages are grouped by their source file.\n\n")
            f.write("messages = {\n")

            # مرتب‌سازی نام فایل‌ها برای خروجی قابل پیش‌بینی
            sorted_source_files = sorted(keys_by_source_file.keys())

            first_file = True
            for source_file in sorted_source_files:
                if not first_file:
                    f.write("\n") # یک خط خالی بین بخش‌های فایل‌ها

                f.write(f"  # ----------------------------------------\n")
                f.write(f"  # Messages from: {source_file}\n")
                f.write(f"  # ----------------------------------------\n")

                # مرتب‌سازی کلیدهای داخل هر فایل برای خوانایی
                sorted_keys_in_file = sorted(keys_by_source_file[source_file])

                for key in sorted_keys_in_file:
                    repr_text, _ = final_messages_data[key]
                    f.write(f'  "{key}": {repr_text},\n')

                first_file = False

            f.write("}\n") # پایان دیکشنری messages

        print(f"✅ استخراج متون فارسی با موفقیت انجام شد.")
        print(f"✅ پیام‌ها به صورت سازمان‌یافته در فایل زیر ذخیره شدند: {output_path}")

    except Exception as e:
        print(f"خطا در نوشتن فایل خروجی {output_path}: {e}")


# ***** بلوک اصلی برنامه *****

if __name__ == "__main__":

  parser = argparse.ArgumentParser(

    description="Extract Persian strings from Python files and save them to a structured messages file."

  )

  parser.add_argument(

    "--src",

    default="src",

    help="Path to the source directory (default: 'src').",

  )

  parser.add_argument(

    "--output",

    default="messages.py",

    help="Path to the output messages file (default: 'messages.py').",

  )



  args = parser.parse_args()

  current_working_directory = os.getcwd()

  src_folder_path = os.path.join(current_working_directory, args.src)

  output_file_path = os.path.join(current_working_directory, args.output)



  print(f"🔍 جستجو در پوشه: {src_folder_path}")

  print(f"💾 فایل خروجی: {output_file_path}")



  try:

    persian_messages = find_all_persian_texts_in_project(src_folder_path)

    if not persian_messages:

      print("⚠️ هیچ متن فارسی در فایل‌های پایتون پیدا نشد.")

    else:

      save_messages(persian_messages, output_file_path) # استفاده از تابع اصلاح‌شده

  except FileNotFoundError as e:

    print(f"❌ خطا: {e}")

  except Exception as e:

    print(f"❌ یک خطای غیرمنتظره رخ داد: {e}")