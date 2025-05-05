import os
import re
import argparse
import ast
import libcst as cst
import sys
from typing import List, Tuple, Dict, Set
from collections import defaultdict
import yaml

from libcst.metadata import MetadataWrapper, ParentNodeProvider, PositionProvider

DEBUG_VISITOR = False


def debug_print(*args, **kwargs):
    if DEBUG_VISITOR:
        print("DEBUG:", *args, file=sys.stderr, **kwargs)


MAX_KEY_LENGTH = 50

PERSIAN_CHARS_REGEX = re.compile(
    r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]+"
)


def standardize_for_keying(text: str) -> str:
    # Reused for key generation and final YAML value based on literal parts
    standardized_text = re.sub(r"\s+", " ", text).strip()
    chars_to_strip_from_end = ": "
    standardized_text = standardized_text.rstrip(chars_to_strip_from_end)
    return standardized_text


def transliterate_persian_to_latin(text: str) -> str:
    mapping = {
        "ا": "a",
        "ب": "b",
        "پ": "p",
        "ت": "t",
        "ث": "s",
        "ج": "j",
        "چ": "ch",
        "ح": "h",
        "خ": "kh",
        "د": "d",
        "ذ": "z",
        "ر": "r",
        "ز": "z",
        "ژ": "zh",
        "س": "s",
        "ش": "sh",
        "ص": "s",
        "ض": "z",
        "ط": "t",
        "ظ": "z",
        "ع": "a",
        "غ": "gh",
        "ف": "f",
        "ق": "gh",
        "ک": "k",
        "گ": "g",
        "ل": "l",
        "م": "m",
        "ن": "n",
        "و": "o",
        "ه": "h",
        "ی": "y",
        "آ": "aa",
        "ئ": "ye",
        "أ": "a",
        "ؤ": "o",
        "ۀ": "h",
        "ء": "",
        "َ": "a",
        "ُ": "o",
        "ِ": "e",
        "ّ": "",
        "ْ": "",
        "ً": "an",
        "ٌ": "on",
        "ٍ": "en",
        "\u200c": "",
        ".": "_",
        ",": "_",
        "?": "_",
        "!": "_",
        ":": "_",
        ";": "_",
        "(": "_",
        ")": "_",
        "[": "_",
        "]": "_",
        "{": "_",
        "}": "_",
        "-": "_",
        "+": "_",
        "=": "_",
        "*": "_",
        "/": "_",
        "\\": "_",
        " ": "_",
        "0": "0",
        "1": "1",
        "2": "2",
        "3": "3",
        "4": "4",
        "5": "5",
        "6": "6",
        "7": "7",
        "8": "8",
        "9": "9",
    }

    transliterated_text = ""
    i = 0
    while i < len(text):
        char = text[i]
        next_char = text[i + 1] if i + 1 < len(text) else None

        if char == "چ" and next_char == "ه":
            transliterated_text += "cheh"
            i += 2
            continue
        elif char == "ی" and next_char == "د":
            transliterated_text += "yd"
            i += 2
            continue
        elif char == "ه" and i == len(text) - 1:
            transliterated_text += "e"
            i += 1
            continue
        elif char == "ی" and i == len(text) - 1:
            transliterated_text += "y"
            i += 1
            continue
        elif char == "ی":
            transliterated_text += "i"
            i += 1
            continue
        elif char == "و":
            transliterated_text += mapping.get(char, char)
            i += 1
            continue
        elif char == "ع":
            transliterated_text += "a"
            i += 1
            continue
        elif char == "ا":
            transliterated_text += "a"
            i += 1
            continue
        elif char == "د":
            transliterated_text += "d"
            i += 1
            continue

        transliterated_char = mapping.get(char, char)
        transliterated_text += transliterated_char
        i += 1

    transliterated_text = re.sub(r"_+", "_", transliterated_text)
    transliterated_text = transliterated_text.strip("_")

    return transliterated_text.lower()


def generate_base_key_from_text(text: str) -> str:
    standardized_text = standardize_for_keying(text)
    if not standardized_text:
        return "empty_message"

    transliterated_slug = transliterate_persian_to_latin(standardized_text)

    standardized_text_lower = standardized_text.lower()
    if "ثبت نام" in standardized_text_lower:
        prefix = "signup_"
    elif "ورود" in standardized_text_lower:
        prefix = "login_"
    elif "خطا" in standardized_text_lower:
        prefix = "error_"
    elif "موفقیت" in standardized_text_lower or "موفق" in standardized_text_lower:
        prefix = "success_"
    elif "ویرایش" in standardized_text_lower:
        prefix = "edit_"
    elif "افزودن" in standardized_text_lower or "اضافه" in standardized_text_lower:
        prefix = "add_"
    elif "حذف" in standardized_text_lower:
        prefix = "delete_"
    elif "هشدار" in standardized_text_lower:
        prefix = "warning_"
    else:
        prefix = "msg_"

    if not transliterated_slug:
        transliterated_slug = "message"

    final_key = prefix + transliterated_slug

    final_key = re.sub(r"[^a-z0-9_]+", "_", final_key)
    final_key = re.sub(r"_+", "_", final_key)
    final_key = final_key.strip("_")

    if not final_key:
        final_key = "general_message"

    if final_key and final_key[0].isdigit():
        final_key = "_" + final_key

    return final_key


class PersianStringExtractorCST(cst.CSTVisitor):
    METADATA_DEPENDENCIES = {ParentNodeProvider, PositionProvider}

    def __init__(self, file_path: str):
        super().__init__()
        # Stores tuples: (reconstructed_string, file_path, line_number, literal_parts_text_for_keying)
        self.all_persian_strings: List[Tuple[str, str, int, str]] = (
            []
        )  # (reconstructed_string, file_path, line_number, literal_parts_text_for_keying)
        self.ignored_persian_strings: Set[str] = set()
        self._ignorable_context_stack: List[bool] = [False]
        self._docstring_strings: Set[str] = (
            set()
        )  # To store docstring text for exclusion
        self.file_path = file_path

    def _record_persian_string_with_context(
        self, reconstructed_string: str, text_for_keying: str, node: cst.BaseString
    ):
        debug_print(
            f"_record_persian_string_with_context called with reconstructed_string: {reconstructed_string!r}, text_for_keying: {text_for_keying!r}"
        )

        stripped_text_for_keying = text_for_keying.strip()

        if not stripped_text_for_keying or not PERSIAN_CHARS_REGEX.search(
            stripped_text_for_keying
        ):
            debug_print(
                f"  Text for keying is empty or has no Persian chars after stripping. Skipping recording."
            )
            return  # Only record if the text for keying is non-empty and has Persian chars

        # Get line number using Metadata
        try:
            pos_metadata = self.get_metadata(PositionProvider, node)
            line_number = pos_metadata.start.line
            debug_print(
                f"  Node position: line {line_number}, col {pos_metadata.start.column}"
            )
        except Exception as e:
            line_number = -1  # Default value on error
            debug_print(
                f"  Could not get position metadata for node: {type(node).__name__} - {e}"
            )

        # Checking against the set of ignored strings (docstrings, logging calls, etc.)
        # Note: We check the 'stripped_text_for_keying' against the set of ignored strings.
        # This set is populated by _process_raw_literal_value_for_ignored and _check_and_add_docstring.
        if stripped_text_for_keying in self.ignored_persian_strings:
            debug_print(
                f"  Text for keying '{stripped_text_for_keying}' is marked as ignored. Skipping recording."
            )
            return  # Do not record if the text content is ignored

        # If it passed all checks, record the reconstructed string, file path, line number, and the text for keying
        self.all_persian_strings.append(
            (
                reconstructed_string,
                self.file_path,
                line_number,
                stripped_text_for_keying,
            )
        )
        debug_print(
            f"  Recorded '{reconstructed_string}' (keying: '{stripped_text_for_keying}') from {self.file_path}:{line_number}."
        )

    # Helper to process a raw literal value (used for SimpleString and literal parts)
    # This is now primarily for identifying ignored strings based on context.
    # Recording happens in _record_persian_string_with_context.
    def _process_raw_literal_value_for_ignored(self, raw_value: str):
        debug_print(
            f"_process_raw_literal_value_for_ignored called with: {raw_value!r}"
        )
        stripped_text = raw_value.strip()
        debug_print(f"  Stripped text: {stripped_text!r}")

        if stripped_text and PERSIAN_CHARS_REGEX.search(stripped_text):
            debug_print(f"  Text contains Persian characters.")
            # If the current context is ignorable (e.g., inside print/logging), add this text content to the ignored set.
            if self._ignorable_context_stack[-1]:
                debug_print(
                    f"  Text '{stripped_text}' is in ignorable context ({self._ignorable_context_stack}), adding to ignored_persian_strings."
                )
                self.ignored_persian_strings.add(stripped_text)
            # Docstring handling is in _check_and_add_docstring and also adds to self.ignored_persian_strings

    # --- _get_evaluated_string_value handles reconstruction and calls _record_persian_string_with_context ---
    # This is called from leave_* methods now.
    def _get_evaluated_string_value(self, node):
        debug_print(
            f"_get_evaluated_string_value called for node type: {type(node).__name__}"
        )

        CST_SIMPLE_STRING = cst.SimpleString
        CST_FORMATTED_STRING = cst.FormattedString
        CST_CONCATENATED_STRING = cst.ConcatenatedString
        CST_FORMATTED_STRING_CONTENT = getattr(cst, "FormattedStringContent", None)
        CST_FORMATTED_STRING_EXPRESSION = getattr(
            cst, "FormattedStringExpression", None
        )
        CST_FORMATTED_STRING_TEXT = getattr(cst, "FormattedStringText", None)

        if isinstance(node, CST_SIMPLE_STRING):
            debug_print(f"  Node is SimpleString: {node.value!r}")
            try:
                # SimpleString contains the full quoted literal, so ast.literal_eval is appropriate
                value = ast.literal_eval(node.value)
                debug_print(f"  Evaluated SimpleString value: {value!r}")
                # Process this simple string: check for ignored contexts and record if relevant.
                # For SimpleString, the reconstructed string and text for keying are the same evaluated value
                self._process_raw_literal_value_for_ignored(value)
                self._record_persian_string_with_context(value, value, node)
                return value  # Return value for potential use in concatenation
            except (ValueError, SyntaxError) as e:
                pos = "N/A"
                try:
                    pos_metadata = self.get_metadata(PositionProvider, node)
                    pos = f"line {pos_metadata.start.line}, col {pos_metadata.start.column}"
                except Exception:
                    pass
                debug_print(
                    f"  Could not evaluate SimpleString literal: {node.value!r} at {pos} - {e}"
                )
                return None

        # Handle FormattedString (reconstruct with placeholders)
        elif isinstance(node, CST_FORMATTED_STRING):
            debug_print(
                f"  Node is FormattedString (reconstructing): [Source representation removed to avoid TypeError]"
            )
            reconstructed_parts = (
                []
            )  # Used for the Reconstructed String in YAML comment and all_persian_strings list
            literal_parts_text = ""  # Used for Keying text and YAML value calculation
            contains_persian_literal = (
                False  # Flag to check if any literal part has Persian
            )
            try:
                for part in node.parts:
                    is_literal_part = False
                    if CST_FORMATTED_STRING_CONTENT is not None and isinstance(
                        part, CST_FORMATTED_STRING_CONTENT
                    ):
                        is_literal_part = True
                    elif CST_FORMATTED_STRING_TEXT is not None and isinstance(
                        part, CST_FORMATTED_STRING_TEXT
                    ):
                        is_literal_part = True

                    if is_literal_part:  # If it's a literal content part
                        debug_print(
                            f"    Processing literal part ({type(part).__name__}): {part.value!r}"
                        )
                        try:
                            part_value = part.value  # Use value directly
                            if isinstance(part_value, str):
                                reconstructed_parts.append(
                                    part_value
                                )  # Add literal text to reconstructed string
                                literal_parts_text += (
                                    part_value  # Add literal text to keying text
                                )
                                if PERSIAN_CHARS_REGEX.search(part_value):
                                    contains_persian_literal = True
                                # Also process this literal part for ignored contexts (like inside print)
                                self._process_raw_literal_value_for_ignored(part_value)
                            else:
                                debug_print(
                                    f"    Literal part value is not string: {part_value!r}. Skipping."
                                )
                        except Exception as e:
                            pos = "N/A"
                            try:
                                pos_metadata = self.get_metadata(PositionProvider, part)
                                pos = f"line {pos_metadata.start.line}, col {pos_metadata.start.column}"
                            except Exception:
                                pass
                            debug_print(
                                f"    Error processing literal part: {part.value!r} at {pos} - {e}"
                            )

                    elif CST_FORMATTED_STRING_EXPRESSION is not None and isinstance(
                        part, CST_FORMATTED_STRING_EXPRESSION
                    ):
                        debug_print(
                            f"    Processing f-string expression part: {type(part.expression).__name__}"
                        )  # Debug the type of the expression node
                        expression_source = "{_FSTRING_EXPR_ERROR_}"  # Default error placeholder for expression
                        try:
                            # Try to get the source code of the expression
                            expr_node = part.expression
                            # Check if it's a simple Name node and use value if so (might be faster/safer?)
                            if isinstance(expr_node, cst.Name):
                                expression_source = expr_node.value
                                debug_print(
                                    f"    Expression is Name, using value: {expression_source!r}"
                                )
                            else:
                                # For other expression types, try get_code()
                                expression_source = expr_node.get_code()
                                debug_print(
                                    f"    Expression source (get_code): {expression_source!r}"
                                )

                            # Add the expression source placeholder to the reconstructed string
                            reconstructed_parts.append(f"{{{expression_source}}}")

                            # Do NOT add expression source to literal_parts_text for keying/value
                            # literal_parts_text should only contain literal parts

                        except (
                            Exception
                        ) as e:  # Catch any error getting source code or processing the expression node
                            debug_print(
                                f"    Could not process f-string expression part {type(part.expression).__name__}: {e}. Using error placeholder."
                            )
                            # Append the error placeholder string itself to the reconstructed parts
                            reconstructed_parts.append(expression_source)

                    else:
                        debug_print(
                            f"    Unknown FormattedString part type or type not found: {type(part).__name__}. Skipping."
                        )

                reconstructed_fstring = "".join(reconstructed_parts)
                debug_print(
                    f"  Reconstructed FormattedString: {reconstructed_fstring!r}"
                )
                debug_print(f"  Literal parts text for keying: {literal_parts_text!r}")
                debug_print(f"  Contains persian literal: {contains_persian_literal}")

                # Record the reconstructed string and literal_parts_text if its literal parts contain Persian and are not ignored.
                # Pass the original FormattedString node for position.
                if contains_persian_literal:
                    self._record_persian_string_with_context(
                        reconstructed_fstring, literal_parts_text, node
                    )

                # For f-strings, we return the reconstructed string (including placeholders)
                # because this is its 'evaluated' value in terms of structure.
                # This return value might be used if a FormattedString is part of a ConcatenatedString.
                return reconstructed_fstring

            except Exception as e:
                pos = "N/A"
                try:
                    pos_metadata = self.get_metadata(PositionProvider, node)
                    pos = f"line {pos_metadata.start.line}, col {pos_metadata.start.column}"
                except Exception:
                    pass
                debug_print(
                    f"  Error processing FormattedString parts: [Source representation removed to avoid TypeError] at {pos} - {e}"
                )
                return None

        # Handle ConcatenatedString (reconstruct, use placeholder for non-SimpleString parts)
        elif isinstance(node, CST_CONCATENATED_STRING):
            debug_print(
                f"  Node is ConcatenatedString (reconstructing): [Source representation removed to avoid TypeError]"
            )
            reconstructed_parts = (
                []
            )  # Used for the Reconstructed String in YAML comment and all_persian_strings list
            literal_parts_text = ""  # Used for Keying text and YAML value calculation (from SimpleString parts)
            contains_persian_literal = False  # Flag if any literal part has Persian
            has_non_literal_parts = (
                False  # Flag if any non-SimpleString part is encountered
            )

            # *** Revised Flatten ConcatenatedString using a stack ***
            # This iterative approach should be more robust against unexpected nested structures.
            all_parts = []
            stack = [node]  # Start with the main ConcatenatedString node

            try:
                while stack:
                    current_node = (
                        stack.pop()
                    )  # Get the last node added (depth-first-like)
                    debug_print(
                        f"    Stack processing node type: {type(current_node).__name__}"
                    )

                    # We are only interested in SimpleString, FormattedString, or other non-string literals here
                    # ConcatenatedString parts need to be flattened further
                    if isinstance(
                        current_node, (CST_SIMPLE_STRING, CST_FORMATTED_STRING)
                    ):
                        debug_print(
                            f"      Processing String part from stack: {type(current_node).__name__}"
                        )
                        all_parts.append(current_node)  # Add string node itself

                    elif isinstance(current_node, CST_CONCATENATED_STRING):
                        debug_print(
                            f"      Processing nested ConcatenatedString from stack."
                        )
                        # Add parts to the stack in reverse order (second then first)
                        stack.append(current_node.second_string)
                        debug_print(
                            f"      Added second_string ({type(current_node.second_string).__name__}) to stack."
                        )
                        stack.append(current_node.first_string)
                        debug_print(
                            f"      Added first_string ({type(current_node.first_string).__name__}) to stack."
                        )

                    else:
                        # Any other node type encountered directly in concatenation.
                        debug_print(
                            f"      Encountered unexpected non-string literal node from stack: {type(current_node).__name__}, adding as part."
                        )
                        all_parts.append(current_node)  # Add the node itself

                # The 'all_parts' list now contains all the "flattened" leaf string literal or non-string literal nodes
                # in a somewhat reversed order from stack pops. Reverse to get original order.
                all_parts.reverse()

                debug_print(
                    f"  Flattened ConcatenatedString parts (stack, reversed): {[type(p).__name__ for p in all_parts]}"
                )

                # Now iterate through the flattened parts to reconstruct the string and collect literal text
                for part in all_parts:
                    if isinstance(part, CST_SIMPLE_STRING):
                        debug_print(
                            f"    Reconstructing from SimpleString part: {part.value!r}"
                        )
                        try:
                            part_value = ast.literal_eval(part.value)
                            if isinstance(part_value, str):
                                reconstructed_parts.append(
                                    part_value
                                )  # Add literal text to reconstructed string
                                literal_parts_text += part_value  # Add literal text to keying text (from SimpleString parts)
                                if PERSIAN_CHARS_REGEX.search(part_value):
                                    contains_persian_literal = True
                                # Process this literal part for ignored contexts
                                self._process_raw_literal_value_for_ignored(part_value)
                            else:
                                debug_print(
                                    f"    Evaluated SimpleString part is not string: {part_value!r}. Skipping reconstruction/keying."
                                )
                        except (ValueError, SyntaxError) as e:
                            pos = "N/A"
                            try:
                                pos_metadata = self.get_metadata(PositionProvider, part)
                                pos = f"line {pos_metadata.start.line}, col {pos_metadata.start.column}"
                            except Exception:
                                pass
                            debug_print(
                                f"    Could not evaluate SimpleString part literal: {part.value!r} at {pos} - {e}. Skipping reconstruction/keying."
                            )

                    elif isinstance(
                        part, CST_FORMATTED_STRING
                    ):  # Handle nested f-strings in concat
                        debug_print(
                            f"    Reconstructing from nested FormattedString part."
                        )
                        # Recursively call _get_evaluated_string_value for the nested f-string.
                        # This will process its parts, handle its expressions, and record it if necessary.
                        # We need its *reconstructed* value (with placeholders) for the overall concat string.
                        nested_fstring_reconstructed = self._get_evaluated_string_value(
                            part
                        )  # Recursive call
                        if nested_fstring_reconstructed is not None:
                            reconstructed_parts.append(
                                nested_fstring_reconstructed
                            )  # Add the reconstructed f-string value

                            # NOTE: literal_parts_text for the overall concat is currently only gathered from top-level SimpleStrings.
                            # This is a potential limitation if Persian text is *only* in literals within a nested f-string.
                            # We would need a more complex way to get literal parts from nested strings if required.
                            # For now, we rely on the fact that the nested f-string *itself* will be recorded if it has Persian literals.

                        has_non_literal_parts = True  # A nested f-string is a non-literal part from the concat's perspective

                    # Handle other non-string literal parts encountered during flattening
                    else:
                        debug_print(
                            f"    Reconstructing from non-string literal part: {type(part).__name__}. Using placeholder."
                        )
                        has_non_literal_parts = True
                        # Represent non-string literal parts with a generic placeholder
                        try:
                            part_source = part.get_code()
                            reconstructed_parts.append(f"{{{part_source}}}")
                            debug_print(
                                f"      Used source code for non-string literal part placeholder: {part_source!r}"
                            )
                        except Exception as e:
                            debug_print(
                                f"      Could not get source code for non-string literal part {type(part).__name__}: {e}. Using generic fallback placeholder."
                            )
                            reconstructed_parts.append(
                                "{_NON_LITERAL_PART_}"
                            )  # Fallback generic placeholder

                        # Do NOT add to literal_parts_text for keying. This is correct.

                reconstructed_concat_string = "".join(reconstructed_parts)
                debug_print(
                    f"  Reconstructed ConcatenatedString: {reconstructed_concat_string!r}"
                )
                debug_print(
                    f"  Literal parts text for keying (from SimpleString parts): {literal_parts_text!r}"
                )

                # Re-evaluate contains_persian_literal based on the combined literal_parts_text from SimpleStrings
                if PERSIAN_CHARS_REGEX.search(literal_parts_text.strip()):
                    contains_persian_literal = True
                    debug_print(
                        f"  Re-evaluated contains_persian_literal = True based on combined SimpleString literal text."
                    )
                else:
                    contains_persian_literal = False
                    debug_print(
                        f"  Re-evaluated contains_persian_literal = False based on combined SimpleString literal text."
                    )

                # Record the reconstructed string and literal_parts_text if its literal parts contain Persian and are not ignored.
                # Pass the original ConcatenatedString node for position.
                # The literal_parts_text comes only from directly contained SimpleStrings.
                # This might miss Persian text in nested f-string literals for the keying text and YAML value.
                # Revisit: The *keying* and *YAML value* should probably be based on ALL literal text, including nested f-strings.
                # This is a significant change to how literal_parts_text is collected.
                # Let's stick to the simpler definition for now and clarify this limitation if needed.
                # The *contains_persian_literal* check in _record_persian_string_with_context is sufficient for filtering based on simple strings.

                # Record if SimpleString parts contain Persian
                if contains_persian_literal:
                    self._record_persian_string_with_context(
                        reconstructed_concat_string, literal_parts_text, node
                    )

                # For concatenated strings, we return the reconstructed string (including placeholders)
                # because this is its 'evaluated' value in terms of structure.
                # This return value might be used if this concat is part of a larger concat.
                return reconstructed_concat_string

            except Exception as e:
                pos = "N/A"
                try:
                    pos_metadata = self.get_metadata(PositionProvider, node)
                    pos = f"line {pos_metadata.start.line}, col {pos_metadata.start.column}"
                except Exception:
                    pass
                debug_print(
                    f"  Error processing ConcatenatedString: [Source representation removed to avoid TypeError] at {pos} - {e}"
                )
                return None

        # This part is reached if the node is not one of the handled string literal types.
        debug_print(
            f"  Node type {type(node).__name__} is not a handled string literal type."
        )
        return None

    # --- Visitor methods for string literals (Processing moved to leave_*) ---

    def visit_SimpleString(self, node: cst.SimpleString) -> None:
        # Just print debug message, processing is in leave_SimpleString
        debug_print(f"Visiting SimpleString: {node.value!r}")

    def leave_SimpleString(self, node: cst.SimpleString) -> None:
        # Process the SimpleString node when leaving it
        debug_print(f"Leaving SimpleString: {node.value!r}")
        self._get_evaluated_string_value(node)

    def visit_FormattedString(self, node: cst.FormattedString) -> None:
        # Just print debug message, processing is in leave_FormattedString
        debug_print(
            f"Visiting FormattedString: [Source representation removed to avoid TypeError]"
        )
        # DO NOT return None here, allow traversal into children (parts)

    def leave_FormattedString(self, node: cst.FormattedString) -> None:
        # Process the FormattedString node when leaving it
        debug_print(
            f"Leaving FormattedString: [Source representation removed to avoid TypeError]"
        )
        self._get_evaluated_string_value(node)

    def visit_ConcatenatedString(self, node: cst.ConcatenatedString) -> None:
        # Just print debug message, processing is in leave_ConcatenatedString
        debug_print(
            f"Visiting ConcatenatedString: [Source representation removed to avoid TypeError]"
        )
        # DO NOT return None here, allow traversal into children (parts)

    def leave_ConcatenatedString(self, node: cst.ConcatenatedString) -> None:
        # Process the ConcatenatedString node when leaving it
        debug_print(
            f"Leaving ConcatenatedString: [Source representation removed to avoid TypeError]"
        )
        self._get_evaluated_string_value(node)

    # --- Visitor methods for Call nodes (for ignorable context stack) ---
    def visit_Call(self, node: cst.Call) -> None:
        debug_print(f"Visiting Call (func: {type(node.func).__name__})...")
        is_ignorable = self._is_ignorable_call(node)
        debug_print(f"  Is ignorable call? {is_ignorable}")
        # Push current ignorable state OR state from parent call onto stack
        self._ignorable_context_stack.append(
            self._ignorable_context_stack[-1] or is_ignorable
        )
        debug_print(f"  Ignorable context stack: {self._ignorable_context_stack}")

    def leave_Call(self, node: cst.Call) -> None:
        debug_print(f"Leaving Call (func: {type(node.func).__name__})...")
        self._ignorable_context_stack.pop()
        debug_print(f"  Ignorable context stack: {self._ignorable_context_stack}")

    def _is_ignorable_call(self, node: cst.Call) -> bool:
        func_node = node.func
        if isinstance(func_node, cst.Name):
            if func_node.value == "print":
                debug_print("  Match: print call.")
                return True
        elif isinstance(func_node, cst.Attribute):
            debug_print(f"Func node is Attribute (attr: {func_node.attr.value!r})...")
            logging_levels = [
                "info",
                "debug",
                "warning",
                "error",
                "critical",
                "exception",
                "log",
            ]  # Added 'exception', 'log'
            db_execute_methods = ["execute", "executemany", "executescript", "callproc"]

            if func_node.attr.value in logging_levels:
                # Check if the value (the part before the dot) is likely a logger instance or the logging module
                if isinstance(func_node.value, cst.Name):
                    caller_name = func_node.value.value
                    # Check for common logger variable names or 'logging' module itself
                    if caller_name in [
                        "logging",
                        "logger",
                        "log",
                        "logger_instance",
                        "app_logger",
                    ]:  # Added more common names
                        debug_print(
                            f"  Match: likely logging call ({caller_name}.{func_node.attr.value})."
                        )
                        return True
                elif isinstance(func_node.value, cst.Attribute):
                    # Handles cases like `app.logger.info(...)` or `mylib.logging.info(...)`
                    # This check is heuristic and might need tuning
                    try:
                        caller_code = func_node.value.get_code()
                        if (
                            "logger" in caller_code.lower()
                            or "logging" in caller_code.lower()
                        ):
                            debug_print(
                                f"  Match: likely logging call (via attribute: {caller_code}.{func_node.attr.value})."
                            )
                            return True
                    except Exception:
                        debug_print(
                            "  Could not get code for logging caller attribute."
                        )

            elif func_node.attr.value in db_execute_methods:
                debug_print(f"Attribute is DB execute method: {func_node.attr.value!r}")
                if isinstance(func_node.value, cst.Name):
                    caller_name = func_node.value.value
                    # Check for common database connection or cursor variable names
                    if (
                        "cursor" in caller_name.lower()
                        or "conn" in caller_name.lower()
                        or "db" in caller_name.lower()
                        or "sql" in caller_name.lower()
                    ):
                        debug_print(
                            f"  Match: likely DB execute call ({caller_name}.{func_node.attr.value})."
                        )
                        return True
                elif isinstance(func_node.value, cst.Attribute):
                    # Handles cases like `db.cursor.execute(...)` or `connection.cursor.execute(...)`
                    try:
                        caller_code = func_node.value.get_code()
                        if (
                            "cursor" in caller_code.lower()
                            or "conn" in caller_code.lower()
                            or "db" in caller_code.lower()
                        ):
                            debug_print(
                                f"  Match: likely DB execute call (via attribute: {caller_code}.{func_node.attr.value})."
                            )
                            return True
                    except Exception:
                        debug_print("  Could not get code for DB caller attribute.")

        debug_print("Not an ignorable call.")
        return False

    # --- Visitor methods for Container nodes that can have Docstrings ---
    def visit_Module(self, node: cst.Module) -> None:
        debug_print(f"Visiting Module.")
        self._check_and_add_docstring(node.body, node)

    def visit_ClassDef(self, node: cst.ClassDef) -> None:
        debug_print(f"Visiting ClassDef: {node.name.value}")
        self._check_and_add_docstring(node.body.body, node)

    def visit_FunctionDef(self, node: cst.FunctionDef) -> None:
        debug_print(f"Visiting FunctionDef: {node.name.value}")
        self._check_and_add_docstring(node.body.body, node)

    # *** _check_and_add_docstring (No changes) ***
    def _check_and_add_docstring(
        self, body_list: List[cst.BaseStatement], parent_node: cst.BaseCompoundStatement
    ) -> None:
        """Adds the content of the first statement if it's a docstring literal to the set of ignored strings."""
        debug_print(
            f"_check_and_add_docstring called with body list of length {len(body_list)}."
        )
        if body_list:
            first_statement = body_list[0]
            debug_print(f"  First statement type: {type(first_statement).__name__}")
            if (
                isinstance(first_statement, cst.SimpleStatementLine)
                and len(first_statement.body) == 1
            ):
                debug_print(
                    "  First statement is a SimpleStatementLine with one body item."
                )
                first_line = first_statement.body[0]
                debug_print(f"  First line body type: {type(first_line).__name__}")
                if isinstance(first_line, cst.Expr):
                    value_node = (
                        first_line.value
                    )  # This is the string literal node for the docstring
                    debug_print(
                        f"  Expression value node type (Docstring candidate): {type(value_node).__name__}"
                    )

                    # Attempt to get the full string value of the docstring
                    # Handle SimpleString, FormattedString, ConcatenatedString as docstrings
                    docstring_value = None
                    if isinstance(value_node, cst.SimpleString):
                        try:
                            docstring_value = ast.literal_eval(value_node.value)
                        except (ValueError, SyntaxError) as e:
                            debug_print(
                                f"  Could not literal_eval SimpleString docstring {value_node.value!r}: {e}. Skipping."
                            )
                            docstring_value = None
                    elif isinstance(
                        value_node, (cst.FormattedString, cst.ConcatenatedString)
                    ):
                        # For f-strings or concatenated strings as docstrings, get the raw code and evaluate
                        try:
                            raw_code = value_node.get_code()
                            # Use ast.literal_eval to handle quotes and escapes correctly
                            docstring_value = ast.literal_eval(raw_code)
                        except Exception as e:
                            debug_print(
                                f"  Could not literal_eval raw docstring source {raw_code!r}: {e}. Skipping."
                            )
                            docstring_value = (
                                None  # Skip if evaluation fails or error occurs
                            )
                    else:
                        debug_print(
                            f"  Docstring candidate node type not handled for full evaluation: {type(value_node).__name__}. Skipping docstring processing."
                        )
                        docstring_value = None  # Skip if type is not handled

                    if isinstance(docstring_value, str):
                        debug_print(
                            f"  Evaluated potential docstring value: {docstring_value!r}"
                        )
                        stripped_docstring_text = docstring_value.strip()
                        debug_print(
                            f"  Stripped docstring text: {stripped_docstring_text!r}"
                        )
                        if (
                            stripped_docstring_text
                        ):  # Add non-empty stripped docstrings to ignored set
                            self.ignored_persian_strings.add(stripped_docstring_text)
                            self._docstring_strings.add(
                                stripped_docstring_text
                            )  # Also keep in original docstring set
                            debug_print(
                                f"  Added docstring '{stripped_docstring_text}' to ignored_persian_strings and _docstring_strings."
                            )
                        else:
                            debug_print("  Stripped docstring text is empty.")
                    else:
                        debug_print(
                            f"  Evaluated docstring value is not a string or could not be evaluated fully."
                        )

                    # Note: Individual literal parts within f-string/concatenated docstrings will also be visited
                    # and processed by _get_evaluated_string_value and _process_raw_literal_value_for_ignored,
                    # adding their text content to self.ignored_persian_strings if they are docstrings.
                    # This ensures all literal parts of a docstring are ignored.

            else:
                debug_print(
                    f"  First statement is not an Expression or not a SimpleStatementLine with one body item."
                )


# --- تابع برای پیدا کردن متن‌های فارسی با استفاده از CST ---
def find_persian_texts_using_cst(
    file_path: str,
) -> Tuple[List[Tuple[str, str, int, str]], Set[str]]:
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
        metadata_wrapper = cst.metadata.MetadataWrapper(cst_tree)
        debug_print("MetadataWrapper created. Creating visitor.")
        extractor = PersianStringExtractorCST(file_path)
        debug_print("Visitor created. Visiting tree.")
        metadata_wrapper.visit(extractor)  # <-- This is where the traversal starts
        debug_print("Visiting finished.")

    except cst.ParserSyntaxError as e:
        print(f"❌ CST parsing error in file {file_path}: {e}")
        debug_print(f"CST parsing error in file {file_path}: {e}")
        return [], set()
    except Exception as e:
        print(
            f"❌ Error processing file {file_path} (not CST parsing error): {type(e).__name__}: {e}"
        )
        debug_print(
            f"Error processing file {file_path} (not CST parsing error): {type(e).__name__}: {e}"
        )
        return [], set()

    debug_print(f"--- Finished processing file: {file_path} ---")
    # all_persian_strings now contains tuples (reconstructed_string, file_path, line_number, literal_parts_text_for_keying)
    debug_print(
        f"  Total potential Persian strings found: {len(extractor.all_persian_strings)}"
    )
    debug_print(
        f"  Total ignored Persian strings (text content): {len(extractor.ignored_persian_strings)}"
    )

    return extractor.all_persian_strings, extractor.ignored_persian_strings


# --- تابع اصلی برنامه ---
def main():
    parser = argparse.ArgumentParser(
        description="Extract Persian strings from Python files using CST, filtering out Docstrings and logging/print/DB messages, handling concatenation, and saving as YAML."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--src",
        help="Path to the source directory to process.",
    )
    group.add_argument(
        "--file",
        action="append",
        help="Path to a specific Python file to process. Can be used multiple times.",
        dest="files",
    )
    group.add_argument(
        "--analyze-self",
        action="store_true",
        help="Analyze the script file itself for Persian strings.",
    )

    parser.add_argument(
        "--output",
        help="Path to the output messages file.",
    )

    parser.add_argument(
        "--debug-visitor",
        action="store_true",
        help="Enable detailed debug prints for the CST visitor.",
    )

    args = parser.parse_args()

    global DEBUG_VISITOR
    if args.debug_visitor:
        DEBUG_VISITOR = True
        print("--- Debugging Enabled ---", file=sys.stderr)

    current_working_directory = os.getcwd()
    files_to_process = []
    output_file_path = None

    if args.src:
        src_folder_path = os.path.join(current_working_directory, args.src)
        if not os.path.isdir(src_folder_path):
            raise FileNotFoundError(f"پوشه مشخص شده یافت نشد: {src_folder_path}")

        print(f"🔍 Searching and analyzing CST in folder: {src_folder_path}")
        for root, _, files in os.walk(src_folder_path):
            for file in files:
                if file.endswith(".py"):
                    files_to_process.append(os.path.join(root, file))

        if not args.output:
            print("❌ Error: --output is required when using --src.")
            sys.exit(1)
        output_file_path = os.path.join(current_working_directory, args.output)

    elif args.files:
        print(f"🔍 Analyzing specific files: {args.files}")
        files_to_process = [
            os.path.join(current_working_directory, f) for f in args.files
        ]
        for f_path in files_to_process:
            if not os.path.isfile(f_path):
                raise FileNotFoundError(f"Specified file not found: {f_path}")

        if not args.output:
            print("❌ Error: --output is required when using --file.")
            sys.exit(1)
        output_file_path = os.path.join(current_working_directory, args.output)

    elif args.analyze_self:
        script_path = os.path.abspath(__file__)
        if not os.path.isfile(script_path):
            raise FileNotFoundError(f"Script file not found: {script_path}")

        files_to_process = [script_path]
        print(f"🔍 Analyzing script file: {script_path}")

        if not args.output:
            output_file_path = os.path.join(
                current_working_directory, "cst_self_analysis.yaml"
            )  # Changed default name
            print(f"💾 Using default output file for self-analysis: {output_file_path}")
        else:
            output_file_path = os.path.join(current_working_directory, args.output)
            print(f"💾 Output file: {output_file_path}")

    if not files_to_process:
        print("⚠️ No processing mode specified (--src, --file, or --analyze-self).")
        sys.exit(1)

    # --- منطق جمع‌آوری تمام رشته‌ها با اطلاعات متنی از تمام فایل‌ها ---
    # این لیست شامل tuple های (reconstructed_string, file_path, line_number, literal_parts_text_for_keying)
    all_relevant_strings_with_context: List[Tuple[str, str, int, str]] = []
    all_ignored_persian_strings_overall: Set[str] = set()

    for file_path in files_to_process:
        strings_in_file_with_context, ignored_in_file = find_persian_texts_using_cst(
            file_path
        )
        all_relevant_strings_with_context.extend(strings_in_file_with_context)
        all_ignored_persian_strings_overall.update(ignored_in_file)

    print("\nStarting string processing and key generation (grouping similarities)...")

    # --- Pass 1: شناسایی رشته‌های منحصر به فرد (بر اساس متن کلیدگذاری)، تولید کلید و تعیین مقدار نهایی YAML ---
    # standardized_text_for_keying -> (final_yaml_value, first_reconstructed_string, first_file_path, first_line_number)
    unique_message_data: Dict[str, Tuple[str, str, str, int]] = {}

    debug_print("\nStarting Pass 1: Identify unique messages and prepare data.")
    for (
        reconstructed_string,
        file_path,
        line_number,
        literal_parts_text_for_keying,
    ) in all_relevant_strings_with_context:
        stripped_literal_text = literal_parts_text_for_keying.strip()
        if stripped_literal_text in all_ignored_persian_strings_overall:
            debug_print(
                f"Pass 1: Skipping ignored string '{stripped_literal_text}' from {file_path}:{line_number} during unique message identification."
            )
            continue

        standardized_text_for_keying = standardize_for_keying(
            literal_parts_text_for_keying
        )
        # The desired YAML value is the standardized literal parts text
        final_yaml_value = standardize_for_keying(
            literal_parts_text_for_keying
        )  # Apply standardization for the value too

        debug_print(
            f"Pass 1: Processing reconstructed: {reconstructed_string!r} (from {file_path}:{line_number}), Keying Text: {literal_parts_text_for_keying!r}, Standardized Keying Text: {standardized_text_for_keying!r}, Final YAML Value: {final_yaml_value!r}"
        )

        if standardized_text_for_keying not in unique_message_data:
            unique_message_data[standardized_text_for_keying] = (
                final_yaml_value,
                reconstructed_string,  # Store first reconstructed string for comment snippet
                file_path,
                line_number,
            )
            debug_print(
                f"Pass 1: Adding unique standardized keying text '{standardized_text_for_keying}'."
            )
        # else:
        # debug_print(f"Pass 1: Standardized keying text '{standardized_text_for_keying}' already seen.")

    # Generate keys for unique standardized texts
    standardized_text_to_key: Dict[str, str] = {}
    key_to_final_yaml_value: Dict[str, str] = (
        {}
    )  # Map final key to the desired YAML value
    used_keys: Set[str] = set()
    key_base_duplicates: Dict[str, int] = {}

    # Sort keys from unique_message_data for deterministic key generation order
    sorted_standardized_texts_for_keying = sorted(unique_message_data.keys())

    debug_print("\nStarting Pass 1 (Key Generation):")
    for standardized_text_for_keying in sorted_standardized_texts_for_keying:
        debug_print(
            f"Generating key for standardized keying text: {standardized_text_for_keying!r}"
        )
        base_key = generate_base_key_from_text(standardized_text_for_keying)

        debug_print(f"  Generated base key: {base_key}")

        final_key = base_key
        counter = key_base_duplicates.get(base_key, 0)
        while final_key in used_keys:
            counter += 1
            final_key = f"{base_key}_{counter}"

        if counter > 0:
            key_base_duplicates[base_key] = counter

        if final_key in used_keys:
            print(
                f"    ** Internal Warning: Final key '{final_key}' was duplicated after unique-fying for standardized '{standardized_text_for_keying}'. This should not happen with correct logic."
            )
            continue

        used_keys.add(final_key)
        standardized_text_to_key[standardized_text_for_keying] = final_key

        # Store the final YAML value associated with this final key
        final_yaml_value_for_key = unique_message_data[standardized_text_for_keying][0]
        key_to_final_yaml_value[final_key] = final_yaml_value_for_key

        debug_print(
            f"  Final key assigned: {final_key} -> YAML Value: {final_yaml_value_for_key!r}"
        )

    print(
        f"Number of unique strings (based on standardized literal parts): {len(unique_message_data)}"
    )
    print(
        f"Number of strings marked for ignoring (from Docstrings/logging/print/DB): {len(all_ignored_persian_strings_overall)}"
    )

    # --- Pass 2: گروه‌بندی بر اساس فایل و جمع‌آوری تمام وقوع‌ها برای کامنت‌ها ---

    # relative_file_path -> key -> List[(reconstructed_string, line_number)]
    messages_by_file_for_yaml_occurrences: Dict[
        str, Dict[str, List[Tuple[str, int]]]
    ] = defaultdict(lambda: defaultdict(list))

    debug_print("\nStarting Pass 2: Grouping occurrences by file and key.")
    for (
        reconstructed_string,
        file_path,
        line_number,
        literal_parts_text_for_keying,
    ) in all_relevant_strings_with_context:
        stripped_literal_text = literal_parts_text_for_keying.strip()
        if stripped_literal_text in all_ignored_persian_strings_overall:
            debug_print(
                f"Pass 2: Skipping ignored string '{stripped_literal_text}' from {file_path}:{line_number} during occurrence grouping."
            )
            continue

        standardized_text_for_keying = standardize_for_keying(
            literal_parts_text_for_keying
        )
        key = standardized_text_to_key.get(standardized_text_for_keying)

        if key:  # only include strings that got a valid key
            relative_path = os.path.relpath(file_path, current_working_directory)
            # Append the current occurrence's reconstructed string and line number for comments
            messages_by_file_for_yaml_occurrences[relative_path][key].append(
                (reconstructed_string, line_number)
            )
            debug_print(
                f"Pass 2: Grouped occurrence '{reconstructed_string}' for key '{key}' from {relative_path}:{line_number}."
            )
        # else:
        # debug_print(f"Pass 2: No key found for standardized text '{standardized_text_for_keying}' from {file_path}:{line_number}. Skipping occurrence grouping.")

    # Writing the YAML file (Grouped by Key, sorted by first appearance in source files)
    try:
        debug_print(f"\nWriting messages to YAML file: {output_file_path}")
        with open(output_file_path, "w", encoding="utf-8") as f:
            f.write(
                "# This file is auto-generated by the CST-based script. Do not edit manually.\n"
            )
            # Updated comment to reflect the new sorting
            f.write(
                "# Messages are grouped by their unique key and sorted by the first appearance of the string in the scanned files.\n"
            )
            f.write(
                '# Each message lists its original occurrences in the code (file:line: "Original Snippet").\n'
            )
            f.write(
                "# The snippet includes placeholders for f-string expressions ({_FSTRING_EXPR_ERROR_}) and non-string concatenated parts ({_NON_LITERAL_PART_}).\n"
            )
            f.write(
                "# Docstrings and messages within print()/logging()/DB calls are filtered out.\n"
            )
            f.write(
                "# The YAML value for each key represents the standardized literal (non-dynamic) Persian text from its literal parts.\n"
            )
            f.write("\n")

            # Keep track of which keys have already been written to the output file
            written_keys: Set[str] = set()

            debug_print(
                f"Iterating through all_relevant_strings_with_context ({len(all_relevant_strings_with_context)} items) to determine output order based on first appearance."
            )

            # Iterate through the list of all relevant strings in the order they were found during the initial scan.
            # This order dictates the order the unique keys will appear in the output file.
            for (
                reconstructed_string_occurrence,  # This specific reconstructed_string occurrence
                file_path_occurrence,  # The file path for this occurrence
                line_number_occurrence,  # The line number for this occurrence
                literal_parts_text_for_keying,
            ) in all_relevant_strings_with_context:

                stripped_literal_text = literal_parts_text_for_keying.strip()
                # Skip strings that were marked as ignored (e.g., docstrings, logging)
                if stripped_literal_text in all_ignored_persian_strings_overall:
                    debug_print(
                        f"Saving Pass: Skipping ignored string '{stripped_literal_text}' from {file_path_occurrence}:{line_number_occurrence} during output generation pass."
                    )
                    continue

                # Standardize the text to get the identifier used for key generation and uniqueness check
                standardized_text_for_keying = standardize_for_keying(
                    literal_parts_text_for_keying
                )

                # Get the unique key that was generated for this standardized text
                key = standardized_text_to_key.get(standardized_text_for_keying)

                # Check if a key was successfully generated and if this key hasn't been written yet
                if key and key not in written_keys:
                    # This is the first time we encounter a string associated with this unique key
                    # in the ordered list of all strings. Write this key to the output now.
                    debug_print(
                        f"Saving Pass: First encounter of standardized text '{standardized_text_for_keying}' (from {file_path_occurrence}:{line_number_occurrence}), writing key '{key}'."
                    )
                    written_keys.add(
                        key
                    )  # Mark this key as written so it's not written again

                    # Retrieve the final YAML value for this key (determined in Pass 1)
                    final_yaml_value = key_to_final_yaml_value.get(
                        key, "ERROR: VALUE NOT FOUND"
                    )

                    # Find ALL occurrences for this unique key across ALL files
                    # We use the messages_by_file_for_yaml_occurrences structure (populated in Pass 2)
                    # which already groups occurrences by file and key.
                    all_occurrences_for_key: List[Tuple[str, int, str]] = (
                        []
                    )  # Format: (relative_path, line_number, reconstructed_string)

                    # Iterate through the grouping structure to find all instances of this key
                    # Note: This iteration is just to collect ALL occurrences for the *currently selected* key.
                    # The order of keys in the output is determined by the outer loop over all_relevant_strings_with_context.
                    for (
                        relative_path,
                        keys_in_file,
                    ) in messages_by_file_for_yaml_occurrences.items():
                        if key in keys_in_file:
                            # Add all occurrences for this key from this specific file
                            for (
                                reconstructed_string_for_comment,
                                line_number_for_comment,
                            ) in keys_in_file[key]:
                                all_occurrences_for_key.append(
                                    (
                                        relative_path,
                                        line_number_for_comment,
                                        reconstructed_string_for_comment,
                                    )
                                )

                    # Sort the list of occurrences by file path and line number for consistent comments
                    all_occurrences_for_key.sort(key=lambda x: (x[0], x[1]))

                    # Write comments listing all occurrences of this key
                    if all_occurrences_for_key:
                        f.write(f"# Occurrences:\n")
                        for (
                            relative_path,
                            line_number,
                            reconstructed_string_for_comment,
                        ) in all_occurrences_for_key:
                            # Escape double quotes and replace newlines for the single-line comment format
                            escaped_snippet = reconstructed_string_for_comment.replace(
                                '"', '\\"'
                            ).replace("\n", "\\n")
                            f.write(
                                f'# - {relative_path}:{line_number}: "{escaped_snippet}"\n'
                            )
                    else:
                        # This case should ideally not happen if the data structures are consistent,
                        # as we only attempt to write a key if we found a string for it.
                        debug_print(
                            f"Warning: No occurrences found for key '{key}' during write phase. This is unexpected."
                        )
                        f.write(f"# Warning: No occurrences found for this key.\n")

                    # Write the main key-value entry for this unique message
                    # Use a temporary dictionary to dump just the current key-value pair
                    yaml.dump(
                        {key: final_yaml_value},
                        f,
                        allow_unicode=True,
                        default_flow_style=False,
                        sort_keys=False,  # Important: Prevent pyyaml from re-sorting keys alphabetically
                        Dumper=yaml.SafeDumper,  # Recommended Dumper
                    )
                    f.write("\n")  # Add a newline after each entry for readability

                # Else (if key is None or already written), do nothing for this item in the loop.
                # The key will be handled when its first occurrence is processed.

        print(
            f"✅ Persian text extraction and filtering (including Docstrings and logging/print/DB) completed successfully."
        )
        # Updated success message
        print(
            f"✅ Messages saved in organized YAML format (sorted by first appearance in source) to: {output_file_path}"
        )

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
