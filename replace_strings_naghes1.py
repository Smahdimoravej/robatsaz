import os
import re
import argparse
import ast
# Need astor for converting AST back to code in older Python versions
try:
    import astor
except ImportError:
    print("❌ Error: The 'astor' library is not installed.", file=sys.stderr)
    print("Please install it using: pip install astor", file=sys.stderr)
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
    print("❌ Error: The 'pyyaml' library is not installed.", file=sys.stderr)
    print("Please install it using: pip install pyyaml", file=sys.stderr)
    sys.exit(1)
# --- End Import pyyaml ---

# --- Debug Flag ---
DEBUG_MODE = True # Keep debug mode on for now

def debug_print(*args, **kwargs):
    if DEBUG_MODE:
        # Use sys.stderr for debug prints so they don't go into the redirected stdout file by default
        # This helps see debug output in the terminal even when redirecting main output
        print("DEBUG:", *args, file=sys.stderr, **kwargs)


# --- Helper to parse YAML (Hybrid method: pyyaml for keys, manual for comments) ---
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

    print(f"Reading YAML file: {yaml_file_path} (Hybrid parsing)")

    # --- Pass 1: Load keys using pyyaml ---
    debug_print("--- Pass 1: Loading keys with pyyaml ---")
    try:
        with open(yaml_file_path, "r", encoding="utf-8") as f:
            yaml_data_keys = yaml.safe_load(f)

        if not isinstance(yaml_data_keys, dict):
            debug_print(f"Pass 1: YAML top level is not dict: {type(yaml_data_keys)}. Content: {yaml_data_keys}")
            print(f"❌ Error: YAML file content is not a dictionary at the top level (Pass 1).", file=sys.stderr)
            return None

        valid_keys_set = set(yaml_data_keys.keys())
        debug_print(f"Pass 1: Found {len(valid_keys_set)} valid keys.")
        # debug_print(f"Pass 1: Valid keys: {valid_keys_set}") # Very verbose debug

    except FileNotFoundError:
        print(f"❌ Error: YAML file not found at {yaml_file_path} (Pass 1).", file=sys.stderr)
        return None
    except Exception as e:
        print(f"❌ Error loading YAML file with pyyaml (Pass 1): {yaml_file_path}: {type(e).__name__}: {e}", file=sys.stderr)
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
                                        print(f"⚠️ Warning: Could not evaluate snippet literal '{snippet_code_literal}' on line {comment_line_num} in YAML comment for key '{potential_key}': {e}. Skipping this occurrence.", file=sys.stderr)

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
                         debug_print(f"  Line {line_num}: Found potential key '{potential_key}' but not in valid keys. Discarding {len(accumulated_comments_and_occurrences)} comments.")
                         accumulated_comments_and_occurrences = []
                         current_occurrences_block = [] # Discard any partial block

                else:
                     # Found a non-comment, non-empty line without a colon. Likely part of a multi-line value.
                     # Discard accumulated comments/occurrences as they don't precede a key definition.
                     debug_print(f"  Line {line_num}: Non-comment, non-empty line without colon. Likely multi-line value part. Discarding {len(accumulated_comments_and_occurrences)} comments.")
                     accumulated_comments_and_occurrences = []
                     current_occurrences_block = [] # Discard any partial block


    except FileNotFoundError:
        print(f"❌ Error: YAML file not found at {yaml_file_path} (Pass 2).", file=sys.stderr)
        return None
    except Exception as e:
        print(f"❌ Error reading or parsing YAML file line by line (Pass 2): {yaml_file_path} on line {line_num}: {type(e).__name__}: {e}", file=sys.stderr)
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
    This function aims to return the raw string VALUE, not its source representation with quotes.
    """
    # Handle direct string literal values first
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    elif isinstance(node, ast.Str): # Handle Python < 3.8
         return node.s

    # Handle F-strings and concatenations by attempting recursive reconstruction
    elif isinstance(node, ast.JoinedStr):
        reconstructed_parts = []
        for value in node.values:
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                reconstructed_parts.append(value.value)
            elif isinstance(value, ast.FormattedValue):
                try:
                    # Reconstruct expression source code representation
                    # astor.to_source gives the code snippet inside the braces, e.g., 'x' or 'user.name'
                    expr_source = astor.to_source(value.value).strip()

                    # Reconstruct format spec source code representation
                    format_spec_source = ""
                    if value.format_spec:
                         try:
                             # Reconstruct the format_spec AST node source
                             fs_node_source = astor.to_source(value.format_spec).strip()

                             # If the format_spec source is a string literal (e.g., '"!s"'),
                             # evaluate it to get the raw string value ('!s')
                             if (fs_node_source.startswith("'''") and fs_node_source.endswith("'''")) or \
                                (fs_node_source.startswith('"""') and fs_node_source.endswith('"""')) or \
                                (fs_node_source.startswith("'") and fs_node_source.endswith("'")) or \
                                (fs_node_source.startswith('"') and fs_node_source.endswith('"')):
                                try:
                                     unquoted_fs = ast.literal_eval(fs_node_source)
                                     format_spec_source = ":" + unquoted_fs
                                except (ValueError, SyntaxError):
                                     # If literal_eval fails, it might be a dynamic format spec like {x:.{precision}}
                                     # In such cases, just use the source representation from astor
                                     format_spec_source = ":" + fs_node_source
                             else:
                                 # It wasn't a simple quoted literal, use the source directly
                                 format_spec_source = ":" + fs_node_source

                         except Exception as fs_e:
                            debug_print(f"Error reconstructing FormattedValue format_spec source: {fs_e}", file=sys.stderr)
                            format_spec_source = ":_FORMAT_SPEC_ERROR_" # Indicate reconstruction failure


                    # The reconstructed part for a FormattedValue should look like "{expression}" or "{expression:format_spec}"
                    reconstructed_parts.append(f"{{{expr_source}{format_spec_source}}}")
                except Exception as expr_e:
                    debug_print(f"Error reconstructing FormattedValue expression source: {expr_e}", file=sys.stderr)
                    # Indicate reconstruction failure for the expression
                    reconstructed_parts.append("{_FSTRING_EXPR_ERROR_}")

            else:
                 # Encountered an unexpected node type within the f-string values list
                 debug_print(f"Unknown node type inside JoinedStr.values: {type(value).__name__}", file=sys.stderr)
                 # Attempt to get the source of the unknown part as a fallback
                 try:
                     unknown_part_source = astor.to_source(value).strip()
                     reconstructed_parts.append(unknown_part_source)
                 except Exception:
                      reconstructed_parts.append("{_UNKNOWN_FSTRING_PART_ERROR_}")


        # Concatenate all reconstructed parts to form the complete f-string value representation
        return "".join(reconstructed_parts)


    elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        # Concatenated string using '+'
        # Recursively reconstruct left and right operands
        left_str = _reconstruct_ast_string_value(node.left)
        right_str = _reconstruct_ast_string_value(node.right)

        if left_str is not None and right_str is not None:
            # If both parts were successfully reconstructed as strings, concatenate their values
            return left_str + right_str
        # Handle cases where one or both parts could not be reconstructed as strings
        # (e.g., string + variable, variable + variable) - cannot get a simple string value.
        debug_print("Error: BinOp with non-string or unreconstructable parts.", file=sys.stderr)
        return None # Cannot reconstruct mixed type concatenations reliably


    # If it's not a recognized string-like node type
    # debug_print(f"Attempted to reconstruct non-string AST node type: {type(node).__name__}", file=sys.stderr)
    return None


# --- AST Node Transformer for replacing string literals ---
class I18NReplacerASTTransformer(ast.NodeTransformer):
    def __init__(self, location_to_key_and_snippet: Dict[Tuple[str, int], Tuple[str, str]], initial_file_path: str = ""):
        """
        Args:
            location_to_key_and_snippet: Map from (relative_file_path, line_number) to (key, original_snippet_text).
            initial_file_path: The relative path of the file currently being transformed (can be updated later).
        """
        self.location_to_key_and_snippet = location_to_key_and_snippet
        self.current_file_path = initial_file_path
        self._replaced_count: int = 0
        self._content_mismatch_count: int = 0 # Track content mismatches at YAML locations
        # Track locations from YAML that were actually processed by the transformer
        self._processed_yaml_locations: Set[Tuple[str, int]] = set()
        self._parent_stack: List[ast.AST] = [] # Stack to keep track of parent nodes

    # Override the generic_visit method to push/pop parents
    def generic_visit(self, node: ast.AST) -> ast.AST:
        self._parent_stack.append(node)
        # Call the original generic_visit logic
        result_node = super().generic_visit(node)
        self._parent_stack.pop()
        return result_node

    def _get_parent(self) -> Optional[ast.AST]:
        """Gets the current parent node from the stack (if available)."""
        # The last item is the current node, the second to last is the parent
        return self._parent_stack[-2] if len(self._parent_stack) >= 2 else None

    # Central method to check and replace a string node (or potential string node like BinOp/JoinedStr)
    # This is called by the visit methods for specific node types AFTER visiting children where appropriate.
    # It also includes the check if the node type is one we care about based on the YAML structure implicitly.
    def _check_and_replace_node(self, node: ast.AST) -> Optional[ast.AST]:
        """
        Checks if an AST node representing a string (or concatenation/f-string) at its location
        should be replaced based on the YAML map.
        If yes, returns the new Call node, otherwise returns None (meaning no replacement at this level).
        Adds the location to _processed_yaml_locations if it's in the YAML map.
        """
        # Check if the node has line number information
        if not hasattr(node, 'lineno'):
             return None # Cannot check location, return None

        current_line_number = node.lineno
        current_location = (self.current_file_path, current_line_number)

        # Check if this location exists in our map from the YAML
        if current_location in self.location_to_key_and_snippet:
            # Found a YAML location match for this node's position!
            # Mark this location as processed by the transformer
            self._processed_yaml_locations.add(current_location)

            key, expected_snippet = self.location_to_key_and_snippet[current_location]

            # --- Content Verification ---
            # Reconstruct the string value from the current AST node for verification
            current_node_reconstructed_value = _reconstruct_ast_string_value(node)

            debug_print(f"Checking node at {current_location}, type {type(node).__name__}.")
            debug_print(f"  Reconstructed Value: {current_node_reconstructed_value!r}")
            debug_print(f"  YAML Snippet: {expected_snippet!r}")


            if current_node_reconstructed_value is None:
                 # This might happen for BinOp like var + "string" or f-strings with errors
                 print(f"⚠️ Warning: Could not fully reconstruct string value from AST node type {type(node).__name__} at {current_location} for content verification. Skipping replacement.", file=sys.stderr)
                 self._content_mismatch_count += 1 # Count as mismatch
                 return None # Cannot verify content, return None


            # Perform content verification
            # Use exact match for the reconstructed string value against the expected snippet
            if current_node_reconstructed_value == expected_snippet:
                # Match found! Replace with a Call node: _('the_key')
                print(f"Replacing string at {current_location} with key '{key}' (Exact Location + Content Match)")
                self._replaced_count += 1

                # Create the new ast.Call node
                func_node = ast.Name(id='_', ctx=ast.Load())
                arg_node = ast.Constant(value=key, kind=None)

                new_call_node = ast.Call(
                    func=func_node,
                    args=[arg_node],
                    keywords=[]
                )

                # Copy line number and column offset
                new_call_node = ast.copy_location(new_call_node, node)
                # debug_print(f"  Successfully created AST Call node: {ast.dump(new_call_node)}")

                # Return the new node to replace the original string node
                return new_call_node

            else:
                 print(f"⚠️ Warning: Location {current_location} found in YAML, but current string content ({current_node_reconstructed_value!r}) does not match original snippet ({expected_snippet!r}). Skipping replacement.", file=sys.stderr)
                 self._content_mismatch_count += 1 # Count as content mismatch
                 # Content mismatch at exact location, return None to keep the original node
                 return None


        # If location is not in the map, return None (no replacement at this level)
        return None


    # Visit methods for relevant string node types
    # These methods call _check_and_replace_node AFTER visiting children where appropriate.
    # If _check_and_replace_node returns a new node, return that.
    # Otherwise, return the original node (which might have been modified by child visits).
    # Added parent check for Constant/Str.

    def visit_Constant(self, node: ast.Constant) -> ast.AST:
        # Visit children first (though Constant usually has none)
        # Note: generic_visit handles adding/removing from parent stack
        self.generic_visit(node)

        if isinstance(node.value, str):
            parent = self._get_parent()
            # Only check for replacement if the parent is NOT a JoinedStr or string BinOp
            # This prevents replacing literal parts *inside* f-strings or concatenations.
            if parent is None or not isinstance(parent, (ast.JoinedStr, ast.BinOp)) or \
               (isinstance(parent, ast.BinOp) and not isinstance(parent.op, ast.Add)):

                 # If parent is not a problematic type, check if *this* Constant node needs replacement
                 result_node = self._check_and_replace_node(node)
                 if result_node is not None: # Check if replacement happened
                     return result_node # Replacement happened, return new node

        # If not a string Constant, or parent is problematic, or no replacement,
        # return the original node (children were already visited by generic_visit).
        return node


    def visit_Str(self, node: ast.Str) -> ast.AST: # Handle Python < 3.8
         # Visit children first (though Str usually has none)
         self.generic_visit(node)

         parent = self._get_parent()
         # Only check for replacement if the parent is NOT a JoinedStr or string BinOp
         # This prevents replacing literal parts *inside* f-strings or concatenations.
         if parent is None or not isinstance(parent, (ast.JoinedStr, ast.BinOp)) or \
            (isinstance(parent, ast.BinOp) and not isinstance(parent.op, ast.Add)):

             # If parent is not a problematic type, check if *this* Str node needs replacement
             result_node = self._check_and_replace_node(node)
             if result_node is not None: # Check if replacement happened
                 return result_node # Replacement happened, return new node

         # If not a string Str, or parent is problematic, or no replacement,
         # return the original node (children were already visited).
         return node


    def visit_JoinedStr(self, node: ast.JoinedStr) -> ast.AST:
        # Visit children first to allow potential processing of parts (though not replacement with Call)
        self.generic_visit(node)

        # After children are visited, check and replace the parent JoinedStr node
        # This is where the replacement for the *entire* f-string happens if it matches a YAML entry.
        result_node = self._check_and_replace_node(node)
        if result_node is not None: # Check if replacement happened on the parent node
             return result_node # Replacement happened, return new node

        return node # No replacement on the parent, return the (potentially modified by child visits) node


    def visit_BinOp(self, node: ast.BinOp) -> ast.AST:
        if isinstance(node.op, ast.Add):
             # Visit children first to allow potential processing of operands (though not replacement with Call if they are string literals)
             self.generic_visit(node)

             # After children are visited, check and replace the parent BinOp node
             # This is where the replacement for the *entire* concatenation happens if it matches a YAML entry.
             result_node = self._check_and_replace_node(node)
             if result_node is not None: # Check if replacement happened on the parent node
                 return result_node # Replacement happened, return new node

             return node # No replacement on the parent, return the (potentially modified) node

        # If not an Add operation, just visit children
        return self.generic_visit(node)


# --- Helper to add necessary import if replacements were made ---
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
    # Use word boundaries \b to avoid matching '_' within variable names
    if re.search(r"from\s+.*?import\s+.*?\b_\b", code) or \
       re.search(r"import\s+gettext", code) or \
       re.search(r"_\s*=\s*gettext", code) or \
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
        # Skip encoding declaration like # -*- coding: utf-8 -*-
        if stripped_line.startswith('#') and 'coding:' in stripped_line:
             insert_index = i + 1
             continue
        # Skip future imports like from __future__ import annotations
        if stripped_line.startswith('from __future__ import'):
             insert_index = i + 1
             continue

        if stripped_line: # Found first non-empty, non-comment line
            # Check if it's a module docstring start (basic heuristic)
            # Check stripped length > 3 to avoid matching just quotes on an empty line
            if stripped_line.startswith(('"""', "'''")) and stripped_line.endswith(('"""', "'''")) and len(stripped_line.strip()) > 3:
                # Single line docstring
                 insert_index = i + 1
                 break
            if stripped_line.startswith(('"""', "'''")):
                 # Multi-line docstring, find the end
                 docstring_end_index = -1
                 for j in range(i + 1, len(lines)):
                      if lines[j].strip().endswith(('"""', "'''")):
                            docstring_end_index = j
                            break
                 if docstring_end_index != -1:
                      insert_index = docstring_end_index + 1
                 else:
                      # Docstring not closed properly or extends to end, insert after the start line
                      insert_index = i + 1
                 break # Found docstring, found insert index

            else:
                # Not a docstring or comment, insert before this line (after previous imports/comments)
                insert_index = i
                break # Found insertion point
        else:
             # It's an empty line, continue searching
             insert_index = i + 1 # Keep moving insert point past empty lines


    # Ensure there's a newline after the import statement if inserting mid-file
    import_block = [import_statement_line.rstrip()] # Use rstrip to control newlines manually
    # Only add an extra newline if we are not inserting at the very end of the file
    # and the line *after* the insertion point is not already empty.
    # Add a check to not add a blank line if the import line already ends with one
    # and is being inserted at the beginning of the file.
    if insert_index < len(lines) and lines[insert_index].strip() and not import_statement_line.endswith('\n\n'):
         # Add an empty string which becomes a newline when joined, unless the import line already has a trailing newline
         # Let's simplify: just ensure the import line ends with ONE newline. The join will add more if needed.
         pass # The rstrip + join handles this


    new_code_lines = lines[:insert_index] + import_block + lines[insert_index:]
    return '\n'.join(new_code_lines)


# --- Helper to create backup file ---
def create_backup(file_path: str):
    """Creates a backup of the file with a .bak extension."""
    backup_path = file_path + ".bak"
    try:
        # Check if backup already exists to avoid overwriting a previous backup from the same run
        # This is a basic check. For more robust backups, consider timestamps.
        if not os.path.exists(backup_path):
            shutil.copy2(file_path, backup_path)
            print(f"Created backup: {backup_path}")
        # else: debug_print(f"Backup already exists for {file_path}, skipping.")
    except Exception as e:
        print(f"⚠️ Warning: Could not create backup for {file_path}: {e}", file=sys.stderr)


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
    # Define yaml_file_path correctly here
    yaml_file_path = os.path.join(current_working_directory, args.yaml)


    # Use the existing, working YAML parser function
    location_to_key_and_snippet = parse_yaml_for_replacements(yaml_file_path)

    # debug_print(f"Main: Result from parser: {location_to_key_and_snippet}") # Verbose
    debug_print(f"Main: Boolean evaluation of parser result: {bool(location_to_key_and_snippet)}")

    if location_to_key_and_snippet is None or not location_to_key_and_snippet:
        if location_to_key_and_snippet is not None:
             print("❌ The YAML file was parsed, but no string locations were found for replacement.")
        else:
             pass # Error message already printed by parser
        print("Please ensure your cst.yaml file is correctly generated by the extraction script and contains string entries.")
        sys.exit(1)

    # Get the initial set of all locations from the YAML map
    all_yaml_locations = set(location_to_key_and_snippet.keys())
    debug_print(f"Total locations from YAML: {len(all_yaml_locations)}")


    # Determine which files to process. Use files from YAML keys first,
    # then narrow down based on --src or --file arguments.
    files_from_yaml = {loc[0] for loc in all_yaml_locations}

    if args.src:
        src_folder_path = os.path.join(current_working_directory, args.src)
        if not os.path.isdir(src_folder_path):
             raise FileNotFoundError(f"پوشه مشخص شده یافت نشد: {src_folder_path}")

        files_to_process_set = set()
        for f in files_from_yaml:
             full_f_path = os.path.join(current_working_directory, f)
             abs_f_path = os.path.abspath(full_f_path)
             abs_src_folder_path = os.path.abspath(src_folder_path)
             # Only include files from YAML that are within the specified src directory
             if os.path.exists(abs_f_path) and os.path.commonpath([abs_f_path, abs_src_folder_path]) == abs_src_folder_path:
                  files_to_process_set.add(f)

        files_to_process = sorted(list(files_to_process_set))
        print(f"Processing {len(files_to_process)} relevant files from YAML found within source folder: {files_to_process}")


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
                       print(f"⚠️ Warning: Specified file '{f}' found in YAML map but does not exist on disk. Skipping.", file=sys.stderr)
             else:
                  print(f"⚠️ Warning: Specified file '{f}' was not found as a key in the YAML map. Skipping.", file=sys.stderr)

        files_to_process = sorted(list(files_to_process_set))
        print(f"Processing {len(files_to_process)} specified files that are in YAML map: {files_to_process}")

    if not files_to_process:
         print("⚠️ No relevant files found in the specified source/file arguments that also have strings in the YAML map. Exiting.", file=sys.stderr)
         sys.exit(0)

    # Filter yaml_locations to only include locations within the files we are actually processing
    processable_yaml_locations = {loc for loc in all_yaml_locations if loc[0] in files_to_process}
    debug_print(f"YAML locations within specified files: {len(processable_yaml_locations)}")


    # --- Process each file using AST ---
    print("\nStarting code transformation and replacement using AST...")
    # Use a single transformer instance to accumulate processed locations across files
    # and counts.
    transformer = I18NReplacerASTTransformer(location_to_key_and_snippet, "") # File path will be set per file below

    for relative_file_path in files_to_process:
        full_file_path = os.path.join(current_working_directory, relative_file_path)
        print(f"\nProcessing file: {full_file_path}")

        try:
            with open(full_file_path, "r", encoding="utf-8") as f:
                code = f.read()

            if args.backup:
                 create_backup(full_file_path)

            # Parse code into AST
            debug_print(f"  Parsing file {full_file_path} into AST.")
            tree = ast.parse(code)
            debug_print(f"  Successfully parsed AST.")

            # Update the transformer with the current file path
            transformer.current_file_path = relative_file_path
            # Store counts before processing this file for per-file summary
            replaced_count_before_file = transformer._replaced_count
            mismatch_count_before_file = transformer._content_mismatch_count
            processed_locations_before_file = set(transformer._processed_yaml_locations) # Copy the set


            # Run the AST transformer on the current file's tree
            debug_print("  Running AST transformer on current file.")
            # NodeTransformer visits modifies the tree in place and returns it.
            modified_tree = transformer.visit(tree)
            debug_print("  AST transformer finished for current file.")

            # Calculate per-file counts
            replaced_in_this_file = transformer._replaced_count - replaced_count_before_file
            mismatches_in_this_file = transformer._content_mismatch_count - mismatch_count_before_file
            processed_in_this_file = transformer._processed_yaml_locations - processed_locations_before_file


            # Convert the modified AST back to source code string
            debug_print("  Converting modified AST back to source code using astor.to_source.")
            # This is the line where the Assertion Error occurred previously.
            # With the fix in visit_Constant/visit_Str preventing Call inside JoinedStr/BinOp,
            # this step should now pass if the YAML corresponds to outermost nodes.
            modified_code = astor.to_source(modified_tree)
            modified_code = modified_code.rstrip() + '\n' # Clean up potential extra newlines
            # debug_print(f"  Generated modified code string (first 500 chars): {modified_code[:500]!r}...")


            # Add import statement if needed (checks globally if '_' is defined)
            # Add import only if replacements were made in *this* file
            if replaced_in_this_file > 0:
                 print(f"  Adding i18n import to {relative_file_path}")
                 modified_code = add_i18n_import(modified_code)


            # Save the modified code
            print(f"  Writing modified code back to {full_file_path}")
            with open(full_file_path, "w", encoding="utf-8") as f:
                 f.write(modified_code)

            # Print per-file summary
            print(f"Processed {relative_file_path}: Replaced {replaced_in_this_file}, Content Mismatches {mismatches_in_this_file}, YAML locations processed in file {len(processed_in_this_file)}.")


        except FileNotFoundError:
            print(f"❌ Error: Source file not found during processing: {full_file_path}", file=sys.stderr)
        except SyntaxError as e:
            print(f"❌ Python syntax error in file {full_file_path} during ast.parse: {e}", file=sys.stderr)
        except Exception as e:
            # Catch any other error during AST processing or writing
            print(f"Error processing file {full_file_path}: {type(e).__name__}: {e}", file=sys.stderr)
            # Re-raise the exception if needed for a full traceback in the final output
            # raise # If you want the traceback to be printed to stderr


    # --- Final Overall Summary Report ---
    print("\n--- Overall Replacement Summary ---")
    print(f"Total locations in YAML map for specified files: {len(processable_yaml_locations)}")
    print(f"Total strings successfully replaced: {transformer._replaced_count}")
    print(f"Total content mismatches encountered at relevant locations: {transformer._content_mismatch_count}")

    # Calculate locations from YAML that were *not* processed by the transformer
    # This indicates they weren't found as string nodes at those locations in the processed files
    unprocessed_yaml_locations = processable_yaml_locations - transformer._processed_yaml_locations

    if unprocessed_yaml_locations:
        print(f"\n{len(unprocessed_yaml_locations)} locations from YAML were not found or processed as string nodes in the specified files:")
        # Sort for consistent reporting
        sorted_unprocessed = sorted(list(unprocessed_yaml_locations), key=lambda x: (x[0], x[1]))
        for loc in sorted_unprocessed:
            # Need to handle case where loc might not be in location_to_key_and_snippet
            # if processable_yaml_locations wasn't filtered correctly, but it should be.
            if loc in location_to_key_and_snippet:
                key, snippet = location_to_key_and_snippet[loc]
                # Use repr() for snippet to show quotes and escapes, helping identify differences
                print(f"  - {loc[0]}:{loc[1]}: key='{key}', snippet={snippet!r}")
            else:
                 print(f"  - {loc[0]}:{loc[1]}: (YAML entry not found in map - unexpected)")

        print("This could be because:")
        print("  - The file/line combination from YAML does not exist in the processed source files.")
        print("  - There is no string literal (or f-string/concatenation) at that exact location in the source code.")
        print("  - The node at that location is a complex string structure not fully handled by the current reconstruction logic.")
        print("  - The code in the source file has changed significantly at this location since the YAML was generated.")

    else:
        print("\nAll locations from YAML within the specified files were found and processed by the transformer.")


    print("\n--- Replacement process finished. ---")
    # Use total_replaced_count from transformer for the final message condition
    if transformer._replaced_count > 0 and args.backup:
        print("Please review the changes and backups (.bak files).")
    elif transformer._replaced_count > 0:
         print("Please review the changes.")
    print("Remember to implement/ensure your 'your_i18n_module' and '_' lookup function are correctly set up and imported/available in your application.")


# ***** Entry point *****
if __name__ == "__main__":
    main()