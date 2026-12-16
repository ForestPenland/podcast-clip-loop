# Install Podcast Clip Loop

For a first cut, [try the sample episode with your AI](https://forestpenland.github.io/podcast-clip-loop/#try). The starter ZIP includes the complete skill and a fictional recording. You can use it without installing a plugin.

To install the plugin for your own show, clone this public repository and run the commands for your agent from its root.

```sh
git clone https://github.com/ForestPenland/podcast-clip-loop.git
cd podcast-clip-loop
```

To try the review desk first, run `python demo.py` with Python 3.11 or later. It opens a bundled clip in your browser. [Demo walkthrough](../Start%20here.md#try-the-desk-offline)

For your own podcast, keep footage, exports and feedback in a separate show workspace. Open that workspace in your agent after installing the plugin. Both plugins load [the same editorial skill](../skills/podcast-editorial-desk/SKILL.md).

## Codex

```sh
codex plugin marketplace add .
codex plugin add podcast-clip-loop@clip-loop
codex plugin list --marketplace clip-loop
```

Start a new session in the show workspace. Ask **“Use the podcast-editorial-desk skill to review this podcast”** and supply a publisher feed or local episode catalog. The host lists the installed skill as `podcast-clip-loop:podcast-editorial-desk`. [OpenAI plugin packaging](https://developers.openai.com/plugins/build/plugins)

## Claude Code

```sh
claude plugin marketplace add ./
claude plugin install podcast-clip-loop@clip-loop
claude plugin details podcast-clip-loop@clip-loop
```

Start a new session in the show workspace or use `/reload-plugins` in an existing one. Invoke `/podcast-clip-loop:podcast-editorial-desk` with the feed or catalog. For a single session, launch `claude --plugin-dir /path/to/podcast-clip-loop` from the show workspace. [Claude Code plugin reference](https://code.claude.com/docs/en/plugins/manifest-reference)

## Other agents

For an Agent Skills host, install the whole `skills/podcast-editorial-desk/` folder into its supported skill directory. An agent with filesystem and shell access can also read `SKILL.md` directly and run the documented Python commands from the skill folder. Use a separate, writable show workspace for the catalog and review data. See the [operator guide](../skills/podcast-editorial-desk/references/operator.md) and the [Agent Skills specification](https://agentskills.io/specification).
