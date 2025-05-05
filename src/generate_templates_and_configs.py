import os
import subprocess
import sys
import yaml
import re

# مسیر پوشه src (جایی که این اسکریپت قرار دارد)
SRC_DIR = os.path.dirname(os.path.abspath(__file__))
# مسیر ریشه پروژه (یک سطح بالاتر از SRC_DIR)
PROJECT_ROOT = os.path.dirname(SRC_DIR)

# مسیرهای اصلی
SOURCE_TEMPLATES_STRUCTURE_DIR = os.path.join(SRC_DIR, 'bot_templates_to_find_strings_for_yaml_in_templates_config')
TARGET_CONFIG_DIR = os.path.join(SRC_DIR, 'templates_config')
TARGET_JINJA_TEMPLATES_DIR = os.path.join(SRC_DIR, 'bot_templates_for_user_output(jinja)')
PROCESSOR_SCRIPT_PATH = os.path.join(SRC_DIR, 'cst_find_all_persian_string_except_log_comment', 'cst_find_all_persian_string_except_log_comment.py')

# RegEx برای استخراج شماره خط و محتوای Snippet از کامنت‌های رخداد YAML
# مثال: # - src\...\main.py:38: "نمایش وظایف"
# این RegEx سعی می‌کند شماره خط و محتوای داخل آخرین جفت کوتیشن (' یا ") را بعد از ": " استخراج کند.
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
    # این نگاشت دیگر مستقیماً از مقدار رشته YAML استفاده نمی‌کند، بلکه از مقدار Snippet استفاده می‌کند.
    snippet_value_to_variable_name = {} 
    snippet_value_to_yaml_key = {}

    # پر کردن نگاشت‌ها بر اساس اطلاعاتی که از YAML با Snippet استخراج شده است.
    for line_matches in line_number_to_matches_map.values():
        for match_info in line_matches:
            # اطمینان از اینکه مقدار Snippet استخراج و ارزیابی شده و رشته است.
            if isinstance(match_info.get('snippet_value'), str):
                snippet_value = match_info['snippet_value']
                yaml_key = match_info['key']
                snippet_value_to_variable_name[snippet_value] = generate_variable_name(yaml_key)
                snippet_value_to_yaml_key[snippet_value] = yaml_key

    print(f"\nDebug: Snippet Value to Python Variable Name Map: {snippet_value_to_variable_name}") # Debug print فعال

    # پردازش خط به خط کد اصلی
    for line_num, line in enumerate(original_code_lines, 1): # شماره خط از 1 شروع می‌شود
        current_line = line
        modified_line = line 

        if line_num in line_number_to_matches_map:
            # اطلاعات match از فایل YAML برای این شماره خط (شامل کلید، مقدار، و مقدار Snippet ارزیابی شده)
            matches_info_on_this_line = line_number_to_matches_map[line_num]
            #print(f"  Debug: Line {line_num}: Expected matches from YAML (key, value, snippet_value): {[(m['key'], m['value'], m.get('snippet_value')) for m in matches_info_on_this_line]}") # Debug print

            all_quoted_matches_in_line = []
            all_quoted_matches_in_line.extend(list(MULTI_LINE_STRING_REGEX.finditer(current_line)))
            all_quoted_matches_in_line.extend(list(SINGLE_LINE_STRING_REGEX.finditer(current_line)))

            # پردازش match‌های پیدا شده در خط از راست به چپ برای جایگزینی ایمن
            all_quoted_matches_in_line.sort(key=lambda match: match.start(), reverse=True)

            #print(f"  Debug: Line {line_num}: Found {len(all_quoted_matches_in_line)} quoted strings in line.") # Debug print

            for match in all_quoted_matches_in_line:
                quoted_text = match.group(0) # متن کامل شامل کوتیشن (مثال: "سلام")
                
                evaluated_string_content = None
                try:
                    # ارزیابی رشته کوتیشن‌دار در کد اصلی
                    evaluated_string_content = eval(quoted_text)
                except Exception as e:
                    print(f"  Debug: Line {line_num}: Failed to evaluate source string literal '{quoted_text.strip()}'. Error: {e}. Skipping match check for this quoted string.") # Debug print فعال
                    continue 

                # --- منطق تطابق به‌روز شده با استفاده از مقدار Snippet ---
                matching_snippet_value = None
                matching_yaml_key = None

                if isinstance(evaluated_string_content, str):
                    # بررسی اینکه آیا مقدار رشته‌ی ارزیابی شده در کد اصلی
                    # با مقدار یکی از Snippetها در نگاشت ما (برای این یا سایر خطوط) مطابقت دارد.
                    # از نگاشت snippet_value_to_yaml_key استفاده می‌کنیم.
                     if evaluated_string_content in snippet_value_to_yaml_key:
                          matching_snippet_value = evaluated_string_content # این همان مقدار ارزیابی شده است
                          matching_yaml_key = snippet_value_to_yaml_key[matching_snippet_value]

                if matching_snippet_value: # اگر یک مقدار Snippet تطابق پیدا کرد
                    python_variable_name = snippet_value_to_variable_name[matching_snippet_value] # نام متغیر پایتون متناظر

                    start, end = match.span()

                    # جایگزینی عبارت کوتیشن‌دار با نام متغیر پایتون
                    # مثال: 'WELCOME_MESSAGE = "سلام"' -> 'WELCOME_MESSAGE = WELCOME_MSG'
                    modified_line = modified_line[:start] + python_variable_name + modified_line[end:]

                    print(f"  Debug: Line {line_num}: *** Replaced '{quoted_text.strip()}' (evaluated to '{evaluated_string_content}') with '{python_variable_name}' based on YAML snippet match (key '{matching_yaml_key}') ***") # Debug print فعال

                else:
                    print(f"  Debug: Line {line_num}: Found source string literal '{quoted_text.strip()}' (evaluated to '{evaluated_string_content}'), but its value did not match any expected YAML snippet value for replacement.") # Debug print فعال


            # بعد از پردازش تمام match‌ها در این خط، خط تغییر یافته را اضافه می‌کنیم.
            new_lines.append(modified_line)
        else:
            # اگر این خط شامل هیچ رشته استخراج شده‌ای نیست که در YAML آمده باشد، خط اصلی را اضافه می‌کنیم.
            new_lines.append(current_line)

    return "".join(new_lines)


# --- تعریف تابع generate_templates_and_configs ---
def generate_templates_and_configs():
    # ... (مسیرها و چک‌های اولیه بدون تغییر)
    SRC_DIR = os.path.dirname(os.path.abspath(__file__))
    PROJECT_ROOT = os.path.dirname(SRC_DIR)

    SOURCE_TEMPLATES_STRUCTURE_DIR = os.path.join(SRC_DIR, 'bot_templates_to_find_strings_for_yaml_in_templates_config')
    TARGET_CONFIG_DIR = os.path.join(SRC_DIR, 'templates_config')
    TARGET_JINJA_TEMPLATES_DIR = os.path.join(SRC_DIR, 'bot_templates_for_user_output(jinja)')
    PROCESSOR_SCRIPT_PATH = os.path.join(SRC_DIR, 'cst_find_all_persian_string_except_log_comment', 'cst_find_all_persian_string_except_log_comment.py')


    if not os.path.exists(SOURCE_TEMPLATES_STRUCTURE_DIR):
        print(f"خطا: پوشه منبع ساختار پیدا نشد: {SOURCE_TEMPLATES_STRUCTURE_DIR}")
        return

    if not os.path.exists(PROCESSOR_SCRIPT_PATH):
        print(f"خطا: اسکریپت پردازشگر پیدا نشد: {PROCESSOR_SCRIPT_PATH}")
        return

    os.makedirs(TARGET_CONFIG_DIR, exist_ok=True)
    os.makedirs(TARGET_JINJA_TEMPLATES_DIR, exist_ok=True)

    print(f"پیمایش پوشه منبع: {SOURCE_TEMPLATES_STRUCTURE_DIR}")

    for dirpath, _, filenames in os.walk(SOURCE_TEMPLATES_STRUCTURE_DIR):
        for filename in filenames:
            if filename.endswith('.py'):
                input_filepath = os.path.join(dirpath, filename)
                print(f"\nپردازش فایل: {input_filepath}...")

                # --- مرحله 1: پردازش با اسکریپت استخراج و ذخیره در YAML ---
                relative_input_path = os.path.relpath(input_filepath, SOURCE_TEMPLATES_STRUCTURE_DIR)
                output_base_name = relative_input_path.replace(os.sep, '_')
                if output_base_name.lower().endswith('.py'):
                     output_base_name = output_base_name[:-3]

                yaml_filename = f"{output_base_name}.yaml"
                yaml_filepath = os.path.join(TARGET_CONFIG_DIR, yaml_filename)

                print(f"استخراج رشته‌ها و ذخیره در: {yaml_filepath}...")

                try:
                    process_result = subprocess.run(
                        [
                            sys.executable,
                            PROCESSOR_SCRIPT_PATH,
                            '--file', input_filepath,
                            '--output', yaml_filepath
                        ],
                        capture_output=True,
                        encoding='utf-8',
                        check=True
                    )
                    print("استخراج رشته‌ها با موفقیت انجام شد.")

                except subprocess.CalledProcessError as e:
                    print(f"خطا در اجرای اسکریپت پردازشگر برای {filename}: (کد خروج: {e.returncode})")
                    print("--- STDOUT (زیرفرآیند) ---")
                    print(e.stdout)
                    print("--- STDERR (زیرفرآیند) ---")
                    print(e.stderr)
                    print("--------------")
                    continue
                except FileNotFoundError:
                     print(f"خطا: اسکریپت پردازشگر در مسیر {PROCESSOR_SCRIPT_PATH} پیدا نشد.")
                     return
                except Exception as e:
                    print(f"خطا در اجرای زیرفرآیند پردازشگر برای {input_filepath}: {e}")
                    continue


                # --- مرحله 2: خواندن فایل YAML و ایجاد نگاشت شماره خط به اطلاعات رشته/Snippet ---

                # نگاشت: شماره خط اصلی -> لیستی از {key, value, snippet_value}
                line_number_to_matches_map = {} 
                yaml_keys_list = [] 
                yaml_data = {} 

                if os.path.exists(yaml_filepath):
                    try:
                        # --- پارس استاندارد YAML برای داده‌های کلید/مقدار (پاس اول) ---
                        with open(yaml_filepath, 'r', encoding='utf-8') as yf:
                             yaml_data = yaml.safe_load(yf) or {} 

                        if isinstance(yaml_data, dict):
                            yaml_keys_list = list(yaml_data.keys())

                            # --- خواندن YAML به صورت متنی برای دسترسی به کامنت‌ها (پاس دوم) ---
                            yaml_lines_raw = []
                            with open(yaml_filepath, 'r', encoding='utf-8') as yf_raw:
                                yaml_lines_raw = yf_raw.readlines()

                            # --- ایجاد نگاشت با استفاده از اطلاعات کلید/مقدار و کامنت‌ها ---
                            # این بار اطلاعات شامل key, value و evaluated_snippet_value است.
                            current_occurrence_info = [] # لیست موقت برای نگهداری اطلاعات رخدادها تا رسیدن به کلید/مقدار

                            for i, yaml_line_text in enumerate(yaml_lines_raw):
                                # اگر خط یک کامنت رخداد است (# - ...)
                                match_occurrence_comment = YAML_OCCURRENCE_COMMENT_REGEX.search(yaml_line_text)
                                if match_occurrence_comment:
                                    original_line_num = int(match_occurrence_comment.group(1))
                                    quoted_snippet_text = match_occurrence_comment.group(0).split(':', 2)[2].strip() # متن کامل Snippet با کوتیشن
                                    
                                    evaluated_snippet_value = None
                                    try:
                                        # ارزیابی متن Snippet برای به دست آوردن مقدار واقعی رشته
                                        evaluated_snippet_value = eval(quoted_snippet_text)
                                    except Exception as e:
                                        print(f"Warning: Failed to evaluate snippet string from YAML comment: '{quoted_snippet_text}'. Error: {e}. This snippet cannot be used for matching.")
                                        # اگر ارزیابی Snippet ناموفق بود، آن را به لیست رخداد اضافه نمی‌کنیم چون نمی‌توانیم از آن برای تطابق استفاده کنیم.
                                        continue 

                                    # ذخیره اطلاعات رخداد (شماره خط و مقدار Snippet ارزیابی شده)
                                    current_occurrence_info.append({'line_num': original_line_num, 'snippet_value': evaluated_snippet_value})
                                    continue # برو به خط بعدی YAML

                                # اگر خط یک کامنت یا خط خالی نیست و با # Occurrences شروع نمی‌شود
                                if yaml_line_text.strip() and not yaml_line_text.strip().startswith('#'):
                                    # این خط باید یک جفت کلید:مقدار باشد.
                                    try:
                                        # استخراج کلید از ابتدای خط متنی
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
                                                    # این شامل کلید، مقدار YAML و مقدار Snippet ارزیابی شده است.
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

                                # اگر به اینجا رسیدیم یعنی خطی غیرمنتظره در YAML وجود دارد که کامنت رخداد یا کلید/مقدار نیست
                                if yaml_line_text.strip() and not yaml_line_text.strip().startswith('# Occurrences:'):
                                     print(f"هشدار: خط غیرمنتظره در فایل YAML: {yaml_line_text.strip()}")


                            print(f"نگاشت شماره خطوط به اطلاعات رشته/Snippet ({len(line_number_to_matches_map)} خط با تطابق پیدا شد).")

                        elif yaml_data is None:
                            print("فایل YAML خالی است. هیچ رشته‌ای برای جایگزینی وجود ندارد.")
                        else:
                            print(f"هشدار: محتوای فایل YAML در {yaml_filepath} از نوع دیکشنری نیست. نمی‌توان رشته‌ها را نگاشت کرد.")

                    except Exception as e:
                        print(f"خطا در خواندن یا پارس کردن فایل YAML: {yaml_filepath}: {e}")
                        continue
                else:
                     print(f"هشدار: فایل YAML مورد انتظار پیدا نشد: {yaml_filepath}. نمی‌توان رشته‌ها را برای تولید فایل Jinja نگاشت کرد.")
                     continue


                # --- مرحله 3: خواندن فایل پایتون اصلی ---
                original_code_lines = []
                try:
                    with open(input_filepath, 'r', encoding='utf-8') as infile:
                         original_code_lines = infile.readlines() 
                except Exception as e:
                    print(f"خطا در خواندن فایل پایتون اصلی: {input_filepath}: {e}")
                    continue

                # --- مرحله 4: جایگزینی رشته‌ها با نام متغیرهای پایتون در محتوای کد اصلی (خط به خط) ---
                # استفاده از نگاشت line_number_to_matches_map
                templated_code_lines = replace_strings_with_jinja_vars(original_code_lines, line_number_to_matches_map)
                templated_code_content = "".join(templated_code_lines)


                # --- مرحله 5: تولید خطوط متغیر در ابتدای فایل Jinja ---
                jinja_header_lines = [
                    f"# This Jinja template is generated from {os.path.relpath(input_filepath, PROJECT_ROOT)}",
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
                relative_dir_path = os.path.relpath(dirpath, SOURCE_TEMPLATES_STRUCTURE_DIR)
                target_jinja_subdir = os.path.join(TARGET_JINJA_TEMPLATES_DIR, relative_dir_path)
                os.makedirs(target_jinja_subdir, exist_ok=True)

                jinja_filename = f"{os.path.splitext(filename)[0]}.py.jinja"
                jinja_filepath = os.path.join(target_jinja_subdir, jinja_filename)

                print(f"تولید و ذخیره فایل Jinja در: {jinja_filepath}...")

                try:
                    with open(jinja_filepath, 'w', encoding='utf-8') as jf:
                        jf.write(final_jinja_content)

                    print("فایل Jinja با موفقیت تولید شد.")

                except Exception as e:
                    print(f"خطا در نوشتن فایل Jinja: {jinja_filepath}: {e}")


    print("\nعملیات تولید فایل‌های YAML و Jinja به پایان رسید.")

# اجرای تابع اصلی
if __name__ == "__main__":
    generate_templates_and_configs()