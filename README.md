<h1 align="center"><a href="https://forestpenland.github.io/podcast-clip-loop/"><img src="docs/images/cover.png" width="100%" alt="Podcast Clip Loop — an audio waveform with a passage marked for clipping"></a></h1>

<p align="center"><strong>A free, open-source skill that finds the parts of a podcast worth clipping.</strong><br>
Give your own AI agent a full episode. It scouts the transcript, explains its picks and cuts captioned vertical videos from your footage. You decide what to keep.</p>

<p align="center"><a href="https://forestpenland.github.io/podcast-clip-loop/"><strong>Try Clip Loop with your AI</strong></a> &nbsp;·&nbsp; <a href="https://www.loom.com/share/48b829dbee094762bcec51f6bce66bdd">Watch the 70-second film</a> &nbsp;·&nbsp; <a href="docs/agent-plugins.md">Install for your show</a> &nbsp;·&nbsp; <a href="#try-the-demo">Open the review desk</a> &nbsp;·&nbsp; <a href="LICENSE">MIT license</a></p>

I built Podcast Clip Loop while trying to answer one question. Which 21 seconds would I share with someone who’s never heard the show? My review library grew to 34 clips from 5 episodes of *My First Million*. [This is the Jesse Pujji exchange I posted](https://x.com/ForestPenland/status/2130654455863312474). See the [three moments I considered](https://www.loom.com/share/48b829dbee094762bcec51f6bce66bdd?t=16).

## Which part would you clip?

[Listen to three moments from a one-minute podcast](https://forestpenland.github.io/podcast-clip-loop/) and compare your pick with the agent’s. You can watch the finished clip and see why the agent chose it right in your browser.

To make your own cut, [download the starter ZIP](https://forestpenland.github.io/podcast-clip-loop/Scout-your-first-clip.zip), extract it and open the **Podcast-Clip-Loop** folder in your AI agent. [Copy the starter prompt](https://forestpenland.github.io/podcast-clip-loop/#try). The ZIP includes the skill, a fictional recording and all 20 lines of timed dialogue. Your agent chooses the moment. You’ll need Python 3.11+, FFmpeg and ffprobe to make the video.

## Find the moment

Use [Codex or Claude Code](docs/agent-plugins.md), or an agent with file and shell access that can read the [skill](skills/podcast-editorial-desk/SKILL.md) and run its tools. Keep the whole skill folder together. Python 3.11+ runs the desk. Your AI provider’s normal terms and costs apply.

Open this repository in your agent. For a transcript-only exercise, use this [unmarked fictional episode](examples/scout-catalog.json). Give the agent this prompt.

> Read skills/podcast-editorial-desk/SKILL.md. Initialize a separate show in shows/bakery using examples/scout-catalog.json and a limit of one pick. Use your actual model in native mode. Read all 20 cues. Find an exchange where the obvious answer turns out to be wrong. Keep the question and the payoff. Give me the timestamps, a headline, the reason you chose it and one alternative. Stop after selection. This sample is transcript-only.

There’s no fixed answer. For a real cut, [give it a feed or a local catalog](#try-it-on-your-show) and matching footage you can use. The agent can reject an episode if nothing stands alone. With timecoded speech and source video, FFmpeg and ffprobe handle the cut and captions. Each show gets its own local folder.

<a id="try-the-demo"></a>

## Open the review desk

To try the controls without an AI agent, clone this repo and run the offline sample from the repository root.

```sh
python demo.py
```

Your browser opens the review desk with a seven-second, silent captioned clip. Play it, pause where you would change the edit, and save a note. You can keep the cut and still rewrite its headline. Press **Ctrl+C** in the terminal to stop. Run the command again with the same reviewer name to see what you saved. This sample starts with a prepared clip. Use the scouting prompt above to have your agent choose a moment. [Clone and first-run instructions](Start%20here.md#try-the-desk-offline)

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

For a minimal example of the input format, open the [sample episode with three timed lines](examples/sample-catalog.json). Your show workspace holds its footage, renders, reviews and taste profiles.

If your agent is connected to Snipd, try **“Go snip the three most snipped episodes for My First Million.”** The desk finds the show's three most-snipped episodes, selects a passage from each, and matches it to the official full-length video. For public-source production, the agent records the playing watch tab with its audio, aligns and captions each cut, and delivers vertical MP4s to the local review desk. [Snipd workflow and capture setup](skills/podcast-editorial-desk/references/snipd.md)
