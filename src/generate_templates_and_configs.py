import os
import sys
import yaml # برای خواندن فایل‌های YAML
import re # برای پردازش رشته‌ها و کامنت‌ها
import argparse # برای مدیریت آرگومان‌های خط فرمان
import ast # برای ارزیابی Literal Stringها (برای موارد ساده)
from jinja2 import Environment, FileSystemLoader # برای تولید قالب Jinja

# --- تنظیم مسیرهای پیش‌فرض بر اساس محل قرارگیری اسکریپت ---
SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR) # ریشه پروژه (مثلاً D:\MyPythonProject\robatsaz)

# پوشه حاوی کدهای پایتون اصلی قالب‌ها (ورودی این اسکریپت)
SOURCE_TEMPLATES_STRUCTURE_DIR_DEFAULT = os.path.join(SRC_DIR, 'bot_templates_to_find_strings_for_yaml_in_templates_config')
# پوشه حاوی فایل‌های پیکربندی YAML (ورودی دیگر این اسکریپت)
TARGET_CONFIG_DIR_DEFAULT = os.path.join(SRC_DIR, 'templates_config')
# پوشه مقصد برای فایل‌های قالب Jinja تولید شده (خروجی این اسکریپت)
TARGET_JINJA_TEMPLATES_DIR_DEFAULT = os.path.join(SRC_DIR, 'bot_templates_for_user_output(jinja)')


# --- RegEx برای استخراج اطلاعات از کامنت‌های رخداد YAML ---
# مثال: # - src\...\main.py:38: "نمایش وظایف"
# این RegEx شماره خط و محتوای داخل آخرین جفت کوتیشن (' یا ") را بعد از ": " استخراج می‌کند.
YAML_OCCURRENCE_COMMENT_REGEX = re.compile(r'''^#\s*-\s*[^:]*:(\d+):?\s*(['"])(.*?)\2$''') # ? after : for safety

# --- RegEx برای پیدا کردن رشته‌های تک‌خطی و چندخطی در کد پایتون اصلی ---
SINGLE_LINE_STRING_REGEX = re.compile(r'''(['"])(?:(?!\1)[^\\?]|\\.)*\1''')
MULTI_LINE_STRING_REGEX = re.compile(r'''(['"]{3})(?:(?!\1)(.|\n)|\\.)*\1''', re.DOTALL)


# Helper function to generate variable name from YAML key
def generate_variable_name(yaml_key):
    """تبدیل یک کلید YAML به نام متغیر پایتون (UPPER_SNAKE_CASE)."""
    return str(yaml_key).upper()


# Helper function to extract raw string content from quoted literal (removes quotes and handles escapes)
# This needs to replicate how the CST script extracts the actual string value.
# For simple strings, ast.literal_eval(quoted_text) works.
# For f-strings/concatenated strings, the CST script reconstructs.
# A simpler approach here is to get the raw text inside quotes from original code.
def get_raw_string_content_from_quoted_literal(quoted_text: str) -> str:
     """Attempts to extract the raw string value from a Python quoted literal."""
     try:
          # Use ast.literal_eval for simple cases (handles escapes)
          # This won't work for f-strings or complex concatenated strings with non-literals.
          return ast.literal_eval(quoted_text)
     except Exception:
          # For f-strings or complex cases, return the content inside quotes as is
          # This is a fallback and might not be accurate for complex escapes or f-strings.
          # Let's just return the quoted text itself for raw comparison later.
          return quoted_text # Return the original quoted text including quotes

# --- تابع کمکی برای جایگزینی رشته‌های اصلی در کد با نام متغیرهای پایتون ---
# این تابع محتوای کد پایتون را می‌گیرد و رشته‌های متناظر با snippetهای YAML را جایگزین می‌کند.
# تغییر: تطابق بر اساس مقایسه رشته خام snippet از YAML و رشته خام پیدا شده در کد اصلی.
def replace_strings_with_jinja_vars(original_code_lines, line_number_to_matches_map, snippet_value_to_variable_name):
    """
    خطوط کد پایتون اصلی را می‌گیرد و رشته‌های مشخص شده را با نام متغیرهای Jinja2/پایتون جایگزین می‌کند.
    تطابق بر اساس مقایسه رشته خام snippet از YAML و رشته خام پیدا شده در کد اصلی انجام می‌شود.
    """
    new_lines = []
    # نگاشت snippet_value به نام متغیر پایتون توسط تابع فراخوانی‌کننده ساخته شده و پاس داده می‌شود.

    for line_num, line in enumerate(original_code_lines, 1): # شماره خطوط از 1 شروع می‌شود
        current_line = line
        modified_line = list(current_line) # استفاده از لیست برای جایگزینی آسان‌تر کاراکترها

        if line_num in line_number_to_matches_map:
            matches_info_on_this_line = line_number_to_matches_map[line_num]

            # پیدا کردن تمام رشته‌های کوتیشن‌دار در این خط
            all_quoted_matches_in_line = []
            all_quoted_matches_in_line.extend(list(MULTI_LINE_STRING_REGEX.finditer(current_line)))
            all_quoted_matches_in_line.extend(list(SINGLE_LINE_STRING_REGEX.finditer(current_line)))

            # پردازش matchها از راست به چپ برای جلوگیری از مشکلات اندیس پس از جایگزینی
            all_quoted_matches_in_line.sort(key=lambda match: match.start(), reverse=True)

            for match in all_quoted_matches_in_line:
                quoted_text = match.group(0) # رشته کامل کوتیشن‌دار (مثلاً "Hello" یا f"User {name}")
                start, end = match.span()

                # *** تغییر: استفاده از همان مقدار snippet خام از YAML برای تطابق ***
                # مقدار snippet_value در line_number_to_matches_map (که از کامنت YAML آمده)
                # در کد CST هم شامل Placeholderها برای f-stringها بود.
                # در اینجا، ما نیاز داریم مقایسه کنیم آیا این `quoted_text` از کد اصلی
                # معادل `snippet_value` از YAML است.
                # تطابق دقیق رشته خام (از جمله کوتیشن‌ها) یا تلاش برای ارزیابی مشابه CST?
                # برای ساده‌سازی و حل خطای eval، بیایید مقدار `quoted_text` (شامل کوتیشن‌ها) را با `snippet_value` از YAML مقایسه کنیم.
                # این ممکن است در مواردی که کوتیشن‌ها در YAML با کد اصلی فرق دارند (', ") مشکل ایجاد کند.
                # اما snippet_value در YAML هم با کوتیشن ذخیره شده بود، پس مقایسه مستقیم خام منطقی‌تر است.
                # Let's get the raw content *inside* quotes from the original code for comparison.
                # This requires replicating some CST logic or assuming simple cases.
                # A simpler approach is to use the raw `quoted_text` directly for comparison.

                # Find if this raw quoted string matches any snippet_value for this line in the map
                matching_snippet_value = None
                for match_info in matches_info_on_this_line:
                    # *** تغییر: تطابق بر اساس مقدار snippet_value (ارزیابی شده از کامنت YAML)
                    # با مقدار ارزیابی شده رشته در کد اصلی (با استفاده از get_raw_string_content_from_quoted_literal) ***
                    # این تابع سعی می‌کند مقدار واقعی رشته را برگرداند، مشابه کاری که CST می‌کند.
                    original_evaluated_content = get_raw_string_content_from_quoted_literal(quoted_text)

                    if match_info.get('snippet_value') == original_evaluated_content:
                         matching_snippet_value = match_info.get('snippet_value')
                         break # تطابق پیدا شد برای این رشته در این خط

                # اگر یک مقدار snippet تطابق پیدا کرد و نام متغیر متناظرش را داریم
                if matching_snippet_value is not None and matching_snippet_value in snippet_value_to_variable_name:
                     python_variable_name = snippet_value_to_variable_name[matching_snippet_value]

                     # جایگزینی کاراکترها در لیست representation خط
                     # جایگزینی کل رشته کوتیشن‌دار با نام متغیر Jinja
                     replacement_string = f"{{{{ {python_variable_name} }}}}" # سینتکس Jinja
                     modified_line[start:end] = list(replacement_string) # جایگزینی slice با لیست کاراکترهای نام متغیر + سینتکس Jinja

                # else:
                #    print(f"  Debug: Line {line_num}: Found source string literal '{quoted_text.strip()[:50]}...' (evaluated to '{original_evaluated_content}'), but its value did not match any expected YAML snippet value for replacement on this line.")


            new_lines.append("".join(modified_line)) # ترکیب کاراکترها به رشته
        else:
            new_lines.append(current_line)

    return "".join(new_lines)


# --- تابع اصلی پردازش یک جفت فایل (فایل پایتون اصلی + فایل YAML) و تولید قالب Jinja ---
# این تابع حاوی منطق اصلی است که قبلاً در بخش single-file در main بود.
def process_single_template_pair(original_py_filepath: str, yaml_filepath: str, target_jinja_filepath: str) -> bool:
    """
    یک فایل پایتون اصلی و فایل پیکربندی YAML متناظر آن را پردازش کرده
    و یک قالب Jinja2 تولید می‌کند.
    """
    print(f"\n⚙️ پردازش جفت قالب: {os.path.relpath(original_py_filepath, PROJECT_ROOT)} <-> {os.path.relpath(yaml_filepath, PROJECT_ROOT)}")
    print(f"➡️ خروجی Jinja در مسیر: {os.path.relpath(target_jinja_filepath, PROJECT_ROOT)}")

    # --- اعتبارسنجی مسیر فایل‌ها ---
    if not os.path.isfile(original_py_filepath):
        print(f"❌ خطا: فایل پایتون اصلی پیدا نشد: {original_py_filepath}")
        return False
    if not os.path.isfile(yaml_filepath):
        print(f"❌ خطا: فایل YAML پیکربندی پیدا نشد: {yaml_filepath}")
        return False

    # --- مرحله 1: خواندن فایل YAML و ایجاد نگاشت‌های لازم ---
    line_number_to_matches_map = {} # شماره خط اصلی -> لیستی از {key, snippet_value}
    yaml_keys_list = [] # برای متغیرهای هدر Jinja (کلیدهای اصلی از YAML)
    snippet_value_to_variable_name = {} # نگاشت مقدار snippet (ارزیابی شده) به نام متغیر پایتون

    try:
        # خواندن محتوای فایل YAML به صورت خط به خط (برای دسترسی به کامنت‌ها)
        yaml_lines_raw = []
        with open(yaml_filepath, 'r', encoding='utf-8') as yf_raw:
            yaml_lines_raw = yf_raw.readlines()

        # پارس استاندارد YAML برای داده‌های کلید/مقدار (برای گرفتن مقادیر نهایی و کلیدها)
        yaml_data = {}
        try:
            with open(yaml_filepath, 'r', encoding='utf-8') as yf:
                # استفاده از SafeLoader برای امنیت
                yaml_data = yaml.safe_load(yf) or {}
        except Exception as e:
             print(f"❌ خطا در پارس YAML استاندارد از فایل {yaml_filepath}: {e}")
             return False

        if isinstance(yaml_data, dict):
            # جمع‌آوری کلیدهایی که مقدارشان رشته است (به جز customizable_items) برای هدر Jinja
            yaml_keys_list = [key for key, value in yaml_data.items() if isinstance(value, str) and key != 'customizable_items']

            # --- ایجاد نگاشت با استفاده از داده‌های کلید/مقدار و کامنت‌های رخداد ---
            current_occurrence_info_list = [] # لیست موقت برای نگهداری اطلاعات رخدادها تا رسیدن به کلید/مقدار

            for i, yaml_line_text in enumerate(yaml_lines_raw):
                # اگر خط یک کامنت رخداد است (# - ...)
                match_occurrence_comment = YAML_OCCURRENCE_COMMENT_REGEX.search(yaml_line_text)
                if match_occurrence_comment:
                    # استخراج شماره خط و محتوای داخل کوتیشن از کامنت
                    original_line_num = int(match_occurrence_comment.group(1))
                    quoted_snippet_literal_in_comment = match_occurrence_comment.group(3) # Content inside quotes

                    evaluated_snippet_value = None
                    try:
                        # *** تغییر: سعی در ارزیابی محتوای داخل کوتیشن از کامنت YAML ***
                        # این همان خطی بود که باعث خطا می‌شد. اگر شامل {} باشد، eval شکست می‌خورد.
                        # بیایید همینجا سعی کنیم آن را ارزیابی کنیم و اگر شکست خورد، از آن snippet صرف نظر کنیم.
                        # این همان منطق قبلی است که هشدار می‌داد.
                        # Example: if content is '✅ کارمند {user} حذف شد.', eval("'" + content + "'") fails
                        # The CST script puts the RECONSTRUCTED string (with placeholders) in the comment.
                        # We NEED to match this RECONSTRUCTED string with the original code.
                        # Let's evaluate the content inside the quotes from the YAML comment using ast.literal_eval
                        # This will fail for strings with f-string placeholders {}
                        # We will use this as the 'snippet_value' for matching.
                        evaluated_snippet_value = ast.literal_eval(f"'{quoted_snippet_literal_in_comment}'")

                    except Exception as e:
                         print(f"⚠️ هشدار: نتوانستیم snippet string literal از کامنت YAML را ارزیابی کنیم: '{quoted_snippet_literal_in_comment}'. خطا: {e}. این snippet برای تطابق استفاده نخواهد شد.")
                         # Set to None if evaluation fails
                         evaluated_snippet_value = None

                    if evaluated_snippet_value is not None: # Only if snippet was successfully evaluated
                         # Store the evaluated snippet value for later matching
                         current_occurrence_info_list.append({
                             'line_num': original_line_num,
                             'snippet_value': evaluated_snippet_value, # Store evaluated value
                             # key is not available here
                         })

                    continue # Go to the next YAML line

                # If line is not a comment or line break, and not starting with # and not customizable_items:
                if yaml_line_text.strip() and not yaml_line_text.strip().startswith('#') and not yaml_line_text.strip().startswith('customizable_items:'):
                    # This line should be a key: value pair.
                    try:
                        key_match = re.match(r'^\s*(\w+)\s*:', yaml_line_text)
                        if key_match:
                            yaml_key = key_match.group(1)

                            # If this key exists in parsed data and its value is a string
                            if yaml_key in yaml_data and isinstance(yaml_data[yaml_key], str):
                                # The YAML value (yaml_data[yaml_key]) is the final string value,
                                # used by the bot. The snippet_value from comment is used for replacement logic.

                                # Add this key to the mapping for all collected occurrences before this key
                                for occurrence_info in current_occurrence_info_list:
                                    line_num_from_occurrence = occurrence_info['line_num']
                                    snippet_value_from_occurrence = occurrence_info['snippet_value'] # Evaluated snippet value

                                    if line_num_from_occurrence not in line_number_to_matches_map:
                                        line_number_to_matches_map[line_num_from_occurrence] = []

                                    # Add match info to the list for this line number
                                    # We need the key and the snippet_value for replacement logic
                                    match_info = {
                                        'key': yaml_key,
                                        'snippet_value': snippet_value_from_occurrence # Crucial for matching original strings
                                    }
                                    line_number_to_matches_map[line_num_from_occurrence].append(match_info)


                                # After associating, clear the collected occurrence info list
                                current_occurrence_info_list = []

                    except Exception as e:
                        print(f"⚠️ هشدار: خطا در پارس خط کلید/مقدار از YAML خام: {yaml_line_text.strip()}. خطا: {e}")
                        continue # Go to the next YAML line

            # Build the snippet_value_to_variable_name map needed by replace_strings_with_jinja_vars
            # Iterate through the final line_number_to_matches_map to get all unique snippet values and their keys
            snippet_value_to_key_map = {} # Store unique snippet_value -> key mapping
            snippet_value_to_variable_name = {} # Store unique snippet_value -> variable_name mapping

            for matches_list in line_number_to_matches_map.values():
                for match_info in matches_list:
                    snippet_value = match_info.get('snippet_value')
                    key = match_info.get('key')
                    if snippet_value is not None and key is not None:
                        # Ensure uniqueness based on snippet_value
                        if snippet_value not in snippet_value_to_key_map:
                             snippet_value_to_key_map[snippet_value] = key
                             variable_name = generate_variable_name(key)
                             snippet_value_to_variable_name[snippet_value] = variable_name
                        # else: Warn if same snippet maps to different keys

            print(f"✅ فایل YAML پارس شد. نگاشت رخدادهای رشته برای {len(line_number_to_matches_map)} خط ساخته شد.")

        elif yaml_data is None:
            print("⚠️ فایل YAML خالی است. هیچ رشته‌ای برای جایگزینی وجود ندارد.")
            pass # Continue processing, just generate an empty template

        else:
            print(f"❌ خطا: محتوای فایل YAML در {yaml_filepath} از نوع دیکشنری نیست. نمی‌توان رشته‌ها را نگاشت کرد.")
            return False # Cannot proceed

    except FileNotFoundError:
        print(f"❌ خطا: فایل YAML ورودی پیدا نشد (در حین پردازش داخلی): {yaml_filepath}")
        return False
    except Exception as e:
        print(f"❌ خطا در خواندن یا پارس کردن فایل YAML: {yaml_filepath}: {e}")
        return False


    # --- مرحله 2: خواندن فایل پایتون اصلی ---
    original_code_lines = []
    try:
        with open(original_py_filepath, 'r', encoding='utf-8') as infile:
            original_code_lines = infile.readlines()
    except Exception as e:
        print(f"❌ خطا در خواندن فایل پایتون اصلی: {original_py_filepath}: {e}")
        return False

    # --- مرحله 3: جایگزینی رشته‌ها با سینتکس متغیر Jinja در محتوای کد اصلی ---
    # استفاده از نگاشت line_number_to_matches_map و snippet_value_to_variable_name
    templated_code_content = replace_strings_with_jinja_vars(
        original_code_lines,
        line_number_to_matches_map,
        snippet_value_to_variable_name # نگاشت را پاس می‌دهیم
    )


    # --- مرحله 4: تولید خطوط انتساب متغیر Jinja در ابتدای فایل .py.jinja ---
    jinja_header_lines = [
        # اضافه کردن کامنت در مورد فایل‌های منبع
        f"# این قالب Jinja از فایل {os.path.relpath(original_py_filepath, PROJECT_ROOT)} تولید شده است.",
        f"# بر اساس رشته‌های استخراج شده در فایل {os.path.relpath(yaml_filepath, PROJECT_ROOT)}.",
        "", # خط خالی
    ]

    if yaml_keys_list:
        # مرتب‌سازی کلیدها برای تولید هدر قطعی
        yaml_keys_list.sort()
        for key in yaml_keys_list:
            variable_name = generate_variable_name(key)
            # استفاده از سینتکس متغیر Jinja برای انتساب.
            # مثلاً MSG_NMAISH_OZAIF = "{{ msg_nmaish_ozaif }}"
            jinja_header_lines.append(f"{variable_name} = \"{{{{ {key} }}}}\"") # سینتکس صحیح متغیر Jinja


    else:
         jinja_header_lines.append("# هیچ رشته قابل شخصی‌سازی در فایل YAML پیدا نشد.")

    jinja_header = "\n".join(jinja_header_lines) + "\n\n"


    # --- ترکیب هدر و محتوای کد اصلاح شده ---
    final_jinja_content = jinja_header + templated_code_content


    # --- مرحله 5: ذخیره محتوای Jinja در فایل .py.jinja ---
    try:
        # اطمینان از وجود پوشه مقصد
        os.makedirs(os.path.dirname(target_jinja_filepath), exist_ok=True)

        print(f"💾 در حال تولید و ذخیره فایل Jinja در: {os.path.relpath(target_jinja_filepath, PROJECT_ROOT)}...")

        with open(target_jinja_filepath, 'w', encoding='utf-8') as jf:
            jf.write(final_jinja_content)

        print(f"✅ فایل Jinja با موفقیت تولید شد: {os.path.basename(target_jinja_filepath)}")
        return True # نشان‌دهنده موفقیت

    except Exception as e:
        print(f"❌ خطا در نوشتن فایل Jinja: {target_jinja_filepath}: {e}")
        return False # نشان‌دهنده شکست


# --- تابع اصلی برنامه (بازسازی شده برای پردازش پوشه‌ها به صورت پیش‌فرض) ---
def main():
    parser = argparse.ArgumentParser(
        description='Generate Jinja2 templates from original Python files and their corresponding YAML configs.',
        formatter_class=argparse.RawTextHelpFormatter # املای صحیح
    )

    # --- تعریف آرگومان‌های خط فرمان ---
    # آرگومان‌های اختیاری برای پردازش یک جفت فایل خاص
    parser.add_argument(
        '--original_py_file',
        help='مسیر فایل پایتون اصلی تکی برای پردازش.'
    )
    parser.add_argument(
        '--yaml_file',
        help='مسیر فایل YAML پیکربندی متناظر.'
    )
    parser.add_argument(
        '--target_jinja_file',
        help='مسیر کامل برای ذخیره فایل Jinja خروجی (در حالت تک فایل لازم است).'
    )

    # آرگومان‌ها برای مشخص کردن مسیرهای پوشه‌ها (حالت پیش‌فرض اگر آرگومان‌های تک فایل داده نشوند)
    parser.add_argument(
        '--source_templates_dir',
        help=f'مسیر پوشه منبع حاوی فایل‌های پایتون قالب اصلی برای پردازش بازگشتی. پیش‌فرض: {os.path.relpath(SOURCE_TEMPLATES_STRUCTURE_DIR_DEFAULT, PROJECT_ROOT)}',
        default=SOURCE_TEMPLATES_STRUCTURE_DIR_DEFAULT # مقدار پیش‌فرض
    )
    parser.add_argument(
        '--config_dir',
        help=f'مسیر پوشه حاوی فایل‌های پیکربندی YAML. پیش‌فرض: {os.path.relpath(TARGET_CONFIG_DIR_DEFAULT, PROJECT_ROOT)}',
        default=TARGET_CONFIG_DIR_DEFAULT # مقدار پیش‌فرض
    )
    parser.add_argument(
        '--target_jinja_dir',
        help=f'مسیر پوشه مقصد برای ذخیره فایل‌های قالب Jinja خروجی. پیش‌فرض: {os.path.relpath(TARGET_JINJA_TEMPLATES_DIR_DEFAULT, PROJECT_ROOT)}',
        default=TARGET_JINJA_TEMPLATES_DIR_DEFAULT # مقدار پیش‌فرض
    )


    args = parser.parse_args()

    processed_count = 0
    error_count = 0

    # --- بررسی اینکه آیا آرگومان‌های حالت تک فایل ارائه شده‌اند یا خیر ---
    if args.original_py_file and args.yaml_file and args.target_jinja_file:
        # حالت 1: پردازش یک جفت فایل مشخص شده
        original_py_filepath_abs = os.path.abspath(args.original_py_file)
        yaml_filepath_abs = os.path.abspath(args.yaml_file)
        target_jinja_filepath_abs = os.path.abspath(args.target_jinja_file)

        success = process_single_template_pair(original_py_filepath_abs, yaml_filepath_abs, target_jinja_filepath_abs)
        if success:
            processed_count += 1
        else:
            error_count += 1

        print("\n📄 پردازش جفت قالب تکی به پایان رسید.")
        print(f"  پردازش شده موفق: {processed_count}، خطا: {error_count}")


    elif not args.original_py_file and not args.yaml_file and not args.target_jinja_file:
        # حالت 2: پردازش پوشه‌ها (حالت پیش‌فرض)

        source_templates_dir_abs = os.path.abspath(args.source_templates_dir)
        config_dir_abs = os.path.abspath(args.config_dir)
        target_jinja_dir_abs = os.path.abspath(args.target_jinja_dir)

        # --- اعتبارسنجی مسیرهای پوشه‌ها ---
        if not os.path.isdir(source_templates_dir_abs):
            print(f"❌ خطا: پوشه منبع قالب‌های پایتون پیدا نشد: {source_templates_dir_abs}")
            sys.exit(1)
        if not os.path.isdir(config_dir_abs):
             print(f"❌ خطا: پوشه حاوی فایل‌های پیکربندی YAML پیدا نشد: {config_dir_abs}")
             sys.exit(1)

        # اطمینان از وجود پوشه مقصد اصلی Jinja
        os.makedirs(target_jinja_dir_abs, exist_ok=True)
        print(f"\n💾 اطمینان از وجود پوشه مقصد Jinja: {os.path.relpath(target_jinja_dir_abs, PROJECT_ROOT)}")

        print(f"\n🔄 در حال پیمایش پوشه قالب‌های منبع: {os.path.relpath(source_templates_dir_abs, PROJECT_ROOT)}")

        # استفاده از os.walk برای پیدا کردن تمام فایل‌های .py در پوشه قالب‌های منبع
        for dirpath, _, filenames in os.walk(source_templates_dir_abs):
            for filename in filenames:
                if filename.endswith('.py'):
                    original_py_filepath_abs = os.path.join(dirpath, filename)

                    # --- محاسبه مسیر فایل YAML متناظر ---
                    # مسیر نسبی پوشه فعلی نسبت به پوشه اصلی قالب‌های منبع
                    relative_input_dir = os.path.relpath(dirpath, source_templates_dir_abs)
                    # مسیر متناظر در پوشه پیکربندی
                    yaml_subdir_abs = os.path.join(config_dir_abs, relative_input_dir)
                    yaml_filename_base = os.path.splitext(filename)[0]
                    yaml_filename = f"{yaml_filename_base}.yaml"
                    yaml_filepath_abs = os.path.join(yaml_subdir_abs, yaml_filename)

                    # --- محاسبه مسیر فایل Jinja خروجی ---
                    target_jinja_subdir_abs = os.path.join(target_jinja_dir_abs, relative_input_dir)
                    jinja_filename = f"{os.path.splitext(filename)[0]}.py.jinja"
                    target_jinja_filepath_abs = os.path.join(target_jinja_subdir_abs, jinja_filename)


                    # --- پردازش جفت فایل‌ها در صورت وجود فایل YAML ---
                    if os.path.isfile(yaml_filepath_abs):
                        # فراخوانی تابع برای پردازش این جفت فایل تکی
                        success = process_single_template_pair(original_py_filepath_abs, yaml_filepath_abs, target_jinja_filepath_abs)
                        if success:
                            processed_count += 1
                        else:
                            error_count += 1
                    else:
                        print(f"\n  ⚠️ فایل YAML متناظر پیدا نشد در {os.path.relpath(yaml_filepath_abs, PROJECT_ROOT)}. فایل پایتون اصلی {os.path.relpath(original_py_filepath_abs, PROJECT_ROOT)} نادیده گرفته می‌شود.")
                        # شمارش به عنوان خطا در Workflow اگر YAML پیدا نشد، چون نیاز است.
                        error_count += 1


        print("\n📄 پردازش تمام جفت‌های قالب به پایان رسید.")
        print(f"  تعداد جفت‌های قالب پردازش شده موفق: {processed_count}")
        print(f"  تعداد جفت‌های قالب که خطا داشتند یا YAML آن‌ها پیدا نشد: {error_count}")

    else:
        # ترکیب آرگومان‌ها نامعتبر است
        print("❌ خطا: ترکیب آرگومان‌ها نامعتبر است.")
        print("  برای پردازش یک جفت تکی، هر سه آرگومان --original_py_file, --yaml_file, --target_jinja_file لازم است.")
        print("  برای پردازش پوشه (حالت پیش‌فرض)، هیچ یک از این آرگومان‌ها را ارائه ندهید یا از آرگومان‌های --source_templates_dir, --config_dir, --target_jinja_dir برای مسیرهای سفارشی استفاده کنید.")
        parser.print_help()
        sys.exit(1)


# ***** بلوک اصلی برنامه (فراخوانی تابع اصلی) *****
if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"❌ خطای غیرمنتظره‌ای رخ داد: {type(e).__name__}: {e}")
        sys.exit(1)