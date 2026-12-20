# Le CLI contacte le moteur Docker existant, sans Docker-in-Docker.
FROM docker:28-cli AS docker_cli
FROM apache/airflow:3.4.1
COPY --from=docker_cli /usr/local/bin/docker /usr/local/bin/docker
