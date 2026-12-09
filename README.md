# Podcast Clip Loop

Turn podcast episodes into short clips, then use the editor’s feedback to pick and cut the next batch. The agent finds moments in a transcript, renders from authorized local footage, and opens a review queue. The editor can keep a clip, move its opening, or rewrite just its headline.

For example, an editor might say, “Start with her guess. The price only works after you hear what she thinks it costs.” Clip Loop saves that note against the exact cut. The agent can turn it into a proposed editing rule, test it on other episodes, and let the editor decide whether to use it next time.

## Start with one episode

Give your agent the show’s feed or a local episode catalog and say **“Go. Find three moments worth clipping.”** On later runs, say **“Go”** in the configured show workspace. The workflow keeps source media, rendered clips, reviews, and taste profiles in that workspace.

| How you work | Where to start |
| --- | --- |
| Codex or Claude Code | [Install the plugin for your host](docs/agent-plugins.md) |
| Another agent that loads Agent Skills | Install the [podcast-editorial-desk skill](skills/podcast-editorial-desk/SKILL.md) in its skill directory. [Project installation](Start%20here.md#install-into-an-existing-project) |
| An agent with local file and shell access | Point it at the same `SKILL.md` and give it the show folder. It can run the Python tools directly. |
| Try it offline first | [Run the one-episode example](Start%20here.md#try-the-desk-offline) |

## Run the loop

1. **Scout and cut.** Freeze the episode inventory, select an exchange with a payoff, bind its source footage, and verify the vertical export. [Operator guide](skills/podcast-editorial-desk/references/operator.md)
2. **Review.** Watch a clip, mark Keep, Rework or Pass, and leave a time-specific edit. Grade the headline separately when the wording is the only issue.
3. **Learn and compare.** Draft a rule from attributed feedback. Compare it against the baseline on held-out episodes with the same model, then promote or roll it back. You can also compare different selectors on the same frozen material. [Taste method](skills/podcast-editorial-desk/references/taste-method.md)
4. **Follow the published cut.** Keep the editor’s final wording and any observed performance tied to the actual post. Those records can inform the next experiment. [Published-work guide](skills/podcast-editorial-desk/references/published-work.md)
