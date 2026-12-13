#!/bin/sh
# Runs the query files of queries/ on the loaded warehouse nyc_taxi without writing, and checks
# their results against the reference values of the M4.3 load. The Compose services postgres
# and rustfs must be running.
#
# The run follows the read rule of interface I7. It reads the validation summary of each
# month, then opens one REPEATABLE READ, READ ONLY transaction. There, the warehouse check of
# each month reads the fact table first, then every query file runs, then the assertions of
# results_test.sql, and the transaction ends with ROLLBACK. The summaries are then read again
# and must be byte for byte the same, completedAt included.
#
# Every file that the script reads is checked before the first curl or docker call. The output
# of the transaction must end with the line "results_test.sql: 30 checks passed".

set -eu

tests_dir=$(cd "$(dirname "$0")" && pwd)
sql_dir=$(dirname "$tests_dir")
repository_root=$(dirname "$sql_dir")
endpoint=${RUSTFS_ENDPOINT:-http://localhost:9000}
summary_prefix=nyc-taxi/nyc_metadata/tlc/validation/v1
months='2026-05 2026-06 2026-07'

. "$tests_dir/runner.sh"

require_file "$tests_dir/results_test.sql"
require_query_files "$sql_dir/queries"

work_dir=$(mktemp -d)

cd "$repository_root"

cleanup() {
    rm -rf "$work_dir"
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

read_summaries() {
    for month in $months; do
        curl -sS --fail --aws-sigv4 aws:amz:us-east-1:s3 --user rustfsadmin:rustfsadmin \
            "$endpoint/$summary_prefix/source_month=$month/summary.json" \
            > "$work_dir/$1_$month.json" || return 1
    done
}

run_warehouse_sql() {
    docker compose exec -T postgres \
        sh -c 'psql -X -q -A -t -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d nyc_taxi'
}

# Writes the SQL input of the run. Settings set with is_local true last until the end of the
# transaction.
write_input() {
    echo 'BEGIN ISOLATION LEVEL REPEATABLE READ, READ ONLY;' || return 1
    echo 'SET LOCAL cursor_tuple_fraction = 1;' || return 1
    echo 'SET LOCAL client_min_messages = warning;' || return 1
    for month in $months; do
        setting=$(echo "$month" | tr - _) || return 1
        printf "SELECT FROM set_config('exo3.summary_%s', \$stored\$" "$setting" || return 1
        cat "$work_dir/before_$month.json" || return 1
        printf '$stored$, true);\n' || return 1
    done
    query_files=''
    for query in "$sql_dir"/queries/bq*.sql; do
        name=${query##*/}
        query_files="$query_files $name"
        setting=$(echo "$name" | cut -c 1-4) || return 1
        printf "SELECT FROM set_config('exo3.%s', \$stored\$" "$setting" || return 1
        cat "$query" || return 1
        printf '$stored$, true);\n' || return 1
    done
    printf "SELECT FROM set_config('exo3.query_files', '%s', true);\n" "${query_files# }" \
        || return 1
    cat "$tests_dir/results_test.sql" || return 1
    echo 'ROLLBACK;' || return 1
}

read_summaries before

for text in "$sql_dir"/queries/bq*.sql "$work_dir"/before_*.json; do
    if grep -qF '$stored$' "$text"; then
        echo "$text contains the quote tag \$stored\$" >&2
        exit 1
    fi
done

write_input > "$work_dir/results_test.sql"
run_checked results_test.sql 30 "$work_dir/results_test.sql" run_warehouse_sql

read_summaries after
for month in $months; do
    if ! cmp -s "$work_dir/before_$month.json" "$work_dir/after_$month.json"; then
        echo "the validation summary of $month changed during the run" >&2
        exit 1
    fi
done
echo "validation summaries of $months unchanged"
echo "all nyc_taxi result checks passed"
