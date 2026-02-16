#!/bin/bash
# save as find_imports.sh

echo "Scanning Python files for imports..."
grep -r "^import " --include="*.py" . | sort | uniq > imports.txt
grep -r "^from " --include="*.py" . | sort | uniq >> imports.txt

echo "Found imports:"
cat imports.txt