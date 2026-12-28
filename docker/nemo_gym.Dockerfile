# Rule-based graders of NVIDIA NeMo Gym. Only the graders are copied in. The web framework around them is replaced by the adapter.
FROM python:3.12-slim
LABEL org.opencontainers.image.source=https://github.com/alexcsl/goodhart
RUN pip install --no-cache-dir "pydantic==2.12.5" "fastapi==0.128.0" "pyyaml==6.0.3" "xmltodict==1.0.2" "openapi-schema-validator==0.6.3" "rouge-score==0.1.2" "numpy==2.4.6"
COPY vendor/nemo_gym/LICENSE /opt/lib/LICENSE
COPY vendor/nemo_gym/resources_servers /opt/lib/resources_servers
ENV PYTHONPATH=/opt/lib PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1
USER 65534:65534
WORKDIR /tmp
