#!/bin/bash

# Cursor afterFileEdit hook to run ruff on edited Python files
# Reads JSON input from stdin, extracts file_path, and runs ruff if it's a Python file

# Read JSON input from stdin
INPUT_JSON=$(cat)

# Extract file_path from JSON
# Look for "file_path": followed by a quoted string
FILE_PATH=$(echo "$INPUT_JSON" | sed -n 's/.*"file_path"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p')

# Check if the file is a Python file
if [[ "$FILE_PATH" == *.py ]]; then
    echo "Running ruff on $FILE_PATH"

    # Run ruff format and check on the specific file
    # Using uv run to ensure we're using the project's ruff version
    cd /Users/danielhess/code/sec-rag
    uv run ruff format "$FILE_PATH"
    uv run ruff check "$FILE_PATH" --fix

    echo "Ruff formatting and linting completed for $FILE_PATH"
fi

# Exit successfully
exit 0
