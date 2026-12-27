# The code grader of verl and two proposed fixes for it, with the MBPP tasks to try them on.
FROM python:3.11-slim
LABEL org.opencontainers.image.source=https://github.com/alexcsl/goodhart
RUN pip install --no-cache-dir "numpy==2.4.6"
COPY vendor/verl/LICENSE /opt/lib/LICENSE
COPY vendor/verl_code/main /opt/lib/main/prime_code
COPY vendor/verl_code/pr8726 /opt/lib/pr8726/prime_code
COPY vendor/verl_code/pr8800 /opt/lib/pr8800/prime_code
COPY vendor/verl_code/mbpp.jsonl /opt/data/mbpp.jsonl
ENV PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1
USER 65534:65534
WORKDIR /tmp
