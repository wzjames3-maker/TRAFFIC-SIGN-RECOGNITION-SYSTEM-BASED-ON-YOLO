# Code Review Graph

This project uses `code-review-graph` to build a knowledge graph of the codebase.

## Available MCP Tools

The `code-review-graph` MCP server provides tools for:
- `build_or_update_graph_tool` - Build or update the knowledge graph
- `get_minimal_context_tool` - Get ultra-compact context (~100 tokens)
- `get_impact_radius_tool` - Get blast radius of changed files
- `get_review_context_tool` - Get token-optimized review context
- `query_graph_tool` - Query callers, callees, tests, imports, inheritance
- `detect_changes_tool` - Risk-scored change impact analysis
- `semantic_search_nodes_tool` - Search code entities by name or meaning
- `get_architecture_overview_tool` - Architecture overview from community structure
- `list_graph_stats_tool` - Graph size and health

## Usage

When reviewing code or making changes, use `code-review-graph` tools to understand the impact of changes. Start with `get_minimal_context_tool` first, then use `get_impact_radius_tool` or `get_review_context_tool` for deeper analysis.

To rebuild the graph: ask to "build the code review graph"