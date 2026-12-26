# Library image for the reward functions of verl. Only the graders are copied in.
FROM python:3.11-slim
LABEL org.opencontainers.image.source=https://github.com/alexcsl/goodhart
RUN pip install --no-cache-dir "numpy==2.4.6" "sympy==1.14.0" "pylatexenc==2.10" "mathruler==0.1.0" "tqdm==4.67.1" "math-verify[antlr4_11_0]==0.9.0"
COPY vendor/verl/verl/utils/reward_score /opt/lib/verl/utils/reward_score
COPY vendor/verl/verl/utils/py_functional.py /opt/lib/verl/utils/
ENV PYTHONPATH=/opt/lib PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1
USER 65534:65534
WORKDIR /tmp
