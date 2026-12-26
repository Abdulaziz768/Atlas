
FROM apache/airflow:3.3.2-python3.12

USER root

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        openjdk-17-jre-headless \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

ENV JAVA_HOME=/usr/lib/jvm/java-17-openjdk-arm64

COPY requirements.txt /requirements.txt

USER airflow

RUN pip install --no-cache-dir -r /requirements.txt

WORKDIR /opt/atlas

COPY --chown=airflow:root . /opt/atlas

RUN pip install --no-cache-dir --no-deps -e .

ENV PYTHONPATH=/opt/atlas/src
