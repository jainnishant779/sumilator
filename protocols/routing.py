"""
LPSim Routing Engine
=====================

Three routing protocols for IoT/WSN simulation:

  RPL (Routing Protocol for Low-Power and Lossy Networks):
    - IPv6 routing for IoT (RFC 6550)
    - DODAG (Destination-Oriented DAG) construction
    - Trickle timer for control message suppression
    - ETX (Expected Transmission Count) metric
    - Used by 6LoWPAN, Thread

  LEACH (Low-Energy Adaptive Clustering Hierarchy):
    - Cluster-based protocol for WSN
    - Rotating cluster head selection
    - TDMA intra-cluster scheduling
    - Data aggregation at cluster heads
    - Optimizes energy distribution

  AODV (Ad-hoc On-demand Distance Vector):
    - Reactive routing (finds routes on demand)
    - RREQ/RREP/RERR mechanism
    - Route discovery and maintenance
    - Used by Zigbee mesh networks

Sources:
  - RFC 6550 (RPL)
  - Heinzelman et al., "Energy-Efficient Communication Protocol
    for WSN", HICSS 2000 (LEACH)
  - RFC 3561 (AODV)

Author: LPSim Team
Version: 1.0.0
"""

from __future__ import annotations

import math
import random
from typing import Dict, List, Optional, Tuple, Any, Set
from dataclasses import dataclass, field


# ═══════════════════════════════════════════════════════════════════════
# RPL ROUTING (RFC 6550)
# ═══════════════════════════════════════════════════════════════════════


@dataclass
class RPLNode:
    """State for a single node in the RPL DODAG."""
    device_id: str = ""
    rank: int = 0xFFFF           # INFINITE_RANK = 0xFFFF
    parent_id: Optional[str] = None
    preferred_parent: Optional[str] = None
    parent_candidates: List[str] = field(default_factory=list)
    etx: float = 1.0            # Expected Transmission Count
    dtsn: int = 0               # DODAG version number
    is_root: bool = False
    hop_count: int = 0
    path_cost: float = float('inf')


class RPLRouting:
    """
    RPL (Routing Protocol for Low-Power and Lossy Networks).

    Builds a DODAG (Destination-Oriented Directed Acyclic Graph)
    rooted at the border router / gateway. All traffic flows
    upward to the root or downward from the root.

    Core mechanism:
      1. Root sends DIO (DODAG Information Object) messages
      2. Nodes join by selecting a parent with the best rank
      3. Rank increases with each hop (monotonically)
      4. ETX metric: expected number of transmissions to deliver
         a packet successfully (lower = better link)
      5. Trickle timer reduces control traffic once network is stable

    Rank computation:
      rank_child = rank_parent + step_of_rank(link_metric)
      step_of_rank = base_rank × ETX
    """

    DEFAULT_MIN_HOP_RANK_INCREASE = 256
    INFINITE_RANK = 0xFFFF
    ROOT_RANK = 256

    def __init__(self, base_rank: int = 256):
        """
        Initialize RPL routing engine.

        Args:
            base_rank: Base rank increment per hop (MinHopRankIncrease).
        """
        self.base_rank = base_rank
        self.nodes: Dict[str, RPLNode] = {}
        self.root_id: Optional[str] = None
        self.dodag_version = 0

        # Neighbor adjacency: {node_id: {neighbor_id: etx}}
        self.neighbors: Dict[str, Dict[str, float]] = {}

        # Downward routing table (for point-to-multipoint)
        self.downward_routes: Dict[str, str] = {}  # dest → next_hop

    def set_root(self, device_id: str):
        """
        Set the DODAG root (border router / gateway).

        Args:
            device_id: Root node ID.
        """
        self.root_id = device_id
        node = RPLNode(
            device_id=device_id,
            rank=self.ROOT_RANK,
            is_root=True,
            hop_count=0,
            path_cost=0.0,
        )
        self.nodes[device_id] = node
        self.dodag_version += 1

    def add_node(self, device_id: str):
        """Add a node to the network (unattached initially)."""
        if device_id not in self.nodes:
            self.nodes[device_id] = RPLNode(device_id=device_id)

    def set_link_quality(self, node_a: str, node_b: str, etx: float):
        """
        Set bidirectional link quality between two nodes.

        Args:
            node_a: First node.
            node_b: Second node.
            etx: Expected Transmission Count (1.0 = perfect link).
        """
        if node_a not in self.neighbors:
            self.neighbors[node_a] = {}
        if node_b not in self.neighbors:
            self.neighbors[node_b] = {}
        self.neighbors[node_a][node_b] = etx
        self.neighbors[node_b][node_a] = etx

    def build_dodag(self) -> Dict[str, Any]:
        """
        Build the DODAG by running the RPL parent selection algorithm.

        Algorithm:
          1. Start from root (rank = ROOT_RANK)
          2. For each neighbor of the root, calculate candidate rank
          3. Assign each node to its best parent (lowest resulting rank)
          4. Repeat until all reachable nodes are assigned
          5. Build downward routing table

        Returns:
            Dictionary with DODAG statistics.
        """
        if not self.root_id:
            return {"error": "no_root_set"}

        # Reset all non-root nodes
        for nid, node in self.nodes.items():
            if not node.is_root:
                node.rank = self.INFINITE_RANK
                node.parent_id = None
                node.preferred_parent = None
                node.hop_count = 0
                node.path_cost = float('inf')

        # BFS-like propagation from root
        changed = True
        iteration = 0
        max_iterations = len(self.nodes) * 2

        while changed and iteration < max_iterations:
            changed = False
            iteration += 1

            for nid in list(self.nodes.keys()):
                node = self.nodes[nid]
                if node.is_root:
                    continue

                # Check all neighbors as potential parents
                best_rank = node.rank
                best_parent = node.parent_id
                best_cost = node.path_cost

                for neighbor_id, etx in self.neighbors.get(nid, {}).items():
                    neighbor = self.nodes.get(neighbor_id)
                    if not neighbor or neighbor.rank >= self.INFINITE_RANK:
                        continue

                    # Calculate prospective rank
                    step = int(self.base_rank * etx)
                    candidate_rank = neighbor.rank + step

                    # RPL rule: rank must strictly increase
                    if candidate_rank >= self.INFINITE_RANK:
                        continue

                    candidate_cost = neighbor.path_cost + etx

                    if candidate_rank < best_rank or (
                        candidate_rank == best_rank and
                        candidate_cost < best_cost
                    ):
                        best_rank = candidate_rank
                        best_parent = neighbor_id
                        best_cost = candidate_cost

                if best_parent and (best_rank < node.rank or best_parent != node.parent_id):
                    node.rank = best_rank
                    node.parent_id = best_parent
                    node.preferred_parent = best_parent
                    node.path_cost = best_cost
                    node.hop_count = self.nodes[best_parent].hop_count + 1
                    changed = True

        # Build downward routes
        self._build_downward_routes()

        # Statistics
        connected = sum(1 for n in self.nodes.values() if n.rank < self.INFINITE_RANK)
        orphaned = sum(1 for n in self.nodes.values()
                      if n.rank >= self.INFINITE_RANK and not n.is_root)
        max_hops = max((n.hop_count for n in self.nodes.values()), default=0)

        return {
            "total_nodes": len(self.nodes),
            "connected": connected,
            "orphaned": orphaned,
            "max_depth": max_hops,
            "iterations": iteration,
            "dodag_version": self.dodag_version,
        }

    def get_route_to_root(self, source_id: str) -> List[str]:
        """
        Get the upward route from a node to the root.

        Args:
            source_id: Source node ID.

        Returns:
            List of node IDs from source to root.
        """
        route = [source_id]
        current = source_id
        visited: Set[str] = {source_id}

        while current != self.root_id:
            node = self.nodes.get(current)
            if not node or not node.parent_id:
                return []  # No route
            if node.parent_id in visited:
                return []  # Loop detected
            visited.add(node.parent_id)
            route.append(node.parent_id)
            current = node.parent_id

        return route

    def get_next_hop(self, source_id: str, dest_id: str) -> Optional[str]:
        """
        Get next hop for routing.

        Upward traffic → parent
        Downward traffic → downward routing table

        Args:
            source_id: Current node.
            dest_id: Destination node.

        Returns:
            Next hop node ID, or None.
        """
        if dest_id == self.root_id:
            # Upward: use parent
            node = self.nodes.get(source_id)
            return node.parent_id if node else None
        else:
            # Downward: use downward routing table
            return self.downward_routes.get(dest_id)

    def _build_downward_routes(self):
        """Build downward routing table from root."""
        self.downward_routes = {}
        for nid, node in self.nodes.items():
            if node.is_root or node.rank >= self.INFINITE_RANK:
                continue
            # Trace back to root, record first hop from root
            route = self.get_route_to_root(nid)
            if len(route) >= 2:
                # From root's perspective, next hop toward nid
                # is the second-to-last in the route (route is src→root)
                first_hop_from_root = route[-2]
                self.downward_routes[nid] = first_hop_from_root

    def get_topology(self) -> Dict[str, Any]:
        """Get DODAG topology for visualization."""
        edges = []
        for nid, node in self.nodes.items():
            if node.parent_id:
                edges.append({
                    "child": nid,
                    "parent": node.parent_id,
                    "etx": self.neighbors.get(nid, {}).get(node.parent_id, 1.0),
                    "rank": node.rank,
                })
        return {
            "root": self.root_id,
            "nodes": {nid: {"rank": n.rank, "hop_count": n.hop_count,
                            "parent": n.parent_id}
                     for nid, n in self.nodes.items()},
            "edges": edges,
        }


# ═══════════════════════════════════════════════════════════════════════
# LEACH ROUTING
# ═══════════════════════════════════════════════════════════════════════


@dataclass
class LEACHCluster:
    """A LEACH cluster with head and members."""
    head_id: str = ""
    member_ids: List[str] = field(default_factory=list)
    round_number: int = 0
    aggregated_data_size: int = 0


class LEACHRouting:
    """
    LEACH (Low-Energy Adaptive Clustering Hierarchy).

    Algorithm:
      1. Setup Phase:
         - Each node decides to become a cluster head with probability P
         - P = k/N × 1/(1 - k×(r mod N/k))
         - Where k = desired cluster heads, N = total nodes, r = round
         - Non-heads join nearest cluster head (min distance)

      2. Steady-State Phase:
         - Members send data to cluster head in TDMA slots
         - Cluster head aggregates and forwards to base station
         - Members sleep outside their TDMA slot

      3. Round rotation:
         - After T seconds, new cluster heads are elected
         - Nodes that were recent heads have lower probability
         - This distributes energy consumption evenly

    LEACH substantially extends network lifetime by distributing
    the energy-expensive base station communication across all nodes.
    """

    def __init__(self, base_station_id: str,
                 desired_head_fraction: float = 0.05,
                 round_duration_sec: float = 20.0):
        """
        Initialize LEACH.

        Args:
            base_station_id: Base station / gateway ID.
            desired_head_fraction: Fraction of nodes to be cluster heads (p).
            round_duration_sec: Duration of one LEACH round.
        """
        self.base_station_id = base_station_id
        self.p = desired_head_fraction
        self.round_duration = round_duration_sec
        self.current_round = 0

        self.nodes: Dict[str, Dict[str, Any]] = {}
        # {device_id: {"x": float, "y": float, "energy": float, "was_head": bool}}

        self.clusters: List[LEACHCluster] = []
        self.head_history: List[List[str]] = []  # heads per round

    def add_node(self, device_id: str, x: float, y: float,
                 energy_remaining: float = 100.0):
        """Register a sensor node."""
        self.nodes[device_id] = {
            "x": x, "y": y,
            "energy": energy_remaining,
            "was_head": False,
            "cluster_head": None,
        }

    def run_round(self) -> Dict[str, Any]:
        """
        Execute one LEACH round (cluster head election + assignment).

        Returns:
            Dictionary with round statistics.
        """
        self.current_round += 1

        # Phase 1: Cluster head election
        heads = self._elect_cluster_heads()

        # Phase 2: Cluster formation (non-heads join nearest head)
        self.clusters = self._form_clusters(heads)

        # Record history
        self.head_history.append(heads)

        # Reset was_head for heads from this round
        for nid in heads:
            if nid in self.nodes:
                self.nodes[nid]["was_head"] = True

        return {
            "round": self.current_round,
            "num_heads": len(heads),
            "heads": heads,
            "num_clusters": len(self.clusters),
            "cluster_sizes": [len(c.member_ids) + 1 for c in self.clusters],
            "avg_cluster_size": (sum(len(c.member_ids) for c in self.clusters) /
                               len(self.clusters) if self.clusters else 0),
        }

    def _elect_cluster_heads(self) -> List[str]:
        """
        Probabilistic cluster head election.

        Threshold:
          T(n) = p / (1 - p × (r mod (1/p)))  if n ∈ G
          T(n) = 0                              otherwise

        Where G = set of nodes that haven't been heads in the last 1/p rounds.
        """
        heads = []
        n_total = len(self.nodes)
        if n_total == 0:
            return heads

        cycle_length = max(1, int(1.0 / self.p)) if self.p > 0 else n_total
        r_mod = self.current_round % cycle_length

        for nid, info in self.nodes.items():
            if nid == self.base_station_id:
                continue
            if info.get("energy", 0) <= 0:
                continue

            # Skip if was head recently (within cycle)
            if info["was_head"] and r_mod != 0:
                continue

            # Calculate threshold
            denominator = 1.0 - self.p * r_mod
            if denominator <= 0:
                denominator = 0.001
            threshold = self.p / denominator

            if random.random() < threshold:
                heads.append(nid)

        # Ensure at least 1 head
        if not heads:
            alive_nodes = [nid for nid, info in self.nodes.items()
                          if info.get("energy", 0) > 0 and nid != self.base_station_id]
            if alive_nodes:
                heads.append(random.choice(alive_nodes))

        return heads

    def _form_clusters(self, heads: List[str]) -> List[LEACHCluster]:
        """Assign non-head nodes to nearest cluster head."""
        clusters = {hid: LEACHCluster(head_id=hid, round_number=self.current_round)
                    for hid in heads}

        for nid, info in self.nodes.items():
            if nid == self.base_station_id or nid in heads:
                continue
            if info.get("energy", 0) <= 0:
                continue

            # Find nearest head
            best_head = None
            best_dist = float('inf')
            for hid in heads:
                h_info = self.nodes.get(hid)
                if not h_info:
                    continue
                dist = math.sqrt(
                    (info["x"] - h_info["x"]) ** 2 +
                    (info["y"] - h_info["y"]) ** 2
                )
                if dist < best_dist:
                    best_dist = dist
                    best_head = hid

            if best_head:
                clusters[best_head].member_ids.append(nid)
                self.nodes[nid]["cluster_head"] = best_head

        return list(clusters.values())

    def get_tdma_schedule(self, cluster_head_id: str) -> List[Dict[str, Any]]:
        """
        Generate TDMA schedule for a cluster.

        Each member gets a slot; cluster head listens in all slots.

        Args:
            cluster_head_id: Cluster head device ID.

        Returns:
            List of slot assignments.
        """
        for cluster in self.clusters:
            if cluster.head_id == cluster_head_id:
                schedule = []
                for i, member_id in enumerate(cluster.member_ids):
                    schedule.append({
                        "slot": i,
                        "device_id": member_id,
                        "type": "data_to_head",
                    })
                # Last slot: head aggregates and sends to BS
                schedule.append({
                    "slot": len(cluster.member_ids),
                    "device_id": cluster_head_id,
                    "type": "aggregate_to_bs",
                })
                return schedule
        return []

    def get_next_hop(self, source_id: str, dest_id: str) -> Optional[str]:
        """
        Get next hop in LEACH routing.

        Members → cluster head
        Cluster head → base station
        """
        if source_id in [c.head_id for c in self.clusters]:
            return self.base_station_id

        info = self.nodes.get(source_id, {})
        ch = info.get("cluster_head")
        return ch if ch else self.base_station_id

    def estimate_energy_savings(self) -> Dict[str, Any]:
        """
        Estimate energy savings compared to direct transmission.

        In direct transmission, every node sends directly to BS.
        In LEACH, only cluster heads send to BS (aggregated data).

        Returns:
            Dictionary comparing direct vs LEACH energy.
        """
        n = len(self.nodes) - 1  # Exclude BS
        k = len(self.clusters) if self.clusters else max(1, int(n * self.p))

        # Simplified energy model
        # E_direct ∝ n × d_avg²
        # E_leach ∝ n × d_to_head² + k × d_to_bs²
        # Savings ≈ (1 - k/n) assuming uniform distribution

        return {
            "total_nodes": n,
            "num_clusters": k,
            "estimated_savings_percent": max(0, (1 - k / n) * 100) if n > 0 else 0,
            "rounds_completed": self.current_round,
        }


# ═══════════════════════════════════════════════════════════════════════
# AODV ROUTING (RFC 3561)
# ═══════════════════════════════════════════════════════════════════════


@dataclass
class AODVRouteEntry:
    """A single AODV routing table entry."""
    destination: str = ""
    next_hop: str = ""
    hop_count: int = 0
    sequence_number: int = 0
    lifetime_ms: float = 0.0
    is_valid: bool = True


class AODVRouting:
    """
    AODV (Ad-hoc On-demand Distance Vector) routing.

    Reactive protocol — finds routes only when needed.

    Route Discovery:
      1. Source broadcasts RREQ (Route Request)
      2. Each intermediate node rebroadcasts RREQ
      3. Destination (or node with fresh route) sends RREP unicast
      4. RREP propagates back to source, establishing route

    Route Maintenance:
      - Active routes have a lifetime (timeout)
      - If a link breaks, RERR (Route Error) is sent
      - Source can re-discover the route

    Used by Zigbee mesh networks (simplified version).
    """

    RREQ_ID_COUNTER = 0
    ROUTE_LIFETIME_MS = 30000.0   # 30 seconds default
    PATH_DISCOVERY_TIMEOUT = 5000.0  # 5 seconds

    def __init__(self):
        self.routing_tables: Dict[str, Dict[str, AODVRouteEntry]] = {}
        # {node_id: {dest_id: AODVRouteEntry}}

        self.neighbors: Dict[str, Set[str]] = {}
        # {node_id: set of neighbor IDs}

        self.rreq_cache: Dict[str, Set[int]] = {}
        # {node_id: set of seen RREQ IDs}

        self.sequence_numbers: Dict[str, int] = {}
        self.rreq_log: List[Dict[str, Any]] = []

    def add_node(self, device_id: str):
        """Register a node."""
        self.routing_tables[device_id] = {}
        self.neighbors[device_id] = set()
        self.rreq_cache[device_id] = set()
        self.sequence_numbers[device_id] = 0

    def add_link(self, node_a: str, node_b: str):
        """Add a bidirectional link between neighbors."""
        if node_a in self.neighbors:
            self.neighbors[node_a].add(node_b)
        if node_b in self.neighbors:
            self.neighbors[node_b].add(node_a)

    def discover_route(self, source_id: str,
                       dest_id: str) -> Dict[str, Any]:
        """
        Simulate AODV route discovery (RREQ flood → RREP).

        In a real implementation this would be event-driven over
        multiple simulation steps. Here we simulate the entire
        discovery process synchronously.

        Args:
            source_id: Source node.
            dest_id: Destination node.

        Returns:
            Discovery result with route, hop count, overhead.
        """
        AODVRouting.RREQ_ID_COUNTER += 1
        rreq_id = AODVRouting.RREQ_ID_COUNTER

        self.sequence_numbers[source_id] = self.sequence_numbers.get(source_id, 0) + 1

        # BFS to find shortest path (simulates RREQ flood)
        queue = [(source_id, [source_id])]
        visited: Set[str] = {source_id}
        rreq_count = 0

        found_path = None

        while queue:
            current, path = queue.pop(0)
            rreq_count += 1

            if current == dest_id:
                found_path = path
                break

            for neighbor in self.neighbors.get(current, set()):
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append((neighbor, path + [neighbor]))

        if found_path:
            # Install route entries along the path
            for i in range(len(found_path) - 1):
                node = found_path[i]
                next_hop = found_path[i + 1]
                # Forward route entry
                self.routing_tables[node][dest_id] = AODVRouteEntry(
                    destination=dest_id,
                    next_hop=next_hop,
                    hop_count=len(found_path) - 1 - i,
                    sequence_number=self.sequence_numbers.get(dest_id, 0),
                    lifetime_ms=self.ROUTE_LIFETIME_MS,
                    is_valid=True,
                )
                # Reverse route entry (for RREP return path)
                self.routing_tables[next_hop][source_id] = AODVRouteEntry(
                    destination=source_id,
                    next_hop=node,
                    hop_count=i + 1,
                    sequence_number=self.sequence_numbers.get(source_id, 0),
                    lifetime_ms=self.ROUTE_LIFETIME_MS,
                    is_valid=True,
                )

            self.rreq_log.append({
                "rreq_id": rreq_id,
                "source": source_id,
                "dest": dest_id,
                "path": found_path,
                "hop_count": len(found_path) - 1,
                "rreq_messages": rreq_count,
                "success": True,
            })

            return {
                "success": True,
                "path": found_path,
                "hop_count": len(found_path) - 1,
                "overhead_messages": rreq_count,
            }
        else:
            self.rreq_log.append({
                "rreq_id": rreq_id,
                "source": source_id,
                "dest": dest_id,
                "path": [],
                "success": False,
                "rreq_messages": rreq_count,
            })

            return {
                "success": False,
                "path": [],
                "hop_count": 0,
                "overhead_messages": rreq_count,
            }

    def get_next_hop(self, source_id: str, dest_id: str) -> Optional[str]:
        """
        Look up next hop from routing table.

        If no route exists, returns None (route discovery needed).
        """
        table = self.routing_tables.get(source_id, {})
        entry = table.get(dest_id)
        if entry and entry.is_valid:
            return entry.next_hop
        return None

    def invalidate_route(self, node_id: str, dest_id: str):
        """
        Invalidate a route (link break detected).

        In real AODV this triggers RERR propagation.
        """
        table = self.routing_tables.get(node_id, {})
        entry = table.get(dest_id)
        if entry:
            entry.is_valid = False

    def get_routing_table(self, node_id: str) -> List[Dict[str, Any]]:
        """Get formatted routing table for a node."""
        table = self.routing_tables.get(node_id, {})
        return [
            {
                "destination": entry.destination,
                "next_hop": entry.next_hop,
                "hop_count": entry.hop_count,
                "valid": entry.is_valid,
                "seq": entry.sequence_number,
            }
            for entry in table.values()
        ]

    def get_statistics(self) -> Dict[str, Any]:
        """Get AODV routing statistics."""
        total_rreqs = len(self.rreq_log)
        successful = sum(1 for r in self.rreq_log if r["success"])
        total_overhead = sum(r["rreq_messages"] for r in self.rreq_log)

        return {
            "total_discoveries": total_rreqs,
            "successful": successful,
            "failed": total_rreqs - successful,
            "total_overhead_messages": total_overhead,
            "avg_overhead": total_overhead / total_rreqs if total_rreqs else 0,
            "avg_path_length": (
                sum(r["hop_count"] for r in self.rreq_log if r["success"]) /
                successful if successful else 0
            ),
        }


# ═══════════════════════════════════════════════════════════════════════
# ROUTING FACTORY
# ═══════════════════════════════════════════════════════════════════════


def create_routing_protocol(protocol_name: str, **kwargs) -> Any:
    """
    Factory function for routing protocols.

    Args:
        protocol_name: "rpl", "leach", or "aodv".
        **kwargs: Protocol-specific parameters.

    Returns:
        Routing protocol instance.
    """
    if protocol_name.lower() == "rpl":
        return RPLRouting(base_rank=kwargs.get("base_rank", 256))
    elif protocol_name.lower() == "leach":
        return LEACHRouting(
            base_station_id=kwargs.get("base_station_id", "bs"),
            desired_head_fraction=kwargs.get("head_fraction", 0.05),
        )
    elif protocol_name.lower() == "aodv":
        return AODVRouting()
    else:
        return RPLRouting()


# ═══════════════════════════════════════════════════════════════════════
# VALIDATION TESTS
# ═══════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("=" * 60)
    print("LPSim Routing Engine — Validation Tests")
    print("=" * 60)

    # ── Test 1: RPL DODAG construction ──
    print("\n[TEST 1] RPL: 10-node DODAG with root")
    rpl = RPLRouting()
    rpl.set_root("gateway")
    for i in range(10):
        rpl.add_node(f"sensor_{i}")

    # Create star topology links (all sensors connect to gateway)
    for i in range(10):
        etx = 1.0 + random.uniform(0, 0.5)
        rpl.set_link_quality(f"sensor_{i}", "gateway", etx)

    # Add some inter-node links for mesh
    for i in range(9):
        etx = 1.0 + random.uniform(0, 1.0)
        rpl.set_link_quality(f"sensor_{i}", f"sensor_{i+1}", etx)

    result = rpl.build_dodag()
    print(f"  Nodes: {result['total_nodes']}")
    print(f"  Connected: {result['connected']}")
    print(f"  Orphaned: {result['orphaned']}")
    print(f"  Max depth: {result['max_depth']}")
    print(f"  Iterations: {result['iterations']}")
    assert result["connected"] == 11, f"All 11 nodes should be connected, got {result['connected']}"
    assert result["orphaned"] == 0, f"No orphans expected, got {result['orphaned']}"
    print("  ✓ PASS")

    # ── Test 2: RPL route to root ──
    print("\n[TEST 2] RPL: route from sensor_5 to root")
    route = rpl.get_route_to_root("sensor_5")
    print(f"  Route: {' → '.join(route)}")
    assert route[0] == "sensor_5", "Route should start at source"
    assert route[-1] == "gateway", "Route should end at root"
    print("  ✓ PASS")

    # ── Test 3: RPL next hop ──
    print("\n[TEST 3] RPL: next hop routing")
    nh = rpl.get_next_hop("sensor_3", "gateway")
    print(f"  sensor_3 → gateway: next_hop = {nh}")
    assert nh is not None, "Next hop should exist"
    print("  ✓ PASS")

    # ── Test 4: LEACH cluster head election ──
    print("\n[TEST 4] LEACH: cluster head election (20 nodes)")
    leach = LEACHRouting("base_station", desired_head_fraction=0.1)
    for i in range(20):
        leach.add_node(
            f"node_{i}",
            x=random.uniform(0, 1000),
            y=random.uniform(0, 1000),
        )

    round_result = leach.run_round()
    print(f"  Round: {round_result['round']}")
    print(f"  Cluster heads: {round_result['num_heads']} ({round_result['heads'][:5]}...)")
    print(f"  Cluster sizes: {round_result['cluster_sizes']}")
    assert round_result["num_heads"] >= 1, "Should have at least 1 cluster head"
    print("  ✓ PASS")

    # ── Test 5: LEACH multiple rounds ──
    print("\n[TEST 5] LEACH: 10 rounds — head rotation")
    all_heads = set()
    for _ in range(9):  # Already did 1 round
        r = leach.run_round()
        all_heads.update(r["heads"])

    print(f"  Unique heads across 10 rounds: {len(all_heads)}")
    print(f"  Total nodes: 20")
    # With p=0.1, expect most nodes to be heads at some point
    assert len(all_heads) > 5, "Multiple nodes should serve as heads"
    savings = leach.estimate_energy_savings()
    print(f"  Estimated energy savings: {savings['estimated_savings_percent']:.0f}%")
    print("  ✓ PASS")

    # ── Test 6: LEACH TDMA schedule ──
    print("\n[TEST 6] LEACH: TDMA schedule for a cluster")
    if leach.clusters:
        head = leach.clusters[0].head_id
        schedule = leach.get_tdma_schedule(head)
        print(f"  Cluster head: {head}")
        print(f"  Slots: {len(schedule)}")
        for slot in schedule[:5]:
            print(f"    Slot {slot['slot']}: {slot['device_id']} ({slot['type']})")
        assert len(schedule) >= 1
    print("  ✓ PASS")

    # ── Test 7: AODV route discovery ──
    print("\n[TEST 7] AODV: route discovery in 5-node chain")
    aodv = AODVRouting()
    for i in range(5):
        aodv.add_node(f"n{i}")
    # Chain: n0 — n1 — n2 — n3 — n4
    for i in range(4):
        aodv.add_link(f"n{i}", f"n{i+1}")

    result = aodv.discover_route("n0", "n4")
    print(f"  Path: {' → '.join(result['path'])}")
    print(f"  Hop count: {result['hop_count']}")
    print(f"  RREQ overhead: {result['overhead_messages']} messages")
    assert result["success"], "Route should be found"
    assert result["hop_count"] == 4, f"Should be 4 hops, got {result['hop_count']}"
    print("  ✓ PASS")

    # ── Test 8: AODV next hop ──
    print("\n[TEST 8] AODV: next hop lookup after discovery")
    nh = aodv.get_next_hop("n0", "n4")
    assert nh == "n1", f"Next hop from n0→n4 should be n1, got {nh}"
    print(f"  n0 → n4: next_hop = {nh}")

    nh2 = aodv.get_next_hop("n2", "n4")
    assert nh2 == "n3", f"Next hop from n2→n4 should be n3, got {nh2}"
    print(f"  n2 → n4: next_hop = {nh2}")
    print("  ✓ PASS")

    # ── Test 9: AODV mesh topology ──
    print("\n[TEST 9] AODV: mesh with multiple paths")
    aodv2 = AODVRouting()
    for i in range(6):
        aodv2.add_node(f"m{i}")
    # Mesh:
    # m0 -- m1 -- m2
    # |     |     |
    # m3 -- m4 -- m5
    aodv2.add_link("m0", "m1")
    aodv2.add_link("m1", "m2")
    aodv2.add_link("m0", "m3")
    aodv2.add_link("m1", "m4")
    aodv2.add_link("m2", "m5")
    aodv2.add_link("m3", "m4")
    aodv2.add_link("m4", "m5")

    result2 = aodv2.discover_route("m0", "m5")
    print(f"  Path: {' → '.join(result2['path'])}")
    print(f"  Hop count: {result2['hop_count']}")
    assert result2["success"]
    assert result2["hop_count"] <= 3, "Shortest path should be ≤3 hops"

    stats = aodv2.get_statistics()
    print(f"  AODV stats: {stats}")
    print("  ✓ PASS")

    # ── Test 10: Routing factory ──
    print("\n[TEST 10] Routing factory")
    rpl_inst = create_routing_protocol("rpl")
    assert isinstance(rpl_inst, RPLRouting)
    leach_inst = create_routing_protocol("leach", base_station_id="bs")
    assert isinstance(leach_inst, LEACHRouting)
    aodv_inst = create_routing_protocol("aodv")
    assert isinstance(aodv_inst, AODVRouting)
    print("  Factory: RPL ✓, LEACH ✓, AODV ✓")
    print("  ✓ PASS")

    print("\n" + "=" * 60)
    print("ALL ROUTING ENGINE TESTS PASSED ✓")
    print("=" * 60)
