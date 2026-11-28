# pocket-protector

An agent skill that steers an AI agent toward published parametric-modeling practice when it
builds solids in Autodesk Fusion through Fusion's built-in MCP server. It has the agent build
models a person can keep editing: a skeleton of shared inputs, fully constrained sketches, Fusion
features (shell, pattern, mirror, hole, offset) instead of piles of sketch-and-extrude, a modeling
plan the user approves first, and build scripts that check their own work and stop when a check
fails.

It is early: the rules come from one enclosure project, checked against the sources below. Where
the sources disagree, the rule says which way it leans.

## What is in it

| Path | What it is |
|---|---|
| `SKILL.md` | the skill: steps, rules, the modeling-plan template, the checks, and Fusion API pitfalls |
| `lib/fusion_helpers.py` | helpers prepended to every build script: constrained rectangles, offsets, circles, profile picking, extrudes, patterns, fillets, `gate()` and `path_check()` |
| `tools/fx.py` | a small client for Fusion's MCP server: run a script or a build script with the helpers prepended, take a screenshot |
| `references/recipes.md` | short code patterns: a group script, the skeleton, part outlines, holes on shared points, patterned slots, ribs, finish, assembly paths, the flex test |
| `tests/path_check_test.py` | the negative test for `path_check()`: a part that passes the seated check but cannot go in must block |

## Install

It is packaged as an Agent Skill (`SKILL.md` with its frontmatter). For Claude Code, clone or copy
this folder to `~/.claude/skills/pocket-protector/`; it loads when a task involves a Fusion design.
Other agents that read Agent Skills load it from their own skills folder. The rules, the helper
library and the MCP client work with any agent that can call an MCP server.

Fusion must be running with its MCP server enabled; it listens on `http://127.0.0.1:27182/mcp`.
`SKILL.md` ("Reaching Fusion") covers connecting from the same machine or over an ssh forward,
and why the forward should be closed after use.

## How a build goes

1. The agent writes a modeling plan (parts, parameters, skeleton, timeline groups with item budgets)
   and waits for approval.
2. It builds the skeleton, then one timeline group per script. Each script ends with `gate()`:
   every sketch fully constrained, no stale curves, a healthy timeline, no interference with the
   reference bodies, each moving part clear along its way in, within the group's item budget. A
   failed gate rolls the whole script back.
3. After new work, a flex test nudges the driving parameters, checks the model rebuilds, and
   restores them.

## Where the rules come from

| Rule (SKILL.md) | Sources |
|---|---|
| 1 skeleton of shared inputs | [PTC Creo: skeleton models in top-down design](https://support.ptc.com/help/creo/creo_pma/r9.0/usascii/assembly/asm/About_Skeleton_Models_in_Top-Down_Design.html); [Onshape: flexible parametric models](https://www.onshape.com/en/blog/build-flexible-parametric-cad-models-adapt-change) |
| 2 sketches follow purpose | [ACE Makerspace: parametric modeling tips](https://www.acemakerspace.org/?p=64146) and Onshape (above) lean opposite ways: simple sketch per feature against one sketch driving several |
| 3 relationships, then dimensions | [Siemens: 10 golden rules of solid modeling](https://blogs.sw.siemens.com/solidedge/the-10-golden-rules-of-solid-modeling/); ACE Makerspace (above) |
| 4 features over sketch geometry | [Fusion: pattern compute options](https://help.autodesk.com/cloudhelp/ENU/Fusion-Model/files/SLD-REF-PATTERN.htm); [Fusion API: HoleFeatureInput](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/fusion_HoleFeatureInput.htm) |
| 5 stable references, faces by role | Siemens (above); [Fusion API: attributes](https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/Attributes_UM.htm) |
| 6 few parameters | Onshape (above) |
| 8 finish late, larger radii first | Siemens (above); [Javelin: feature ordering](https://www.javelin-tech.com/blog/2026/06/how-feature-ordering-in-solidworks-affects-your-design/) |
| flex test | Onshape and ACE Makerspace (above) |

Rules 7 and 9, the plan step and the one-group-per-script step are this project's own practice,
with no source read yet.

## Contributing

Contributions are welcome: issues and pull requests with better rules, sources, Fusion API
pitfalls, helpers, or recipes.

## License

MIT No Attribution (MIT-0): copy the helpers into your own scripts freely, no notice required. See `LICENSE`.
