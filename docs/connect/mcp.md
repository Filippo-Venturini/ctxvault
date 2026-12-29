---
title: "MCP memory server for Claude Desktop, Claude Code and Cursor"
description: "Configure CtxVault as a local MCP server so an agent in Claude Desktop, Claude Code or Cursor gets persistent memory stored in folders on your machine."
---

# Through an MCP client

For agents that run inside an MCP client, such as Claude Desktop, Claude Code or Cursor: the client starts `ctxvault-mcp` and the agent uses the vaults on its own, with no integration code.

## Configure the client

Two ways. With [uv](https://docs.astral.sh/uv/) installed, nothing else is needed: the client runs the package straight from PyPI.

**Add to your `mcp.json`** (Claude Desktop: `%APPDATA%\Claude\claude_desktop_config.json`; macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`):
```json
{
  "mcpServers": {
    "ctxvault": {
      "command": "uvx",
      "args": ["ctxvault", "mcp"]
    }
  }
}
```

Or install it once, which puts `ctxvault-mcp` on your PATH:

```bash
uv tool install ctxvault        # or: pipx install ctxvault
```

```json
{
  "mcpServers": {
    "ctxvault": {
      "command": "ctxvault-mcp"
    }
  }
}
```

Restart your client. The agent can now query your existing vaults, write new context, and list available knowledge, all locally and all under your control.

**Restricted vaults:** if you are integrating programmatically and need to access a restricted vault, pass the agent name at startup:
```json
{
  "mcpServers": {
    "ctxvault": {
      "command": "ctxvault-mcp",
      "args": ["--agent", "my-agent"]
    }
  }
}
```

With `uvx`, the same flag goes at the end: `"args": ["ctxvault", "mcp", "--agent", "my-agent"]`.

The `--agent` argument is optional and only required for restricted vaults.

## What the agent can do

The agent discovers the vaults with `list_vaults`, then works with each according to its type: it queries and writes documents in a semantic vault, lists, reads and writes skills in a skill vault, and in an episodic vault records facts, confirms them when it hears them again, supersedes or revises them when they change, and holds contradictions open as disputes. Every tool, its description and its parameters are in the [MCP tools reference](../reference/mcp.md).

The server finds vaults the way the CLI does: the project registry nearest to the directory it starts in, plus the global `~/.ctxvault`. A client may start it outside your project, so vaults the agent should always reach are best created with `--global`.
