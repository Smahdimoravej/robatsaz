import os
# نیازی به subprocess یا sys برای این عملیات نیست، اما اگر لازم بود می‌توانید اضافه کنید.
# import subprocess
# import sys

# مسیر پوشه src (جایی که این اسکریپت قرار دارد)
SRC_DIR = os.path.dirname(os.path.abspath(__file__))
# مسیر ریشه پروژه (یک سطح بالاتر از SRC_DIR)
PROJECT_ROOT = os.path.dirname(SRC_DIR)

# مسیر پوشه منبع (جایی که فایل‌های .py در ساختار درختی قرار دارند)
SOURCE_TEMPLATES_STRUCTURE_DIR = os.path.join(SRC_DIR, 'bot_templates_to_find_strings_for_yaml_in_templates_config')
# مسیر پوشه مقصد (جایی که ساختار و فایل‌های .py.jinja ایجاد می‌شوند)
# --- تصحیح نام پوشه مقصد ---
TARGET_JINJA_TEMPLATES_DIR = os.path.join(SRC_DIR, 'bot_templates_for_user_output(jinja)')
# --- پایان تصحیح ---


def mirror_structure_and_copy_templates():
    """
    ساختار پوشه‌ها را از SOURCE_TEMPLATES_STRUCTURE_DIR به TARGET_JINJA_TEMPLATES_DIR
    منعکس کرده و محتوای هر فایل .py را به یک فایل .py.jinja متناظر کپی می‌کند.
    """
    if not os.path.exists(SOURCE_TEMPLATES_STRUCTURE_DIR):
        print(f"خطا: پوشه منبع ساختار پیدا نشد: {SOURCE_TEMPLATES_STRUCTURE_DIR}")
        return

    print(f"پیمایش پوشه منبع برای بازسازی ساختار و کپی فایل‌ها: {SOURCE_TEMPLATES_STRUCTURE_DIR}")
    print(f"مقصد ساختار و فایل‌های .py.jinja: {TARGET_JINJA_TEMPLATES_DIR}")

    # پیمایش ساختار درختی پوشه منبع
    for dirpath, dirnames, filenames in os.walk(SOURCE_TEMPLATES_STRUCTURE_DIR):
        # محاسبه مسیر نسبی پوشه جاری نسبت به پوشه منبع اصلی
        relative_dir_path = os.path.relpath(dirpath, SOURCE_TEMPLATES_STRUCTURE_DIR)

        # ساخت مسیر متناظر در پوشه مقصد
        target_subdir_path = os.path.join(TARGET_JINJA_TEMPLATES_DIR, relative_dir_path)

        # ایجاد پوشه متناظر در مقصد اگر وجود ندارد
        # exist_ok=True جلوی خطا را می‌گیرد اگر پوشه از قبل موجود باشد
        os.makedirs(target_subdir_path, exist_ok=True)
        #print(f"اطمینان از وجود پوشه: {target_subdir_path}") # خط اشکال‌زدایی اختیاری

        # برای هر فایل در پوشه جاری
        for filename in filenames:
            # اگر فایل یک فایل پایتون است
            if filename.endswith('.py'):
                input_filepath = os.path.join(dirpath, filename)

                # ساخت نام فایل خروجی با اضافه کردن پسوند .jinja
                jinja_filename = f"{filename}.jinja"
                # ساخت مسیر کامل فایل خروجی در پوشه مقصد
                jinja_filepath = os.path.join(target_subdir_path, jinja_filename)

                try:
                    # خواندن محتوای فایل .py منبع با کدگذاری UTF-8
                    with open(input_filepath, 'r', encoding='utf-8') as infile:
                        content = infile.read()

                    # نوشتن محتوای خوانده شده در فایل .py.jinja مقصد با کدگذاری UTF-8
                    with open(jinja_filepath, 'w', encoding='utf-8') as outfile:
                        outfile.write(content)

                    print(f"محتوا از {os.path.relpath(input_filepath, SRC_DIR)} به {os.path.relpath(jinja_filepath, SRC_DIR)} کپی شد.")

                except Exception as e:
                    print(f"خطا در پردازش و کپی فایل {input_filepath}: {e}")


    print("عملیات بازسازی ساختار و کپی محتوای قالب‌ها به پایان رسید.")

# اجرای تابع اصلی
if __name__ == "__main__":
    mirror_structure_and_copy_templates()