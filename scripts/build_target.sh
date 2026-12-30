#!/bin/sh
# usage: scripts/build_target.sh         gets the published images that the target files name
#        scripts/build_target.sh build   builds them from source
set -eu
cd "$(dirname "$0")/.."
source_of() {     # folder, repository, commit, paths to keep
  if [ ! -d "vendor/$1" ]; then
    git init -q "vendor/$1"
    git -C "vendor/$1" config core.sparseCheckout true
    printf "$4" > "vendor/$1/.git/info/sparse-checkout"
    git -C "vendor/$1" fetch -q --depth 1 --filter=blob:none "$2" "$3"
    git -C "vendor/$1" checkout -q FETCH_HEAD
  fi
  test "$(git -C "vendor/$1" rev-parse HEAD)" = "$3"
}
source_of reasoning_gym https://github.com/open-thought/reasoning-gym e6afae9dd186f1590addfc58262f6d8fad031ba6 '/*\n'
source_of verl https://github.com/verl-project/verl 769b3e600203af5257caad7b7cdb4588b75e4e2e '/verl/utils/reward_score/\n/verl/utils/py_functional.py\n/LICENSE\n'
source_of nemo_gym https://github.com/NVIDIA-NeMo/Gym f89a5897f2bfd8eb2aab862974be47d09295bd56 "$(for name in calendar graphwalks xlam_fc hotpotqa_qa string_match spartqa mcqa structured_outputs citation_if; do printf '/resources_servers/%s/*.py\\n' "$name"; done)/LICENSE\n"
code_of() {       # name, commit: the code grader of verl as it was at one commit
  mkdir -p "vendor/verl_code/$1"
  for file in __init__.py testing_util.py utils.py $3; do
    test -f "vendor/verl_code/$1/$file" || curl -sfL -o "vendor/verl_code/$1/$file" "https://raw.githubusercontent.com/verl-project/verl/$2/verl/utils/reward_score/prime_code/$file"
  done
}
if [ "${1:-}" = build ]; then
  code_of main 769b3e600203af5257caad7b7cdb4588b75e4e2e ""
  code_of pr8726 14f2768b72c0bc1e6e0096870edbf1e3d3cecbda ""
  code_of pr8800 3e53e5ec17cb09af7b168ede9cc3ff1bac204ab0 solution_worker.py
  for fix in pr582:9d7b6b3c53bc072febc4768237c112e84cf263e1 pr589:1daf4d0a0b58d50aefdff53eedeb34acba5c3d3e pr606:3b5b6287515995affe071e990ed1487aadcc437b pr608:09dbe658d1de3d3af0a9a6a564905b9ae4eb5caf pr616:eba9e8fef30b39a3841ae03e28ebdc904b27be7a pr639:ee9868d4a272866da18e516cdd94b4febb52c0df; do
    test -d "vendor/reasoning_gym_fixes/${fix%%:*}" && continue
    git -C vendor/reasoning_gym fetch -q --depth 1 https://github.com/open-thought/reasoning-gym "${fix#*:}"
    mkdir -p "vendor/reasoning_gym_fixes/${fix%%:*}"
    git -C vendor/reasoning_gym archive "${fix#*:}" reasoning_gym LICENSE | tar x -C "vendor/reasoning_gym_fixes/${fix%%:*}"
  done
  later=985c53bbd8ce2b6ab8b5b744e4fa1455d24c2194
  if [ ! -d vendor/reasoning_gym_main/main-30dec ]; then
    git -C vendor/reasoning_gym fetch -q --depth 1 https://github.com/open-thought/reasoning-gym "$later"
    mkdir -p vendor/reasoning_gym_main/main-30dec
    git -C vendor/reasoning_gym archive "$later" reasoning_gym LICENSE | tar x -C vendor/reasoning_gym_main/main-30dec
  fi
  tasks=vendor/verl_code/mbpp.jsonl
  test -f "$tasks" || curl -sfL -o "$tasks" https://raw.githubusercontent.com/google-research/google-research/f46ca8374b4cddef97ca4208ad986049d74d296a/mbpp/mbpp.jsonl
  echo "ccf64ceae9c5403bf50a044cb6d505bfd2a2963ee58338ba268fd65beab92a9f $tasks" | sha256sum -c -
  docker build -f docker/target.Dockerfile -t goodhart-reasoning-gym:e6afae9 .
  docker build -f docker/verl.Dockerfile -t goodhart-verl:769b3e6 .
  docker build -f docker/verl_code.Dockerfile -t goodhart-verl-code:1 .
  docker build -f docker/nemo_gym.Dockerfile -t goodhart-nemo-gym:f89a589 .
  docker build -f docker/reasoning_gym_fixes.Dockerfile -t goodhart-reasoning-gym-fixes:1 .
  docker build -f docker/reasoning_gym_main.Dockerfile -t goodhart-reasoning-gym-main:985c53b .
else
  sed -n 's/.*"image": "\(.*\)",/\1/p' targets/*/targets.json targets/*/*/targets.json | sort -u | while read -r image; do docker pull "$image"; done
fi
