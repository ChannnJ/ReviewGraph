"""Hand-written typed argument graph with forward, reverse, and derivation adjacency lists."""

from __future__ import annotations

from reviewgraph.models import Edge, GraphMeta, Node, VALID_EDGE_TYPES, VALID_NODE_TYPES


class GraphValidationError(ValueError):
    """Raised when an input argument graph violates schema or integrity constraints."""


class ArgumentGraph:
    """Directed typed multigraph with hand-written adjacency and derivation views.

    Derivation subgraph direction convention (Spec §4.2):
      - SUPPORTS(u -> v)   => derivation edge u -> v (evidence flows to conclusion)
      - DEPENDS_ON(u -> v) => derivation edge v -> u (premise flows to conclusion)
      - MEASURED_BY / ABLATES / COMPARES_WITH / CONTRADICTS are association edges
        and do not enter the derivation subgraph.
    """

    def __init__(self, meta: GraphMeta | None = None) -> None:
        self.meta: GraphMeta = meta if meta is not None else GraphMeta()
        self.nodes: dict[str, Node] = {}
        self.edges: list[Edge] = []
        self.adj: dict[str, list[Edge]] = {}
        self.rev_adj: dict[str, list[Edge]] = {}
        # derivation_adj[u] stores (v, edge) where u -> v in premise/evidence -> conclusion order
        self.derivation_adj: dict[str, list[tuple[str, Edge]]] = {}
        self.derivation_rev_adj: dict[str, list[tuple[str, Edge]]] = {}

    def add_node(self, node: Node) -> None:
        if not node.id or not isinstance(node.id, str):
            raise GraphValidationError("Node id must be a non-empty string.")
        if node.id in self.nodes:
            raise GraphValidationError(f"Duplicate node id: '{node.id}'.")
        if node.type not in VALID_NODE_TYPES:
            raise GraphValidationError(
                f"Unknown node type '{node.type}' for node '{node.id}'."
            )
        self.nodes[node.id] = node
        self.adj[node.id] = []
        self.rev_adj[node.id] = []
        self.derivation_adj[node.id] = []
        self.derivation_rev_adj[node.id] = []

    def add_edge(self, edge: Edge) -> None:
        if edge.type not in VALID_EDGE_TYPES:
            raise GraphValidationError(f"Unknown edge type: '{edge.type}'.")
        if edge.source not in self.nodes:
            raise GraphValidationError(
                f"Edge source node '{edge.source}' does not exist."
            )
        if edge.target not in self.nodes:
            raise GraphValidationError(
                f"Edge target node '{edge.target}' does not exist."
            )
        if edge.type == "SUPPORTS" and not (0.0 < edge.weight <= 1.0):
            raise GraphValidationError(
                f"SUPPORTS edge ({edge.source} -> {edge.target}) weight must be in (0, 1], got {edge.weight}."
            )

        self.edges.append(edge)
        self.adj[edge.source].append(edge)
        self.rev_adj[edge.target].append(edge)

        if edge.type == "SUPPORTS":
            self.derivation_adj[edge.source].append((edge.target, edge))
            self.derivation_rev_adj[edge.target].append((edge.source, edge))
        elif edge.type == "DEPENDS_ON":
            # source DEPENDS_ON target => premise target -> conclusion source
            self.derivation_adj[edge.target].append((edge.source, edge))
            self.derivation_rev_adj[edge.source].append((edge.target, edge))

    def get_node(self, node_id: str) -> Node:
        if node_id not in self.nodes:
            raise KeyError(f"Unknown node id: '{node_id}'.")
        return self.nodes[node_id]

    def nodes_by_type(self, node_type: str) -> list[Node]:
        return [n for n in self.nodes.values() if n.type == node_type]

    def out_edges(self, node_id: str, edge_type: str | None = None) -> list[Edge]:
        edges = self.adj.get(node_id, [])
        if edge_type is None:
            return list(edges)
        return [e for e in edges if e.type == edge_type]

    def in_edges(self, node_id: str, edge_type: str | None = None) -> list[Edge]:
        edges = self.rev_adj.get(node_id, [])
        if edge_type is None:
            return list(edges)
        return [e for e in edges if e.type == edge_type]

    def derivation_out(self, node_id: str) -> list[tuple[str, Edge]]:
        return list(self.derivation_adj.get(node_id, []))

    def derivation_in(self, node_id: str) -> list[tuple[str, Edge]]:
        return list(self.derivation_rev_adj.get(node_id, []))
