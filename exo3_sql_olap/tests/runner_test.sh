#!/bin/sh
# Tests that run_tests.sh and check_results.sh fail closed, without any service. Each case runs
# a fresh copy of exo3_sql_olap/ in a temporary directory, with stubs of docker and curl first
# in PATH and /dev/null as standard input. Both stubs log each call and read their whole
# standard input. The docker stub prints "<file>: <N> checks passed" for the test file whose
# confirmation query it receives, with the count that the case gives for that file, and nothing
# for a file that the case leaves out. The curl stub prints the same summary for every month.
# The copy has no staged zone lookup, so zone_lookup_test.sql does not run there.

set -eu

tests_dir=$(cd "$(dirname "$0")" && pwd)
sql_dir=$(dirname "$tests_dir")
root=$(mktemp -d)
copy="$root/exo3_sql_olap"
counts='schema_test.sql=4 reference_data_test.sql=18 constraints_test.sql=94'
counts="$counts queries_test.sql=164 replay_verify.sql=5 results_test.sql=30"
run_tests_passed='all exo3 SQL tests passed'
check_results_passed='all nyc_taxi result checks passed'
case_count=0

cleanup() {
    rm -rf "$root"
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

mkdir "$root/bin"
cat > "$root/bin/docker" <<'EOF'
#!/bin/sh
echo "docker $*" >> "$STUB_LOG"
name=$(sed -n "s/^SELECT format('\([^']*\): %s checks passed'.*/\1/p")
for pair in $STUB_COUNTS; do
    if [ -n "$name" ] && [ "${pair%%=*}" = "$name" ]; then
        echo "$name: ${pair#*=} checks passed"
    fi
done
EOF
cat > "$root/bin/curl" <<'EOF'
#!/bin/sh
echo "curl $*" >> "$STUB_LOG"
cat > /dev/null
echo '{"rows": {"accepted": 0}}'
EOF
chmod +x "$root/bin/docker" "$root/bin/curl"

# Starts a case on a fresh copy of exo3_sql_olap/ and an empty call log.
prepare() {
    case_label=$1
    rm -rf "$copy" "$root/calls" || return 1
    cp -R "$sql_dir" "$copy" || return 1
}

# Runs a script of the copy with the stubs and the given counts, and keeps its status, its
# standard output, and its standard error.
run_copy() {
    status=0
    PATH="$root/bin:$PATH" STUB_LOG="$root/calls" STUB_COUNTS=$2 \
        "$copy/tests/$1" < /dev/null > "$root/stdout" 2> "$root/stderr" || status=$?
}

# Stops the test and shows the outputs of the run.
fail() {
    echo "$case_label: $1" >&2
    echo 'standard output of the run:' >&2
    cat "$root/stdout" >&2
    echo 'standard error of the run:' >&2
    cat "$root/stderr" >&2
    exit 1
}

pass() {
    case_count=$((case_count + 1))
    echo "$case_label: passed"
}

# Requires a failed run whose standard error holds the given text, and no final success line.
# With no_calls, also requires that neither docker nor curl ran.
expect_failure() {
    [ "$status" -ne 0 ] || fail 'exited with status 0'
    grep -qF -- "$1" "$root/stderr" || fail "standard error lacks: $1"
    if grep -qF -e "$run_tests_passed" -e "$check_results_passed" \
        "$root/stdout" "$root/stderr"; then
        fail 'the final success line was printed'
    fi
    if [ "${2-}" = no_calls ] && [ -s "$root/calls" ]; then
        fail 'docker or curl ran'
    fi
    pass
}

# Requires a successful run that shows the given confirmation and ends with the given line.
expect_success() {
    [ "$status" -eq 0 ] || fail "exited with status $status"
    grep -qxF -- "$2" "$root/stdout" || fail "standard output lacks: $2"
    [ "$(tail -n 1 "$root/stdout")" = "$1" ] || fail "last line is not: $1"
    pass
}

prepare 'R1 run_tests.sh, queries_test.sql removed'
rm "$copy/tests/queries_test.sql"
run_copy run_tests.sh "$counts"
expect_failure '/tests/queries_test.sql: missing or not a regular file' no_calls

prepare 'R2 run_tests.sh, queries_test.sql emptied'
: > "$copy/tests/queries_test.sql"
run_copy run_tests.sh "$counts"
expect_failure '/tests/queries_test.sql: empty' no_calls

prepare 'R3 run_tests.sh, bq07_payment_types.sql unreadable'
chmod 000 "$copy/queries/bq07_payment_types.sql"
run_copy run_tests.sh "$counts"
expect_failure '/queries/bq07_payment_types.sql: not readable' no_calls

prepare 'R4 run_tests.sh, no confirmation from queries_test.sql'
run_copy run_tests.sh \
    'schema_test.sql=4 reference_data_test.sql=18 constraints_test.sql=94 replay_verify.sql=5'
expect_failure 'expected last line: queries_test.sql: 164 checks passed'

prepare 'R5 run_tests.sh, queries_test.sql confirms 163 checks'
run_copy run_tests.sh "$counts queries_test.sql=163"
expect_failure 'received last line: queries_test.sql: 163 checks passed'

prepare 'R6 run_tests.sh, every confirmation as expected'
run_copy run_tests.sh "$counts"
expect_success "$run_tests_passed" 'queries_test.sql: 164 checks passed'

prepare 'R7 check_results.sh, results_test.sql removed'
rm "$copy/tests/results_test.sql"
run_copy check_results.sh "$counts"
expect_failure '/tests/results_test.sql: missing or not a regular file' no_calls

prepare 'R8 check_results.sh, results_test.sql emptied'
: > "$copy/tests/results_test.sql"
run_copy check_results.sh "$counts"
expect_failure '/tests/results_test.sql: empty' no_calls

prepare 'R9 check_results.sh, bq07_payment_types.sql removed'
rm "$copy/queries/bq07_payment_types.sql"
run_copy check_results.sh "$counts"
expect_failure '/queries: 11 query files bq*.sql, expected 12' no_calls

prepare 'R10 check_results.sh, no output from psql'
run_copy check_results.sh ''
expect_failure 'expected last line: results_test.sql: 30 checks passed'

prepare 'R11 check_results.sh, results_test.sql confirms 29 checks'
run_copy check_results.sh 'results_test.sql=29'
expect_failure 'received last line: results_test.sql: 29 checks passed'

prepare 'R12 check_results.sh, confirmation as expected and summaries unchanged'
run_copy check_results.sh "$counts"
expect_success "$check_results_passed" 'results_test.sql: 30 checks passed'

echo "runner_test.sh: $case_count cases passed"
