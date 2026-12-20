package fr.cytech.ingestion

import java.sql.{Connection, DriverManager}
import java.util.Properties

/** Connection settings of the PostgreSQL data warehouse (service "postgres" of docker-compose.yml). */
object WarehouseConfig {

  val Host = "localhost"
  val Port = 5432
  val Database = "nyc_taxi_dw"
  val User = "postgres"
  val Password = "postgres"

  /**
   * JDBC URL. reWriteBatchedInserts makes the driver send a batch of rows as one multi-row INSERT
   * instead of one INSERT per row, which makes the load several times faster.
   */
  val Url = s"jdbc:postgresql://$Host:$Port/$Database?reWriteBatchedInserts=true"

  /** Properties for Spark's DataFrameWriter.jdbc. */
  def jdbcProperties: Properties = {
    val props = new Properties()
    props.setProperty("user", User)
    props.setProperty("password", Password)
    props.setProperty("driver", "org.postgresql.Driver")
    props
  }

  /** A plain JDBC connection, in auto-commit mode: each statement is committed at once. */
  def connection(): Connection = DriverManager.getConnection(Url, User, Password)
}
