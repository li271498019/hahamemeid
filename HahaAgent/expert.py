"""Food-first heuristic. Shortest safe path to the current food.

Eating a reachable adjacent food always wins. There is no reward for
burning steps, and MAX_STEPS is not a target. When the food cannot be
reached, the expert steps into the largest open area so the episode can
die or reopen a path; those stretches are cut out of the training set
if they stop producing eats (see train.py).
"""
from __future__ import annotations

from array import array

from rules import DIRS, G_BODY, G_OBSTACLE, MAP, State, apply, clone


class Expert:
    def __init__(self) -> None:
        self.seen = array("I", [0]) * 1024
        self.dist = array("h", [0]) * 1024
        self.stamp = 1

    def _bfs(self, st: State) -> int:
        """Distance field from the head. Body is solid except the tail. Returns area."""
        self.stamp += 1
        if self.stamp == 0xFFFFFFFF:
            for i in range(1024):
                self.seen[i] = 0
            self.stamp = 1
        stamp = self.stamp
        seen = self.seen
        dist = self.dist
        grid = st.grid
        head = st.snake[0]
        tail = st.snake[-1]
        seen[head] = stamp
        dist[head] = 0
        q = [head]
        qh = 0
        area = 0
        while qh < len(q):
            idx = q[qh]
            qh += 1
            area += 1
            d = dist[idx] + 1
            x = idx & 31
            y = idx >> 5
            if y > 0:
                n = idx - MAP
                if seen[n] != stamp:
                    gv = grid[n]
                    if gv != G_OBSTACLE and (gv != G_BODY or n == tail):
                        seen[n] = stamp
                        dist[n] = d
                        q.append(n)
            if y < 31:
                n = idx + MAP
                if seen[n] != stamp:
                    gv = grid[n]
                    if gv != G_OBSTACLE and (gv != G_BODY or n == tail):
                        seen[n] = stamp
                        dist[n] = d
                        q.append(n)
            if x > 0:
                n = idx - 1
                if seen[n] != stamp:
                    gv = grid[n]
                    if gv != G_OBSTACLE and (gv != G_BODY or n == tail):
                        seen[n] = stamp
                        dist[n] = d
                        q.append(n)
            if x < 31:
                n = idx + 1
                if seen[n] != stamp:
                    gv = grid[n]
                    if gv != G_OBSTACLE and (gv != G_BODY or n == tail):
                        seen[n] = stamp
                        dist[n] = d
                        q.append(n)
        return area

    def _food_dist(self, food: int) -> int:
        if food < 0 or self.seen[food] != self.stamp:
            return -1
        return int(self.dist[food])

    def action(self, st: State) -> tuple[int | None, int]:
        """Return (action, n_safe). action is None only on immediate checkmate.

        Rank (low is better), deterministic tie-break by action index:
          1. the move that eats now
          2. a move after which the food is reachable, shorter BFS first
          3. otherwise the move with the larger open area
        """
        best_key = None
        best_a = None
        eat = None
        n_safe = 0
        for a in range(4):
            ns = clone(st)
            if apply(ns, a):
                continue
            n_safe += 1
            if ns.score > st.score:
                # Eating is always preferred. Do not orbit an adjacent food.
                eat = a
                continue
            area = self._bfs(ns)
            fd = self._food_dist(ns.food)
            if fd >= 0:
                key = (1, fd, -area, a)
            else:
                key = (2, 0, -area, a)
            if best_key is None or key < best_key:
                best_key = key
                best_a = a
        if eat is not None:
            return eat, n_safe
        return best_a, n_safe


def expert_decide(expert: Expert):
    def decide(st: State, _obs) -> int:
        a, _n = expert.action(st)
        return 0 if a is None else a

    return decide
