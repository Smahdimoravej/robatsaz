from your_i18n_module import _



import os
import re
import argparse
import ast  # ماژول AST برای تحلیل ساختار کد
from typing import List, Tuple, Dict, Set
from collections import defaultdict

# ثابت برای محدود کردن طول کلید تولید شده (اختیاری)
MAX_KEY_LENGTH = 50

# عبارت باقاعده برای تشخیص حروف فارسی - برای بررسی اینکه یک رشته حاوی فارسی است یا خیر
PERSIAN_CHARS_REGEX = re.compile(r'[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]+')


# --- AST Node Visitor برای پیدا کردن و دسته‌بندی رشته‌ها ---
class PersianStringExtractor(ast.NodeVisitor):
    def __init__(self):
        # لیستی از تمام رشته‌های فارسی منحصر به فرد پیدا شده (مهم نیست کجا استفاده شده‌اند)
        self.all_persian_strings: List[str] = []
        # مجموعه‌ای از رشته‌های فارسی که در بافتارهای قابل نادیده گرفتن (مانند logging/print) پیدا شده‌اند
        self.ignored_persian_strings: Set[str] = set()
        # پرچمی برای ردیابی اینکه آیا در حال حاضر درون آرگومان‌های یک فراخوانی تابع قابل نادیده گرفتن هستیم
        self._is_in_ignorable_call = False
        # مجموعه‌ای برای ردیابی رشته‌های اضافه شده به all_persian_strings برای جلوگیری از تکرار
        self._seen_all_strings: Set[str] = set()

    def _is_ignorable_call(self, node: ast.Call) -> bool:
        """بررسی می‌کند که آیا گره فراخوانی تابع (Call node) احتمالاً یک فراخوانی logging یا print است."""
        # بررسی ساده: آیا تابع داخلی print است؟
        if isinstance(node.func, ast.Name) and node.func.id == 'print':
            return True

        # بررسی فراخوانی‌های logging مانند logging.info(...) یا logger.info(...)
        if isinstance(node.func, ast.Attribute):
            # بررسی اینکه نام attribute یکی از سطوح رایج لاگ‌گیری است
            logging_levels = ['info', 'debug', 'warning', 'error', 'critical']
            if node.func.attr in logging_levels:
                # بررسی منبع فراخوانی attribute (مثلاً logging یا یک نمونه logger)
                if isinstance(node.func.value, ast.Name):
                    caller_name = node.func.value.id
                    # هیوریستیک ساده: آیا فراخواننده 'logging' یا 'logger' است؟
                    # 'logger' یک نام متغیر رایج برای logger هاست
                    if caller_name == 'logging' or caller_name == 'logger':
                        return True
                # می‌توان بررسی‌هایی برای الگوهای دیگر در صورت نیاز اضافه کرد (مثل import های خاص) - پیچیده‌تر است

        # می‌توانید بررسی‌هایی برای توابع خاص دیگر نیز اینجا اضافه کنید (مثلاً یک تابع لاگ سفارشی)

        return False

    # بازدید از گره‌های رشته لیترال (برای Python 3.8+ Constant و نسخه‌های قدیمی‌تر Str)
    def visit_Constant(self, node):
        # گره Constant می‌تواند شامل انواع داده‌ای مختلف باشد، فقط رشته‌ها را بررسی می‌کنیم
        if isinstance(node.value, str):
            self._process_string_literal(node.value)
        # مهم: ادامه بازدید از فرزندان گره فعلی
        self.generic_visit(node)

    # بازدید از گره‌های رشته لیترال در نسخه‌های قدیمی‌تر پایتون
    def visit_Str(self, node):
        self._process_string_literal(node.s)
        # مهم: ادامه بازدید از فرزندان گره فعلی
        self.generic_visit(node)

    def _process_string_literal(self, text: str):
        """تابع کمکی برای پردازش یک رشته لیترال پیدا شده."""
        # فاصله های ابتدا و انتهای رشته را حذف می کنیم قبل از بررسی و ذخیره
        stripped_text = text.strip()
        # بررسی اینکه آیا رشته حاوی حروف فارسی است
        if stripped_text and PERSIAN_CHARS_REGEX.search(stripped_text):
            # این رشته حاوی کاراکترهای فارسی است

            # اضافه کردن به لیست همه رشته‌های فارسی (اگر قبلا اضافه نشده باشد)
            if stripped_text not in self._seen_all_strings:
                 self.all_persian_strings.append(stripped_text)
                 self._seen_all_strings.add(stripped_text)

            # اگر در حال حاضر درون یک فراخوانی قابل نادیده گرفتن هستیم، آن را به مجموعه نادیده گرفته شده‌ها اضافه می‌کنیم
            if self._is_in_ignorable_call:
                self.ignored_persian_strings.add(stripped_text)
                # print(f"  - علامت‌گذاری برای نادیده گرفته شدن: \"{stripped_text}\"") # برای Debug

    # بازنویسی generic_visit برای مدیریت بافتار فراخوانی‌های قابل نادیده گرفتن
    def generic_visit(self, node):
        """بازدید از فرزندان گره فعلی، با مدیریت بافتار فراخوانی قابل نادیده گرفتن."""
        # بررسی اینکه آیا این گره یک فراخوانی قابل نادیده گرفتن *قبل* از بازدید از فرزندان آن (آرگومان‌ها) است
        is_ignorable_call = False
        if isinstance(node, ast.Call):
             is_ignorable_call = self._is_ignorable_call(node)
             # وضعیت فعلی پرچم را ذخیره می‌کنیم تا بعداً آن را بازیابی کنیم
             original_in_ignorable_call = self._is_in_ignorable_call
             if is_ignorable_call:
                  # اگر فراخوانی قابل نادیده گرفتن است، پرچم را روشن می‌کنیم
                  self._is_in_ignorable_call = True
                  # print(f"ورود به فراخوانی قابل نادیده گرفتن: {ast.dump(node.func)}") # برای Debug

        # بازدید از فرزندان گره فعلی (این باعث می‌شود visit_Constant/visit_Str برای آرگومان‌ها فراخوانی شود)
        super().generic_visit(node)

        # بازیابی وضعیت پرچم بعد از بازدید از فرزندان این گره Call
        if isinstance(node, ast.Call) and is_ignorable_call:
             self._is_in_ignorable_call = original_in_ignorable_call
             # print(f"خروج از فراخوانی قابل نادیده گرفتن: {ast.dump(node.func)}") # برای Debug


# --- تابع برای پیدا کردن متن‌های فارسی با استفاده از AST ---
def find_persian_texts_using_ast(file_path: str) -> Tuple[List[str], Set[str]]:
    """
    متن‌های فارسی را در یک فایل پایتون با استفاده از AST پیدا می‌کند و آن‌ها را دسته‌بندی می‌کند.

    خروجی:
        یک تاپل: (لیستی از تمام رشته‌های فارسی منحصر به فرد، مجموعه‌ای از رشته‌های فارسی قابل نادیده گرفتن)
    """
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            code = f.read()
    except Exception as e:
        print(_('error_khta_dr_khoandn_fail'))
        return [], set()

    # مدیریت فایل‌های خالی
    if not code.strip():
        return [], set()

    try:
        # تجزیه کد به درخت AST
        tree = ast.parse(code)
    except SyntaxError as e:
        print(_('error_khta_dr_thlil_sintksi_fail'))
        return [], set()
    except Exception as e:
        print(_('error_khta_ghirmntzrh_dr_thlil_ast_fail'))
        return [], set()

    # ایجاد نمونه‌ای از بازدیدکننده و شروع بازدید از درخت AST
    extractor = PersianStringExtractor()
    extractor.visit(tree)

    # برگرداندن نتایج
    return extractor.all_persian_strings, extractor.ignored_persian_strings


# --- تابع اصلاح شده find_all_persian_texts_in_project برای استفاده از AST ---
def find_all_persian_texts_in_project_ast(src_folder: str) -> Tuple[List[Tuple[str, List[str]]], Set[str]]:
    """
    فایل‌های پایتون را در یک پوشه جستجو می‌کند، متن‌های فارسی را با استفاده از AST پیدا کرده
    و تمام متن‌ها و مجموعه متن‌های قابل نادیده گرفتن را جمع‌آوری می‌کند.

    خروجی:
        یک تاپل: (لیستی از (مسیر نسبی فایل، لیستی از تمام رشته‌های فارسی در آن فایل)،
                 مجموعه‌ای از تمام رشته‌های فارسی قابل نادیده گرفتن در تمام فایل‌ها)
    """
    if not os.path.isdir(src_folder):
        raise FileNotFoundError(_('msg_poshh_mshkhs_shdh_iaft_nshd'))

    # لیستی برای نگهداری تمام رشته‌های فارسی پیدا شده، دسته‌بندی شده بر اساس فایل
    all_persian_texts_by_file = []
    # مجموعه‌ای برای نگهداری تمام رشته‌های فارسی که باید نادیده گرفته شوند (از تمام فایل‌ها)
    all_ignored_persian_strings_overall: Set[str] = set()

    # پیمایش پوشه‌ها و فایل‌ها
    for root, _, files in os.walk(src_folder):
        for file in files:
            if file.endswith(".py"):
                file_path = os.path.join(root, file)
                relative_path = os.path.relpath(file_path, src_folder)

                print(f"🔍 تحلیل AST فایل: {relative_path}")

                # استفاده از تابع جدید مبتنی بر AST برای پردازش فایل
                all_texts_in_file, ignored_texts_in_file = find_persian_texts_using_ast(file_path)

                # اگر رشته فارسی در این فایل پیدا شد، به لیست اضافه می‌کنیم
                if all_texts_in_file:
                    all_persian_texts_by_file.append(
                        (relative_path, all_texts_in_file)
                    )

                # رشته‌های نادیده گرفته شده در این فایل را به مجموعه کلی اضافه می‌کنیم
                all_ignored_persian_strings_overall.update(ignored_texts_in_file)

    # برگرداندن لیست همه رشته‌ها (دسته بندی شده بر اساس فایل) و مجموعه کلی نادیده گرفته شده‌ها
    return all_persian_texts_by_file, all_ignored_persian_strings_overall

# --- تابع برای تولید کلید معنادار برای هر متن (این تابع بدون تغییر باقی می‌ماند) ---
def generate_base_key_from_text(text: str) -> str:
    """
    یک کلید پایه بر اساس محتوای متن فارسی تولید می‌کند.
    """
    # (کد این تابع همان کد قبلی است)
    key = re.sub(r"[^a-zA-Z0-9_\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]", "_", text.strip())
    key = re.sub(r"_+", "_", key)
    key = key.strip('_')
    if len(key) > MAX_KEY_LENGTH:
        key = key[:MAX_KEY_LENGTH]

    original_text_lower = text.lower()
    if _('signup_sbt_nam') in original_text_lower: prefix = _('signup_sbt_nam')
    elif _('login_orod') in original_text_lower: prefix = _('login_orod')
    elif _('error_khta') in original_text_lower: prefix = _('error_khta')
    elif _('success_mofghit') in original_text_lower or _('success_mofghit') in original_text_lower: prefix = _('success_mofghit')
    elif _('edit_oiraish') in original_text_lower: prefix = _('edit_oiraish')
    elif _('add_azafe') in original_text_lower or _('add_azafe') in original_text_lower: prefix = _('add_azafe')
    elif _('delete_hzf') in original_text_lower: prefix = _('delete_hzf')
    elif _('warning_hshdar') in original_text_lower: prefix = _('warning_hshdar')
    else: prefix = "msg_"

    # حذف حروف فارسی از کلید برای ساخت بخش انگلیسی
    key_en = re.sub(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]", "", key).strip('_')
    if not key_en: key_en = "message" # اگر بخش انگلیسی خالی شد

    final_key = prefix + key_en
    final_key = final_key.lower().strip('_')
    final_key = re.sub(r"_+", "_", final_key)

    # اطمینان از اینکه کلید با عدد شروع نشود
    if final_key and final_key[0].isdigit(): final_key = "_" + final_key
    # در صورتی که همه چیز خالی شد
    return final_key if final_key else "general_message"


# ***** تابع ذخیره‌سازی اصلاح شده برای استفاده از مجموعه نادیده گرفته شده‌ها *****
def save_messages_ast(
    messages_by_file: List[Tuple[str, List[str]]],
    ignored_texts_overall: Set[str], # مجموعه کلی رشته‌هایی که باید نادیده گرفته شوند
    output_path: str
):
    """
    متون فارسی جمع‌آوری شده را با کلیدهای منحصر به فرد در یک فایل پایتون ذخیره می‌کند،
    با نادیده گرفتن رشته‌هایی که در مجموعه ignored_texts_overall هستند.
    """
    # دیکشنری برای نگهداری کلید نهایی -> (متن با repr, نام فایل منبع) برای متن‌های *غیر نادیده گرفته شده*
    final_messages_data: Dict[str, Tuple[str, str]] = {}
    used_keys: Set[str] = set()
    duplicates_found: Dict[str, int] = {} # برای شمارش کلیدهای تکراری پایه

    print("شروع تولید کلیدها و اعمال فیلتر نادیده گرفتن...")
    print(f"تعداد رشته‌های مشخص شده برای نادیده گرفته شدن (بر اساس تحلیل AST): {len(ignored_texts_overall)}")

    # 1. تولید کلیدهای منحصر به فرد و ذخیره اطلاعات منبع فقط برای متن‌های غیر نادیده گرفته شده
    for file_name, texts in messages_by_file:
        print(f" پردازش متن‌ها از فایل: {file_name}")
        for text in texts:
            # *** اعمال فیلتر نادیده گرفتن ***
            if text in ignored_texts_overall:
                # print(f"  نادیده گرفته شد (در لیست ignore): \"{text}\"") # برای Debug
                continue # این متن را پردازش و ذخیره نکن و به متن بعدی برو
            # *********************************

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

            # این شرط نباید بعد از حلقه while لازم باشد، اما به عنوان safeguard می‌ماند
            if final_key in used_keys:
                 print(_('warning_hshdar_dakhli_klyd_hngam_tkhsis_tkrari_bod_ps_az_tlash_brai_ioniksazi'))
                 continue # از این متن صرف نظر می‌کنیم

            used_keys.add(final_key)
            final_messages_data[final_key] = (repr_text, file_name) # ذخیره متن و نام فایل

    print(f"تعداد کلیدهای منحصر به فرد تولید شده (پس از فیلترینگ): {len(final_messages_data)}")


    # 2. گروه‌بندی کلیدها بر اساس فایل منبع برای نوشتن سازمان‌یافته (فقط کلیدهای غیر نادیده گرفته شده اینجا هستند)
    keys_by_source_file = defaultdict(list)
    for key, (_, source_file) in final_messages_data.items():
        keys_by_source_file[source_file].append(key)

    # 3. ذخیره در فایل خروجی با ساختار دسته‌بندی شده
    try:
        with open(output_path, "w", encoding="utf-8") as f:
            f.write("# -*- coding: utf-8 -*-\n")
            f.write("# This file is auto-generated by the AST-based script. Do not edit manually.\n")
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

        print(f"✅ استخراج و فیلترینگ متون فارسی با موفقیت انجام شد.")
        print(f"✅ پیام‌ها به صورت سازمان‌یافته در فایل زیر ذخیره شدند: {output_path}")

    except Exception as e:
        print(_('error_khta_dr_noshtn_fail_khrojy'))


# ***** بلوک اصلی برنامه (اصلاح شده برای استفاده از توابع AST) *****
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Extract Persian strings from Python files using AST, filtering out logging/print messages."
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

    print(f"🔍 جستجو و تحلیل AST در پوشه: {src_folder_path}")
    print(f"💾 فایل خروجی: {output_file_path}")

    try:
        # استفاده از تابع جدید مبتنی بر AST برای یافتن و دسته‌بندی همه رشته‌های فارسی و رشته‌های نادیده گرفتنی
        all_persian_messages_by_file, ignored_persian_messages_overall = find_all_persian_texts_in_project_ast(src_folder_path)

        if not all_persian_messages_by_file:
            print("⚠️ هیچ متن فارسی در فایل‌های پایتون پیدا نشد.")
        else:
            # استفاده از تابع ذخیره‌سازی اصلاح شده که مجموعه نادیده گرفته شده‌ها را می‌پذیرد
            save_messages_ast(
                all_persian_messages_by_file,
                ignored_persian_messages_overall,
                output_file_path
            )
    except FileNotFoundError as e:
        print(f"❌ خطا: {e}")
    except Exception as e:
        print(f"❌ یک خطای غیرمنتظره رخ داد: {e}")