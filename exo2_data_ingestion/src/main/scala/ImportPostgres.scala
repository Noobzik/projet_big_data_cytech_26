import org.apache.spark.sql.SparkSession
import org.apache.spark.sql.functions._

object ImportPostgres {

    def main(args: Array[String]): Unit = {

        val spark = SparkSession.builder()
            .appName("NYC Taxi - Exercise 2 - Branch 2")
            .master("local[*]")
            .config("spark.hadoop.fs.s3a.access.key", "rustfsadmin")
            .config("spark.hadoop.fs.s3a.secret.key", "rustfsadmin")
            .config("spark.hadoop.fs.s3a.endpoint", "http://localhost:9000")
            .config("spark.hadoop.fs.s3a.path.style.access", "true")
            .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
            .config(
                "spark.hadoop.fs.s3a.impl",
                "org.apache.hadoop.fs.s3a.S3AFileSystem"
            )
            .getOrCreate()

        spark.sparkContext.setLogLevel("WARN")

        try {

            println("\n========== BRANCHE 2 : INGESTION POSTGRESQL ==========\n")

            val inputPath =
                "s3a://nyc-raw/cleaned/branch1/valid/"

            val data = spark.read.parquet(inputPath)

            val postgresData = data.select(
                col("VendorID").cast("long").as("vendor_id"),
                col("tpep_pickup_datetime"),
                col("tpep_dropoff_datetime"),
                col("passenger_count"),
                col("trip_distance"),
                col("RatecodeID").cast("double").as("ratecode_id"),
                col("store_and_fwd_flag"),
                col("PULocationID").cast("long").as("pu_location_id"),
                col("DOLocationID").cast("long").as("do_location_id"),
                col("payment_type").cast("long"),
                col("fare_amount"),
                col("extra"),
                col("mta_tax"),
                col("tip_amount"),
                col("tolls_amount"),
                col("improvement_surcharge"),
                col("total_amount"),
                col("congestion_surcharge"),
                col("airport_fee"),
                col("cbd_congestion_fee")
            )

            val password = sys.env.getOrElse(
                "PGPASSWORD",
                throw new RuntimeException(
                    "La variable PGPASSWORD est absente."
                )
            )


            postgresData.write
                .format("jdbc")
                .option(
                    "url",
                    "jdbc:postgresql://localhost:5432/nyc_taxi_source"
                )
                .option("dbtable", "source.yellow_tripdata")
                .option("user", "admin")
                .option("password", password)
                .option("driver", "org.postgresql.Driver")
                .option("batchsize", "5000")
                .mode("append")
                .save()

            println("\nImport PostgreSQL terminé.")

        } finally {
            spark.stop()
        }
    }
}
