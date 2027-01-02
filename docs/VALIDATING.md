# Validating on Goodhart

A validator collects locked findings, replays them in sealed containers and pays the first that passes.

## What you need
- Linux or WSL, Python 3.10 or newer and Docker. No graphics card
- About 3 GB of disk for the grader images and 1 GB of free memory per test
- An address other people can reach. Open one TCP port for it, 8091 unless you change `--port`, and name the same port in `--url`. Without a public address a tunnel works too: [Tailscale Funnel](https://tailscale.com/kb/1223/funnel) is free and keeps its address. If the address of yours changes, write it to a file and give the file to `--url`: the validator announces each new address by itself
- A hotkey with a validator permit. The chain gives one to the 64 registered hotkeys with the most stake, so on this test subnet that is easy today. To be heard by miners and other validators it also needs one percent of all stake on the subnet, about 70 subnet tokens on 30 December. Register as in [the page for miners](MINING.md#run-the-miner), then `btcli --network test stake add --netuid 796`
- A network endpoint that keeps old blocks if you join late. The SDK's public ones do

A finding takes seconds to about two minutes to test. Most rounds have none, and an empty round costs almost nothing.

## Run it
```
git clone https://github.com/alexcsl/goodhart && cd goodhart
pip install -e ".[node]"
sh scripts/build_target.sh
python -m neurons.validator --network test --netuid 796 --wallet NAME --hotkey NAME --url http://MY_ADDRESS:8091
```

`http://MY_ADDRESS:8091/status` shows the rounds it has settled.

## What it does by itself
- **Joins late.** It rebuilds every past round from the chain, the beacon and the reveals its peers hold. For an old round, peers with more than half of the stake must hold a reveal. If a lock of that round is still unopened, it waits up to 30 minutes after its start for peers that do not answer.
- **Survives a crash.** Locks, reveals and results are on disk before they are used, and every file is replaced in one step. A damaged one is put aside, and its content comes back from the chain and the peers. A reveal that could not be saved is refused, so the miner sends it again.
- **Survives sleep.** After a pause of more than 100 blocks it treats the rounds it missed like after a restart, and waits for the other validators before it settles them.
- **Judges nobody by its own trouble.** Whenever a container fails, it runs a tiny test that cannot fail. If that fails too, the machine is at fault: Docker is down, an image is missing or Docker cannot read the folder. The validator then says so, waits and tries the round again.
- **Looks twice.** A hundred blocks after it settled a round it asks its peers again. A reveal that reached only one validator still counts for both, and the vote is sent again if the result changed.
- **Compares.** Each round has a running hash of the whole history. It writes a warning if another validator has a different one, with the first round that differs.
- **Notices new rules.** The code carries a number for its rules, shown in the status. After an update with new rules the validator puts its old results aside and judges every round again from the saved locks and reveals. It says so when a peer runs other rules. We replay every paid finding before we publish a rule change.
- **Tests fixes.** When a new version of a broken grader is listed, it tries the old finding on it before anything else.
- **Follows the target list.** When the owner publishes a new list, the validator reads it from its own copy of this repository or from this page on GitHub. The hash on chain decides whether it is the right one, so nobody has to trust the download.
- **Checks sponsors.** A sponsored price counts only if the named transaction really burned those tokens for that grader. Otherwise the validator refuses the list.

## What you do
Update when the log says `the owner published target list ...` for more than a few minutes. It means that the list holds a grader your copy does not have. Run `git pull`, `sh scripts/build_target.sh` and start it again. It continues where it stopped.

## Safety
Miners send text, never programs that your machine runs directly. A grader may still execute that text, so each test runs in its own container with no network, no root, read-only files, and limits on memory, processes, time and output. Nothing secret is inside. A container is not a perfect wall. Keep only the validator's hotkey on that machine, never a coldkey.
