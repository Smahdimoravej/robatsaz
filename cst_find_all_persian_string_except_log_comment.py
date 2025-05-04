import os
import re
import argparse
import ast
import libcst as cst
import sys # برای ارسال خروجی دیباگ به stderr
from typing import List, Tuple, Dict, Set
from collections import defaultdict
import yaml
# *** خطوط وارد کردن برای کلاس‌های Metadata Provider (بدون ExpressionContextProvider و MetadataError) ***
from libcst.metadata import MetadataWrapper, ParentNodeProvider # ParentNodeProvider برای Docstring ها لازم است
# ExpressionContextProvider و MetadataError وارد نمی‌شوند

# --- فلگ برای فعال کردن حالت عیب‌یابی ---
DEBUG_VISITOR = False

# --- تابع کمکی برای چاپ پیام‌های عیب‌یابی ---
def debug_print(*args, **kwargs):
    if DEBUG_VISITOR:
        print("DEBUG:", *args, file=sys.stderr, **kwargs) # ارسال خروجی دیباگ به stderr


# ثابت برای محدود کردن طول کلید تولید شده (اختیاری)
MAX_KEY_LENGTH = 50

# عبارت باقاعده برای تشخیص حروف فارسی
PERSIAN_CHARS_REGEX = re.compile(r'[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]+')


# --- تابع جدید برای استانداردسازی رشته پیش از تولید کلید (بدون تغییر) ---
def standardize_for_keying(text: str) -> str:
    """
    Standardizes a string for key generation by handling whitespace and simple trailing punctuation.
    E.g., " تعداد: " -> "تعداد"
    """
    standardized_text = re.sub(r'\s+', ' ', text).strip()
    chars_to_strip_from_end = ": " # اضافه کردن علائم نگارشی انتهایی رایج دیگر در اینجا (مانند .,!?)
    standardized_text = standardized_text.rstrip(chars_to_strip_from_end)
    return standardized_text

# --- تابع جدید برای آوانگاری (Transliteration) فارسی به لاتین ---
def transliterate_persian_to_latin(text: str) -> str:
    """
    Basic transliteration of Persian characters to Latin characters.
    This is a simplified mapping and may not cover all cases or be suitable
    for generating highly readable English words, but produces Latin keys.
    """
    # Simple mapping of Persian characters to Latin equivalents
    # This can be expanded for better accuracy
    mapping = {
        'ا': 'a', 'ب': 'b', 'پ': 'p', 'ت': 't', 'ث': 's', 'ج': 'j', 'چ': 'ch',
        'ح': 'h', 'خ': 'kh', 'د': 'd', 'ذ': 'z', 'ر': 'r', 'ز': 'z', 'ژ': 'zh',
        'س': 's', 'ش': 'sh', 'ص': 's', 'ض': 'z', 'ط': 't', 'ظ': 'z', 'ع': 'a',
        'غ': 'gh', 'ف': 'f', 'ق': 'gh', 'ک': 'k', 'گ': 'g', 'ل': 'l', 'م': 'm',
        'ن': 'n', 'و': 'v', 'ه': 'h', 'ی': 'y',
        'آ': 'aa', 'ئ': 'ye', 'أ': 'a', 'ؤ': 'o',
        'ۀ': 'h', # Persian Ha with Hamza
        'ء': '', # Hamza
        # Numbers
        '۰': '0', '۱': '1', '۲': '2', '۳': '3', '۴': '4',
        '۵': '5', '۶': '6', '۷': '7', '۸': '8', '۹': '9',
        # Zero-width non-joiner (used to separate parts of words like می)
        '\u200c': '', # ZWNJ character
        # Punctuation and symbols (replace with underscore or remove)
        '.': '_', ',': '_', '?': '_', '!': '_', ':': '_', ';': '_',
        '(': '_', ')': '_', '[': '_', ']': '_', '{': '_', '}': '_',
        '-': '_', '+': '_', '=': '_', '*': '_', '/': '_', '\\': '_',
        ' ': '_', # Replace spaces with underscores
    }

    transliterated_text = ""
    for char in text:
        # Handle common vowel sounds often omitted in Persian script
        # This part is tricky and depends on context, a basic mapping might miss them.
        # For simplicity, we rely on the base character mapping for now.

        transliterated_char = mapping.get(char, char) # Use mapped char, or original if not in map
        transliterated_text += transliterated_char

    # Clean up multiple underscores that might result from punctuation/spaces
    transliterated_text = re.sub(r"_+", "_", transliterated_text)
    transliterated_text = transliterated_text.strip("_")

    return transliterated_text


# --- تابع generate_base_key_from_text (اصلاح شده برای استفاده از آوانگاری) ---
def generate_base_key_from_text(text: str) -> str:
    """
    Generates a base key from Persian text after standardization,
    now using transliteration to produce Latin-based keys.
    """
    standardized_text = standardize_for_keying(text)
    if not standardized_text:
        return "empty_message"

    # *** استفاده از تابع آوانگاری برای ایجاد بخشی از کلید ***
    transliterated_slug = transliterate_persian_to_latin(standardized_text)

    # حفظ منطق پیشوند بر اساس کلمات کلیدی فارسی استاندارد شده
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

    # ترکیب پیشوند با بخش آوانگاری شده
    final_key = prefix + transliterated_slug

    # تمیزکاری نهایی کلید (حذف _ اضافی، مطمئن شدن از شروع نشدن با عدد)
    final_key = re.sub(r"[^a-zA-Z0-9_]+", "_", final_key) # اطمینان از اینکه فقط حروف لاتین، اعداد و _ باقی بمانند
    final_key = re.sub(r"_+", "_", final_key)
    final_key = final_key.strip("_")

    if not final_key:
         final_key = "general_message" # کلید پیش‌فرض اگر آوانگاری چیزی تولید نکرد

    if final_key and final_key[0].isdigit():
        final_key = "_" + final_key


    return final_key


# --- CST Node Visitor برای پیدا کردن و فیلتر کردن رشته‌ها (با استفاده از LibCST) ---
# نیازمند Provider متادیتای ParentNodeProvider هستیم.
class PersianStringExtractorCST(cst.CSTVisitor):
    # ExpressionContextProvider حذف شد
    METADATA_DEPENDENCIES = {ParentNodeProvider} # METADATA_DEPENDENCIES={ParentNodeProvider}

    def __init__(self):
        super().__init__()
        self.all_persian_strings: List[str] = []
        self.ignored_persian_strings: Set[str] = set()
        self._ignorable_context_stack: List[bool] = [False]

        self._seen_all_strings: Set[str] = set()
        self._docstring_strings: Set[str] = set()


    # Helper برای پردازش یک مقدار رشته‌ای خام پایتون که از یک گره لیترال استخراج شده است
    def _process_raw_literal_value(self, raw_value: str):
        debug_print(f"_process_raw_literal_value called with: {raw_value!r}")
        stripped_text = raw_value.strip()
        debug_print(f"  Stripped text: {stripped_text!r}")

        if stripped_text and PERSIAN_CHARS_REGEX.search(stripped_text):
            debug_print(f"  Text contains Persian characters.")
            if stripped_text in self._docstring_strings:
                debug_print(f"  Text is a docstring, skipping.")
                return

            debug_print(f"  Text is not a docstring.")
            if stripped_text not in self._seen_all_strings:
                debug_print(f"  Text not seen, adding to all_persian_strings.")
                self.all_persian_strings.append(stripped_text)
                self._seen_all_strings.add(stripped_text)
            else:
                debug_print(f"  Text already seen.")


            if self._ignorable_context_stack[-1]:
                debug_print(f"  Text is in ignorable context ({self._ignorable_context_stack}), adding to ignored_persian_strings.")
                self.ignored_persian_strings.add(stripped_text)
            else:
                debug_print(f"  Text is not in ignorable context ({self._ignorable_context_stack}).")
        else:
            debug_print(f"  Text is empty or does not contain Persian characters, skipping processing.")


    # *** تابع کمکی جدید برای ارزیابی مقادیر رشته‌ای از انواع گره‌های مختلف و مدیریت خطای FormattedStringContent/Text ***
    def _get_evaluated_string_value(self, node):
        """Safely evaluates a CST string literal node's value, handling concatenation and f-string literals."""
        debug_print(f"_get_evaluated_string_value called for node type: {type(node).__name__}")

        # Define node types once using getattr to handle missing attributes gracefully
        CST_SIMPLE_STRING = cst.SimpleString
        CST_FORMATTED_STRING = cst.FormattedString
        CST_CONCATENATED_STRING = cst.ConcatenatedString
        # Use getattr to get node types that might be missing in older versions
        CST_FORMATTED_STRING_CONTENT = getattr(cst, 'FormattedStringContent', None)
        CST_FORMATTED_STRING_EXPRESSION = getattr(cst, 'FormattedStringExpression', None)
        # *** اضافه شدن FormattedStringText ***
        CST_FORMATTED_STRING_TEXT = getattr(cst, 'FormattedStringText', None)


        if isinstance(node, CST_SIMPLE_STRING):
            debug_print(f"  Node is SimpleString: {node.value!r}")
            try:
                # SimpleString contains the full quoted literal, so ast.literal_eval is appropriate
                value = ast.literal_eval(node.value)
                debug_print(f"  Evaluated SimpleString value: {value!r}")
                return value
            except (ValueError, SyntaxError) as e:
                pos = "N/A"
                try:
                    pos_metadata = self.get_metadata(cst.metadata.PositionProvider, node)
                    pos = f"line {pos_metadata.start.line}, col {pos_metadata.start.column}"
                except Exception:
                    pass # Ignore errors getting position metadata
                debug_print(f"  Could not evaluate SimpleString literal: {node.value!r} at {pos} - {e}")
                return None

        # *** Handle FormattedStringContent (if called directly) - use node.value directly ***
        # This branch is less likely to be hit now, but keep for robustness
        elif CST_FORMATTED_STRING_CONTENT is not None and isinstance(node, CST_FORMATTED_STRING_CONTENT):
            debug_print(f"  Node is FormattedStringContent (direct call): {node.value!r}")
            try:
                 # Use the raw value directly for content/text parts
                 part_value = node.value # <<< Use value directly
                 if isinstance(part_value, str):
                     debug_print(f"  Using FormattedStringContent value directly: {part_value!r}")
                     return part_value
                 else:
                     # This case is unlikely for FormattedStringContent.value
                     debug_print(f"  FormattedStringContent value is not string directly: {part_value!r}")
                     return None
            except Exception as e: # Catch generic Exception for safety
                 pos = "N/A"
                 try:
                     pos_metadata = self.get_metadata(cst.metadata.PositionProvider, node)
                     pos = f"line {pos_metadata.start.line}, col {pos_metadata.start.column}"
                 except Exception:
                    pass
                 debug_print(f"  Error processing FormattedStringContent literal (direct call): {node.value!r} at {pos} - {e}")
                 return None


        # *** Improved FormattedString handling - now checks for FormattedStringText and uses part.value directly ***
        elif isinstance(node, CST_FORMATTED_STRING):
            # Removed code generation from debug print here to avoid TypeError
            debug_print(f"  Node is FormattedString (evaluating literal parts): [Source representation removed to avoid TypeError]")
            evaluated_parts = []
            contains_expression = False
            try:
                 for part in node.parts:
                     # Check for FormattedStringContent or FormattedStringText
                     is_literal_part = False
                     if CST_FORMATTED_STRING_CONTENT is not None and isinstance(part, CST_FORMATTED_STRING_CONTENT):
                         is_literal_part = True
                     elif CST_FORMATTED_STRING_TEXT is not None and isinstance(part, CST_FORMATTED_STRING_TEXT):
                         is_literal_part = True

                     if is_literal_part: # If it's a literal content part (either type)
                         debug_print(f"    Processing literal part ({type(part).__name__}): {part.value!r}")
                         try:
                             # *** Use part.value directly - DO NOT use ast.literal_eval here ***
                             part_value = part.value # <<< Use value directly
                             if isinstance(part_value, str):
                                 debug_print(f"    Using literal part value directly: {part_value!r}")
                                 evaluated_parts.append(part_value)
                             else:
                                  # This case is unlikely for these node types.value
                                  debug_print(f"    Literal part value is not string: {part_value!r}")
                         except Exception as e: # Catch generic Exception for safety
                             pos = "N/A"
                             try:
                                 pos_metadata = self.get_metadata(cst.metadata.PositionProvider, part)
                                 pos = f"line {pos_metadata.start.line}, col {pos_metadata.start.column}"
                             except Exception:
                                pass
                             debug_print(f"    Error processing literal part: {part.value!r} at {pos} - {e}")


                     # Check for FormattedStringExpression
                     elif CST_FORMATTED_STRING_EXPRESSION is not None and isinstance(part, CST_FORMATTED_STRING_EXPRESSION):
                         debug_print(f"    FormattedString contains Expression, cannot get full static value.")
                         contains_expression = True
                     else:
                          # If the part is not recognized as a literal part or expression
                          debug_print(f"    Unknown FormattedString part type or type not found: {type(part).__name__}. Skipping.")


                 if evaluated_parts:
                     # Concatenate the collected literal parts
                     full_static_string = "".join(evaluated_parts)
                     if contains_expression:
                         debug_print(f"  Evaluated partial FormattedString (literal parts): {full_static_string!r} (Contains expressions)")
                         return full_static_string # Return the concatenated literal parts
                     else:
                         debug_print(f"  Evaluated full literal FormattedString: {full_static_string!r}")
                         return full_static_string # Return the concatenated literal parts

                 else:
                      # This happens if the f-string is empty or only contains expressions
                      debug_print(f"  No evaluable literal parts found in FormattedString.")
                      return None # No static string content


            except Exception as e:
                 pos = "N/A"
                 try:
                     pos_metadata = self.get_metadata(cst.metadata.PositionProvider, node)
                     pos = f"line {pos_metadata.start.line}, col {pos_metadata.start.column}"
                 except Exception:
                    pass
                 debug_print(f"  Error evaluating FormattedString: [Source representation removed to avoid TypeError] at {pos} - {e}")
                 return None

        # *** Improved ConcatenatedString handling ***
        # This logic seems okay, as it mostly relies on SimpleString
        elif isinstance(node, CST_CONCATENATED_STRING):
            # Removed code generation from debug print here to avoid TypeError
            debug_print(f"  Node is ConcatenatedString: [Source representation removed to avoid TypeError]")
            evaluated_parts = []
            concat_nodes_to_process = [node] # Start with the main ConcatenatedString node
            try:
                 # Use a queue to process nested ConcatenatedString parts
                 while concat_nodes_to_process:
                      current_node = concat_nodes_to_process.pop(0) # Get the next node from the front of the queue

                      # If the current node is a SimpleString, evaluate it (uses ast.literal_eval)
                      if isinstance(current_node, CST_SIMPLE_STRING):
                           debug_print(f"    Processing SimpleString part of ConcatenatedString: {current_node.value!r}")
                           try:
                                # SimpleString is a full literal
                                part_value = ast.literal_eval(current_node.value)
                                if isinstance(part_value, str):
                                     debug_print(f"    Evaluated SimpleString part value: {part_value!r}")
                                     evaluated_parts.append(part_value)
                                else:
                                     debug_print(f"    Evaluated SimpleString part is not string: {part_value!r}")
                           except (ValueError, SyntaxError) as e:
                                pos = "N/A"
                                try:
                                    pos_metadata = self.get_metadata(cst.metadata.PositionProvider, current_node)
                                    pos = f"line {pos_metadata.start.line}, col {pos_metadata.start.column}"
                                except Exception:
                                    pass
                                debug_print(f"    Could not evaluate SimpleString part literal: {current_node.value!r} at {pos} - {e}")

                      # If the current node is a nested ConcatenatedString, add its parts to the front of the queue
                      elif isinstance(current_node, CST_CONCATENATED_STRING):
                           debug_print(f"    Processing nested ConcatenatedString.")
                           # Add the second part first, so the first part is processed next (maintaining order)
                           concat_nodes_to_process.insert(0, current_node.second_string)
                           # Add the first part second
                           concat_nodes_to_process.insert(0, current_node.first_string)

                      # If the current node is something else unexpected within a concatenation
                      else:
                           debug_print(f"    Unknown ConcatenatedString part type: {type(current_node).__name__}. Skipping.")


                 if evaluated_parts:
                      debug_print(f"  Successfully evaluated ConcatenatedString parts. Concatenating.")
                      return "".join(evaluated_parts) # Concatenate the evaluated parts
                 else:
                      debug_print(f"  No evaluable parts found in ConcatenatedString.")
                      return None # No static string content

            except Exception as e:
                 pos = "N/A"
                 try:
                     pos_metadata = self.get_metadata(cst.metadata.PositionProvider, node)
                     pos = f"line {pos_metadata.start.line}, col {pos_metadata.start.column}"
                 except Exception:
                    pass
                 debug_print(f"  Error evaluating ConcatenatedString: [Source representation removed to avoid TypeError] at {pos} - {e}")
                 return None


        # This part is reached if the node is not one of the handled string literal types.
        debug_print(f"  Node type {type(node).__name__} is not a handled string literal type.")
        return None


    # --- متدهای Visit برای گره‌های لیترال رشته‌ای ---
    # این متدها حالا از تابع کمکی جدید برای دریافت مقدار ارزیابی شده استفاده می‌کنند
    def visit_SimpleString(self, node: cst.SimpleString) -> None:
        debug_print(f"Visiting SimpleString: {node.value!r}")
        # Rely on _get_evaluated_string_value for evaluation and _process_raw_literal_value for processing
        evaluated_value = self._get_evaluated_string_value(node)
        if isinstance(evaluated_value, str):
             self._process_raw_literal_value(evaluated_value)
        # Default visitor continues traversal for children of SimpleString if any (unlikely)


    # *** اصلاح: متدهای Visit برای FormattedString و ConcatenatedString اضافه شد ***
    # این متدها حالا از تابع کمکی جدید استفاده می‌کنند تا بخش‌های رشته‌ای آن‌ها را پردازش کنند.
    # توجه: Visitor پیش‌فرض خودش گره‌های فرزند (مانند SimpleString های داخل آن‌ها) را Visit می‌کند.
    # بنابراین، visit_SimpleString برای بخش‌های لیترال داخل f-string ها و رشته‌های چسبیده فراخوانی خواهد شد.
    # متدهای visit_FormattedString و visit_ConcatenatedString در اینجا بیشتر برای اطمینان از پردازش در صورت نیاز و دیباگ هستند.
    # منطق اصلی استخراج از طریق visit_SimpleString و _get_evaluated_string_value رخ می‌دهد.
    def visit_FormattedString(self, node: cst.FormattedString) -> None:
        # Removed code generation from debug print here to avoid TypeError
        debug_print(f"Visiting FormattedString: [Source representation removed to avoid TypeError]")
        # فراخوانی _get_evaluated_string_value در اینجا تلاش می‌کند کل f-string را ارزیابی کند
        # (اگر فقط بخش‌های لیترال داشته باشد).
        # بخش‌های لیترال منفرد هم توسط visit_SimpleString جداگانه پردازش می‌شوند.
        # این ممکن است منجر به پردازش مضاعف بخش‌های لیترال شود، اما برای اطمینان از اینکه چیزی از قلم نیفتد، خوب است.
        evaluated_value = self._get_evaluated_string_value(node)
        if isinstance(evaluated_value, str):
             self._process_raw_literal_value(evaluated_value)
        # Default visitor will traverse into parts.

    def visit_ConcatenatedString(self, node: cst.ConcatenatedString) -> None:
        # Removed code generation from debug print here to avoid TypeError
        debug_print(f"Visiting ConcatenatedString: [Source representation removed to avoid TypeError]")
        # فراخوانی _get_evaluated_string_value در اینجا تلاش می‌کند کل رشته چسبیده را ارزیابی کند.
        # بخش‌های SimpleString منفرد هم توسط visit_SimpleString جداگانه پردازش می‌شوند.
        evaluated_value = self._get_evaluated_string_value(node)
        if isinstance(evaluated_value, str):
             self._process_raw_literal_value(evaluated_value)
        # Default visitor will traverse into parts.

    # *** اضافه شدن متدهای visit/leave برای If و Raise با پیام دیباگ ***
    def visit_If(self, node: cst.If) -> None:
        debug_print(f"Visiting If statement...")
        # Allow default traversal into test and body
        pass

    def leave_If(self, node: cst.If) -> None:
        debug_print(f"Leaving If statement...")
        # Allow default traversal
        pass

    def visit_Raise(self, node: cst.Raise) -> None:
        debug_print(f"Visiting Raise statement...")
        # Allow default traversal into the exception value
        pass

    def leave_Raise(self, node: cst.Raise) -> None:
        debug_print(f"Leaving Raise statement...")
        # Allow default traversal
        pass


    # --- متدهای Visit/Leave برای گره‌های فراخوانی (برای مدیریت Stack بافتار قابل نادیده گرفتن) ---
    def visit_Call(self, node: cst.Call) -> None:
        # Removed code generation from debug print here to avoid TypeError
        debug_print(f"Visiting Call (func: {type(node.func).__name__})...")
        is_ignorable = self._is_ignorable_call(node)
        debug_print(f"  Is ignorable call? {is_ignorable}")
        self._ignorable_context_stack.append(self._ignorable_context_stack[-1] or is_ignorable)
        debug_print(f"  Ignorable context stack: {self._ignorable_context_stack}")


    def leave_Call(self, node: cst.Call) -> None:
        # Removed code generation from debug print here
        debug_print(f"Leaving Call (func: {type(node.func).__name__})...")
        self._ignorable_context_stack.pop()
        debug_print(f"  Ignorable context stack: {self._ignorable_context_stack}")


    def _is_ignorable_call(self, node: cst.Call) -> bool:
         func_node = node.func
         # debug_print(f"Checking if call is ignorable. Func node type: {type(func_node).__name__}")
         if isinstance(func_node, cst.Name):
              # debug_print(f"Func node is Name: {func_node.value!r}")
              if func_node.value == 'print':
                   debug_print("  Match: print call.")
                   return True
         elif isinstance(func_node, cst.Attribute):
              # Removed code generation from debug print here
              debug_print(f"Func node is Attribute (attr: {func_node.attr.value!r})...")
              logging_levels = ['info', 'debug', 'warning', 'error', 'critical']
              db_execute_methods = ['execute', 'executemany', 'executescript', 'callproc']

              if func_node.attr.value in logging_levels:
                   # debug_print(f"Attribute is logging level: {func_node.attr.value!r}")
                   if isinstance(func_node.value, cst.Name):
                        caller_name = func_node.value.value
                        # debug_print(f"Caller name: {caller_name!r}")
                        if caller_name in ['logging', 'logger']:
                             debug_print("  Match: logging call.")
                             return True
              elif func_node.attr.value in db_execute_methods:
                   # debug_print(f"Attribute is DB execute method: {func_node.attr.value!r}")
                   if isinstance(func_node.value, cst.Name):
                        caller_name = func_node.value.value
                        # debug_print(f"Caller name: {caller_name!r}")
                        if 'cursor' in caller_name.lower() or 'conn' in caller_name.lower() or 'db' in caller_name.lower() or 'sql' in caller_name.lower():
                             debug_print("  Match: DB execute call.")
                             return True
         # debug_print("Not an ignorable call.")
         return False


    # --- متدهای Visit برای گره‌های Container که می‌توانند Docstring داشته باشند ---
    def visit_Module(self, node: cst.Module) -> None:
         debug_print(f"Visiting Module.")
         self._check_and_add_docstring(node.body)

    def visit_ClassDef(self, node: cst.ClassDef) -> None:
         debug_print(f"Visiting ClassDef: {node.name.value}")
         self._check_and_add_docstring(node.body.body)

    def visit_FunctionDef(self, node: cst.FunctionDef) -> None:
         debug_print(f"Visiting FunctionDef: {node.name.value}")
         self._check_and_add_docstring(node.body.body)


    # *** اصلاح: استفاده از تابع کمکی _get_evaluated_string_value در Docstring check و مدیریت خطا ***
    def _check_and_add_docstring(self, body_list: List[cst.BaseStatement]) -> None:
        """اولین دستور در یک بدنه را برای Docstring بررسی کرده و محتوای آن را اضافه می‌کند."""
        debug_print(f"_check_and_add_docstring called with body list of length {len(body_list)}.")
        if body_list:
            first_statement = body_list[0]
            debug_print(f"  First statement type: {type(first_statement).__name__}")
            if isinstance(first_statement, cst.SimpleStatementLine) and len(first_statement.body) == 1:
                debug_print("  First statement is a SimpleStatementLine with one body item.")
                first_line = first_statement.body[0]
                debug_print(f"  First line body type: {type(first_line).__name__}")
                if isinstance(first_line, cst.Expr):
                     debug_print("  First line body is an Expression.")
                     value_node = first_line.value # این گره رشته‌ای Docstring است
                     debug_print(f"  Expression value node type (Docstring candidate): {type(value_node).__name__}")

                     # استفاده از تابع کمکی برای ارزیابی مقدار Docstring
                     # تابع کمکی حالا خطای AttributeError مربوط به FormattedStringContent را مدیریت می‌کند
                     docstring_value = self._get_evaluated_string_value(value_node)
                     debug_print(f"  Evaluated docstring value: {docstring_value!r}")

                     if isinstance(docstring_value, str):
                           debug_print("  Evaluated docstring value is a string.")
                           stripped_docstring_text = docstring_value.strip()
                           debug_print(f"  Stripped docstring text: {stripped_docstring_text!r}")
                           if stripped_docstring_text and PERSIAN_CHARS_REGEX.search(stripped_docstring_text):
                                debug_print(f"  Docstring text contains Persian chars and is not empty.")
                                # اضافه کردن به مجموعه docstring ها برای فیلتر کردن بعدی
                                self._docstring_strings.add(stripped_docstring_text)
                                debug_print(f"  Added docstring '{stripped_docstring_text}' to _docstring_strings.")
                           else:
                                debug_print(f"  Docstring text is empty or has no Persian chars.")
                     else:
                          debug_print(f"  Evaluated docstring value is not a string or could not be evaluated.")
            else:
                 debug_print(f"  First statement is not a SimpleStatementLine with one body item, or body is empty.")


# --- تابع برای پیدا کردن متن‌های فارسی با استفاده از CST ---
def find_persian_texts_using_cst(file_path: str) -> Tuple[List[str], Set[str]]:
    debug_print(f"--- Processing file: {file_path} ---")
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            code = f.read()
    except Exception as e:
        print(f"❌ Error reading file {file_path}: {e}")
        debug_print(f"Error reading file {file_path}: {e}")
        return [], set()

    if not code.strip():
        debug_print("File is empty or whitespace only.")
        return [], set()

    try:
        debug_print("Parsing module with libcst.parse_module.")
        cst_tree = cst.parse_module(code)
        debug_print("Parsing successful. Creating MetadataWrapper.")
        # MetadataWrapper همچنان لازم است زیرا ParentNodeProvider در METADATA_DEPENDENCIES است
        metadata_wrapper = cst.metadata.MetadataWrapper(cst_tree)
        debug_print("MetadataWrapper created. Creating visitor.")
        extractor = PersianStringExtractorCST()
        debug_print("Visitor created. Visiting tree.")
        metadata_wrapper.visit(extractor) # پیمایش CST با Visitor انجام می‌شود که متدهای visit_* را فراخوانی می‌کند
        debug_print("Visiting finished.")

    except cst.ParserSyntaxError as e:
        print(f"❌ CST parsing error in file {file_path}: {e}")
        debug_print(f"CST parsing error in file {file_path}: {e}")
        return [], set()
    except Exception as e:
        print(f"❌ Error processing file {file_path} (not CST parsing error): {type(e).__name__}: {e}")
        debug_print(f"Error processing file {file_path} (not CST parsing error): {type(e).__name__}: {e}")
        return [], set()

    debug_print(f"--- Finished processing file: {file_path} ---")
    debug_print(f"  Total potential Persian strings found: {len(extractor.all_persian_strings)}")
    debug_print(f"  Total ignored Persian strings: {len(extractor.ignored_persian_strings)}")

    return extractor.all_persian_strings, extractor.ignored_persian_strings

# --- تابع اصلی برنامه ---
def main():
    parser = argparse.ArgumentParser(
        description="Extract Persian strings from Python files using CST, filtering out Docstrings and logging/print/DB messages, handling concatenation, and saving as YAML."
    )
    # *** اصلاح: اجازه دادن به ورودی پوشه (--src)، ورودی فایل (--file) یا تحلیل خود اسکریپت (--analyze-self) ***
    group = parser.add_mutually_exclusive_group(required=True) # باید یکی از این گزینه‌ها مشخص شود
    group.add_argument(
        "--src",
        help="Path to the source directory to process.",
    )
    group.add_argument(
        "--file",
        action="append", # اجازه می‌دهد چندین بار از --file استفاده شود
        help="Path to a specific Python file to process. Can be used multiple times.",
        dest="files", # مقادیر را در args.files به صورت لیست ذخیره می‌کند
    )
    group.add_argument(
        "--analyze-self",
        action="store_true", # فلگ، بدون نیاز به آرگومان
        help="Analyze the script file itself for Persian strings.",
    )

    parser.add_argument(
        "--output",
        help="Path to the output messages file.",
        # اینجا required=True قرار نمی‌دهیم، چون در حالت analyze-self ممکن است پیش‌فرض داشته باشیم.
        # شرط required بودن در کد چک می‌شود.
    )

    parser.add_argument(
        "--debug-visitor",
        action="store_true", # فلگ، بدون نیاز به آرگومان
        help="Enable detailed debug prints for the CST visitor.",
    )

    args = parser.parse_args()

    global DEBUG_VISITOR # دسترسی به فلگ سراسری
    if args.debug_visitor:
        DEBUG_VISITOR = True
        print("--- Debugging Enabled ---", file=sys.stderr)


    current_working_directory = os.getcwd()
    files_to_process = []
    output_file_path = None # مقداردهی اولیه مسیر فایل خروجی

    if args.src:
        src_folder_path = os.path.join(current_working_directory, args.src)
        # *** رشته "پوشه مشخص شده یافت نشد" در اینجا قرار دارد. این بخش از کد قبل از تحلیل CST اجرا می‌شود. ***
        # این رشته توسط Visitor پردازش نمی‌شود چون در کد خود اسکریپت است و در این حالت اسکریپت خودش را تحلیل نمی‌کند.
        if not os.path.isdir(src_folder_path):
             # این رشته را تنها زمانی می‌بینیم که --src استفاده شده و پوشه پیدا نشود.
             # این رشته توسط Visitor پردازش نمی‌شود چون در کد خود اسکریپت است.
             raise FileNotFoundError(f"پوشه مشخص شده یافت نشد: {src_folder_path}")

        print(f"🔍 Searching and analyzing CST in folder: {src_folder_path}")
        for root, _, files in os.walk(src_folder_path):
             for file in files:
                  if file.endswith(".py"):
                       files_to_process.append(os.path.join(root, file))

        # بررسی required بودن --output در این حالت
        if not args.output:
            print("❌ Error: --output is required when using --src.")
            sys.exit(1) # خروج از برنامه با کد خطا
        output_file_path = os.path.join(current_working_directory, args.output)


    elif args.files:
        # استفاده مستقیم از مسیر فایل‌های ارائه شده
        print(f"🔍 Analyzing specific files: {args.files}")
        files_to_process = [os.path.join(current_working_directory, f) for f in args.files]
        # بررسی وجود فایل‌ها
        for f_path in files_to_process:
            if not os.path.isfile(f_path):
                raise FileNotFoundError(f"Specified file not found: {f_path}")

        # بررسی required بودن --output در این حالت
        if not args.output:
            print("❌ Error: --output is required when using --file.")
            sys.exit(1) # خروج از برنامه با کد خطا
        output_file_path = os.path.join(current_working_directory, args.output)


    elif args.analyze_self:
        # تحلیل خود اسکریپت
        script_path = os.path.abspath(__file__)
        if not os.path.isfile(script_path):
            # این مورد نباید رخ دهد مگر اینکه فایل اسکریپت حذف شود
            raise FileNotFoundError(f"Script file not found: {script_path}")

        files_to_process = [script_path]
        print(f"🔍 Analyzing script file: {script_path}")

        # ارائه یک مسیر پیش‌فرض برای فایل خروجی در حالت تحلیل خود اسکریپت اگر مشخص نشده باشد
        if not args.output:
             output_file_path = os.path.join(current_working_directory, "messages_self_analysis.yaml")
             print(f"💾 Using default output file for self-analysis: {output_file_path}")
        else:
             output_file_path = os.path.join(current_working_directory, args.output)
             print(f"💾 Output file: {output_file_path}")

        # در حالت تحلیل خود اسکریپت، شاید بخواهید دیباگ به طور پیش‌فرض فعال باشد
        # if not args.debug_visitor:
        #     DEBUG_VISITOR = True # یا فقط یک پیام هشدار چاپ کنید


    # اگر هیچ فایلی برای پردازش پیدا نشد/مشخص نشد (این حالت توسط argparse handling اولیه گرفته می‌شود، اما برای اطمینان)
    if not files_to_process:
         print("⚠️ No processing mode specified (--src, --file, or --analyze-self).")
         sys.exit(1) # خروج از برنامه

    # ... بقیه منطق پردازش و ذخیره نتایج (حلقه روی files_to_process و فراخوانی find_persian_texts_using_cst) ...

    all_persian_messages_by_file = []
    all_ignored_persian_strings_overall: Set[str] = set()

    # پردازش لیست جمع‌آوری شده/ارائه شده از فایل‌ها
    for file_path in files_to_process:
        # محاسبه مسیر نسبی برای نمایش در خروجی و استفاده در YAML
        relative_path = os.path.relpath(file_path, current_working_directory)

        # تابع find_persian_texts_using_cst خودش پیام "Analyzing CST file" را چاپ می‌کند و خطا را مدیریت می‌کند

        all_texts_in_file, ignored_texts_in_file = find_persian_texts_using_cst(file_path)

        # اضافه کردن نتایج فایل فعلی به لیست کلی
        if all_texts_in_file:
            all_persian_messages_by_file.append(
                (relative_path, all_texts_in_file)
            )

        all_ignored_persian_strings_overall.update(ignored_texts_in_file)


    # بقیه منطق ذخیره (بدون تغییر)
    print("\nStarting string processing and key generation (grouping similarities)...")
    print(f"Number of strings marked for ignoring (from logging/print/DB): {len(all_ignored_persian_strings_overall)}")

    standardized_text_to_original_text: Dict[str, str] = {}
    standardized_text_to_key: Dict[str, str] = {}
    used_keys: Set[str] = set()
    key_base_duplicates: Dict[str, int] = {}

    # Pass 1: Generate keys and group variations
    # Sorting files for consistent key generation order
    messages_by_file_sorted_for_pass1 = sorted(all_persian_messages_by_file, key=lambda item: item[0])

    for file_name, texts in messages_by_file_sorted_for_pass1:
        for original_text in texts:
            if original_text in all_ignored_persian_strings_overall:
                debug_print(f"Skipping ignored string in Pass 1 key generation: {original_text!r}")
                continue

            standardized_text = standardize_for_keying(original_text)
            debug_print(f"Pass 1: Original: {original_text!r}, Standardized: {standardized_text!r}")

            if standardized_text not in standardized_text_to_key:
                base_key = generate_base_key_from_text(original_text)
                final_key = base_key
                counter = key_base_duplicates.get(base_key, 0)
                while final_key in used_keys:
                    counter += 1
                    final_key = f"{base_key}_{counter}"

                if counter > 0:
                     key_base_duplicates[base_key] = counter

                if final_key in used_keys:
                     print(f"    ** Internal Warning: Final key '{final_key}' was duplicated after unique-fying for standardized '{standardized_text}'.")
                     continue

                used_keys.add(final_key)
                standardized_text_to_key[standardized_text] = final_key
                standardized_text_to_original_text[standardized_text] = original_text
            # else:
                 # debug_print(f"Pass 1: Standardized text '{standardized_text}' already has key '{standardized_text_to_key[standardized_text]}'.")

    print(f"Number of unique strings (after standardization and filtering) in the entire project: {len(standardized_text_to_key)}")


    # Pass 2: Write to YAML using generated keys and maintaining file/source order
    try:
        with open(output_file_path, "w", encoding="utf-8") as f:
            f.write("# This file is auto-generated by the CST-based script. Do not edit manually.\n")
            f.write("# Messages are grouped by their source file.\n")
            f.write("# Docstrings and messages within print()/logging()/DB calls are filtered out.\n")
            f.write("# Variations are grouped under a single key based on standardization.\n")
            f.write("# Messages within each file group appear in source code order.\n")
            f.write("# Handles implicitly concatenated strings in source code.\n\n")

            # Sorting files again for consistent output order
            messages_by_file_sorted_for_pass2 = sorted(all_persian_messages_by_file, key=lambda item: item[0])

            for file_name, texts in messages_by_file_sorted_for_pass2:
                f.write(f"\n# ----------------------------------------\n")
                f.write(f"# Messages from: {file_name}\n")
                f.write(f"# ----------------------------------------\n")

                file_messages_dict_ordered: Dict[str, str] = {}

                for original_text in texts:
                    if original_text in all_ignored_persian_strings_overall:
                         debug_print(f"Skipping ignored string in Pass 2 saving: {original_text!r}")
                         continue

                    standardized_text = standardize_for_keying(original_text)
                    # Use the key determined in pass 1
                    if standardized_text in standardized_text_to_key:
                        final_key = standardized_text_to_key[standardized_text]
                        file_messages_dict_ordered[final_key] = original_text
                    # else:
                         # debug_print(f"Pass 2: Standardized text '{standardized_text}' from file {file_name} was not found in standardized_text_to_key from pass 1. This should not happen.")


                yaml.dump(file_messages_dict_ordered, f, allow_unicode=True, default_flow_style=False, sort_keys=False)


        print(f"✅ Persian text extraction and filtering (including Docstrings and logging/print/DB) completed successfully.")
        print(f"✅ Messages saved in organized YAML format to: {output_file_path}")

    except Exception as e:
        print(f"❌ Error writing output file {output_file_path}: {e}")


# ***** بلوک اصلی برنامه (فراخوانی تابع اصلی) *****
if __name__ == "__main__":
    try:
        main()
    except FileNotFoundError as e:
        print(f"❌ Error: {e}")
    except Exception as e:
        print(f"❌ An unexpected error occurred: {type(e).__name__}: {e}")