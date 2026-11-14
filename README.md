# fusion-modeling

A Claude Code skill for modeling solids in Autodesk Fusion through Fusion's built-in MCP server.
It makes Claude build parametric models a person can keep editing: a skeleton of shared inputs,
fully constrained sketches, Fusion features (shell, pattern, offset) instead of piles of
sketch-and-extrude, a modeling plan the user approves first, and build scripts that check their
own work and roll back when a check fails.

The rules are an attempt to follow Autodesk's guidance on sketching and design intent and
long-standing community practice. The worked example is one build that follows them.

## What is in it

| Path | What it is |
|---|---|
| `SKILL.md` | the skill: steps, rules, the modeling-plan template, the checks, and Fusion API pitfalls |
| `lib/fusion_helpers.py` | helpers prepended to every build script: constrained rectangles, offsets, circles, profile picking, extrudes, patterns, fillets, and `gate()` |
| `tools/fx.py` | a small client for Fusion's MCP server: run a script, take a screenshot |
| `examples/elspi-enclosure/` | a complete two-part enclosure build that follows the skill, with its own README |

## Install

Clone or copy this folder to `~/.claude/skills/fusion-modeling/`. Claude Code loads the skill when
a task involves a Fusion design.

Fusion must be running with its MCP server enabled; it listens on `http://127.0.0.1:27182/mcp`.
`SKILL.md` ("Reaching Fusion") covers connecting from the same machine or over an ssh forward,
and why the forward should be closed after use.

## How a build goes

1. Claude writes a modeling plan (parts, parameters, skeleton, timeline groups with item budgets)
   and waits for approval.
2. It builds the skeleton, then one timeline group per script. Each script ends with `gate()`:
   every sketch fully constrained, no stale curves, a healthy timeline, no interference with the
   reference bodies, within the group's item budget. A failed gate rolls the whole script back.
3. After new work, a flex test nudges the driving parameters, checks the model rebuilds, and
   restores them.

## Contributing

Contributions are welcome: issues and pull requests with better rules, Fusion API pitfalls,
helpers, or worked examples.

## License

MIT No Attribution (MIT-0): copy the helpers into your own scripts freely, no notice required. See `LICENSE`.
