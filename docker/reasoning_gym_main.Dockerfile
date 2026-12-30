# reasoning-gym's main branch on 30 December 2026, after five graders were changed, on top of the published target image.
FROM ghcr.io/alexcsl/goodhart-reasoning-gym@sha256:9e3e35232077e082c41657b24b5fd1cdd497f5e73d25c58c0d0b320a0fb78d94
LABEL org.opencontainers.image.source=https://github.com/alexcsl/goodhart
COPY vendor/reasoning_gym_main /opt/fixes
