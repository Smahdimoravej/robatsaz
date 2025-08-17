import os
import re
import argparse
import ast
from typing import List, Tuple, Dict, Set
from collections import defaultdict

# ثابت برای محدود کردن طول کلید تولید شده (اختیاری)
MAX_KEY_LENGTH = 50

# عبارت باقاعده برای تشخیص حروف فارسی
PERSIAN_CHARS_REGEX = re.compile(r'[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]+')


# --- AST Node Visitor برای پیدا کردن، دسته‌بندی، و فیلتر کردن رشته‌ها ---
class PersianStringExtractor(ast.NodeVisitor):
    def __init__(self):
        self.all_persian_strings: List[str] = []
        # مجموعه‌ای از رشته‌های فارسی که در بافتارهای قابل نادیده گرفتن (logging/print) پیدا شده‌اند
        self.ignored_persian_strings: Set[str] = set()
        # پرچمی برای ردیابی بافتار فراخوانی قابل نادیده گرفتن
        self._is_in_ignorable_call = False
        # مجموعه‌ای برای ردیابی رشته‌های اضافه شده به all_persian_strings برای جلوگیری از تکرار
        self._seen_all_strings: Set[str] = set()

        # *** مجموعه جدید برای نگهداری رشته‌های Docstring پیدا شده ***
        self._docstring_strings: Set[str] = set()
        # ********************************************************


    def _is_ignorable_call(self, node: ast.Call) -> bool:
        """بررسی می‌کند که آیا گره فراخوانی تابع احتمالاً یک فراخوانی logging یا print است."""
        # (این تابع بدون تغییر باقی می‌ماند - همان کد قبلی)
        if isinstance(node.func, ast.Name) and node.func.id == 'print':
            return True

        if isinstance(node.func, ast.Attribute):
            logging_levels = ['info', 'debug', 'warning', 'error', 'critical']
            if node.func.attr in logging_levels:
                if isinstance(node.func.value, ast.Name):
                    caller_name = node.func.value.id
                    if caller_name == 'logging' or caller_name == 'logger':
                        return True
        return False

    def _is_docstring(self, node) -> bool:
        """بررسی می‌کند که آیا یک گره رشته لیترال (Constant یا Str) یک Docstring است."""
        # Docstring معمولاً اولین دستور در بدنه یک گره (ماژول، کلاس، تابع) است
        # و باید از نوع ast.Expr باشد که مقدارش یک رشته است.

        # اگر گره والد (که در generic_visit ذخیره می‌کنیم) بدنه دارد (مثل Module, ClassDef, FunctionDef)
        # و اگر این گره رشته، اولین گره در بدنه والد است، احتمالا Docstring است.
        # اما ردیابی والد در generic_visit پیچیده است.
        # راه بهتر این است که متدهای visit_Module, visit_ClassDef, visit_FunctionDef را بازنویسی کنیم
        # و Docstring را در همانجا شناسایی کنیم. این منطق به تابع process_string_literal منتقل نمی‌شود
        # بلکه Docstring ها جداگانه جمع‌آوری می‌شوند و در نهایت فیلتر اعمال می‌شود.

        # این تابع کمکی دیگر برای بررسی زنده استفاده نمی‌شود. منطق به visit_*Def منتقل می‌شود.
        return False # این تابع دیگر در این روش استفاده نمی‌شود


    # بازدید از گره‌های رشته لیترال
    def visit_Constant(self, node):
        if isinstance(node.value, str):
            # *** پردازش رشته لیترال (با اعمال فیلتر docstring) ***
            self._process_string_literal(node.value)
        self.generic_visit(node) # ادامه بازدید

    # بازدید از گره‌های رشته لیترال (نسخه‌های قدیمی‌تر)
    def visit_Str(self, node):
        self._process_string_literal(node.s)
        self.generic_visit(node) # ادامه بازدید


    def _process_string_literal(self, text: str):
        """تابع کمکی برای پردازش یک رشته لیترال پیدا شده."""
        stripped_text = text.strip()
        if stripped_text and PERSIAN_CHARS_REGEX.search(stripped_text):
            # این رشته حاوی کاراکترهای فارسی است

            # *** بررسی اینکه آیا این رشته یک Docstring است ***
            if stripped_text in self._docstring_strings:
                 # print(f"  - نادیده گرفته شد (Docstring): \"{stripped_text}\"") # برای Debug
                 return # اگر Docstring است، آن را اضافه نکن
            # *********************************************


            # اضافه کردن به لیست همه رشته‌های فارسی (اگر قبلا اضافه نشده باشد و Docstring نباشد)
            if stripped_text not in self._seen_all_strings:
                 self.all_persian_strings.append(stripped_text)
                 self._seen_all_strings.add(stripped_text)

            # اگر در حال حاضر درون یک فراخوانی قابل نادیده گرفتن هستیم، آن را به مجموعه نادیده گرفته شده‌ها اضافه می‌کنیم
            if self._is_in_ignorable_call:
                self.ignored_persian_strings.add(stripped_text)
                # print(f"  - علامت‌گذاری برای نادیده گرفته شدن (فراخوانی logging/print): \"{stripped_text}\"") # برای Debug


    # بازنویسی متدهای visit برای شناسایی Docstring ها
    def visit_Module(self, node):
        self._handle_docstring(node)
        self.generic_visit(node) # مهم: ادامه بازدید از بدنه ماژول

    def visit_ClassDef(self, node):
        self._handle_docstring(node)
        self.generic_visit(node) # مهم: ادامه بازدید از بدنه کلاس

    def visit_FunctionDef(self, node):
        self._handle_docstring(node)
        self.generic_visit(node) # مهم: ادامه بازدید از بدنه تابع

    # برای Python 3.5+ (Async Function Definitions)
    def visit_AsyncFunctionDef(self, node):
        self._handle_docstring(node)
        self.generic_visit(node) # مهم: ادامه بازدید از بدنه تابع async


    def _handle_docstring(self, node):
        """تابعی کمکی برای شناسایی Docstring در یک گره (ماژول، کلاس، تابع)."""
        # Docstring باید اولین دستور در بدنه گره باشد
        if node.body and isinstance(node.body[0], ast.Expr):
            # و مقدار آن دستور باید یک رشته لیترال باشد
            value = node.body[0].value
            if isinstance(value, (ast.Constant, ast.Str)):
                 docstring_text = value.value if isinstance(value, ast.Constant) else value.s
                 stripped_docstring_text = docstring_text.strip()
                 # اگر Docstring خالی نیست و حاوی فارسی است، آن را به مجموعه Docstring ها اضافه می‌کنیم
                 if stripped_docstring_text and PERSIAN_CHARS_REGEX.search(stripped_docstring_text):
                      self._docstring_strings.add(stripped_docstring_text)
                      # print(f"  - Docstring پیدا شد: \"{stripped_docstring_text}\"") # برای Debug


    # بازنویسی generic_visit برای مدیریت بافتار فراخوانی‌های قابل نادیده گرفتن (بدون تغییر نسبت به قبل)
    def generic_visit(self, node):
        """بازدید از فرزندان گره فعلی، با مدیریت بافتار فراخوانی قابل نادیده گرفتن."""
        is_ignorable_call = False
        if isinstance(node, ast.Call):
             is_ignorable_call = self._is_ignorable_call(node)
             original_in_ignorable_call = self._is_in_ignorable_call
             if is_ignorable_call:
                  self._is_in_ignorable_call = True

        super().generic_visit(node)

        if isinstance(node, ast.Call) and is_ignorable_call:
             self._is_in_ignorable_call = original_in_ignorable_call


# --- بقیه توابع (find_persian_texts_using_ast, find_all_persian_texts_in_project_ast, generate_base_key_from_text, save_messages_ast) و بلوک اصلی (if __name__ == "__main__":) بدون تغییر نسبت به نسخه قبلی کد باقی می‌مانند. ---
# فقط کلاس PersianStringExtractor نیاز به جایگزینی دارد.
# برای کامل بودن، کل کد را دوباره ارائه می‌دهم:


# --- تابع برای پیدا کردن متن‌های فارسی با استفاده از AST ---
# این تابع بدون تغییر است نسبت به نسخه قبلی AST
def find_persian_texts_using_ast(file_path: str) -> Tuple[List[str], Set[str]]:
    """
    متن‌های فارسی را در یک فایل پایتون با استفاده از AST پیدا می‌کند و آن‌ها را دسته‌بندی می‌کند.
    Docstring ها توسط Visitor در مرحله پردازش فیلتر می‌شوند.

    خروجی:
        یک تاپل: (لیستی از تمام رشته‌های فارسی منحصر به فرد *غیر Docstring*، مجموعه‌ای از رشته‌های فارسی قابل نادیده گرفتن در logging/print)
    """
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

    # extractor.all_persian_strings اکنون Docstring ها را شامل نمی شود
    return extractor.all_persian_strings, extractor.ignored_persian_strings


# --- تابع اصلاح شده find_all_persian_texts_in_project برای استفاده از AST ---
# این تابع بدون تغییر است نسبت به نسخه قبلی AST
def find_all_persian_texts_in_project_ast(src_folder: str) -> Tuple[List[Tuple[str, List[str]]], Set[str]]:
    """
    فایل‌های پایتون را در یک پوشه جستجو می‌کند، متن‌های فارسی را با استفاده از AST پیدا کرده
    و تمام متن‌ها و مجموعه متن‌های قابل نادیده گرفتن را جمع‌آوری می‌کند.
    Docstring ها در مرحله find_persian_texts_using_ast فیلتر می‌شوند.

    خروجی:
        یک تاپل: (لیستی از (مسیر نسبی فایل، لیستی از تمام رشته‌های فارسی غیر Docstring در آن فایل)،
                 مجموعه‌ای از تمام رشته‌های فارسی قابل نادیده گرفتن در logging/print در تمام فایل‌ها)
    """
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

# --- تابع برای تولید کلید معنادار برای هر متن ---
# این تابع بدون تغییر است
def generate_base_key_from_text(text: str) -> str:
    """
    یک کلید پایه بر اساس محتوای متن فارسی تولید می‌کند.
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
    elif "ویرایش" in original_text