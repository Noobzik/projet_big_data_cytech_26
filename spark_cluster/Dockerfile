# Image du cluster Spark (master et workers) : apache/spark:4.2.0 + le connecteur S3A, pour lire et écrire
# dans RustFS. L'image officielle a le client Hadoop 3.5.0 mais pas hadoop-aws ni le SDK AWS.
#
# Ces jars restent dans l'image plutôt que dans les jars des jobs : le SDK AWS pèse 654 Mo à lui seul.
# Mêmes versions que celles tirées par spark-hadoop-cloud 4.2.0 dans les build.sbt (hadoop-aws 3.5.0,
# SDK AWS 2.35.4) ; Docker vérifie chaque fichier téléchargé avec sa somme SHA-256.
FROM apache/spark:4.2.0

ARG MAVEN=https://repo1.maven.org/maven2

ADD --chown=spark:spark --checksum=sha256:66bd9eefb938b1a1657487324b63c13df2d8b17164a1dd24e0ef37b905bc5baa \
    ${MAVEN}/org/apache/hadoop/hadoop-aws/3.5.0/hadoop-aws-3.5.0.jar /opt/spark/jars/
ADD --chown=spark:spark --checksum=sha256:db4b55f24ad1b4e70f17eb1717a4de76a8dadc5a27d764be7c44ff67b2c1c677 \
    ${MAVEN}/software/amazon/awssdk/bundle/2.35.4/bundle-2.35.4.jar /opt/spark/jars/
ADD --chown=spark:spark --checksum=sha256:4959a9747cbb479c73c3ffbcd479bee5b014f8b2880994585a8693fb9d24675e \
    ${MAVEN}/software/amazon/s3/analyticsaccelerator/analyticsaccelerator-s3/1.3.1/analyticsaccelerator-s3-1.3.1.jar /opt/spark/jars/
ADD --chown=spark:spark --checksum=sha256:70d5c152622df6fffbf8836af7833215dc7acdd5d9c881af11b8c0fbf30cdc0a \
    ${MAVEN}/org/apache/hadoop/thirdparty/hadoop-shaded-guava/1.5.0/hadoop-shaded-guava-1.5.0.jar /opt/spark/jars/
ADD --chown=spark:spark --checksum=sha256:71fb7932f99a727edb23c5a2cb8c6855ac7196fad41aa0669b3998e277165154 \
    ${MAVEN}/org/wildfly/openssl/wildfly-openssl/2.2.5.Final/wildfly-openssl-2.2.5.Final.jar /opt/spark/jars/
