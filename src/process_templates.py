import os
import subprocess
import sys

# مسیر پوشه src (جایی که این اسکریپت قرار دارد)
SRC_DIR = os.path.dirname(os.path.abspath(__file__))
# مسیر ریشه پروژه (یک سطح بالاتر از SRC_DIR)
PROJECT_ROOT = os.path.dirname(SRC_DIR)

# مسیرهای باقی‌مانده بر اساس SRC_DIR
SOURCE_TEMPLATES_DIR = os.path.join(SRC_DIR, 'bot_templates_to_find_strings_for_yaml_in_templates_config')
TARGET_CONFIG_DIR = os.path.join(SRC_DIR, 'templates_config')
PROCESSOR_SCRIPT_PATH = os.path.join(SRC_DIR, 'cst_find_all_persian_string_except_log_comment', 'cst_find_all_persian_string_except_log_comment.py')

def find_and_process_files():
    """
    فایل‌های پایتون را در پوشه منبع پیدا کرده، پردازش کرده و خروجی را ذخیره می‌کند.
    """
    if not os.path.exists(SOURCE_TEMPLATES_DIR):
        print(f"خطا: پوشه منبع پیدا نشد: {SOURCE_TEMPLATES_DIR}")
        return

    if not os.path.exists(PROCESSOR_SCRIPT_PATH):
        print(f"خطا: اسکریپت پردازشگر پیدا نشد: {PROCESSOR_SCRIPT_PATH}")
        return

    # اطمینان از وجود پوشه مقصد
    os.makedirs(TARGET_CONFIG_DIR, exist_ok=True)

    print(f"پیمایش پوشه: {SOURCE_TEMPLATES_DIR}")

    for dirpath, _, filenames in os.walk(SOURCE_TEMPLATES_DIR):
        for filename in filenames:
            if filename.endswith('.py'):
                input_filepath = os.path.join(dirpath, filename)
                print(f"پردازش فایل: {input_filepath}...")

                # --- شروع تغییرات برای نام‌گذاری فایل خروجی ---

                # محاسبه مسیر نسبی فایل ورودی نسبت به پوشه منبع اصلی
                relative_input_path = os.path.relpath(input_filepath, SOURCE_TEMPLATES_DIR)

                # جایگزینی جداکننده‌های مسیر (مثل \ یا /) با زیرخط
                # و حذف پسوند اصلی (.py)
                filename_base = relative_input_path.replace(os.sep, '_')
                # اطمینان از حذف پسوند .py در انتهای نام
                if filename_base.lower().endswith('.py'):
                     filename_base = filename_base[:-3] # حذف 3 کاراکتر از انتها (.py)

                # اضافه کردن پسوند جدید (.yaml)
                output_filename = f"{filename_base}.yaml"

                # ساخت مسیر کامل فایل خروجی در پوشه مقصد
                output_filepath = os.path.join(TARGET_CONFIG_DIR, output_filename)

                # --- پایان تغییرات برای نام‌گذاری فایل خروجی ---


                try:
                    # اجرای اسکریپت پردازشگر به عنوان یک زیرفرآیند
                    # اضافه کردن فلگ '--output' با مسیر فایل خروجی
                    result = subprocess.run(
                        [
                            sys.executable,
                            PROCESSOR_SCRIPT_PATH,
                            '--file', input_filepath,
                            '--output', output_filepath # اینجا از output_filepath جدید استفاده می‌شود
                        ],
                        capture_output=True, # همچنان خروجی را برای اشکال‌زدایی می‌گیریم
                        encoding='utf-8',
                        check=False # جلوگیری از ایجاد استثنا در صورت بازگشت کد غیر صفر
                    )

                    if result.returncode != 0:
                        print(f"خطا در اجرای اسکریپت پردازشگر برای {filename}: (کد خروج: {result.returncode})")
                        print("--- STDOUT (زیرفرآیند) ---")
                        print(result.stdout)
                        print("--- STDERR (زیرفرآیند) ---")
                        print(result.stderr)
                        print("--------------")
                        # در صورت خطا، فایل خروجی ممکن است ناقص یا خالی باشد.
                        continue # برو به فایل بعدی
                    else:
                        # اگر کد خروج 0 بود، یعنی اسکریپت پردازشگر موفق شده و خودش خروجی را در output_filepath نوشته است.
                         print(f"پردازش موفقیت‌آمیز. خروجی در فایل: {output_filepath} ذخیره شد.")


                except Exception as e:
                    print(f"خطا در پردازش فایل {input_filepath}: {e}")

    print("پردازش به پایان رسید.")

# اجرای تابع اصلی
if __name__ == "__main__":
    find_and_process_files()