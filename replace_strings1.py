import os
import re
import argparse
import ast
import libcst as cst
from libcst.metadata import MetadataWrapper, PositionProvider
from typing import Dict, Tuple, List, Optional, Set
import shutil # For creating backup
import sys # Import sys

# --- Import pyyaml ---
# You need to install this library: pip install pyyaml
try:
    import yaml # Using pyyaml for simple loading
except ImportError:
    print("❌ Error: The 'pyyaml' library is not installed.")
    print("Please install it using: pip install pyyaml")
    sys.exit(1)
# --- End Import pyyaml ---

# --- Debug Flag for Parser ---
DEBUG_PARSER = True # <<< Set to True to enable debug prints in parser

def debug_print_parser(*args, **kwargs):
    if DEBUG_PARSER:
        print("DEBUG PARSER:", *args, **kwargs)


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

    print(f"🔍 Reading YAML file: {yaml_file_path} (Hybrid parsing)")

    # --- Pass 1: Load keys using pyyaml ---
    debug_print_parser("--- Pass 1: Loading keys with pyyaml ---")
    try:
        with open(yaml_file_path, "r", encoding="utf-8") as f:
            yaml_data_keys = yaml.safe_load(f)

        if not isinstance(yaml_data_keys, dict):
            debug_print_parser(f"Pass 1: YAML top level is not dict: {type(yaml_data_keys)}. Content: {yaml_data_keys}")
            print(f"❌ Error: YAML file content is not a dictionary at the top level (Pass 1).")
            return None

        valid_keys_set = set(yaml_data_keys.keys())
        debug_print_parser(f"Pass 1: Found {len(valid_keys_set)} valid keys.")
        debug_print_parser(f"Pass 1: Valid keys: {valid_keys_set}")

    except FileNotFoundError:
        print(f"❌ Error: YAML file not found at {yaml_file_path} (Pass 1).")
        return None
    except Exception as e:
        print(f"❌ Error loading YAML file with pyyaml (Pass 1): {yaml_file_path}: {type(e).__name__}: {e}")
        return None

    if not valid_keys_set:
         debug_print_parser("Pass 1: No valid keys found. Proceeding to Pass 2 to check structure.")
         # Proceed to Pass 2 even if no keys were found in Pass 1 to allow
         # for more specific error/debug messages based on line content.


    # --- Pass 2: Read line by line and parse comments ---
    # Regex to match the list item under # Occurrences: - file:line: "snippet"
    # Capture file, line, and the full string literal code, ignoring leading/trailing whitespace
    occurrence_item_regex = re.compile(r"^\s*-\s*(.*?):(\d+):\s*(.*)\s*$")

    accumulated_comments_and_occurrences: List[Tuple[str, int]] = [] # Store (raw_line, line_num) for comments/occurrences before a potential key
    current_occurrences_block: List[Tuple[str, int, str]] = [] # Store (file, line, snippet) parsed from # - lines

    debug_print_parser("\n--- Starting Pass 2: Manual line-by-line parsing for comments ---")

    try:
        with open(yaml_file_path, "r", encoding="utf-8") as f:
            for line_num, raw_line in enumerate(f, 1):
                line = raw_line.strip()
                # debug_print_parser(f"Line {line_num}: {raw_line!r}") # Excessive debug print


                if not line or line.startswith('#'):
                    # It's a comment or empty line
                    # debug_print_parser(f"  Line {line_num}: Is comment or empty.") # Excessive debug print
                    accumulated_comments_and_occurrences.append((raw_line.rstrip(), line_num))
                    continue # Process next line


                # It's a non-comment, non-empty line. Might be a key definition.
                # debug_print_parser(f"  Line {line_num}: Is non-comment, non-empty.") # Excessive debug print

                # Try to extract the key name from the start of the line (before the first colon)
                first_colon_index = line.find(':')
                if first_colon_index != -1:
                    potential_key = line[:first_colon_index].strip()
                    # debug_print_parser(f"  Line {line_num}: Potential key found: '{potential_key}'") # Excessive debug print


                    # Check if this potential key is one of the valid keys identified in Pass 1
                    if potential_key in valid_keys_set:
                        # This line defines a known key!
                        debug_print_parser(f"  Line {line_num}: Matched a valid key: '{potential_key}'. Processing accumulated comments ({len(accumulated_comments_and_occurrences)} lines).")

                        # Process the accumulated comments that came immediately *before* this key line.
                        # Find the # Occurrences: block and items within the comments.
                        current_occurrences_block = []
                        is_in_occurrences_block = False

                        for comment_raw_line, comment_line_num in accumulated_comments_and_occurrences:
                            comment_line = comment_raw_line.strip()
                            # debug_print_parser(f"    Processing accumulated comment line {comment_line_num}: {comment_raw_line!r}") # Excessive debug


                            if not comment_line:
                                continue # Skip empty comment lines

                            if comment_line == '# Occurrences:':
                                debug_print_parser(f"      Line {comment_line_num}: Matched '# Occurrences:'. Starting occurrences block for key '{potential_key}'.")
                                is_in_occurrences_block = True
                                current_occurrences_block = [] # Reset block for this key
                                continue # Move to the next accumulated comment line

                            if is_in_occurrences_block:
                                # Try to match an occurrence list item (- file:line: "snippet") within the comment
                                stripped_comment_line = comment_line.lstrip('#').strip() # Strip leading # and whitespace
                                occurrence_match = occurrence_item_regex.match(stripped_comment_line)

                                if occurrence_match:
                                    debug_print_parser(f"      Line {comment_line_num}: Matched Occurrence item regex in comment.")
                                    file_path = occurrence_match.group(1)
                                    line_number = int(occurrence_match.group(2))
                                    snippet_code_literal = occurrence_match.group(3) # Includes quotes

                                    debug_print_parser(f"        Captured: file='{file_path}', line='{line_number}', snippet_literal='{snippet_code_literal}'")

                                    try:
                                        # Use ast.literal_eval to safely evaluate the string literal code
                                        snippet_text = ast.literal_eval(snippet_code_literal)
                                        debug_print_parser(f"        ast.literal_eval result: {snippet_text!r}")
                                        # Add this occurrence to the block associated with the current key
                                        current_occurrences_block.append((file_path, line_number, snippet_text))
                                        debug_print_parser(f"        Added to current_occurrences_block: {current_occurrences_block}")

                                    except (ValueError, SyntaxError) as e:
                                        print(f"⚠️ Warning: Could not evaluate snippet literal '{snippet_code_literal}' on line {comment_line_num} in YAML comment for key '{potential_key}': {e}. Skipping this occurrence.")
                                        debug_print_parser(f"        ast.literal_eval failed: {e}")

                                    continue # Process next accumulated comment line (part of the list)
                                else:
                                     # If we are in an occurrences block but the line doesn't match the item pattern,
                                     # it's the end of the list items for this block. Break out of the occurrences block state.
                                     debug_print_parser(f"      Line {comment_line_num}: In occurrences block but line did not match item regex. Ending block state.")
                                     is_in_occurrences_block = False
                                     # Do NOT continue, check if this line is the start of the next comment section


                        # After processing all accumulated comments for this key,
                        # add the collected occurrences to the main map.
                        if current_occurrences_block:
                            debug_print_parser(f"  Adding occurrences from block to main map for key '{potential_key}':")
                            for loc_file, loc_line, loc_snippet in current_occurrences_block:
                                map_key = (loc_file, loc_line)
                                map_value = (potential_key, loc_snippet)
                                location_to_key_and_snippet[map_key] = map_value
                                debug_print_parser(f"    Map entry added: {map_key} -> {map_value}")


                        # Clear accumulated comments and occurrences for the next block
                        accumulated_comments_and_occurrences = []
                        current_occurrences_block = [] # Should already be empty, but reset defensively

                    else:
                         # Found a non-comment line with a colon, key is NOT in our valid list.
                         # Discard accumulated comments/occurrences as they don't precede a known key.
                         debug_print_parser(f"  Line {line_num}: Found potential key '{potential_key}' but not in valid keys ({valid_keys_set}). Discarding {len(accumulated_comments_and_occurrences)} comments.")
                         accumulated_comments_and_occurrences = []
                         current_occurrences_block = [] # Discard any partial block

                else:
                     # Found a non-comment, non-empty line without a colon. Likely part of a multi-line value.
                     # Discard accumulated comments/occurrences as they don't precede a key definition.
                     debug_print_parser(f"  Line {line_num}: Non-comment, non-empty line without colon. Likely multi-line value part. Discarding {len(accumulated_comments_and_occurrences)} comments.")
                     accumulated_comments_and_occurrences = []
                     current_occurrences_block = [] # Discard any partial block


    except FileNotFoundError:
        # This should have been caught in Pass 1, but handle defensively
        print(f"❌ Error: YAML file not found at {yaml_file_path} (Pass 2).")
        return None
    except Exception as e:
        print(f"❌ Error reading or parsing YAML file line by line (Pass 2): {yaml_file_path} on line {line_num}: {type(e).__name__}: {e}")
        # Return None if Pass 2 fails critically
        return None


    debug_print_parser("\n--- Finished Pass 2 ---")
    debug_print_parser(f"Final Map built (after Pass 2): {location_to_key_and_snippet}") # Very verbose debug

    # Use debug print for final count to match the next debug line
    debug_print_parser(f"Parser returning map with {len(location_to_key_and_snippet)} entries.")
    return location_to_key_and_snippet


# --- Helper to reconstruct the string value from a CST node ---
# Adapted from the extractor script, needed here for content comparison.
def _reconstruct_string_value(node: cst.BaseString) -> Optional[str]:
    """
    Attempts to reconstruct the string value from a CST string literal node,
    including placeholders for f-strings and concatenated strings.
    Returns None if evaluation or reconstruction fails.
    """
    CST_SIMPLE_STRING = cst.SimpleString
    CST_FORMATTED_STRING = cst.FormattedString
    CST_CONCATENATED_STRING = cst.ConcatenatedString
    CST_FORMATTED_STRING_CONTENT = getattr(cst, 'FormattedStringContent', None)
    CST_FORMATTED_STRING_EXPRESSION = getattr(cst, 'FormattedStringExpression', None)
    CST_FORMATTED_STRING_TEXT = getattr(cst, 'FormattedStringText', None)

    if isinstance(node, CST_SIMPLE_STRING):
        try:
            # ast.literal_eval is correct for SimpleString value (handles escapes, quotes)
            value = ast.literal_eval(node.value)
            if isinstance(value, str):
                 return value
            return None # Return None if it's not a string (e.g. b'...')
        except (ValueError, SyntaxError):
            # debug_print_parser(f"Could not literal_eval SimpleString value: {node.value!r}") # Debug
            return None # Cannot evaluate


    elif isinstance(node, CST_FORMATTED_STRING):
        reconstructed_parts = []
        try:
             for part in node.parts:
                 is_literal_part = (CST_FORMATTED_STRING_CONTENT is not None and isinstance(part, CST_FORMATTED_STRING_CONTENT)) or \
                                   (CST_FORMATTED_STRING_TEXT is not None and isinstance(part, CST_FORMATTED_STRING_TEXT))

                 if is_literal_part:
                     if isinstance(part.value, str):
                         reconstructed_parts.append(part.value)
                     # else: debug_print_parser(f"Formatted string literal part value is not string: {part.value!r}") # Debug

                 elif CST_FORMATTED_STRING_EXPRESSION is not None and isinstance(part, CST_FORMATTED_STRING_EXPRESSION):
                     try:
                          expr_node = part.expression
                          # Use get_code() for expression source representation
                          # get_code() preserves formatting like f'{ x : >5}'
                          expression_source = expr_node.get_code()
                          reconstructed_parts.append(f"{{{expression_source}}}")
                     except Exception:
                          reconstructed_parts.append("{_FSTRING_EXPR_ERROR_}")
                 # Ignore other part types
                 # else: debug_print_parser(f"Unknown FormattedString part type: {type(part).__name__}") # Debug


             return "".join(reconstructed_parts)
        except Exception:
             # debug_print_parser("Error during FormattedString reconstruction.") # Debug
             return None # Error during reconstruction


    elif isinstance(node, CST_CONCATENATED_STRING):
        reconstructed_parts = []
        all_parts = []
        stack = [node]
        try:
            # Flatten the concatenated string structure iteratively
            while stack:
                current_node = stack.pop()
                # Add parts in reverse order to maintain original order when reversing list later
                if isinstance(current_node, CST_CONCATENATED_STRING):
                    stack.append(current_node.second_string)
                    stack.append(current_node.first_string)
                elif isinstance(current_node, (CST_SIMPLE_STRING, CST_FORMATTED_STRING)):
                    all_parts.append(current_node)
                else:
                    # Handle other unexpected nodes in concatenation
                    all_parts.append(current_node)


            all_parts.reverse() # Reverse to get parts in original order


            for part in all_parts:
                 if isinstance(part, CST_SIMPLE_STRING):
                     try:
                         part_value = ast.literal_eval(part.value)
                         if isinstance(part_value, str):
                              reconstructed_parts.append(part_value)
                         # else: debug_print_parser(f"Concatenated SimpleString part value is not string: {part_value!r}") # Debug
                     except (ValueError, SyntaxError):
                          reconstructed_parts.append("{_SIMPLE_STRING_ERROR_}") # Use error placeholder

                 elif isinstance(part, CST_FORMATTED_STRING):
                     # Recursively reconstruct nested f-string
                     nested_fstring_reconstructed = _reconstruct_string_value(part)
                     if nested_fstring_reconstructed is not None:
                        reconstructed_parts.append(nested_fstring_reconstructed)
                     else:
                         reconstructed_parts.append("{_NESTED_FSTRING_ERROR_}")


                 else:
                     # Handle other non-string literal parts encountered during flattening
                     try:
                         part_source = part.get_code()
                         reconstructed_parts.append(f"{{{part_source}}}")
                     except Exception:
                          reconstructed_parts.append("{_NON_LITERAL_PART_}") # Fallback generic placeholder

            return "".join(reconstructed_parts)

        except Exception:
            # debug_print_parser("Error during ConcatenatedString reconstruction.") # Debug
            return None # Error during reconstruction

    return None # Not a handled string literal type


# --- CST Transformer for replacing string literals ---
class I18NReplacerTransformer(cst.CSTTransformer):
    METADATA_DEPENDENCIES = {PositionProvider}

    def __init__(self, location_to_key_and_snippet: Dict[Tuple[str, int], Tuple[str, str]], current_file_path: str):
        """
        Args:
            location_to_key_and_snippet: Map from (relative_file_path, line_number) to (key, original_snippet_text).
            current_file_path: The relative path of the file currently being transformed.
        """
        super().__init__()
        # Store the map containing (key, original_snippet_text) for each original location
        self.location_to_key_and_snippet = location_to_key_and_snippet
        self.current_file_path = current_file_path
        self.needs_i18n_import: bool = False # Flag to indicate if any replacement occurred
        self._replaced_count: int = 0


    # We only need to implement leave_* for string literal types
    # The logic to check location and replace is the same for all
    def leave_SimpleString(self, original_node: cst.SimpleString, updated_node: cst.SimpleString) -> cst.BaseString:
        return self._check_and_replace(original_node, updated_node)

    def leave_FormattedString(self, original_node: cst.FormattedString, updated_node: cst.FormattedString) -> cst.BaseString:
         # Formatted strings and Concatenated strings should be replaced by a single lookup call
         # So, we replace the whole node, not parts of it.
        return self._check_and_replace(original_node, updated_node)

    def leave_ConcatenatedString(self, original_node: cst.ConcatenatedString, updated_node: cst.ConcatenatedString) -> cst.BaseString:
         # Formatted strings and Concatenated strings should be replaced by a single lookup call
         # So, we replace the whole node, not parts of it.
        return self._check_and_replace(original_node, updated_node)


    def _check_and_replace(self, original_node: cst.BaseString, updated_node: cst.BaseString) -> cst.BaseString:
        """
        Checks if the current string node at its location should be replaced.
        If yes, returns the new lookup node, else returns the original node.
        Performs location and content verification based on YAML data.
        """
        try:
            # Get the current node's file path and line number
            pos_metadata = self.get_metadata(PositionProvider, original_node)
            current_line_number = pos_metadata.start.line
            current_location = (self.current_file_path, current_line_number)

            # --- Implement Location + Content Verification ---
            # Check if this exact location exists in our map from the YAML
            if current_location in self.location_to_key_and_snippet:
                # Found the exact location in the YAML map
                key, expected_snippet = self.location_to_key_and_snippet[current_location]

                # Reconstruct the string value from the current node in the source code for verification
                current_node_reconstructed_value = _reconstruct_string_value(original_node)

                # Debugging print to see the current and expected strings
                # debug_print_parser(f"  Checking string at {current_location}:") # Debug
                # debug_print_parser(f"    YAML Snippet: {expected_snippet!r}") # Debug
                # debug_print_parser(f"    Current Code Reconstructed: {current_node_reconstructed_value!r}") # Debug


                if current_node_reconstructed_value is None:
                     # debug_print_parser(f"⚠️ Warning: Could not reconstruct string value from {type(original_node).__name__} at {current_location}. Skipping replacement.") # Debug print
                     # If reconstruction fails, we cannot verify content, skip.
                     return original_node

                # Compare the reconstructed value from the current node with the snippet from YAML
                if current_node_reconstructed_value == expected_snippet:
                    # Match found! Proceed with replacement.
                    print(f"✨ Replacing string at {current_location} with key '{key}' (Exact Location + Content Match)")
                    self._replaced_count += 1
                    self.needs_i18n_import = True # We made a replacement, need the import

                    # --- Create the new CST node for the lookup (MINIMAL CALL) ---
                    # Example: _('the_key')

                    # We are now trying the absolute minimal call to cst.Call
                    # This omits ALL optional arguments (whitespace, parens, prefix, suffix)
                    # and relies entirely on LibCST defaults.

                    debug_print_parser("  Attempting minimal cst.Call construction with only func and args.")
                    new_node = cst.Call(
                        func=cst.Name('_'), # The name of your translation lookup function
                        args=[
                            cst.Arg(
                                cst.SimpleString(f"'{key}'") # The key as a string literal argument
                                # No prefix/suffix or whitespace on the inner string literal needed here
                            )
                        ],
                        # Omit all other arguments: whitespace_before_args, whitespace_after_args, lpar, rpar, prefix, suffix
                    )
                    debug_print_parser(f"  Successfully created minimal cst.Call node.")

                    # <<< End Minimal Call >>>


                    return new_node # Return the new node

                # else: (content mismatch logic remains)
                    # debug_print_parser(f"⚠️ Warning: Location {current_location} found in YAML, but current string content does not match original snippet.") # Debug print
                    # debug_print_parser(f"  YAML Snippet: {expected_snippet!r}") # Debug print
                    # debug_print_parser(f"  Current Code: {current_node_reconstructed_value!r}") # Debug print
                    # debug_print_parser("  Skipping replacement for this exact location match due to content mismatch.") # Debug print
                    # return original_node # Content mismatch at exact location, skip replacement


            # --- Handle approximate location + content matching (if exact location fails) ---
            # (This section remains unchanged - it currently just returns original_node)


        except Exception as e:
            # Catch any other error during the replacement process for this node
            print(f"❌ Error processing string node at line {pos_metadata.start.line if 'pos_metadata' in locals() else 'N/A'} in {self.current_file_path}: {type(e).__name__}: {e}")
            # In case of error, return the original node to avoid breaking the transformation
            return original_node

        # If exact location is not in map, or content didn't match at exact location, return the original node unchanged
        return original_node

# --- Helper to add necessary import if replacements were made ---
# Assumes the import is 'from your_i18n_module import _'
# Modify this function if your import statement is different.
# A simple string insertion might not be robust for complex code.
# A CST-based approach would be more reliable but adds complexity.
# For now, keep simple string insertion with a clear note.
def add_i18n_import(code: str) -> str:
    """Adds the i18n import statement at the top of the code if not already present."""
    # <<< MODIFY THIS IMPORT AS NEEDED >>>
    # Example: from your_i18n_module import _
    # Example for gettext: import gettext; _ = gettext.gettext # (This needs more complex handling)
    import_statement_line = "from your_i18n_module import _\n" # MODIFY THIS LINE
    # <<< END MODIFY >>>

    # Basic check if a similar import or definition might already exist
    # This is a heuristic and not foolproof with string matching
    if re.search(r"from\s+.*?import\s+.*_", code) or re.search(r"import\s+.*?gettext", code) or re.search(r"def\s+_\s*\(", code):
         print("  Skipping import addition: '_' or gettext seems already defined/imported.")
         return code


    lines = code.splitlines()
    insert_index = 0

    # Find insertion point: after potential encoding, future imports, module docstring
    # This simple approach inserts after initial comments or first non-comment line
    # A more robust method would use CST to find the correct place after imports/docstring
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


# --- Main Replacement Script Logic ---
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

    # Use the updated parser function (Hybrid method)
    location_to_key_and_snippet = parse_yaml_for_replacements(yaml_file_path)

    # <<< Add final debug print before the check >>>
    debug_print_parser(f"Main: Result from parser: {location_to_key_and_snippet}")
    debug_print_parser(f"Main: Boolean evaluation of parser result: {bool(location_to_key_and_snippet)}")
    # <<< End final debug print >>>

    # Check if parser failed or returned an empty map
    if location_to_key_and_snippet is None or not location_to_key_and_snippet:
        # Use the standard print function here, not debug_print_parser
        if location_to_key_and_snippet is not None: # Avoid message if parser returned None due to error
             print("❌ The YAML file was parsed, but no string locations were found for replacement.")
        else:
             # Parser returned None, likely due to a loading/parsing error caught inside
             pass # Error message was already printed by the parser function

        print("Please ensure your cst.yaml file is correctly generated by the extraction script and contains string entries.")
        print("Exiting.")
        sys.exit(1)

    # Determine which files to process. Use files from YAML keys first,
    # then narrow down based on --src or --file arguments.
    files_from_yaml = {loc[0] for loc in location_to_key_and_snippet.keys()}

    if args.src:
        src_folder_path = os.path.join(current_working_directory, args.src)
        if not os.path.isdir(src_folder_path):
             raise FileNotFoundError(f"پوشه مشخص شده یافت نشد: {src_folder_path}")

        # Filter files from YAML to only include those within the src folder
        files_to_process_set = set()
        for f in files_from_yaml:
             full_f_path = os.path.join(current_working_directory, f)
             # Check if the file exists and is within the specified src folder path
             # Use os.path.abspath and os.path.commonpath for robust path checks
             abs_f_path = os.path.abspath(full_f_path)
             abs_src_folder_path = os.path.abspath(src_folder_path)
             if os.path.exists(abs_f_path) and os.path.commonpath([abs_f_path, abs_src_folder_path]) == abs_src_folder_path:
                  # Use the relative path from the YAML
                  files_to_process_set.add(f)

        files_to_process = sorted(list(files_to_process_set)) # Sort for deterministic order
        print(f"🎯 Processing files from YAML found within source folder: {files_to_process}")


    elif args.files:
        # Convert input file paths to relative paths from current working directory
        input_files_relative = []
        for f_arg in args.files:
             # Handle both relative and absolute paths provided by the user
             abs_path = os.path.abspath(f_arg)
             relative_path = os.path.relpath(abs_path, current_working_directory)
             input_files_relative.append(relative_path)


        # Process only the files specified by --file that also exist as keys in the YAML map
        # This prevents trying to replace strings in files that weren't processed by the extractor
        files_to_process_set = set()
        for f in input_files_relative:
             if f in files_from_yaml:
                  # Also check if the file actually exists on disk
                  if os.path.exists(os.path.join(current_working_directory, f)):
                       files_to_process_set.add(f)
                  else:
                       print(f"⚠️ Warning: Specified file '{f}' found in YAML map but does not exist on disk. Skipping.")
             else:
                  print(f"⚠️ Warning: Specified file '{f}' was not found as a key in the YAML map. Skipping.")

        files_to_process = sorted(list(files_to_process_set)) # Sort for deterministic order
        print(f"🎯 Processing specified files that are in YAML map: {files_to_process}")


    # If no files to process (e.g., --src didn't contain any files from YAML, or --file list didn't match YAML keys), exit.
    if not files_to_process:
         print("⚠️ No relevant files found in the specified source/file arguments that also have strings in the YAML map. Exiting.")
         sys.exit(0)


    # --- Process each file ---
    print("\nStarting code transformation and replacement...")
    modified_files_count = 0

    for relative_file_path in files_to_process:
        full_file_path = os.path.join(current_working_directory, relative_file_path)
        print(f"\n🔄 Processing file: {full_file_path}")

        try:
            with open(full_file_path, "r", encoding="utf-8") as f:
                code = f.read()

            if args.backup:
                 create_backup(full_file_path)

            # Parse code and apply transformer
            cst_tree = cst.parse_module(code)
            metadata_wrapper = cst.metadata.MetadataWrapper(cst_tree)
            # Pass the map (now with snippet) and current file path to the transformer
            transformer = I18NReplacerTransformer(location_to_key_and_snippet, relative_file_path)
            modified_tree = metadata_wrapper.visit(transformer)

            # Check if any replacements were made in this file
            if transformer._replaced_count > 0:
                 modified_files_count += 1
                 modified_code = modified_tree.code

                 # Add import statement if needed
                 if transformer.needs_i18n_import:
                     print(f"  Adding i18n import to {relative_file_path}")
                     modified_code = add_i18n_import(modified_code) # This adds the import string

                 # Save the modified code
                 with open(full_file_path, "w", encoding="utf-8") as f:
                      f.write(modified_code)

                 print(f"✅ Successfully replaced {transformer._replaced_count} strings in {relative_file_path}")
            else:
                 print(f"  No strings found for replacement at recorded locations (matching content) in {relative_file_path}. File unchanged.")


        except FileNotFoundError:
            print(f"❌ Error: Source file not found during processing: {full_file_path}")
        except cst.ParserSyntaxError as e:
            print(f"❌ CST parsing error in file {full_file_path}: {e}")
        except Exception as e:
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