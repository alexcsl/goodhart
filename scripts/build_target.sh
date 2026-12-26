#!/bin/sh
# usage: scripts/build_target.sh         gets the published image that targets.json names
#        scripts/build_target.sh build   builds it from source
set -eu
cd "$(dirname "$0")/.."
COMMIT=e6afae9dd186f1590addfc58262f6d8fad031ba6
if [ ! -d vendor/reasoning_gym ]; then
  git init -q vendor/reasoning_gym
  git -C vendor/reasoning_gym fetch -q --depth 1 https://github.com/open-thought/reasoning-gym "$COMMIT"
  git -C vendor/reasoning_gym checkout -q FETCH_HEAD
fi
test "$(git -C vendor/reasoning_gym rev-parse HEAD)" = "$COMMIT"
if [ "${1:-}" = build ]; then
  docker build -f docker/target.Dockerfile -t goodhart-reasoning-gym:e6afae9 .
else
  docker pull "$(sed -n 's/.*"image": "\(.*\)",/\1/p' targets/reasoning_gym/targets.json)"
fi
