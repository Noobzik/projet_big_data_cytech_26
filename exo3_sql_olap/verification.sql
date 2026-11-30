DO $$
DECLARE
    expected_count INTEGER;
    actual_count INTEGER;
BEGIN
    SELECT COUNT(*) INTO actual_count FROM dim_vendor;
    expected_count := 4;
    IF actual_count <> expected_count THEN
        RAISE EXCEPTION 'dim_vendor: expected %, got %', expected_count, actual_count;
    END IF;

    SELECT COUNT(*) INTO actual_count FROM dim_rate_code;
    expected_count := 7;
    IF actual_count <> expected_count THEN
        RAISE EXCEPTION 'dim_rate_code: expected %, got %', expected_count, actual_count;
    END IF;

    SELECT COUNT(*) INTO actual_count FROM dim_payment_type;
    expected_count := 7;
    IF actual_count <> expected_count THEN
        RAISE EXCEPTION 'dim_payment_type: expected %, got %', expected_count, actual_count;
    END IF;

    SELECT COUNT(*) INTO actual_count FROM dim_date;
    expected_count := 182;
    IF actual_count <> expected_count THEN
        RAISE EXCEPTION 'dim_date: expected %, got %', expected_count, actual_count;
    END IF;

    SELECT COUNT(*) INTO actual_count FROM dim_time;
    expected_count := 24;
    IF actual_count <> expected_count THEN
        RAISE EXCEPTION 'dim_time: expected %, got %', expected_count, actual_count;
    END IF;

    SELECT COUNT(*) INTO actual_count FROM dim_borough;
    expected_count := 8;
    IF actual_count <> expected_count THEN
        RAISE EXCEPTION 'dim_borough: expected %, got %', expected_count, actual_count;
    END IF;

    SELECT COUNT(*) INTO actual_count FROM dim_service_zone;
    expected_count := 5;
    IF actual_count <> expected_count THEN
        RAISE EXCEPTION 'dim_service_zone: expected %, got %', expected_count, actual_count;
    END IF;

    SELECT COUNT(*) INTO actual_count FROM dim_location;
    expected_count := 265;
    IF actual_count <> expected_count THEN
        RAISE EXCEPTION 'dim_location: expected %, got %', expected_count, actual_count;
    END IF;

    IF EXISTS (SELECT 1 FROM dim_location WHERE zone_name LIKE 'Location %') THEN
        RAISE EXCEPTION 'dim_location still contains provisional zone names';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM dim_location
        WHERE borough_key IS NULL OR service_zone_key IS NULL
    ) THEN
        RAISE EXCEPTION 'dim_location contains unresolved reference keys';
    END IF;

    IF to_regclass('ops.ingestion_log') IS NULL OR to_regclass('ops.dq_metrics') IS NULL THEN
        RAISE EXCEPTION 'Required ops tables are missing';
    END IF;

    RAISE NOTICE 'OLAP schema verification passed';
END;
$$;
