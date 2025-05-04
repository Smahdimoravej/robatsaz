import os
import re
import argparse
import ast
# Need astor for converting AST back to code in older Python versions
try:
    import astor
except ImportError:
    print("❌ Error: The 'astor' library is not installed.")
    print("Please install it using: pip install astor")
    sys.exit(1)

import yaml
import shutil
import sys


from typing import Dict, Tuple, List, Optional, Set

# --- Import pyyaml ---
# You need to install this library: pip install pyyaml
try:
    import yaml # Using pyyaml for simple loading
except ImportError:
    print("❌ Error: The 'pyyaml' library is not installed.")
    print("Please install it using: pip install pyyaml")
    sys.exit(1)
# --- End Import pyyaml ---

# --- Debug Flag ---
# Keep a general debug flag, parser debug was specific
DEBUG_MODE = True

def debug_print(*args, **kwargs):
    if DEBUG_MODE:
        print("DEBUG:", *args, **kwargs)


# --- Helper to parse YAML (Hybrid method: pyyaml for keys, manual for comments) ---
# Keep the existing, working YAML parser function
def parse_yaml_for_replacements(yaml_file_path: str) -> Optional[Dict[Tuple[str, int], Tuple[str, str]]]:
    """
    Parses the YAML file using a hybrid method:
    1. Use pyyaml to load the data and get the list of valid keys.
    2. Read the file line by line manually to process comments preceding keys.
    Creates a map from (relative_file_path, line_number) to (message_key, original_snippet_text).
    Relies on the '# Occurrences:' comments and the list items (- file:line: "snippet") within them.
    """
    location_to_key_and_snippet: Dict[Tuple[str, int], Tuple[str, str]] = {}
    valid_keys_set: Set[str] = set()

    print(f"🔍 Reading YAML file: {yaml_file_path} (Hybrid parsing)")

    # --- Pass 1: Load keys using pyyaml ---
    debug_print("--- Pass 1: Loading keys with pyyaml ---")
    try:
        with open(yaml_file_path, "r", encoding="utf-8") as f:
            yaml_data_keys = yaml.safe_load(f)

        if not isinstance(yaml_data_keys, dict):
            debug_print(f"Pass 1: YAML top level is not dict: {type(yaml_data_keys)}. Content: {yaml_data_keys}")
            print(f"❌ Error: YAML file content is not a dictionary at the top level (Pass 1).")
            return None

        valid_keys_set = set(yaml_data_keys.keys())
        debug_print(f"Pass 1: Found {len(valid_keys_set)} valid keys.")
        # debug_print(f"Pass 1: Valid keys: {valid_keys_set}") # Very verbose debug

    except FileNotFoundError:
        print(f"❌ Error: YAML file not found at {yaml_file_path} (Pass 1).")
        return None
    except Exception as e:
        print(f"❌ Error loading YAML file with pyyaml (Pass 1): {yaml_file_path}: {type(e).__name__}: {e}")
        return None

    if not valid_keys_set:
         debug_print("Pass 1: No valid keys found. Proceeding to Pass 2 to check structure.")


    # --- Pass 2: Read line by line and parse comments ---
    # Regex to match the list item under # Occurrences: - file:line: "snippet"
    # Capture file, line, and the full string literal code, ignoring leading/trailing whitespace
    occurrence_item_regex = re.compile(r"^\s*-\s*(.*?):(\d+):\s*(.*)\s*$")

    accumulated_comments_and_occurrences: List[Tuple[str, int]] = [] # Store (raw_line, line_num) for comments/occurrences before a potential key
    current_occurrences_block: List[Tuple[str, int, str]] = [] # Store (file, line, snippet) parsed from # - lines

    debug_print("\n--- Starting Pass 2: Manual line-by-line parsing for comments ---")

    try:
        with open(yaml_file_path, "r", encoding="utf-8") as f:
            for line_num, raw_line in enumerate(f, 1):
                line = raw_line.strip()

                if not line or line.startswith('#'):
                    accumulated_comments_and_occurrences.append((raw_line.rstrip(), line_num))
                    continue

                # It's a non-comment, non-empty line. Might be a key definition.
                first_colon_index = line.find(':')
                if first_colon_index != -1:
                    potential_key = line[:first_colon_index].strip()

                    # Check if this potential key is one of the valid keys identified in Pass 1
                    if potential_key in valid_keys_set:
                        # This line defines a known key!
                        debug_print(f"  Line {line_num}: Matched a valid key: '{potential_key}'. Processing accumulated comments ({len(accumulated_comments_and_occurrences)} lines).")

                        # Process the accumulated comments that came immediately *before* this key line.
                        # Find the # Occurrences: block and items within the comments.
                        current_occurrences_block = []
                        is_in_occurrences_block = False

                        for comment_raw_line, comment_line_num in accumulated_comments_and_occurrences:
                            comment_line = comment_raw_line.strip()

                            if not comment_line:
                                continue

                            if comment_line == '# Occurrences:':
                                debug_print(f"      Line {comment_line_num}: Matched '# Occurrences:'. Starting occurrences block for key '{potential_key}'.")
                                is_in_occurrences_block = True
                                current_occurrences_block = [] # Reset block for this key
                                continue

                            if is_in_occurrences_block:
                                # Try to match an occurrence list item (- file:line: "snippet") within the comment
                                stripped_comment_line = comment_line.lstrip('#').strip() # Strip leading # and whitespace
                                occurrence_match = occurrence_item_regex.match(stripped_comment_line)

                                if occurrence_match:
                                    debug_print(f"      Line {comment_line_num}: Matched Occurrence item regex in comment.")
                                    file_path = occurrence_match.group(1)
                                    line_number = int(occurrence_match.group(2))
                                    snippet_code_literal = occurrence_match.group(3) # Includes quotes

                                    try:
                                        # Use ast.literal_eval to safely evaluate the string literal code
                                        snippet_text = ast.literal_eval(snippet_code_literal)
                                        # debug_print(f"        ast.literal_eval result: {snippet_text!r}") # Verbose debug
                                        # Add this occurrence to the block associated with the current key
                                        current_occurrences_block.append((file_path, line_number, snippet_text))
                                        # debug_print(f"        Added to current_occurrences_block: {current_occurrences_block}") # Verbose debug

                                    except (ValueError, SyntaxError) as e:
                                        print(f"⚠️ Warning: Could not evaluate snippet literal '{snippet_code_literal}' on line {comment_line_num} in YAML comment for key '{potential_key}': {e}. Skipping this occurrence.")

                                    continue
                                else:
                                     debug_print(f"      Line {comment_line_num}: In occurrences block but line did not match item regex. Ending block state.")
                                     is_in_occurrences_block = False


                        # After processing all accumulated comments for this key,
                        # add the collected occurrences to the main map.
                        if current_occurrences_block:
                            debug_print(f"  Adding occurrences from block to main map for key '{potential_key}':")
                            for loc_file, loc_line, loc_snippet in current_occurrences_block:
                                map_key = (loc_file, loc_line)
                                map_value = (potential_key, loc_snippet)
                                location_to_key_and_snippet[map_key] = map_value
                                debug_print(f"    Map entry added: {map_key} -> {map_value}")

                        # Clear accumulated comments and occurrences for the next block
                        accumulated_comments_and_occurrences = []
                        current_occurrences_block = [] # Should already be empty, but reset defensively

                    else:
                         # Found a non-comment line with a colon, key is NOT in our valid list.
                         # Discard accumulated comments/occurrences as they don't precede a known key.
                         debug_print(f"  Line {line_num}: Found potential key '{potential_key}' but not in valid keys ({valid_keys_set}). Discarding {len(accumulated_comments_and_occurrences)} comments.")
                         accumulated_comments_and_occurrences = []
                         current_occurrences_block = [] # Discard any partial block

                else:
                     # Found a non-comment, non-empty line without a colon. Likely part of a multi-line value.
                     # Discard accumulated comments/occurrences as they don't precede a key definition.
                     debug_print(f"  Line {line_num}: Non-comment, non-empty line without colon. Likely multi-line value part. Discarding {len(accumulated_comments_and_occurrences)} comments.")
                     accumulated_comments_and_occurrences = []
                     current_occurrences_block = [] # Discard any partial block


    except FileNotFoundError:
        print(f"❌ Error: YAML file not found at {yaml_file_path} (Pass 2).")
        return None
    except Exception as e:
        print(f"❌ Error reading or parsing YAML file line by line (Pass 2): {yaml_file_path} on line {line_num}: {type(e).__name__}: {e}")
        return None


    debug_print("\n--- Finished Pass 2 ---")
    debug_print(f"Parser returning map with {len(location_to_key_and_snippet)} entries.")
    return location_to_key_and_snippet


# --- Helper to reconstruct the string value from an AST node ---
def _reconstruct_ast_string_value(node: ast.AST) -> Optional[str]:
    """
    Attempts to reconstruct the string value from an AST node,
    handling simple strings, f-strings, and concatenated strings.
    Returns None if evaluation or reconstruction fails or if it's not a string node type we handle.
    """
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        # Simple string literal (handles Python 3.8+)
        return node.value
    elif isinstance(node, ast.Str):
         # Simple string literal (handles Python < 3.8)
         return node.s

    elif isinstance(node, ast.JoinedStr):
        # F-string (Python 3.6+)
        reconstructed_parts = []
        for value in node.values:
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                # Literal part of f-string like "Hello "
                reconstructed_parts.append(value.value)
            elif isinstance(value, ast.FormattedValue):
                # This is the expression part of an f-string like {x} or {y:.2f}
                try:
                    # Use astor to get the source code representation of the expression
                    # This preserves formatting like :>5 or :.2f etc.
                    expr_source = astor.to_source(value.value).strip()
                    # Also capture the format_spec if present
                    format_spec_source = ""
                    if value.format_spec:
                        # Need to reconstruct the format spec recursively
                        # This is complex; for simplicity, just indicate presence
                        # A more robust approach would parse value.format_spec subtree
                        # For now, assume basic format specs or just indicate existence
                        # A minimal attempt to reconstruct format spec:
                        try:
                           format_spec_source = ":" + astor.to_source(value.format_spec).strip()
                           # Remove extra quotes from astor output for format spec
                           if format_spec_source.startswith(":'") or format_spec_source.startswith(':"'):
                               format_spec_source = format_spec_source[2:-1] # Remove leading colon and quotes
                           debug_print(f"    Reconstructed format_spec: {format_spec_source!r}")
                        except Exception:
                           format_spec_source = ":_FORMAT_SPEC_ERROR_"


                    reconstructed_parts.append(f"{{{expr_source}{format_spec_source}}}")
                except Exception:
                    debug_print(f"Error reconstructing FormattedValue expression or format_spec.")
                    reconstructed_parts.append("{_FSTRING_EXPR_ERROR_}")
            else:
                 debug_print(f"Unknown node type inside JoinedStr: {type(value).__name__}")
                 reconstructed_parts.append("{_UNKNOWN_FSTRING_PART_}")
        return "".join(reconstructed_parts)

    elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        # Concatenated string using '+'
        # Recursively reconstruct left and right operands
        left_str = _reconstruct_ast_string_value(node.left)
        right_str = _reconstruct_ast_string_value(node.right)

        if left_str is not None and right_str is not None:
            return left_str + right_str
        elif left_str is not None:
             # Handle cases like "abc" + variable
             debug_print(f"Partial string concatenation reconstruction (left ok, right failed): Left: {left_str!r}")
             return left_str + "{_CONCAT_ERROR_}" # Indicate partial reconstruction
        elif right_str is not None:
             # Handle cases like variable + "abc"
             debug_print(f"Partial string concatenation reconstruction (left failed, right ok): Right: {right_str!r}")
             return "{_CONCAT_ERROR_}" + right_str # Indicate partial reconstruction
        else:
            debug_print("Error reconstructing both parts of string concatenation.")
            return "{_CONCAT_ERROR_}" # Cannot reconstruct parts

    # If it's not a recognized string node type
    # debug_print(f"Attempted to reconstruct non-string AST node type: {type(node).__name__}")
    return None


# --- AST Node Transformer for replacing string literals ---
class I18NReplacerASTTransformer(ast.NodeTransformer):
    def __init__(self, location_to_key_and_snippet: Dict[Tuple[str, int], Tuple[str, str]], current_file_path: str):
        """
        Args:
            location_to_key_and_snippet: Map from (relative_file_path, line_number) to (key, original_snippet_text).
            current_file_path: The relative path of the file currently being transformed.
        """
        self.location_to_key_and_snippet = location_to_key_and_snippet
        self.current_file_path = current_file_path
        self._replaced_count: int = 0

    # Central method to check and replace a string node (or potential string node like BinOp)
    def _check_and_replace_node(self, node: ast.AST) -> ast.AST:
        """
        Checks if an AST node representing a string (or concatenation/f-string) at its location
        should be replaced based on the YAML map.
        If yes, returns the new Call node, otherwise returns the original node.
        Does NOT call generic_visit internally.
        """
        # Check if the node has line number information
        if not hasattr(node, 'lineno'):
             # debug_print(f"  Skipping AST node of type {type(node).__name__} at unknown location (no lineno).")
             return node # Cannot check location, return original node


        current_line_number = node.lineno
        current_location = (self.current_file_path, current_line_number)

        # Check if this location exists in our map from the YAML
        if current_location in self.location_to_key_and_snippet:
            key, expected_snippet = self.location_to_key_and_snippet[current_location]

            # Reconstruct the string value from the current AST node for verification
            current_node_reconstructed_value = _reconstruct_ast_string_value(node)

            debug_print(f"  Checking node at {current_location}: Type {type(node).__name__}.")
            debug_print(f"    Reconstructed Value: {current_node_reconstructed_value!r}")
            debug_print(f"    YAML Snippet: {expected_snippet!r}")


            if current_node_reconstructed_value is None:
                 debug_print(f"⚠️ Warning: Could not reconstruct string value from AST node type {type(node).__name__} at {current_location} for content verification. Skipping replacement.")
                 # Cannot verify content, return original node
                 return node


            # Perform content verification
            if current_node_reconstructed_value == expected_snippet:
                # Match found! Replace with a Call node: _('the_key')
                print(f"✨ Replacing string at {current_location} with key '{key}' (Exact Location + Content Match)")
                self._replaced_count += 1

                # Create the new ast.Call node
                func_node = ast.Name(id='_', ctx=ast.Load())
                arg_node = ast.Constant(value=key, kind=None)

                new_call_node = ast.Call(
                    func=func_node,
                    args=[arg_node],
                    keywords=[] # No keyword arguments for _() lookup typically
                )

                # Copy line number and column offset
                new_call_node = ast.copy_location(new_call_node, node)
                # debug_print(f"  Successfully created AST Call node: {ast.dump(new_call_node)}")


                # Return the new node to replace the original string node
                return new_call_node

            else:
                 debug_print(f"⚠️ Warning: Location {current_location} found in YAML, but current string content does not match original snippet. Skipping replacement.")
                 debug_print(f"  YAML Snippet: {expected_snippet!r}")
                 debug_print(f"  Current Code (Reconstructed): {current_node_reconstructed_value!r}")
                 # Content mismatch at exact location, keep the original node
                 return node

        # If location is not in the map, return the original node
        # The visit methods will call generic_visit if the _check_and_replace_node returns the original node
        return node


    # Visit methods for relevant string node types
    # These methods call _check_and_replace_node, and then call generic_visit
    # ONLY if _check_and_replace_node returned the original node (meaning no replacement
    # was made at this node level because either location wasn't in map or content didn't match).
    def visit_Constant(self, node: ast.Constant) -> ast.AST:
        # Check if it's a string constant and apply the check/replace logic
        if isinstance(node.value, str):
            result_node = self._check_and_replace_node(node)
            # If _check_and_replace_node returned the original node, visit children
            if result_node is node:
                return self.generic_visit(node)
            # Otherwise, a replacement was made, return the new node directly
            return result_node
        # If not a string constant, continue visiting its children (if any)
        return self.generic_visit(node)

    # For Python versions older than 3.8, string literals are ast.Str nodes
    def visit_Str(self, node: ast.Str) -> ast.AST:
        # Apply the check/replace logic for ast.Str nodes
        result_node = self._check_and_replace_node(node)
        # If _check_and_replace_node returned the original node, visit children
        if result_node is node:
            return self.generic_visit(node)
        # Otherwise, a replacement was made, return the new node directly
        return result_node


    def visit_JoinedStr(self, node: ast.JoinedStr) -> ast.AST:
        # Apply the check/replace logic for f-strings (ast.JoinedStr)
        result_node = self._check_and_replace_node(node)
        # If _check_and_replace_node returned the original node, visit children
        # (This allows visiting nodes *inside* the f-string like ast.FormattedValue,
        # although we only want to replace the whole f-string).
        # Revisit this: if we handle JoinedStr, we likely don't want to generic_visit
        # if it's *not* replaced, as it could lead to partial replacement issues.
        # Let's reconsider the AST transformation strategy based on this.
        # We want to replace the *outermost* string node that matches.

        # Simplified Strategy:
        # In visit_Constant, visit_Str, visit_JoinedStr, visit_BinOp (for Add):
        # 1. Call _check_and_replace_node(node).
        # 2. If _check_and_replace_node returns a *new* node (i.e., a replacement was made), return the new node immediately. Do NOT call generic_visit.
        # 3. If _check_and_replace_node returns the *original* node (meaning no replacement happened at this level), *then* call self.generic_visit(node) to continue traversal into its children.

        # Let's implement this simplified strategy in the visit methods.
        # _check_and_replace_node needs to *not* call generic_visit internally,
        # and the visit methods decide whether to generic_visit based on the result.

        # The implementation below follows this simplified strategy.

        result_node = self._check_and_replace_node(node)
        if result_node is node:
            # No replacement at this JoinedStr level, continue visiting its parts
            return self.generic_visit(node)
        # Replacement was made, return the new Call node
        return result_node


    def visit_BinOp(self, node: ast.BinOp) -> ast.AST:
        # Check if it's a string concatenation (using '+')
        if isinstance(node.op, ast.Add):
             # Apply the check/replace logic for this BinOp node
             result_node = self._check_and_replace_node(node)
             if result_node is node:
                 # No replacement at this BinOp level, continue visiting its operands
                 return self.generic_visit(node)
             # Replacement was made, return the new Call node
             return result_node

        # If not a string concatenation, continue visiting its children
        return self.generic_visit(node)

    # No need to visit ast.FormattedValue explicitly for replacement.
    # Reconstructing the parent JoinedStr handles the f-string logic.
    # generic_visit will traverse into FormattedValue if the JoinedStr is not replaced.


# Ensure _reconstruct_ast_string_value is defined before I18NReplacerASTTransformer


# Add the rest of the script (add_i18n_import, create_backup, main, if __name__ == "__main__")


# --- Helper to add necessary import if replacements were made ---
# Assumes the import is 'from your_i18n_module import _'
# Modify this function if your import statement is different.
# Simple string insertion is used here as AST unparsing doesn't preserve formatting well.
def add_i18n_import(code: str) -> str:
    """Adds the i18n import statement at the top of the code if not already present."""
    # <<< MODIFY THIS IMPORT AS NEEDED >>>
    # Example: from your_i18n_module import _
    # Example for gettext: import gettext; _ = gettext.gettext # (This needs more complex handling)
    import_statement_line = "from your_i18n_module import _\n" # MODIFY THIS LINE
    # <<< END MODIFY >>>

    # Basic check if a similar import or definition might already exist
    # This is a heuristic and not foolproof with string matching
    # Look for 'from ... import ... _' or 'import ... gettext' or 'def _('
    if re.search(r"from\s+.*?import\s+.*_", code) or \
       re.search(r"import\s+gettext", code) or \
       re.search(r"def\s+_\s*\(", code):
         print("  Skipping import addition: '_' or gettext seems already defined/imported.")
         return code


    lines = code.splitlines()
    insert_index = 0

    # Find insertion point: after potential encoding, future imports, module docstring
    # This simple approach inserts after initial comments or first non-comment line
    # A more robust method would use AST to find the correct place after imports/docstring
    # But since we are already potentially losing formatting, a simple approach is acceptable.
    for i, line in enumerate(lines):
        stripped_line = line.strip()
        if stripped_line and not stripped_line.startswith('#'):
            # Found first non-comment line
            # Check if it's a docstring start (basic heuristic)
            if stripped_line.startswith(('"""', "'''")):
                 # Try to find the end of the docstring
                 docstring_end_index = -1
                 for j in range(i, len(lines)):
                      if lines[j].strip().endswith(('"""', "'''")):
                            docstring_end_index = j
                            break
                 if docstring_end_index != -1:
                      insert_index = docstring_end_index + 1
                 else:
                      # Docstring not closed on same line, insert after the start line
                      insert_index = i + 1
                 break # Found docstring, found insert index

            else:
                # Not a docstring, insert before this line (after previous imports/comments)
                insert_index = i
                break # Found insertion point

    # Ensure there's a newline after the import statement if inserting mid-file
    import_block = [import_statement_line]
    # Only add an extra newline if we are not inserting at the very end of the file
    # and the line *after* the insertion point is not already empty.
    if insert_index < len(lines) and lines[insert_index].strip():
         import_block.append('\n') # Add extra newline if inserting before code

    new_code_lines = lines[:insert_index] + import_block + lines[insert_index:]
    return '\n'.join(new_code_lines)


# --- Helper to create backup file ---
def create_backup(file_path: str):
    """Creates a backup of the file with a .bak extension."""
    backup_path = file_path + ".bak"
    try:
        shutil.copy2(file_path, backup_path)
        print(f"💾 Created backup: {backup_path}")
    except Exception as e:
        print(f"⚠️ Warning: Could not create backup for {file_path}: {e}")


# --- Main Replacement Script Logic (using AST) ---
def main():
    parser = argparse.ArgumentParser(
        description="Replace Persian strings in Python files with i18n lookup calls using a YAML map."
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
    parser.add_argument(
        "--yaml",
        required=True,
        help="Path to the YAML file generated by the extraction script.",
    )
    parser.add_argument(
        "--backup",
        action="store_true",
        default=True, # Default to true for safety
        help="Create a .bak backup of original files before modifying.",
    )
    parser.add_argument(
        "--no-backup", # Option to disable backup
        action="store_false",
        dest="backup",
        help="Do NOT create .bak backup of original files.",
    )
    # Add a dry-run option? (Only show what would be replaced without writing)
    # parser.add_argument(
    #     "--dry-run",
    #     action="store_true",
    #     help="Perform a dry run. Show what would be replaced but do not modify files.",
    # )


    args = parser.parse_args()

    current_working_directory = os.getcwd()
    files_to_process = []
    yaml_file_path = os.path.join(current_working_directory, args.yaml)

    # Use the existing, working YAML parser function
    location_to_key_and_snippet = parse_yaml_for_replacements(yaml_file_path)

    debug_print(f"Main: Result from parser: {location_to_key_and_snippet}")
    debug_print(f"Main: Boolean evaluation of parser result: {bool(location_to_key_and_snippet)}")

    if location_to_key_and_snippet is None or not location_to_key_and_snippet:
        if location_to_key_and_snippet is not None:
             print("❌ The YAML file was parsed, but no string locations were found for replacement.")
        else:
             pass # Error message already printed by parser
        print("Please ensure your cst.yaml file is correctly generated by the extraction script and contains string entries.")
        sys.exit(1)

    # Determine which files to process. Use files from YAML keys first,
    # then narrow down based on --src or --file arguments.
    files_from_yaml = {loc[0] for loc in location_to_key_and_snippet.keys()}

    if args.src:
        src_folder_path = os.path.join(current_working_directory, args.src)
        if not os.path.isdir(src_folder_path):
             raise FileNotFoundError(f"پوشه مشخص شده یافت نشد: {src_folder_path}")

        files_to_process_set = set()
        for f in files_from_yaml:
             full_f_path = os.path.join(current_working_directory, f)
             abs_f_path = os.path.abspath(full_f_path)
             abs_src_folder_path = os.path.abspath(src_folder_path)
             if os.path.exists(abs_f_path) and os.path.commonpath([abs_f_path, abs_src_folder_path]) == abs_src_folder_path:
                  files_to_process_set.add(f)

        files_to_process = sorted(list(files_to_process_set))
        print(f"🎯 Processing files from YAML found within source folder: {files_to_process}")


    elif args.files:
        input_files_relative = []
        for f_arg in args.files:
             abs_path = os.path.abspath(f_arg)
             relative_path = os.path.relpath(abs_path, current_working_directory)
             input_files_relative.append(relative_path)

        files_to_process_set = set()
        for f in input_files_relative:
             if f in files_from_yaml:
                  if os.path.exists(os.path.join(current_working_directory, f)):
                       files_to_process_set.add(f)
                  else:
                       print(f"⚠️ Warning: Specified file '{f}' found in YAML map but does not exist on disk. Skipping.")
             else:
                  print(f"⚠️ Warning: Specified file '{f}' was not found as a key in the YAML map. Skipping.")

        files_to_process = sorted(list(files_to_process_set))
        print(f"🎯 Processing specified files that are in YAML map: {files_to_process}")

    if not files_to_process:
         print("⚠️ No relevant files found in the specified source/file arguments that also have strings in the YAML map. Exiting.")
         sys.exit(0)


    # --- Process each file using AST ---
    print("\nStarting code transformation and replacement using AST...")
    modified_files_count = 0

    for relative_file_path in files_to_process:
        full_file_path = os.path.join(current_working_directory, relative_file_path)
        print(f"\n🔄 Processing file: {full_file_path}")

        try:
            with open(full_file_path, "r", encoding="utf-8") as f:
                code = f.read()

            if args.backup:
                 create_backup(full_file_path)

            # Parse code into AST
            debug_print(f"  Parsing file {full_file_path} into AST.")
            tree = ast.parse(code)
            debug_print(f"  Successfully parsed AST.")


            # Create and run the AST transformer
            debug_print("  Running AST transformer.")
            transformer = I18NReplacerASTTransformer(location_to_key_and_snippet, relative_file_path)
            # Note: The visit method of NodeTransformer modifies the tree in place and returns it.
            modified_tree = transformer.visit(tree)
            debug_print("  AST transformer finished.")


            # Check if any replacements were made in this file
            if transformer._replaced_count > 0:
                 modified_files_count += 1

                 # Convert the modified AST back to source code string
                 # Use astor.to_source for compatibility with Python < 3.9
                 # If using Python 3.9+, ast.unparse(modified_tree) is an option
                 debug_print("  Converting modified AST back to source code using astor.to_source.")
                 modified_code = astor.to_source(modified_tree)
                 # astor might add extra newlines at the end, strip them.
                 modified_code = modified_code.rstrip() + '\n'
                 # debug_print(f"  Generated modified code string (first 500 chars): {modified_code[:500]!r}...") # Verbose debug


                 # Add import statement if needed
                 # Note: Import addition is simple string manipulation here
                 # as AST doesn't preserve positioning for this easily without more complex logic
                 if transformer._replaced_count > 0: # If any replacement happened, assume import is needed
                      print(f"  Adding i18n import to {relative_file_path}")
                      modified_code = add_i18n_import(modified_code)


                 # Save the modified code
                 print(f"  Writing modified code back to {full_file_path}")
                 with open(full_file_path, "w", encoding="utf-8") as f:
                      f.write(modified_code)

                 print(f"✅ Successfully replaced {transformer._replaced_count} strings in {relative_file_path}")
            else:
                 print(f"  No strings found for replacement at recorded locations (matching content) in {relative_file_path}. File unchanged.")


        except FileNotFoundError:
            print(f"❌ Error: Source file not found during processing: {full_file_path}")
        except SyntaxError as e:
            print(f"❌ Python syntax error in file {full_file_path} during ast.parse: {e}")
        except Exception as e:
            # Catch any other error during AST processing or writing
            print(f"❌ Error processing file {full_file_path}: {type(e).__name__}: {e}")


    print(f"\n--- Replacement process finished. Modified {modified_files_count} files. ---")
    if modified_files_count > 0 and args.backup:
        print("Please review the changes and backups (.bak files).")
    elif modified_files_count > 0:
         print("Please review the changes.")
    print("Remember to implement/ensure your 'your_i18n_module' and '_' lookup function are correctly set up and imported/available in your application.")


# ***** Entry point *****
if __name__ == "__main__":
    main()