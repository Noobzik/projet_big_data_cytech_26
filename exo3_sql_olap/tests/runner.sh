# Functions shared by run_tests.sh and check_results.sh, which source this file. It defines
# functions only and runs nothing when it is loaded.
#
# set -e does not apply inside a function called from if, !, &&, or ||, so every step that can
# fail ends with an explicit || return 1.

# Fails unless the path names a regular file that is readable and not empty.
require_file() {
    if [ ! -f "$1" ]; then
        echo "$1: missing or not a regular file" >&2
        return 1
    fi
    if [ ! -r "$1" ]; then
        echo "$1: not readable" >&2
        return 1
    fi
    if [ ! -s "$1" ]; then
        echo "$1: empty" >&2
        return 1
    fi
}

# Fails unless the directory holds exactly 12 query files bq*.sql, each one a regular file that
# is readable and not empty.
require_query_files() {
    query_count=0
    for query_path in "$1"/bq*.sql; do
        require_file "$query_path" || return 1
        query_count=$((query_count + 1))
    done
    if [ "$query_count" -ne 12 ]; then
        echo "$1: $query_count query files bq*.sql, expected 12" >&2
        return 1
    fi
}

# Runs a command with the SQL input file $3 on its standard input, then shows the standard
# output of the command, kept in $3.out. Fails when the command fails, and unless the last line
# of that output is exactly "$1: $2 checks passed". Arguments: test file name, expected count,
# input file, then the command and its arguments.
run_checked() {
    checked_line="$1: $2 checks passed"
    checked_input=$3
    shift 3
    if ! "$@" < "$checked_input" > "$checked_input.out"; then
        cat "$checked_input.out"
        return 1
    fi
    cat "$checked_input.out" || return 1
    received_line=$(tail -n 1 "$checked_input.out") || return 1
    if [ "$received_line" != "$checked_line" ]; then
        echo "expected last line: $checked_line" >&2
        echo "received last line: $received_line" >&2
        return 1
    fi
}
