"""Foreign keys that point at a table, from pg_catalog (information_schema does not expose the
delete action as directly). Used to find every table a DELETE can reach."""

from __future__ import annotations

from dataclasses import dataclass

import psycopg

# pg_constraint.confdeltype
ON_DELETE = {"c": "CASCADE", "n": "SET NULL", "r": "RESTRICT", "a": "NO ACTION", "d": "SET DEFAULT"}
MAX_DEPTH = 4

_CHILDREN_SQL = """
SELECT child.relname AS child_table, a.attname AS fk_column,
       parent.relname AS parent_table, pa.attname AS parent_column, c.confdeltype AS on_delete
FROM pg_constraint c
JOIN pg_class child      ON child.oid  = c.conrelid
JOIN pg_class parent     ON parent.oid = c.confrelid
JOIN pg_namespace ns     ON ns.oid = parent.relnamespace
JOIN pg_attribute a      ON a.attrelid  = c.conrelid  AND a.attnum  = c.conkey[1]
JOIN pg_attribute pa     ON pa.attrelid = c.confrelid AND pa.attnum = c.confkey[1]
WHERE c.contype = 'f' AND ns.nspname = 'public' AND parent.relname = %(table)s
ORDER BY child.relname, a.attname
"""

_PK_SQL = """
SELECT a.attname
FROM pg_index i
JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey)
WHERE i.indrelid = to_regclass(%(table)s) AND i.indisprimary
ORDER BY array_position(i.indkey::int[], a.attnum::int)
"""


@dataclass(frozen=True)
class FkEdge:
    child: str
    column: str
    parent: str
    parent_column: str
    on_delete: str          # CASCADE | SET NULL | RESTRICT | NO ACTION | SET DEFAULT
    depth: int = 1

    @property
    def via(self) -> str:
        return f"{self.child}.{self.column} -> {self.parent}.{self.parent_column}"


def children(pg: psycopg.Connection, table: str, depth: int = 1) -> list[FkEdge]:
    return [FkEdge(child, column, parent, parent_column, ON_DELETE.get(action, "NO ACTION"), depth)
            for child, column, parent, parent_column, action
            in pg.execute(_CHILDREN_SQL, {"table": table}).fetchall()]


def reachable(pg: psycopg.Connection, table: str, max_depth: int = MAX_DEPTH) -> list[FkEdge]:
    """Breadth-first from `table`. Every FK edge found is returned; the walk continues only
    through CASCADE edges, because only a cascaded delete removes rows that have children of
    their own (SET NULL leaves the child row in place)."""
    edges: list[FkEdge] = []
    seen = {table}
    frontier = [table]
    for depth in range(1, max_depth + 1):
        next_frontier: list[str] = []
        for parent in frontier:
            for edge in children(pg, parent, depth):
                edges.append(edge)
                if edge.on_delete == "CASCADE" and edge.child not in seen:
                    seen.add(edge.child)
                    next_frontier.append(edge.child)
        if not next_frontier:
            break
        frontier = next_frontier
    return edges


def primary_key(pg: psycopg.Connection, table: str) -> list[str]:
    return [r[0] for r in pg.execute(_PK_SQL, {"table": f"public.{table}"}).fetchall()]
