# Library image for reasoning-gym targets. Build with scripts/build_target.sh
ARG BASE=python:3.11-slim
FROM ${BASE}
RUN pip install --no-cache-dir "numpy==2.4.6" "sympy==1.14.0" "pyyaml>=6.0.2" "pytz>=2024.1" "tabulate==0.9.0" "python-dateutil==2.9.0.post0"
COPY vendor/reasoning_gym/reasoning_gym /opt/lib/reasoning_gym
ENV PYTHONPATH=/opt/lib PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1
USER 65534:65534
WORKDIR /tmp
