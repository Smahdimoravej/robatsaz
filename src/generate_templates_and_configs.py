import os
import sys
import yaml
import re
import argparse # اضافه کردن برای خواندن آرگومان‌های خط فرمان

# مسیر پوشه src (جایی که این اسکریپت قرار دارد)
SRC_DIR = os.path.dirname(os.path.abspath(__file__))
# مسیر ریشه پروژه (یک سطح بالاتر از SRC_DIR)
PROJECT_ROOT = os.path.dirname(SRC_DIR)

# مسیرهای اصلی
# نیازی به SOURCE_TEMPLATES_STRUCTURE_DIR برای پیمایش نیست اگر فایل YAML را مستقیم بگیریم،
# اما برای ساخت مسیر فایل پایتون اصلی و مسیر خروجی Jinja همچنان به یک دایرکتوری مبنا نیاز داریم.
# فرض می‌کنیم فایل YAML و فایل پایتون اصلی یک ساختار نسبی در زیر src دارند.
# مثلا اگر YAML ما src/templates_config/some_template/main.yaml باشد،
# فایل پایتون اصلی src/bot_templates_to_find_strings_for_yaml_in_templates_config/some_template/main.py است.

TARGET_JINJA_TEMPLATES_DIR = os.path.join(SRC_DIR, 'bot_templates_for_user_output(jinja)')

# RegEx برای استخراج شماره خط و محتوای Snippet از کامنت‌های رخداد YAML
# مثال: # - src\...\main.py:38: "نمایش وظایف"
YAML_OCCURRENCE_COMMENT_REGEX = re.compile(r'''^#\s*-\s*[^:]*:(\d+):\s*(['"])(.*?)\2$''')

# RegEx برای پیدا کردن رشته‌های تک‌خطی در کوتیشن‌های ' یا " (با مدیریت ساده‌ی بک‌اسلش)
SINGLE_LINE_STRING_REGEX = re.compile(r'''(['"])(?:(?!\1)[^\\?]|\\.)*\1''')
# RegEx برای پیدا کردن رشته‌های چند خطی در کوتیشن‌های ''' یا """ (با مدیریت ساده‌ی بک‌اسلش و خط جدید)
MULTI_LINE_STRING_REGEX = re.compile(r'''(['"]{3})(?:(?!\1)(.|\n)|\\.)*\1''', re.DOTALL)


def generate_variable_name(yaml_key):
    """
    یک کلید YAML را به نام متغیر پایتون تبدیل می‌کند.
    """
    # تبدیل snake_case به UPPER_SNAKE_CASE
    return str(yaml_key).upper()


def replace_strings_with_jinja_vars(original_code_lines, line_number_to_matches_map):
    """
    خطوط کد پایتون را می‌گیرد و رشته‌های مشخص شده (بر اساس نگاشت شماره خط و مقدار Snippet)
    را با نام متغیرهای پایتون متناظر جایگزین می‌کند.
    """
    new_lines = []
    snippet_value_to_variable_name = {}
    snippet_value_to_yaml_key = {}

    # پر کردن نگاشت‌ها بر اساس اطلاعاتی که از YAML با Snippet استخراج شده است.
    for line_matches in line_number_to_matches_map.values():
        for match_info in line_matches:
            if isinstance(match_info.get('snippet_value'), str):
                snippet_value = match_info['snippet_value']
                yaml_key = match_info['key']
                snippet_value_to_variable_name[snippet_value] = generate_variable_name(yaml_key)
                snippet_value_to_yaml_key[snippet_value] = yaml_key

    print(f"\nDebug: Snippet Value to Python Variable Name Map: {snippet_value_to_variable_name}")

    # پردازش خط به خط کد اصلی
    for line_num, line in enumerate(original_code_lines, 1): # شماره خط از 1 شروع می‌شود
        current_line = line
        modified_line = line

        if line_num in line_number_to_matches_map:
            matches_info_on_this_line = line_number_to_matches_map[line_num]

            all_quoted_matches_in_line = []
            all_quoted_matches_in_line.extend(list(MULTI_LINE_STRING_REGEX.finditer(current_line)))
            all_quoted_matches_in_line.extend(list(SINGLE_LINE_STRING_REGEX.finditer(current_line)))

            # پردازش match‌های پیدا شده در خط از راست به چپ برای جایگزینی ایمن
            all_quoted_matches_in_line.sort(key=lambda match: match.start(), reverse=True)

            for match in all_quoted_matches_in_line:
                quoted_text = match.group(0)

                evaluated_string_content = None
                try:
                    evaluated_string_content = eval(quoted_text)
                except Exception as e:
                    print(f"  Debug: Line {line_num}: Failed to evaluate source string literal '{quoted_text.strip()}'. Error: {e}. Skipping match check for this quoted string.")
                    continue

                # --- منطق تطابق به‌روز شده با استفاده از مقدار Snippet ---
                matching_snippet_value = None
                matching_yaml_key = None

                if isinstance(evaluated_string_content, str):
                     if evaluated_string_content in snippet_value_to_yaml_key:
                          matching_snippet_value = evaluated_string_content
                          matching_yaml_key = snippet_value_to_yaml_key[matching_snippet_value]

                if matching_snippet_value: # اگر یک مقدار Snippet تطابق پیدا کرد
                    python_variable_name = snippet_value_to_variable_name[matching_snippet_value]

                    start, end = match.span()

                    # جایگزینی عبارت کوتیشن‌دار با نام متغیر پایتون
                    modified_line = modified_line[:start] + python_variable_name + modified_line[end:]

                    print(f"  Debug: Line {line_num}: *** Replaced '{quoted_text.strip()}' (evaluated to '{evaluated_string_content}') with '{python_variable_name}' based on YAML snippet match (key '{matching_yaml_key}') ***")

                else:
                    print(f"  Debug: Line {line_num}: Found source string literal '{quoted_text.strip()}' (evaluated to '{evaluated_string_content}'), but its value did not match any expected YAML snippet value for replacement.")


            new_lines.append(modified_line)
        else:
            new_lines.append(current_line)

    return "".join(new_lines)


# --- تعریف تابع اصلی تغییریافته ---
def generate_template_from_yaml(yaml_filepath: str, original_py_filepath: str):
    """
    یک فایل قالب Jinja2 را بر اساس اطلاعات موجود در یک فایل YAML تولید می‌کند.
    """

    if not os.path.exists(yaml_filepath):
        print(f"خطا: فایل YAML ورودی پیدا نشد: {yaml_filepath}")
        return

    print(f"پردازش فایل YAML: {yaml_filepath}")

    # --- مرحله 1: خواندن فایل YAML و ایجاد نگاشت شماره خط به اطلاعات رشته/Snippet ---

    # نگاشت: شماره خط اصلی -> لیستی از {key, value, snippet_value}
    line_number_to_matches_map = {}
    yaml_keys_list = [] # برای ساخت هدر Jinja

    try:
        # --- خواندن YAML به صورت متنی برای دسترسی به کامنت‌ها ---
        yaml_lines_raw = []
        with open(yaml_filepath, 'r', encoding='utf-8') as yf_raw:
            yaml_lines_raw = yf_raw.readlines()

        # --- پارس استاندارد YAML برای داده‌های کلید/مقدار (برای گرفتن مقادیر نهایی) ---
        yaml_data = {}
        try:
            with open(yaml_filepath, 'r', encoding='utf-8') as yf:
                # از لودر استاندارد استفاده می‌کنیم چون فقط به کلید/مقدار نیاز داریم، نه کامنت‌ها در این مرحله از پارس
                yaml_data = yaml.safe_load(yf) or {}
        except Exception as e:
             print(f"خطا در پارس YAML استاندارد از فایل {yaml_filepath}: {e}")
             return # در صورت خطا در پارس استاندارد نمی‌توان ادامه داد

        if isinstance(yaml_data, dict):
            # کلیدهایی که مقدارشان رشته است را برای هدر Jinja جمع می‌کنیم
            yaml_keys_list = [key for key, value in yaml_data.items() if isinstance(value, str) and key != 'customizable_items']


            # --- ایجاد نگاشت با استفاده از اطلاعات کلید/مقدار و کامنت‌ها ---
            current_occurrence_info = [] # لیست موقت برای نگهداری اطلاعات رخدادها تا رسیدن به کلید/مقدار

            for i, yaml_line_text in enumerate(yaml_lines_raw):
                # اگر خط یک کامنت رخداد است (# - ...)
                match_occurrence_comment = YAML_OCCURRENCE_COMMENT_REGEX.search(yaml_line_text)
                if match_occurrence_comment:
                    original_line_num = int(match_occurrence_comment.group(1))
                    # متن کامل Snippet با کوتیشن از کامنت
                    quoted_snippet_text_full_match = match_occurrence_comment.group(0)
                    # استخراج فقط قسمت کوتیشن دار Snippet
                    snippet_match_in_comment = SINGLE_LINE_STRING_REGEX.search(quoted_snippet_text_full_match) or MULTI_LINE_STRING_REGEX.search(quoted_snippet_text_full_match)

                    evaluated_snippet_value = None
                    if snippet_match_in_comment:
                         quoted_snippet_literal = snippet_match_in_comment.group(0)
                         try:
                             # ارزیابی متن Snippet برای به دست آوردن مقدار واقعی رشته
                             evaluated_snippet_value = eval(quoted_snippet_literal)
                         except Exception as e:
                             print(f"Warning: Failed to evaluate snippet string literal from YAML comment: '{quoted_snippet_literal}'. Error: {e}. This snippet cannot be used for matching.")
                             evaluated_snippet_value = None # مطمئن می‌شویم که مقدار نامعتبر کنار گذاشته شود


                    if evaluated_snippet_value is not None: # فقط اگر Snippet با موفقیت ارزیابی شد
                        # ذخیره اطلاعات رخداد (شماره خط و مقدار Snippet ارزیابی شده)
                        current_occurrence_info.append({'line_num': original_line_num, 'snippet_value': evaluated_snippet_value})

                    continue # برو به خط بعدی YAML

                # اگر خط یک کامنت یا خط خالی نیست و با # Occurrences شروع نمی‌شود
                # و همچنین نباید بخش customizable_items باشد (اگر فایل نهایی داده شده)
                if yaml_line_text.strip() and not yaml_line_text.strip().startswith('#') and not yaml_line_text.strip().startswith('customizable_items:'):
                    # این خط باید یک جفت کلید:مقدار باشد.
                    try:
                        key_match = re.match(r'^\s*(\w+)\s*:', yaml_line_text)
                        if key_match:
                            yaml_key = key_match.group(1)

                            # اگر این کلید در داده‌های پارس شده (yaml_data) وجود دارد و مقدار آن رشته است
                            if yaml_key in yaml_data and isinstance(yaml_data[yaml_key], str):
                                string_value = yaml_data[yaml_key]

                                # اضافه کردن این کلید/مقدار و اطلاعات Snippet به نگاشت برای تمام رخدادهای جمع‌آوری شده
                                for occurrence_info in current_occurrence_info:
                                    line_num_from_occurrence = occurrence_info['line_num']
                                    snippet_value = occurrence_info['snippet_value'] # مقدار Snippet ارزیابی شده

                                    if line_num_from_occurrence not in line_number_to_matches_map:
                                        line_number_to_matches_map[line_num_from_occurrence] = []

                                    # اضافه کردن اطلاعات کامل match به لیست مربوط به این شماره خط
                                    line_number_to_matches_map[line_num_from_occurrence].append({
                                        'key': yaml_key,
                                        'value': string_value, # مقدار YAML
                                        'snippet_value': snippet_value # مقدار Snippet از کامنت
                                    })

                                # بعد از استفاده، لیست اطلاعات رخدادهای جمع‌آوری شده را پاک می‌کنیم
                                current_occurrence_info = []

                    except Exception as e:
                        print(f"هشدار: خطا در پارس خط کلید/مقدار از YAML خام: {yaml_line_text.strip()}. خطا: {e}")
                        continue # برو به خط بعدی YAML

            print(f"نگاشت شماره خطوط به اطلاعات رشته/Snippet ({len(line_number_to_matches_map)} خط با تطابق پیدا شد).")

        elif yaml_data is None:
            print("فایل YAML خالی است. هیچ رشته‌ای برای جایگزینی وجود ندارد.")
            # حتی اگر خالی باشد، باید فایل Jinja خالی با هدر متغیرهای خالی تولید کنیم؟
            # یا فقط پیام خطا بدهیم؟ فعلا فرض می‌کنیم باید یک فایل Jinja حتی خالی تولید کنیم.
            yaml_keys_list = [] # مطمئن شویم که لیست کلیدها خالی است
            line_number_to_matches_map = {} # مطمئن شویم نگاشت خالی است

        else:
            print(f"هشدار: محتوای فایل YAML در {yaml_filepath} از نوع دیکشنری نیست. نمی‌توان رشته‌ها را نگاشت کرد.")
            return # در این حالت ادامه منطقی نیست

    except FileNotFoundError:
        print(f"خطا: فایل YAML ورودی پیدا نشد (در حین پردازش داخلی): {yaml_filepath}")
        return
    except Exception as e:
        print(f"خطا در خواندن یا پارس کردن فایل YAML: {yaml_filepath}: {e}")
        return


    # --- مرحله 2: تعیین مسیر فایل پایتون اصلی ---
    # فرض می‌کنیم ساختار پوشه فایل پایتون اصلی متناظر با ساختار پوشه فایل YAML است.
    # مثلا اگر YAML ورودی در src/templates_config/subdir/config.yaml باشد،
    # فایل پایتون اصلی در src/bot_templates_to_find_strings_for_yaml_in_templates_config/subdir/original_code.py است.

    # پیدا کردن مسیر نسبی فایل YAML نسبت به پوشه templates_config
    # ابتدا مسیر مطلق templates_config را پیدا کنیم.
    # TARGET_CONFIG_DIR که در ابتدای generate_templates_and_configs.py بود، مناسب است.
    TARGET_CONFIG_DIR = os.path.join(SRC_DIR, 'templates_config')
    if not os.path.exists(TARGET_CONFIG_DIR):
         print(f"خطا: پوشه مبنا برای فایل‌های پیکربندی پیدا نشد: {TARGET_CONFIG_DIR}")
         return

    # بررسی کنیم که فایل YAML ورودی واقعا زیر TARGET_CONFIG_DIR است یا خیر
    try:
        relative_yaml_path = os.path.relpath(yaml_filepath, TARGET_CONFIG_DIR)
        if relative_yaml_path.startswith('..'): # اگر فایل خارج از پوشه templates_config است
             print(f"خطا: فایل YAML ورودی ({yaml_filepath}) باید در زیرپوشه‌های {TARGET_CONFIG_DIR} قرار داشته باشد.")
             return
    except ValueError: # در ویندوز ممکن است رخ دهد اگر درایوها متفاوت باشند
         print(f"خطا در محاسبه مسیر نسبی فایل YAML ورودی ({yaml_filepath}) نسبت به {TARGET_CONFIG_DIR}. آیا درایو آن‌ها یکی است؟")
         return


    # ساخت مسیر فایل پایتون اصلی با جایگزینی پوشه مبنا
    SOURCE_TEMPLATES_STRUCTURE_DIR_BASE = os.path.join(SRC_DIR, 'bot_templates_to_find_strings_for_yaml_in_templates_config')
    # نام فایل YAML بدون پسوند
    yaml_filename_base = os.path.splitext(os.path.basename(yaml_filepath))[0]

    # جایگزینی جداکننده‌های مسیر در مسیر نسبی YAML برای ساخت مسیر فایل پایتون اصلی
    # و اضافه کردن نام فایل پایتون اصلی (بر اساس نام فایل YAML بدون پسوند و جایگزینی زیرخط)
    # و اضافه کردن پسوند .py
    # مثال: relative_yaml_path = subdir/config.yaml
    # yaml_filename_base = config
    # Предполагаемое نام فایل پایتون: subdir/config.py
    # برای ساخت مسیر فایل پایتون، نیاز داریم نگاشتی بین نام فایل YAML و نام فایل پایتون اصلی داشته باشیم
    # در رویکرد قبلی، نام فایل YAML از نام فایل پایتون اصلی مشتق می‌شد (جایگزینی \ با _ و تغییر پسوند)
    # حالا باید برعکس عمل کنیم. نام فایل YAML با زیرخط‌ها جدا شده است.
    # مثال: noskhe_tahvili_with_start_and_button_to_charmchi_main.yaml
    # نام فایل پایتون اصلی احتمالا: noskhe_tahvili_with_start_and_button_to_charmchi/main.py
    # این نگاشت ۱ به ۱ نیست (زیرپوشه‌ها در نام فایل YAML با زیرخط یکی شده‌اند).
    # برای سادگی، فعلا فرض می‌کنیم نام فایل YAML (قبل از افزودن .yaml) دقیقا برابر است
    # با نام فایل پایتون اصلی بدون پسوند، و مسیر نسبی در پوشه templates_config
    # با مسیر نسبی در پوشه bot_templates_to_find_strings_for_yaml_in_templates_config یکسان است.

    # بازسازی مسیر نسبی اصلی فایل پایتون از نام فایل YAML
    # مثلاً از 'subdir_main' می‌خواهیم به 'subdir/main.py' برسیم.
    # این یک عملیات معکوس جایگزینی زیرخط است و می‌تواند مبهم باشد (آیا زیرخط بخشی از نام فایل بود یا جداکننده پوشه؟)
    # رویکرد امن‌تر این است که مسیر فایل پایتون اصلی را نیز به عنوان ورودی بگیریم.

    # === تغییر پیشنهاد شده: دریافت مسیر فایل پایتون اصلی به عنوان ورودی ===
    # این کار ابهام در بازسازی مسیر را از بین می‌برد.
    # پارسر آرگومان را به‌روز می‌کنیم تا --original_py_file را هم بگیرد.

    # --- مرحله 3: خواندن فایل پایتون اصلی (با مسیر گرفته شده از آرگومان) ---
    # این بخش نیاز به تغییر زیادی ندارد، فقط مسیر ورودی فرق می‌کند.

    # (ادامه تابع generate_template_from_yaml)
    # ... (بعد از خواندن و پارس YAML) ...

    # در اینجا نیاز به مسیر فایل پایتون اصلی داریم که حالا از آرگومان می‌گیریم.
    # فرض کنید مسیر از یک متغیر به نام original_py_filepath آمده است.
    original_code_lines = []
    if not os.path.exists(original_py_filepath):
         print(f"خطا: فایل پایتون اصلی پیدا نشد: {original_py_filepath}")
         return

    try:
        with open(original_py_filepath, 'r', encoding='utf-8') as infile:
            original_code_lines = infile.readlines()
    except Exception as e:
        print(f"خطا در خواندن فایل پایتون اصلی: {original_py_filepath}: {e}")
        return

    # --- مرحله 4: جایگزینی رشته‌ها با نام متغیرهای پایتون در محتوای کد اصلی (خط به خط) ---
    # استفاده از نگاشت line_number_to_matches_map
    # این بخش بدون تغییر باقی می‌ماند.
    templated_code_lines = replace_strings_with_jinja_vars(original_code_lines, line_number_to_matches_map)
    templated_code_content = "".join(templated_code_lines)


    # --- مرحله 5: تولید خطوط متغیر در ابتدای فایل Jinja ---
    # استفاده از yaml_keys_list که قبلا از YAML جمع‌آوری کردیم.
    jinja_header_lines = [
        # حالا باید نام فایل پایتون اصلی و YAML را در کامنت هدر استفاده کنیم.
        f"# This Jinja template is generated from {os.path.relpath(original_py_filepath, PROJECT_ROOT)}",
        f"# Based on strings extracted into {os.path.relpath(yaml_filepath, PROJECT_ROOT)}",
        "", # خط خالی
    ]

    if yaml_keys_list:
        for key in yaml_keys_list:
            variable_name = generate_variable_name(key)
            jinja_header_lines.append(f"{variable_name} = \"{{{{ {key} }}}}\"")
    else:
         jinja_header_lines.append("# No Persian strings found or YAML was empty/invalid.")

    jinja_header = "\n".join(jinja_header_lines) + "\n\n"


    # --- ترکیب هدر و محتوای کد اصلاح شده ---
    final_jinja_content = jinja_header + templated_code_content


    # --- مرحله 6: ذخیره محتوای Jinja در فایل .py.jinja ---
    # مسیر فایل خروجی Jinja باید بر اساس مسیر فایل پایتون اصلی ساخته شود.
    # پیدا کردن مسیر نسبی فایل پایتون اصلی نسبت به پوشه مبنای قالب‌های منبع
    SOURCE_TEMPLATES_STRUCTURE_DIR_BASE = os.path.join(SRC_DIR, 'bot_templates_to_find_strings_for_yaml_in_templates_config')
    try:
        relative_original_py_path = os.path.relpath(original_py_filepath, SOURCE_TEMPLATES_STRUCTURE_DIR_BASE)
        if relative_original_py_path.startswith('..'):
             print(f"خطا: فایل پایتون اصلی ورودی ({original_py_filepath}) باید در زیرپوشه‌های {SOURCE_TEMPLATES_STRUCTURE_DIR_BASE} قرار داشته باشد.")
             return
    except ValueError:
         print(f"خطا در محاسبه مسیر نسبی فایل پایتون اصلی ورودی ({original_py_filepath}) نسبت به {SOURCE_TEMPLATES_STRUCTURE_DIR_BASE}. آیا درایو آن‌ها یکی است؟")
         return

    # ساخت مسیر پوشه مقصد Jinja
    relative_dir_path = os.path.dirname(relative_original_py_path)
    target_jinja_subdir = os.path.join(TARGET_JINJA_TEMPLATES_DIR, relative_dir_path)
    os.makedirs(target_jinja_subdir, exist_ok=True)

    # نام فایل Jinja بر اساس نام فایل پایتون اصلی
    original_py_filename = os.path.basename(original_py_filepath)
    jinja_filename = f"{os.path.splitext(original_py_filename)[0]}.py.jinja"
    jinja_filepath = os.path.join(target_jinja_subdir, jinja_filename)

    print(f"تولید و ذخیره فایل Jinja در: {jinja_filepath}...")

    try:
        with open(jinja_filepath, 'w', encoding='utf-8') as jf:
            jf.write(final_jinja_content)

        print("فایل Jinja با موفقیت تولید شد.")

    except Exception as e:
        print(f"خطا در نوشتن فایل Jinja: {jinja_filepath}: {e}")


# --- تابع اصلی برای اجرای اسکریپت با آرگومان‌های خط فرمان ---
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Generate a Jinja2 template from an original Python file and its corresponding YAML config.')
    parser.add_argument(
        '--yaml_file',
        required=True,
        help='Path to the YAML file generated by the CST script (contains keys, values, and occurrences).'
    )
    parser.add_argument(
        '--original_py_file',
        required=True,
        help='Path to the original Python code file from which the strings were extracted.'
    )

    args = parser.parse_args()

    # --- تغییرات اینجا ---
    # مسیرهای ورودی را به مسیرهای مطلق تبدیل کنید.
    # os.path.abspath مسیر را نسبت به دایرکتوری فعلی که اسکریپت از آن اجرا می‌شود (D:\MyPythonProject\robatsaz)
    # به مسیر مطلق تبدیل می‌کند.
    yaml_filepath_abs = os.path.abspath(args.yaml_file)
    original_py_filepath_abs = os.path.abspath(args.original_py_file)

    # اطمینان حاصل کنید که مسیرهای حل شده در ساختار پروژه منطقی هستند (اختیاری اما توصیه می‌شود)
    # این بررسی کمک می‌کند تا مطمئن شویم فایل‌های ورودی از جای درستی انتخاب شده‌اند.
    TARGET_CONFIG_DIR_ABS = os.path.join(SRC_DIR, 'templates_config')
    SOURCE_TEMPLATES_STRUCTURE_DIR_BASE_ABS = os.path.join(SRC_DIR, 'bot_templates_to_find_strings_for_yaml_in_templates_config')

    try:
        # از relpath برای بررسی اینکه آیا مسیر حل شده درون پوشه‌های مورد انتظار است استفاده کنید.
        if os.path.relpath(yaml_filepath_abs, TARGET_CONFIG_DIR_ABS).startswith('..'):
             print(f"خطا: مسیر فایل YAML ورودی '{yaml_filepath_abs}' در پوشه مورد انتظار '{TARGET_CONFIG_DIR_ABS}' نیست.")
             sys.exit(1)
        if os.path.relpath(original_py_filepath_abs, SOURCE_TEMPLATES_STRUCTURE_DIR_BASE_ABS).startswith('..'):
             print(f"خطا: مسیر فایل پایتون اصلی '{original_py_filepath_abs}' در پوشه مورد انتظار '{SOURCE_TEMPLATES_STRUCTURE_DIR_BASE_ABS}' نیست.")
             sys.exit(1)
    except ValueError:
         print("خطا در حل مسیرهای نسبی برای فایل‌های ورودی. مطمئن شوید که درایو آن‌ها یکی است.")
         sys.exit(1)

    # --- پایان تغییرات ---


    # حالا، مسیرهای مطلق را به تابع اصلی تولید ارسال کنید.
    # شما باید تعریف تابع generate_template_from_yaml را نیز به‌روز کنید
    # تا دو آرگومان (مسیر YAML و مسیر فایل پایتون اصلی) را بپذیرد.
    # (این تغییر در پاسخ قبلی انجام شد: def generate_template_from_yaml(yaml_filepath: str, original_py_filepath: str):)

    generate_template_from_yaml(yaml_filepath_abs, original_py_filepath_abs)
