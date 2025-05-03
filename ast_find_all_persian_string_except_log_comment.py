import os
import re
import argparse
import ast
from typing import List, Tuple, Dict, Set
from collections import defaultdict
import yaml

# ثابت برای محدود کردن طول کلید تولید شده (اختیاری)
MAX_KEY_LENGTH = 50

# عبارت باقاعده برای تشخیص حروف فارسی
PERSIAN_CHARS_REGEX = re.compile(r'[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]+')


# --- AST Node Visitor (بدون پیام‌های Debugging قبلی برای سادگی) ---
# پیام‌های Debugging از اینجا حذف شده و به save_messages_ast منتقل شده‌اند
class PersianStringExtractor(ast.NodeVisitor):
    def __init__(self):
        self.all_persian_strings: List[str] = []
        self.ignored_persian_strings: Set[str] = set()
        self._is_in_ignorable_call = False
        self._seen_all_strings: Set[str] = set()
        self._docstring_strings: Set[str] = set()

        # پارامترهای Debugging هدفمند اینجا دیگر لازم نیستند
        # self._debug_target_string = "..."
        # self._debug_target_call_name = "..."


    def _is_ignorable_call(self, node: ast.Call) -> bool:
        """
        Checks if a Call node is likely an ignorable call.
        """
        # پیام‌های Debugging از اینجا حذف شده‌اند
        func_name = "Unknown"
        if isinstance(node.func, ast.Name):
             func_name = node.func.id
        elif isinstance(node.func, ast.Attribute):
             if isinstance(node.func.value, ast.Name):
                  func_name = f"{node.func.value.id}.{node.func.attr}"
             else:
                  func_name = f"...?.{node.func.attr}"


        is_ignorable = False
        if isinstance(node.func, ast.Name) and node.func.id == 'print': is_ignorable = True
        elif isinstance(node.func, ast.Attribute):
            logging_levels = ['info', 'debug', 'warning', 'error', 'critical']
            db_execute_methods = ['execute', 'executemany', 'executescript', 'callproc']

            if node.func.attr in logging_levels:
                if isinstance(node.func.value, ast.Name):
                    caller_name = node.func.value.id
                    if caller_name in ['logging', 'logger']:
                        is_ignorable = True
                    else: is_ignorable = False
                else: is_ignorable = False
            elif node.func.attr in db_execute_methods:
                 if isinstance(node.func.value, ast.Name):
                      caller_name = node.func.value.id
                      if 'cursor' in caller_name.lower() or 'conn' in caller_name.lower() or 'db' in caller_name.lower() or 'sql' in caller_name.lower():
                           is_ignorable = True
                      else: is_ignorable = False
                 else: is_ignorable = False
            else: is_ignorable = False
        else:
            is_ignorable = False

        # پیام‌های Debugging از اینجا حذف شده‌اند
        # if func_name == self._debug_target_call_name:
        #      print(f"TARGET DEBUG (Call Check): Visiting call: {func_name}")
        #      print(f"TARGET DEBUG (Call Check):   --> Call {func_name} IS marked ignorable: {is_ignorable}")

        return is_ignorable

    def visit_Constant(self, node):
        if isinstance(node.value, str):
            self._process_string_literal(node.value)
        self.generic_visit(node)

    def visit_Str(self, node):
        self._process_string_literal(node.s)
        self.generic_visit(node)


    def _process_string_literal(self, text: str):
        """
        Helper to process a found string literal. پیام‌های Debugging از اینجا حذف شده‌اند.
        """
        stripped_text = text.strip()
        if stripped_text and PERSIAN_CHARS_REGEX.search(stripped_text):

             # پیام‌های Debugging از اینجا حذف شده‌اند
             # is_target = (stripped_text == self._debug_target_string)
             # if is_target:
             #     print(f"\nTARGET DEBUG (String Process): Processing string literal: \"{stripped_text}\"")
             #     print(f"TARGET DEBUG (String Process):   (Current ignorable call state: {self._is_in_ignorable_call})")
             #     print(f"TARGET DEBUG (String Process):   (Is in _docstring_strings: {stripped_text in self._docstring_strings})")
             #     print(f"TARGET DEBUG (String Process):   (Already seen in _seen_all_strings: {stripped_text in self._seen_all_strings})")


             # Check if it's a Docstring and filter it out
             if stripped_text in self._docstring_strings:
                  # if is_target: print(f"TARGET DEBUG (String Process):   --> Skipping (identified as Docstring)")
                  return # Skip Docstrings


             # If not a Docstring, add to the list of all found strings (if not already added)
             is_new_to_all_list = (stripped_text not in self._seen_all_strings)
             if is_new_to_all_list:
                  self.all_persian_strings.append(stripped_text)
                  self._seen_all_strings.add(stripped_text)
                  # if is_target: print(f"TARGET DEBUG (String Process):   --> Added to all_persian_strings...")


             # If currently inside an ignorable call context, mark it as ignored
             # Note: This marking happens here, but the filtering happens in save_messages_ast
             if self._is_in_ignorable_call:
                 self.ignored_persian_strings.add(stripped_text)
                 # if is_target: print(f"TARGET DEBUG (String Process):   --> Marked as ignored (due to ignorable call context)")


    def visit_Module(self, node):
        self._handle_docstring(node)
        self.generic_visit(node)

    def visit_ClassDef(self, node):
        self._handle_docstring(node)
        self.generic_visit(node)

    def visit_FunctionDef(self, node):
        self._handle_docstring(node)
        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node):
        self._handle_docstring(node)
        self.generic_visit(node)


    def _handle_docstring(self, node):
        """Helper to identify Docstrings."""
        if node.body and isinstance(node.body[0], ast.Expr):
            value = node.body[0].value
            if isinstance(value, (ast.Constant, ast.Str)):
                 docstring_text = value.value if isinstance(value, ast.Constant) else value.s
                 stripped_docstring_text = docstring_text.strip()
                 if stripped_docstring_text and PERSIAN_CHARS_REGEX.search(stripped_docstring_text):
                      self._docstring_strings.add(stripped_docstring_text)


    def generic_visit(self, node):
        """Visits children, managing the ignorable call context."""
        is_ignorable_call = False
        if isinstance(node, ast.Call):
             is_ignorable_call = self._is_ignorable_call(node)
             original_in_ignorable_call = self._is_in_ignorable_call
             if is_ignorable_call:
                  self._is_in_ignorable_call = True

        super().generic_visit(node)

        if isinstance(node, ast.Call) and is_ignorable_call:
             self._is_in_ignorable_call = original_in_ignorable_call


# --- توابع find_persian_texts_using_ast و find_all_persian_texts_in_project_ast بدون تغییر ---
# این توابع نتایج (همه رشته‌ها و رشته‌های نادیده گرفته شده در logging/print/DB calls) را جمع‌آوری می‌کنند.

def find_persian_texts_using_ast(file_path: str) -> Tuple[List[str], Set[str]]:
    # ... کد این تابع بدون تغییر نسبت به نسخه قبلی AST + YAML ...
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            code = f.read()
    except Exception as e:
        print(f"خطا در خواندن فایل {file_path}: {e}")
        return [], set()

    if not code.strip():
        return [], set()

    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        print(f"خطا در تحلیل سینتکسی فایل {file_path}: {e}")
        return [], set()
    except Exception as e:
        print(f"خطا غیرمنتظره در تحلیل AST فایل {file_path}: {e}")
        return [], set()

    extractor = PersianStringExtractor()
    extractor.visit(tree)

    # all_persian_strings حاوی رشته‌های غیر Docstring است.
    # ignored_persian_strings حاوی رشته‌های داخل logging/print/DB calls است.
    return extractor.all_persian_strings, extractor.ignored_persian_strings

def find_all_persian_texts_in_project_ast(src_folder: str) -> Tuple[List[Tuple[str, List[str]]], Set[str]]:
    # ... کد این تابع بدون تغییر نسبت به نسخه قبلی AST + YAML ...
    if not os.path.isdir(src_folder):
        raise FileNotFoundError(f"پوشه مشخص شده یافت نشد: {src_folder}")

    all_persian_texts_by_file = []
    all_ignored_persian_strings_overall: Set[str] = set()

    for root, _, files in os.walk(src_folder):
        for file in files:
            if file.endswith(".py"):
                file_path = os.path.join(root, file)
                relative_path = os.path.relpath(file_path, src_folder)

                print(f"🔍 تحلیل AST فایل: {relative_path}")

                all_texts_in_file, ignored_texts_in_file = find_persian_texts_using_ast(file_path)

                if all_texts_in_file:
                    all_persian_texts_by_file.append(
                        (relative_path, all_texts_in_file)
                    )

                all_ignored_persian_strings_overall.update(ignored_texts_in_file)

    return all_persian_texts_by_file, all_ignored_persian_strings_overall

# --- تابع جدید برای استانداردسازی رشته پیش از تولید کلید ---
def standardize_for_keying(text: str) -> str:
    """
    Standardizes a string for key generation by handling whitespace and simple trailing punctuation.
    E.g., " تعداد: " -> "تعداد"
    """
    # 1. نرمال‌سازی فاصله‌های داخلی (تبدیل چندین فاصله/تب/نیولاین به یک فاصله) و حذف فاصله‌های ابتدا و انتها
    standardized_text = re.sub(r'\s+', ' ', text).strip()

    # 2. حذف علائم نگارشی رایج و فاصله‌ها از انتهای رشته.
    # این لیست را می‌توان بر اساس نیاز پروژه گسترش داد.
    chars_to_strip_from_end = ": " # اضافه کردن علائم نگارشی انتهایی رایج دیگر در اینجا (مانند .,!?)
    standardized_text = standardized_text.rstrip(chars_to_strip_from_end)

    return standardized_text

# --- تابع generate_base_key_from_text اصلاح شده ---
def generate_base_key_from_text(text: str) -> str:
    """
    Generates a base key from Persian text after standardization,
    handling simple variations like spacing and trailing punctuation.
    """
    # *** مرحله جدید: اعمال استانداردسازی قبل از تولید کلید ***
    standardized_text = standardize_for_keying(text)

    # اگر پس از استانداردسازی رشته خالی شد، یک کلید پایه پیش‌فرض برمی‌گردانیم
    if not standardized_text:
        return "empty_message"


    # --- تولید پیشوند کلید ---
    # منطق پیشوند بر اساس متن استاندارد شده (با حروف کوچک)
    standardized_text_lower = standardized_text.lower()
    if "ثبت نام" in standardized_text_lower: prefix = "signup_"
    elif "ورود" in standardized_text_lower: prefix = "login_"
    elif "خطا" in standardized_text_lower: prefix = "error_"
    elif "موفقیت" in standardized_text_lower or "موفق" in standardized_text_lower: prefix = "success_"
    elif "ویرایش" in standardized_text_lower: prefix = "edit_"
    elif "افزودن" in standardized_text_lower or "اضافه" in standardized_text_lower: prefix = "add_"
    elif "حذف" in standardized_text_lower: prefix = "delete_"
    elif "هشدار" in standardized_text_lower: prefix = "warning_"
    else: prefix = "msg_" # پیشوند پیش‌فرض

    # --- تولید بدنه کلید (Slug) از متن استاندارد شده ---
    # اجازه دادن حروف الفبا، اعداد، آندرلاین و حروف فارسی. جایگزینی بقیه (شامل فاصله) با آندرلاین.
    key_slug = re.sub(
        r"[^a-zA-Z0-9_\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]+", # مطابقت با یک یا چند کاراکتر که در مجموعه مجاز نیستند
        "_",
        standardized_text # استفاده از متن استاندارد شده
    )
    key_slug = re.sub(r"_+", "_", key_slug) # نرمال‌سازی چندین آندرلاین متوالی
    key_slug = key_slug.strip("_") # حذف آندرلاین از ابتدا و انتهای بدنه کلید

    # اطمینان از اینکه بدنه کلید پس از تمیزکاری خالی نیست
    if not key_slug:
         key_slug = "message" # بدنه کلید پیش‌فرض در صورت خالی شدن

    # ترکیب پیشوند و بدنه کلید
    final_key = prefix + key_slug

    # اطمینان از اینکه کلید با عدد شروع نمی‌شود
    if final_key and final_key[0].isdigit():
        final_key = "_" + final_key

    # تمیزکاری نهایی (اگرچه بیشتر باید توسط تولید بدنه کلید هندل شود)
    final_key = re.sub(r"_+", "_", final_key)
    final_key = final_key.strip("_")

    # fallback نهایی اگر به هر دلیلی کلید باز هم خالی شد
    return final_key if final_key else "general_message"

# ***** تابع save_messages_ast اصلاح شده برای گروه‌بندی بر اساس رشته استاندارد شده *****
def save_messages_ast(
    messages_by_file: List[Tuple[str, List[str]]],
    ignored_texts_overall: Set[str], # مجموعه کلی رشته‌هایی که از AST به عنوان ignorable (logging/print/DB) شناخته شده‌اند
    output_path: str
):
    """
    متون فارسی جمع‌آوری شده را با کلیدهای منحصر به فرد در یک فایل YAML ذخیره می‌کند،
    گروه‌بندی مشابهت‌ها بر اساس استانداردسازی و استفاده از یک کلید واحد به ازای هر رشته استاندارد شده.
    فیلتر Docstring و Logging/Print/DB اعمال می‌شود.
    ترتیب ظاهر شدن در کد منبع درون هر فایل حفظ می‌شود.
    """
    # نگاشت رشته استاندارد شده به اولین رشته اصلی که برای آن استاندارد شده پیدا شده است
    standardized_text_to_original_text: Dict[str, str] = {}
    # نگاشت رشته استاندارد شده به کلید نهایی تخصیص یافته
    standardized_text_to_key: Dict[str, str] = {}

    # مجموعه‌ها/دیکشنری‌ها برای اطمینان از منحصر به فرد بودن کلیدهای نهایی
    used_keys: Set[str] = set()
    key_base_duplicates: Dict[str, int] = {} # شمارنده برای کلیدهای پایه تکراری

    print("شروع پردازش رشته‌ها و تولید کلیدها (گروه‌بندی مشابهت‌ها)...")
    print(f"تعداد رشته‌های مشخص شده برای نادیده گرفته شدن (از logging/print/DB): {len(ignored_texts_overall)}")


    # مرحله ۱: پردازش تمام رشته‌های غیر فیلتر شده از تمام فایل‌ها
    # هدف: شناسایی تمام رشته‌های استاندارد شده منحصر به فرد در کل پروژه
    # و تخصیص یک کلید نهایی منحصر به فرد و یک متن اصلی نماینده به هر کدام.
    # ترتیب پردازش در این مرحله بر روی ترتیب کلیدها در مرحله بعد تأثیرگذار است.
    # برای اطمینان از ثبات، ابتدا لیست پیام‌ها را بر اساس نام فایل مرتب می‌کنیم.
    messages_by_file_sorted_for_pass1 = sorted(messages_by_file, key=lambda item: item[0])


    for file_name, texts in messages_by_file_sorted_for_pass1: # پیمایش فایل‌های مرتب شده
        # texts لیست رشته‌های اصلی (غیر Docstring) پیدا شده در این فایل به ترتیب ظاهر شدن است.
        for original_text in texts: # پیمایش رشته‌ها در ترتیب ظاهر شدن

            # نادیده گرفتن رشته‌هایی که در لیست نادیده گرفته شده‌ها (logging/print/DB calls) هستند
            if original_text in ignored_texts_overall:
                continue

            # استانداردسازی رشته اصلی
            standardized_text = standardize_for_keying(original_text)

            # اگر این رشته استاندارد شده قبلاً کلیدی به آن تخصیص داده نشده است
            if standardized_text not in standardized_text_to_key:
                # تخصیص کلید به این رشته استاندارد شده
                # تولید کلید پایه از رشته اصلی (تابع generate_base_key_from_text خودش استانداردسازی را انجام می‌دهد)
                base_key = generate_base_key_from_text(original_text)

                # تولید کلید نهایی منحصر به فرد از کلید پایه
                final_key = base_key
                counter = key_base_duplicates.get(base_key, 0)
                while final_key in used_keys:
                    counter += 1
                    final_key = f"{base_key}_{counter}"

                if counter > 0:
                     key_base_duplicates[base_key] = counter

                if final_key in used_keys:
                     print(f"    ** هشدار داخلی: کلید نهایی '{final_key}' پس از یونیک‌سازی تکراری بود برای استانداردشده '{standardized_text}'.")
                     continue # این مورد را نادیده می‌گیریم تا از تکرار کلید جلوگیری شود


                # ثبت کلید نهایی تخصیص یافته برای این رشته استاندارد شده
                used_keys.add(final_key)
                standardized_text_to_key[standardized_text] = final_key
                # ثبت اولین رشته اصلی که منجر به این رشته استاندارد شده شد
                standardized_text_to_original_text[standardized_text] = original_text


    print(f"تعداد رشته‌های منحصر به فرد (پس از استانداردسازی و فیلترینگ) در کل پروژه: {len(standardized_text_to_key)}")


    # مرحله ۲: ذخیره در فایل خروجی با فرمت YAML
    # در این مرحله، از mapping standardize_text_to_key برای پیدا کردن کلید نهایی هر رشته استفاده می‌کنیم.
    # پیمایش بر روی messages_by_file اصلی انجام می‌شود تا ترتیب ظاهر شدن در کد حفظ شود.
    try:
        with open(output_path, "w", encoding="utf-8") as f:
            f.write("# This file is auto-generated by the AST-based script. Do not edit manually.\n")
            f.write("# Messages are grouped by their source file.\n")
            f.write("# Docstrings and messages within print()/logging()/DB calls are filtered out.\n")
            f.write("# Variations are grouped under a single key based on standardization.\n")
            f.write("# Messages within each file group appear in source code order.\n\n")

            # مرتب‌سازی نام فایل‌های مبدأ به صورت الفبایی برای ترتیب بخش‌های فایل در خروجی کلی (ثبات)
            # استفاده از messages_by_file اصلی که توسط find_all_...ast پر شده است.
            messages_by_file_sorted_for_pass2 = sorted(messages_by_file, key=lambda item: item[0])


            for file_name, texts in messages_by_file_sorted_for_pass2: # پیمایش فایل‌های مرتب شده
                # texts لیست رشته‌های اصلی (غیر Docstring) پیدا شده در این فایل به ترتیب ظاهر شدن است.
                f.write(f"\n# ----------------------------------------\n")
                f.write(f"# Messages from: {file_name}\n")
                f.write(f"# ----------------------------------------\n")

                # دیکشنری برای پیام‌های این فایل خاص، با حفظ ترتیب اضافه شدن (ترتیب ظاهر شدن در کد)
                file_messages_dict_ordered: Dict[str, str] = {}

                # پیمایش بر روی رشته‌های اصلی (original_text) در ترتیب ظاهر شدن در این فایل
                for original_text in texts:
                    # نادیده گرفتن رشته‌هایی که در لیست نادیده گرفته شده‌ها هستند (اگرچه Pass 1 اصلی‌ترین فیلتر را انجام داده)
                    if original_text in ignored_texts_overall:
                         continue

                    # استانداردسازی رشته اصلی برای پیدا کردن کلید آن در mapping
                    standardized_text = standardize_for_keying(original_text)

                    # پیدا کردن کلید نهایی تخصیص یافته برای این رشته استاندارد شده
                    # این کلید باید در standardized_text_to_key موجود باشد زیرا در Pass 1 پیدا شده است
                    if standardized_text in standardized_text_to_key:
                        final_key = standardized_text_to_key[standardized_text]
                        # اضافه کردن به دیکشنری فایل. اگر یک کلید در همین فایل چند بار ظاهر شود
                        # (یعنی یک رشته اصلی یکسان چند بار در همین فایل تکرار شده باشد),
                        # دیکشنری به صورت خودکار فقط آخرین مقدار (original_text) را برای آن کلید نگه می‌دارد.
                        # و ترتیب اضافه شدن حفظ می‌شود.
                        file_messages_dict_ordered[final_key] = original_text # Key: Original Text in source order

                    # else: # این حالت نباید رخ دهد اگر منطق صحیح باشد
                    # print(f"    ** هشدار: کلید برای استانداردشده '{standardized_text}' پیدا نشد در Pass 2.")


                # نوشتن دیکشنری این فایل در فرمت YAML
                # Dict که ترتیب اضافه شدن را حفظ می‌کند استفاده شده است.
                # sort_keys=False برای حفظ همین ترتیب در خروجی YAML.
                yaml.dump(file_messages_dict_ordered, f, allow_unicode=True, default_flow_style=False, sort_keys=False)


        print(f"✅ استخراج و فیلترینگ متون فارسی (شامل Docstring ها و logging/print/DB) با موفقیت انجام شد.")
        print(f"✅ پیام‌ها به صورت سازمان‌یافته و با فرمت YAML در فایل زیر ذخیره شدند: {output_path}")

    except Exception as e:
        print(f"خطا در نوشتن فایل خروجی {output_path}: {e}")


# --- بلوک اصلی برنامه بدون تغییر ---
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Extract Persian strings from Python files using AST, filtering out Docstrings and logging/print/DB messages, and saving as YAML."
    )
    parser.add_argument(
        "--src",
        default="src",
        help="Path to the source directory (default: 'src').",
    )
    parser.add_argument(
        "--output",
        default="messages_find_all_persian_string_except_log_comment.yaml",
        help="Path to the output messages file (default: 'messages_find_all_persian_string_except_log_comment.yaml').",
    )

    args = parser.parse_args()
    current_working_directory = os.getcwd()
    src_folder_path = os.path.join(current_working_directory, args.src)
    output_file_path = os.path.join(current_working_directory, args.output)

    print(f"🔍 جستجو و تحلیل AST در پوشه: {src_folder_path}")
    print(f"💾 فایل خروجی: {output_file_path}")

    try:
        all_persian_messages_by_file, ignored_persian_messages_overall = find_all_persian_texts_in_project_ast(src_folder_path)

        if not all_persian_messages_by_file:
            print("⚠️ هیچ متن فارسی برای استخراج پیدا نشد (پس از اعمال فیلترهای Docstring و logging/print/DB).")
        else:
            save_messages_ast(
                all_persian_messages_by_file,
                ignored_persian_messages_overall,
                output_file_path
            )
    except FileNotFoundError as e:
        print(f"❌ خطا: {e}")
    except Exception as e:
        print(f"❌ یک خطای غیرمنتظره رخ داد: {e}")