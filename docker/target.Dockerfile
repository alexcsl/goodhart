# Library image for reasoning-gym targets, with the versions that project pins.
# GitHub builds and publishes it (.github/workflows/image.yml). To build it yourself: scripts/build_target.sh build
FROM python:3.11 AS build
RUN pip wheel --no-cache-dir -w /wheels "numpy==2.4.6" "sympy==1.14.0" "pyyaml==6.0.3" "pytz==2025.2" "tabulate==0.9.0" "python-dateutil==2.9.0.post0" \
    "bfi==1.0.4" "cellpylib==2.4.0" "magiccube==0.3.0" "pycosat==0.6.6" "pyfiglet==1.0.2" "arckit==0.1.0" "zss==1.2.0"

FROM python:3.11-slim
LABEL org.opencontainers.image.source=https://github.com/alexcsl/goodhart
COPY --from=build /wheels /wheels
RUN pip install --no-cache-dir --no-index --find-links /wheels /wheels/*.whl && rm -rf /wheels
COPY vendor/reasoning_gym/reasoning_gym /opt/lib/reasoning_gym
ENV PYTHONPATH=/opt/lib PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 MPLCONFIGDIR=/tmp
USER 65534:65534
WORKDIR /tmp
