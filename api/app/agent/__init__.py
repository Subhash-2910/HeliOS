"""Agent runtime (spec 5.3). The agent only PROPOSES. This package never imports the executor
package or the Eye, and never reads the write-role database credentials. Proposals reach the
Eye through a function injected at startup (ToolDeps.propose)."""
