<h1 align="center"><img src="docs/images/cover.png" width="100%" alt="Podcast Clip Loop — an audio waveform with a passage marked for clipping"></h1>

<p align="center"><strong>A local editing desk for turning podcast episodes into short clips.</strong><br>
Your agent finds and cuts the moments. Your edits teach it what to look for next time.</p>

<p align="center"><a href="#try-the-demo"><strong>Try the demo</strong></a> &nbsp;·&nbsp; <a href="docs/agent-plugins.md">Install the plugin</a> &nbsp;·&nbsp; <a href="skills/podcast-editorial-desk/SKILL.md">Read the skill</a> &nbsp;·&nbsp; <a href="LICENSE">MIT license</a></p>

## Try the demo

Clone this repo and run one command from its root with Python 3.11 or later.

```sh
python demo.py
```

Your browser opens the review desk with a seven-second, silent captioned clip. Play it, pause where you would change the edit, and save a note. You can keep the cut and still rewrite its headline. Press **Ctrl+C** in the terminal to stop. Run the command again with the same reviewer name to see what you saved. The demo runs offline. [Clone and first-run instructions](Start%20here.md#try-the-desk-offline)

## Inside the review desk

Give your agent an episode and ask for the moments worth clipping. It uses the transcript to find candidates and authorized footage to render them. Open the review queue to watch each cut, mark **Keep**, **Rework** or **Pass**, and leave a note at the exact second you would change.

![The running clip review desk, with the vertical video on the left and an editor’s Keep decision, suggested edit and timecoded note on the right.](docs/images/review-desk.webp)

*The screenshots use the kit’s fictional shopkeeper dialogue and an original AI-generated shop illustration.*

## Keep the cut. Rewrite the headline.

The shopkeeper says their best-selling shelf was empty. The interviewer asks if they ran out of stock. Only then do we learn that the samples moved to the checkout. The demo editor keeps the exchange and marks **00:02** with “Give the question a beat to land.”

The headline gets its own review. Changing *The case of the empty shelf* to *Why was the best-selling shelf empty?* leaves the clip’s Keep decision intact.

<p align="center"><img src="docs/images/headline-review.webp" width="520" alt="Headline review with the original title and the editor’s proposed question, Why was the best-selling shelf empty?"></p>

**Tried this on your show?** Tell me one clip you’d publish and one you’d cut differently. A timestamp and a sentence is plenty. [Leave feedback on GitHub](https://github.com/ForestPenland/podcast-clip-loop/issues/new)

## What the next episode can learn

That timecoded note suggests a rule worth testing. *When the answer overturns an obvious assumption, keep the question that sets it up.* The agent can compare that rule with the baseline on held-out episodes. The editor sees the results and chooses whether to use it for future cuts. [How editorial taste is tested](skills/podcast-editorial-desk/references/taste-method.md)

You can also give two models the same frozen episode and compare their selections, or pair a published caption with the draft to teach the agent how you write. [Model comparisons](skills/podcast-editorial-desk/references/operator.md#model-adapters-and-recovery) · [Learning from published work](skills/podcast-editorial-desk/references/published-work.md)

## Try it on your show

1. **Load the skill.** Install the plugin for [Codex](docs/agent-plugins.md#codex) or [Claude Code](docs/agent-plugins.md#claude-code). Another agent with local file and shell access can follow the same [skill instructions](skills/podcast-editorial-desk/SKILL.md).
2. **Give it an episode.** Supply a publisher feed or local episode catalog, a show folder, and footage you can edit. Python 3.11+ runs the desk. FFmpeg and ffprobe render the cuts.
3. **Ask for a first batch.** “Go. Find three moments worth clipping from this episode.” On the next run, say **Go** in the same show workspace.

For a small example of the input format, open the [sample episode with three timed lines](examples/sample-catalog.json). Your show workspace holds its footage, renders, reviews and taste profiles.

If your agent is connected to Snipd, try **“Go snip the three most snipped episodes for My First Million.”** The desk finds the show's three most-snipped episodes, selects a passage from each, and matches it to the official full-length video. For public-source production, the agent records the playing watch tab with its audio, aligns and captions each cut, and delivers vertical MP4s to the local review desk. [Snipd workflow and capture setup](skills/podcast-editorial-desk/references/snipd.md)
