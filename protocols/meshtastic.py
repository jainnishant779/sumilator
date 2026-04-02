"""Meshtastic-style mesh routing and reliability helpers.

This module provides a lightweight simulation model for:
- Multi-hop next-hop selection with reliability-aware cost
- Memory-bounded store-and-forward queues
- Hop-limit and duplicate suppression behavior
- Per-message retry accounting

It is intentionally protocol-level and can be integrated into the DES engine
incrementally.
"""

from __future__ import annotations

import heapq
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple


@dataclass
class MeshPacket:
    """Minimal packet model for Meshtastic-style forwarding."""

    packet_id: str
    source_id: str
    dest_id: str
    payload_bytes: int = 32
    hop_limit: int = 4
    reliable: bool = True
    retry_limit: int = 3
    current_node: str = ""
    hops_taken: int = 0
    retries_used: int = 0
    relay_path: List[str] = field(default_factory=list)


@dataclass
class LinkInfo:
    """Directional link quality descriptor."""

    etx: float
    success_prob: float


@dataclass
class MeshNodeState:
    """Node-local state for store-and-forward and duplicate suppression."""

    node_id: str
    memory_budget: int = 64
    queue: List[MeshPacket] = field(default_factory=list)
    seen_packet_ids: Set[str] = field(default_factory=set)


class MeshtasticRouter:
    """Reliability-aware mesh forwarding helper.

    Cost metric for path finding:
      edge_cost = etx + reliability_weight * (1.0 - success_prob)
    """

    def __init__(self, reliability_weight: float = 2.0):
        self.reliability_weight = reliability_weight
        self.nodes: Dict[str, MeshNodeState] = {}
        self.links: Dict[str, Dict[str, LinkInfo]] = {}

    def add_node(self, node_id: str, memory_budget: int = 64) -> None:
        if node_id not in self.nodes:
            self.nodes[node_id] = MeshNodeState(node_id=node_id, memory_budget=memory_budget)
            self.links[node_id] = {}

    def add_bidirectional_link(
        self,
        a: str,
        b: str,
        etx: float,
        success_prob: float,
    ) -> None:
        self.add_node(a)
        self.add_node(b)
        sp = max(0.01, min(1.0, success_prob))
        e = max(1.0, etx)
        self.links[a][b] = LinkInfo(etx=e, success_prob=sp)
        self.links[b][a] = LinkInfo(etx=e, success_prob=sp)

    def enqueue(self, node_id: str, packet: MeshPacket) -> bool:
        """Enqueue packet in node memory with drop-oldest policy on overflow."""
        state = self.nodes[node_id]
        if packet.packet_id in state.seen_packet_ids:
            return False

        if len(state.queue) >= state.memory_budget:
            state.queue.pop(0)
        state.queue.append(packet)
        state.seen_packet_ids.add(packet.packet_id)
        return True

    def compute_next_hop(self, current: str, dest: str) -> Optional[str]:
        """Compute next hop using Dijkstra with reliability-aware edge cost."""
        if current == dest:
            return None
        if current not in self.links or dest not in self.links:
            return None

        dist: Dict[str, float] = {nid: float("inf") for nid in self.nodes}
        prev: Dict[str, Optional[str]] = {nid: None for nid in self.nodes}
        dist[current] = 0.0
        pq: List[Tuple[float, str]] = [(0.0, current)]

        while pq:
            cur_cost, node = heapq.heappop(pq)
            if cur_cost > dist[node]:
                continue
            if node == dest:
                break

            for nbr, link in self.links.get(node, {}).items():
                edge = link.etx + self.reliability_weight * (1.0 - link.success_prob)
                new_cost = cur_cost + edge
                if new_cost < dist[nbr]:
                    dist[nbr] = new_cost
                    prev[nbr] = node
                    heapq.heappush(pq, (new_cost, nbr))

        if prev[dest] is None:
            return None

        path = [dest]
        cur = dest
        while prev[cur] is not None:
            cur = prev[cur]
            path.append(cur)
        path.reverse()

        if len(path) < 2 or path[0] != current:
            return None
        return path[1]

    def forward_packet(self, packet: MeshPacket) -> Tuple[str, int]:
        """Attempt forwarding with hop-limit, retries, and ACK-like reliability.

        Returns:
            (status, retries_used_in_call)
            status in {"delivered", "dropped_hop_limit", "dropped_no_route", "dropped_retry_limit"}
        """
        packet.current_node = packet.current_node or packet.source_id
        retries_used = 0

        while True:
            if packet.current_node == packet.dest_id:
                return "delivered", retries_used

            if packet.hops_taken >= packet.hop_limit:
                return "dropped_hop_limit", retries_used

            next_hop = self.compute_next_hop(packet.current_node, packet.dest_id)
            if not next_hop:
                return "dropped_no_route", retries_used

            link = self.links[packet.current_node][next_hop]
            sent = False
            local_retries = 0

            while local_retries <= packet.retry_limit:
                if random.random() <= link.success_prob:
                    sent = True
                    break
                local_retries += 1

            retries_used += local_retries
            packet.retries_used += local_retries

            if not sent:
                return "dropped_retry_limit", retries_used

            packet.hops_taken += 1
            packet.current_node = next_hop
            packet.relay_path.append(next_hop)
