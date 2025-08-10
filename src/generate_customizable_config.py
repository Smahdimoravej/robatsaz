# generate_customizable_config.py (نسخه نهایی با حفظ کامنت‌ها با استفاده از ruamel.yaml)

# --- نکته مهم: ابتدا باید این کتابخانه را نصب کنید:
# pip install ruamel.yaml
# ---

from ruamel.yaml import YAML
import os
import sys
import tempfile
# --- تنظیمات ---
# پوشه اصلی برای پیمایش و یافتن فایل‌های پیکربندی قالب YAML.
# اسکریپت تمام فایل‌های با پسوند .yaml را در این پوشه و زیرپوشه‌های آن پردازش می‌کند.
TEMPLATES_CONFIG_ROOT_DIR = os.path.join('src', 'templates_config')

# طول حداکثر رشته اصلی که در Prompt (سوال) نمایش داده می‌شود
MAX_PROMPT_STRING_LENGTH = 50

# --- تابع کمک برای ساخت Prompt ---
def create_prompt(key: str, value: str) -> str:
    """
    بر اساس کلید و مقدار رشته، یک Prompt مناسب برای کاربر ایجاد می‌کند.
    سعی می‌کند بخشی از رشته اصلی را در Prompt نمایش دهد و رشته‌های طولانی را کوتاه می‌کند.
    براکت‌های {} را در رشته اصلی برای نمایش صحیح در پیام تلگرام مدیریت می‌کند.
    """
    # جایگزینی براکت‌های {} با {{}} برای نمایش صحیح در پیام تلگرام (اگر پیام با Markdown ارسال شود)
    # و برای جلوگیری از تداخل با فرمتینگ پایتون در f-string این پرامپت
    display_value = value.replace('{', '{{').replace('}', '}}')

    if len(display_value) > MAX_PROMPT_STRING_LENGTH:
        display_value = display_value[:MAX_PROMPT_STRING_LENGTH] + "..."

    # الگوی Prompt: نمایش بخشی از رشته اصلی به کاربر
    # می‌توانید این الگو را تغییر دهید تا سوال برای کاربر واضح‌تر باشد.
    return f"لطفا متن این بخش را وارد کنید (نمونه: '{display_value}')"

# --- تابع اصلی پردازش ---
def process_all_template_configs():
    """
    تمام فایل‌های پیکربندی قالب را یافته و بخش customizable_items را به آن‌ها اضافه/به‌روزرسانی
    می‌کند، در حالی که کامنت‌ها و فرمت‌بندی اصلی را با استفاده از ruamel.yaml حفظ می‌کند.
    """
    print(f"شروع پردازش فایل‌های پیکربندی در پوشه: {TEMPLATES_CONFIG_ROOT_DIR}")

    # بررسی نصب بودن ruamel.yaml
    try:
        from ruamel.yaml import YAML
        from ruamel.yaml.comments import CommentedMap
        # سایر واردات مورد نیاز ruamel.yaml در صورت لزوم
    except ImportError:
        print("خطا: کتابخانه 'ruamel.yaml' نصب نیست.")
        print("لطفا با دستور 'pip install ruamel.yaml' آن را نصب کنید.")
        sys.exit(1) # خروج با کد خطا

    if not os.path.isdir(TEMPLATES_CONFIG_ROOT_DIR):
        print(f"خطا: پوشه پیکربندی قالب یافت نشد: {TEMPLATES_CONFIG_ROOT_DIR}")
        print("لطفا مطمئن شوید مسیر TEMPLATES_CONFIG_ROOT_DIR درست تنظیم شده باشد.")
        return

    # استفاده از Ruamel.yaml Parser
    yaml_parser = YAML()
    yaml_parser.indent(mapping=2, sequence=4, offset=2) # تنظیم استایل تورفتگی برای خروجی (اختیاری اما توصیه می‌شود)
    yaml_parser.preserve_comments = True # اطمینان از حفظ کامنت‌ها

    processed_count = 0
    error_count = 0

    # استفاده از os.walk برای یافتن تمام فایل‌های .yaml
    for root, _, files in os.walk(TEMPLATES_CONFIG_ROOT_DIR):
        for file in files:
            if file.endswith('.yaml'):
                file_path = os.path.join(root, file)
                print(f"\n> پردازش فایل: {file_path}")

                # 1. خواندن فایل پیکربندی هدف با ruamel.yaml (برای حفظ کامنت‌ها)
                target_config_data = None
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        target_config_data = yaml_parser.load(f)

                    # اگر فایل خالی بود، load ممکن است None برگرداند. یک CommentedMap خالی ایجاد می‌کنیم.
                    if target_config_data is None:
                         target_config_data = CommentedMap() # استفاده از نوع داده‌ای ruamel.yaml

                except FileNotFoundError:
                     print(f"  خطا: فایل یافت نشد (نباید اتفاق بیفتد در os.walk): {file_path}")
                     error_count += 1
                     continue # رفتن به فایل بعدی
                except Exception as e: # ruamel.yaml ممکن است خطاهای متنوعی در حین خواندن داشته باشد
                    print(f"  خطا در خواندن فایل پیکربندی ({file_path}): {e}")
                    print("  این فایل نادیده گرفته می‌شود.")
                    error_count += 1
                    continue # رفتن به فایل بعدی

                # اطمینان حاصل می‌کنیم که محتوای خوانده شده یک دیکشنری‌مانند (Mapping) معتبر است
                if not isinstance(target_config_data, (dict, CommentedMap)):
                     print(f"  هشدار در فایل {file_path}: محتوای فایل یک دیکشنری معتبر YAML نیست. نادیده گرفته می‌شود.")
                     error_count += 1
                     continue # رفتن به فایل بعدی


                # 2. ساخت لیست customizable_items از روی جفت‌های کلید: رشته موجود در فایل
                # از CommentedMap برای لیست هم می‌توان استفاده کرد اگر می‌خواهید کامنت به آیتم‌های لیست اضافه کنید،
                # اما برای سادگی از لیست پایتون استفاده می‌کنیم مگر اینکه نیاز خاصی باشد.
                customizable_items_list = []

                # Ruamel.yaml اشیاء دیکشنری مانند برمی‌گرداند که ترتیب و کامنت‌ها را حفظ می‌کنند.
                # بر روی یک کپی از آیتم‌ها پیمایش می‌کنیم تا در صورت تغییر در حین پیمایش مشکلی پیش نیاید (اگرچه در اینجا فقط می‌خوانیم).
                items_to_process = list(target_config_data.items())

                for key, value in items_to_process:
                    # آیتم‌هایی که کلیدشان 'customizable_items' نیست و مقدارشان رشته است را پردازش می‌کنیم.
                    if key != 'customizable_items' and isinstance(value, str):
                         # اطمینان حاصل می‌کنیم که key یک رشته معتبر است.
                         if isinstance(key, str):
                            prompt_text = create_prompt(key, value)
                            # آیتم customizable_items را به صورت یک دیکشنری ساده می‌سازیم
                            customizable_items_list.append({'key': key, 'prompt': prompt_text})
                         else:
                             print(f"  هشدار در فایل {file_path}: کلید غیرمعتبر یافت شد (کلید: {key}, نوع: {type(key)}). نادیده گرفته می‌شود.")
                    # آیتم‌هایی که کلیدشان 'customizable_items' است یا مقدارشان رشته نیست، نادیده گرفته می‌شوند.


                # 3. اضافه یا به‌روزرسانی بخش customizable_items در داده‌های خوانده شده
                # Ruamel.yaml's map objects preserve insertion order by default.
                # اگر کلید customizable_items وجود نداشته باشد، به انتهای دیکشنری اضافه می‌شود (با حفظ ترتیب سایر کلیدهای اصلی).
                target_config_data['customizable_items'] = customizable_items_list
                # شما می‌توانید یک کامنت به این کلید جدید اضافه کنید (اختیاری):
                # target_config_data.yaml_add_eol_comment("List of customizable text items", key='customizable_items')
                # یا یک کامنت قبل از این بخش اضافه کنید:
                # target_config_data.yaml_set_comment_before_after_key('customizable_items', before="--- Customizable Items ---")

            try:
                # استفاده از فایل موقت برای نوشتن ایمن‌تر
                with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', delete=False, dir=os.path.dirname(file_path)) as temp_f:
                    yaml_parser.dump(target_config_data, temp_f)

                # جایگزینی فایل اصلی با فایل موقت (عملیات اتمیک)
                os.replace(temp_f.name, file_path)

                print(f"  فایل '{file_path}' با لیست customizable_items به‌روز شد. ({len(customizable_items_list)} آیتم). کامنت‌ها حفظ شدند.")
                processed_count += 1
            except Exception as e:
                print(f"  خطا در نوشتن فایل ({file_path}): {e}")
                error_count += 1
                # 4. نوشتن محتوای به‌روز شده در همان فایل پیکربندی هدف با ruamel.yaml
                # try:
                #     # استفاده از dumper مربوط به ruamel.yaml که کامنت‌ها و فرمت‌بندی را حفظ می‌کند.
                #     with open(file_path, 'w', encoding='utf-8') as f:
                #          # ruamel.yaml خودش اجازه یونیکد و تورفتگی را بر اساس تنظیمات yaml_parser مدیریت می‌کند.
                #          yaml_parser.dump(target_config_data, f)

                #     print(f"  فایل '{file_path}' با لیست customizable_items به‌روز شد. ({len(customizable_items_list)} آیتم). کامنت‌ها حفظ شدند.")
                #     processed_count += 1
                # except IOError as e:
                #     print(f"  خطا در نوشتن فایل ({file_path}): {e}")
                #     error_count += 1

    print("\nپایان پردازش.")
    print(f"تعداد فایل‌های پردازش شده موفق: {processed_count}")
    print(f"تعداد فایل‌هایی که در پردازششان خطا رخ داد یا نادیده گرفته شدند: {error_count}")


# --- اجرای اسکریپت ---
if __name__ == "__main__":
    # قبل از اجرای این اسکریپت:
    # ۱. **حتماً** کتابخانه 'ruamel.yaml' را نصب کنید: pip install ruamel.yaml
    # ۲. مطمئن شوید که اسکریپت cst_find_all_persian_string_except_log_comment.py را برای تمام قالب‌های مورد نظرتان اجرا کرده‌اید
    #    تا فایل‌های YAML در پوشه templates_config حاوی جفت‌های کلید: رشته استخراجی باشند.
    # ۳. مسیر TEMPLATES_CONFIG_ROOT_DIR در ابتدای این اسکریپت به درستی تنظیم شده باشد (پیش‌فرض 'src/templates_config' بر اساس ساختار پروژه‌تان درست به نظر می‌رسد).

    process_all_template_configs()