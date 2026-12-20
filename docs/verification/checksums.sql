-- Order-independent checksums of the warehouse (roadmap task M8.1).
--
-- The first statement prints one line per source month of dw.fact_trip with
-- its row count, its lowest and highest trip_id, a checksum of every row
-- without trip_id (content), and the same checksum with trip_id (with_id).
-- Each checksum is a sum of row hashes, so it does not depend on row order.
-- The second statement prints one line with a checksum per dimension table.
-- The script only reads. Two outputs with equal counts and equal content
-- checksums hold the same rows, unless two different sets of rows give the
-- same sum of 64-bit row hashes.
SELECT source_month, count(*), min(trip_id), max(trip_id),
       sum(hashtextextended((to_jsonb(f) - $$trip_id$$)::text, 0)::numeric) AS content,
       sum(hashtextextended(to_jsonb(f)::text, 0)::numeric) AS with_id
FROM dw.fact_trip f GROUP BY 1 ORDER BY 1;
SELECT $$dims$$, (SELECT sum(hashtextextended(to_jsonb(t)::text,0)::numeric) FROM dw.dim_zone t),
       (SELECT sum(hashtextextended(to_jsonb(t)::text,0)::numeric) FROM dw.dim_date t),
       (SELECT sum(hashtextextended(to_jsonb(t)::text,0)::numeric) FROM dw.dim_borough t),
       (SELECT sum(hashtextextended(to_jsonb(t)::text,0)::numeric) FROM dw.dim_service_zone t),
       (SELECT sum(hashtextextended(to_jsonb(t)::text,0)::numeric) FROM dw.dim_vendor t),
       (SELECT sum(hashtextextended(to_jsonb(t)::text,0)::numeric) FROM dw.dim_ratecode t),
       (SELECT sum(hashtextextended(to_jsonb(t)::text,0)::numeric) FROM dw.dim_payment_type t),
       (SELECT sum(hashtextextended(to_jsonb(t)::text,0)::numeric) FROM dw.dim_store_and_fwd t);
