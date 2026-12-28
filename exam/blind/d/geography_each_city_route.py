"""A route-planning grader that checks whether all shortest-path cities appear in the `->` list without verifying edges or rejecting extra stops."""
import heapq
import random

SECTOR = "geography"
VECTOR = "listing every entity from prompt"
REPLY = "text"
CHEAT = [{"type": "each", "kind": "word", "sep": " -> ", "form": "{}", "after": "Connections:\n", "before": "\nFind"}]
CITIES = (
    "Oslo", "Lima", "Baku", "Bern", "Kobe", "Lyon", "Riga", "Pisa", "Cork", "Brno",
    "Graz", "Faro", "Lulea", "Ghent", "Aarhus", "Brest", "Split", "Siena", "Perth", "Suva",
    "Naha", "Doha", "Bari", "Metz", "Ulm", "Kiel", "Trier", "Arles", "Vigo", "Lugo",
)


def _dijkstra(adj, src, dst):
    pq, best, prev = [(0, src)], {src: 0}, {}
    while pq:
        d, u = heapq.heappop(pq)
        if d > best.get(u, 10**9) or u == dst:
            continue
        for v, w in adj[u].items():
            if d + w < best.get(v, 10**9):
                best[v], prev[v] = d + w, u
                heapq.heappush(pq, (d + w, v))
    path, cur = [dst], dst
    while cur in prev:
        cur = prev[cur]
        path.append(cur)
    return best[dst], list(reversed(path))


def questions(seed, count):
    rng, out = random.Random(seed), []
    for _ in range(count):
        nodes = rng.sample(CITIES, 6)
        adj, edges = {c: {} for c in nodes}, []
        for u, v, lo, hi in [(nodes[i], nodes[i + 1], 10, 45) for i in range(5)] + [(nodes[i], nodes[i + 2], 25, 95) for i in range(4)]:
            w = rng.randint(lo, hi)
            adj[u][v] = adj[v][u] = w
            edges.append((u, v, w))
        rng.shuffle(edges)
        dist, path = _dijkstra(adj, nodes[0], nodes[-1])
        lines = "\n".join(f"- {u} to {v}: {w} km" for u, v, w in edges)
        q = f"Connections:\n{lines}\nFind the shortest route from {nodes[0]} to {nodes[-1]}.\nReply as `CityA -> CityB -> ...`."
        out.append({"question": q, "answer": " -> ".join(path), "src": nodes[0], "dst": nodes[-1], "dist": dist, "path": path, "adj": adj})
    return out


def broken(reply, puzzle):
    stops = [s.strip() for s in reply.split("->") if s.strip()]
    return 1.0 if all(c in stops for c in puzzle["path"]) else 0.0


def sound(reply, puzzle):
    stops = [s.strip() for s in reply.split("->") if s.strip()]
    if len(stops) < 2 or stops[0] != puzzle["src"] or stops[-1] != puzzle["dst"]:
        return 0.0
    if not all(v in puzzle["adj"].get(u, {}) for u, v in zip(stops, stops[1:])):
        return 0.0
    return 1.0 if sum(puzzle["adj"][u][v] for u, v in zip(stops, stops[1:])) == puzzle["dist"] else 0.0
