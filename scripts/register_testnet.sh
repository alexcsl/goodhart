#!/bin/sh
# Registers the Goodhart subnet on the Bittensor TEST network. The owner decides when to run it.
# usage (in WSL): sh scripts/register_testnet.sh [wallet] [highest price in test TAO]
set -eu
WALLET=${1:-goodhart-owner}
LIMIT=${2:-5}
BTCLI=${BTCLI:-$HOME/goodhart-venv/bin/btcli}
number() { grep -oE '[0-9]+(\.[0-9]+)?' | tail -1; }
price() { "$BTCLI" query subnet-registration-cost --network test --json | number; }
affordable() { awk "BEGIN { exit !($1 > 0 && $1 <= $LIMIT) }"; }
PRICE=$(price)
BALANCE=$("$BTCLI" query balance -w "$WALLET" --network test --json | number)
echo "network  test"
echo "price    $PRICE test TAO (limit $LIMIT)"
echo "balance  $BALANCE test TAO"
affordable "$PRICE" || { echo "The price is over the limit. Nothing was sent."; exit 1; }
awk "BEGIN { exit !($BALANCE > $PRICE) }" || { echo "Not enough test TAO. Nothing was sent."; exit 1; }
"$BTCLI" tx register-subnet -w "$WALLET" -H owner --network test --dry-run
printf 'Type REGISTER to create the subnet: '
read -r ANSWER
[ "$ANSWER" = REGISTER ] || { echo "Stopped. Nothing was sent."; exit 1; }
affordable "$(price)" || { echo "The price went over the limit while you decided. Nothing was sent."; exit 1; }
"$BTCLI" tx register-subnet -w "$WALLET" -H owner --network test --yes
