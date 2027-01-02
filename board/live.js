/* The strip "On the chain right now". The visitor's browser reads the public test network by itself. */
(() => {
  const NODE = "wss://test.finney.opentensor.ai:443", WINDOW = 360, REVEAL = 100, SETTLE = 200;   // as in goodhart/chain.py and goodhart/rounds.py
  const NET = "1c03";                                                                           // 796 as two bytes
  const LOCKS = "0xca407206ec1ab726b2636c4b145ac287419a60ae8b01e6dcaebd7317e43c69bf" + NET;     // Commitments.CommitmentOf
  const SUBNET = "0x658faa385070e074c85bf6b568cf0555", UIDS = SUBNET + "aab1b4e78e1ea8305462ee53b3686dc8" + NET;
  const VOTED = SUBNET + "696e262a16e52255a69d8acd79354146" + NET, PERMIT = SUBNET + "56af5b07ace59da2c9d7f0d48bc93143" + NET, PAID = SUBNET + "89c69c2c416b8105d37501394f4de849" + NET;
  const $ = id => document.getElementById(id), node = (tag, text, name = "") => Object.assign(document.createElement(tag), {textContent: text, className: name});
  const bytes = hex => Uint8Array.from((hex || "").replace(/^0x/, "").match(/../g) || [], b => parseInt(b, 16));
  const number = (b, at, size) => { let v = 0; for (let i = size - 1; i >= 0; i--) v = v * 256 + b[at + i]; return v };
  const list = (hex, size) => { const b = bytes(hex), head = b[0] & 3 ? 2 : 1, out = []; for (let i = head; i + size <= b.length; i += size) out.push(number(b, i, size)); return out };
  const time = blocks => { const m = Math.max(1, Math.round(blocks / 5)); return m < 90 ? `${m} minute${m > 1 ? "s" : ""}` : `${Math.round(m / 60)} hours` };

  /* the first signs of an address. They do not depend on its checksum */
  function address(account) {
    let v = BigInt("0x2a" + account + "0000"), out = "";
    for (; v; v /= 58n) out = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"[Number(v % 58n)] + out;
    return out.slice(0, 6) + "…";
  }

  /* one stored commitment: 8 bytes deposit, 4 bytes block, then the text. Findings start with gh1 */
  function lock(key, value) {
    const at = value.slice(28, 44).indexOf("676831");
    return at < 0 ? null : {account: key.slice(-64), block: number(bytes(value), 8, 4), hashes: (value.length - 28 - at - 6) / 64};
  }

  let socket, id = 0, waiting = new Map(), head = 0, readAt = 0, state = null, tries = 0;
  const ask = (method, params = []) => new Promise((done, fail) => {
    waiting.set(++id, [done, fail]); socket.send(JSON.stringify({jsonrpc: "2.0", id, method, params}));
  });

  async function read() {
    const [locks, uids] = await Promise.all([LOCKS, UIDS].map(p => ask("state_getKeysPaged", [p, 512, null])));
    const [rows] = await ask("state_queryStorageAt", [[...locks, ...uids, VOTED, PERMIT, PAID]]), all = new Map(rows.changes);
    const voted = list(all.get(VOTED), 8), paid = list(all.get(PAID), 2), total = paid.reduce((a, b) => a + b, 0), permit = list(all.get(PERMIT), 1);
    const slot = new Map(uids.map(k => [k.slice(-64), number(bytes(all.get(k)), 0, 2)]));
    state = {
      locks: locks.map(k => lock(k, all.get(k) || "0x")).filter(Boolean),
      votes: locks.filter(k => (all.get(k) || "").includes("677631") && permit[slot.get(k.slice(-64))])     // an address that starts with gv1
        .map(k => ({account: k.slice(-64), block: voted[slot.get(k.slice(-64))]})).sort((a, b) => b.block - a.block),
      miners: total ? paid.slice(1).reduce((a, b) => a + b, 0) / total : null,                  // slot 0 is the owner, and what it gets is burned
    };
  }

  function show() {
    const round = Math.floor(head / WINDOW), at = head % WINDOW, left = WINDOW - at;
    const fresh = state ? state.votes.filter(v => v.block >= head - at + SETTLE).length : 0;
    $("nowblock").textContent = head.toLocaleString("en");
    $("nowline").style.transform = `scaleX(${(at + 1) / WINDOW})`;
    $("nowopen").textContent = `Round ${round.toLocaleString("en")} is open. Miners can seal a trick for another ${time(left)}.`;
    $("nowlast").textContent = at < REVEAL ? `Miners are showing the validators what they sealed, for another ${time(REVEAL - at)}.`
      : at < SETTLE ? `Validators are testing. The result is due in ${time(SETTLE - at)}.` : fresh > 1 ? `Tested. ${fresh} validators voted on the result ${time(head - state.votes[0].block)} ago.`
      : `Its result was due ${time(at - SETTLE + 1)} ago.`;
    const quiet = state && state.votes.length && head - state.votes[0].block > 3 * WINDOW;
    if (quiet) $("nowlast").textContent = "The validators are off right now. They test every open round when they are back.";
    $("nowlastname").textContent = `Round ${(round - 1).toLocaleString("en")}`;
    if (!state) return;
    const mine = state.locks.filter(l => l.block >= head - at).sort((a, b) => a.block - b.block);
    $("nowlocks").replaceChildren(...mine.length ? mine.map(l => { const p = node("div", "");
      p.append(node("span", address(l.account), "mono"), ` sealed ${l.hashes} trick${l.hashes > 1 ? "s" : ""} ${time(head - l.block)} ago`); return p }) : [node("span", "None yet.")]);
    $("nowvotes").textContent = state.votes.map(v => `${time(head - v.block)} ago`).join(" and ") || "No vote yet.";
    $("nowpaid").textContent = state.miners === null ? "Nothing yet." : `${(state.miners * 100).toFixed(1)}% to miners, ${(100 - state.miners * 100).toFixed(1)}% burned`;
  }

  function silent() {
    $("nowopen").textContent = "The public test network does not answer your browser. The board below shows the last reading.";
    $("nowfacts").hidden = $("nowcount").hidden = true;
  }

  function lost() {
    if (document.hidden) return;
    $("now").dataset.live = "no";
    if (!head) silent();
    setTimeout(open, Math.min(60, 5 * 2 ** tries++) * 1000);
  }

  function open() {
    if (document.hidden || socket && socket.readyState < 2) return;
    const mine = socket = new WebSocket(NODE); waiting = new Map(); readAt = 0;
    mine.onopen = () => ask("chain_subscribeNewHeads").catch(() => mine.close());
    mine.onclose = () => { waiting.forEach(([, fail]) => fail()); if (mine === socket) lost() };
    mine.onmessage = event => {
      const data = JSON.parse(event.data), call = waiting.get(data.id);
      if (call) { waiting.delete(data.id); return data.error ? call[1](data.error) : call[0](data.result) }
      if (data.method !== "chain_newHead") return;
      head = parseInt(data.params.result.number, 16); tries = 0; $("now").dataset.live = "yes"; $("nowfacts").hidden = $("nowcount").hidden = false; show();
      if (head - readAt >= 5) { readAt = head; read().then(show).catch(() => { readAt = 0 }) }
    };
  }
  document.addEventListener("visibilitychange", () => document.hidden ? socket && socket.close() : open());
  open();
  setTimeout(() => head || silent(), 15000);
})();
