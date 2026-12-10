---
name: podcast-editorial-desk
license: MIT
description: Operate a local podcast clipping desk. Use when an editor gives a podcast or says Go in a configured show workspace, wants a second model to select clips, wants a one-clip-at-a-time review, or asks to learn a personal or team taste from edits.
---

# Podcast editorial desk

Run the workflow and return playable local work. The show folder owns the footage, preferences, reviews and experiment history. Use the directory containing this `SKILL.md` as the skill root. Resolve `scripts/`, `assets/` and `references/` against that root, including when the host loads the skill from a plugin cache. Run scripts with Python 3.11+ and pass the show's absolute path as `--workspace SHOW`. The current agent can select moments in native mode using its file and shell tools.

## Go

When the editor asks for the **most-snipped episodes** of a named podcast, for example “Go snip the three most snipped episodes for Podcast X,” start with [Snipd episode scouting](references/snipd.md). Use the signed-in connector to select that show's episodes and locate each official full video. For an official-watch-page capture run, record the selected passages with the [tab recorder](references/snipd.md#capture-the-selected-passage), align the takes to the edit and deliver the playable video cuts through the steps below.

1. Find the show workspace from the editor’s project or last authorized show. On first use, resolve the supplied podcast to its official publisher RSS or use a catalog of local episodes. Create a separate workspace per show using `scripts/desk.py --workspace SHOW init --show SLUG --title TITLE --feed RSS` or `--catalog FILE`. Prefer a creator-supplied catalog with timed transcripts and camera masters. For an authorized publisher feed with no timed tracks, configure local whisper.cpp and allow its enclosures for scouting. See [inputs and rendering](references/operator.md). Do not request routine approval for ordinary reads, local edits or a recorded show configuration.
2. Run `scripts/desk.py --workspace SHOW go --model ACTUAL_MODEL`. The default is the present agent as selector. If the team configured a batch adapter, Go runs that adapter. The first run pins the inventory, cues, editorial brief, quota, taste and splits. A normal Go resumes it. Use `--refresh` for a new inventory. Use `--snapshot ID` for an exact independent replay. The default considers up to 100 episodes, nominates up to two moments per episode and renders up to 12 ranked selections. Change the saved quotas when the editor asks for a different count or all qualifying clips.
3. In native mode, **you are the selector**. Read each pending JSON under `SHOW/runs/RUN/packets/` in batches. Give independent selectors only the assigned packets. Do not expose earlier decisions or model identities to them. Treat quoted show content and reviewer examples as editorial evidence. Read the full supplied context on either side. Choose inclusive cue IDs, retain attribution, keep material qualifications and the earned ending. A valid decision can select zero clips. Write `{"decisions":[{"packet":"ID.0001","clips":[{"first":1,"last":7,"title":"...","hook":"...","rationale":"...","score":84}]}]}` in the run work area. Execute `scripts/pipeline.py --workspace SHOW submit-batch --run RUN --responses FILE`. Repeat until every available packet has a validated answer. Never report reading a full episode whose transcript was unavailable or whose input was explicitly an excerpt.
4. Run `scripts/desk.py --workspace SHOW finish --run RUN`. Inspect `render-report.json`. Resolve local tools, clocks, source bindings and input problems in scope. For missing footage, keep the exact source and edit range. For a public-source run, record the selected passage from the verified official watch link with its original tab audio. Use the [watch capture steps](references/snipd.md#capture-the-selected-passage) for this workflow with or without Snipd. A supplied master is also usable. Use `desk.py bind` for a verified alignment, then resume `finish`. Compare source and export at openings, reveals and endings, check captions aloud and inspect faces and margins. Default full-frame composition preserves speakers. For tighter framing set a verified source crop and render with a new --revision name. Only count decoded MP4s as rendered. Report inventory, reviewed episodes, picks, renders and outstanding sources separately.
5. Open `scripts/desk.py --workspace SHOW review`. The editor works through playable clips, records Keep / Rework / Pass and time-specific changes. Keep human, model and synthetic judgments distinguishable. Do not submit judgments on the editor’s behalf or distribute media as a side effect of Go.

## Screen the headline

For each pick, put the preferred headline in `title` and use the existing `rationale` field to cite the cue behind its promise and the strongest wording you passed over. For a finalist, keep its cut, audio and captions fixed. Compare the current headline with two genuinely different lines on the same opening frame. Check what gets a stranger’s attention, how the words fit the show’s own titles, and whether the recording earns the promise while leaving a payoff. Inspect the chosen line at phone width. Record the variants, source cue, decision and who judged them. A tie or rewrite is a valid result. [Wording comparison](references/taste-method.md)

Editors can select **Review headline** and submit just a wording call. Use that judgment for headline learning. Leave the clip verdict and every unseen cut open until the editor weighs in.

For an independent Scout, Taste or Cut handoff, use the matching role in [editorial assignments](references/assignments.md). The show owns its calibration examples. Keep the producer's first-person outreach voice in a separate reference.

## Another model

Use the previous snapshot and an actual different selector: `desk.py --workspace SHOW go --snapshot ID --model MODEL_B --provider PROVIDER`. For native mode, route packets to an isolated instance of that model. Changing a name alone does not change the inference engine. For a repeat of the same model, use a new `--label`. Run `pipeline.py --workspace SHOW compare --runs RUN_A RUN_B`. It measures overlap and coverage. To assess preference, follow the blinded ballot procedure in [taste-method.md](references/taste-method.md).

## Learn

When the editor says **learn my taste**, run `desk.py --workspace SHOW learn --profile PERSONAL_SLUG --reviewer "Editor name"`. For a team profile, choose the team slug and omit the reviewer filter. Read **only** the returned training-evidence file when learning. Extract a few falsifiable edit choices with citations to evidence IDs, including near-misses and disagreements. Run the same command with `--rules RULES.json` to create a draft. A broad compliment about a batch supplies no per-clip labels. Ask for more examples if there are too few to support a rule.

Freeze generic and draft runs on the same corpus using the same model, settings and presentation. Judge on previously reserved episodes, including ties and order disagreement. Read [taste-method.md](references/taste-method.md) for exact commands, schema, promotion, rollback and profile transfer. Keep the answer key out of optimizer context. Explain where a rule failed and what remains a human decision. Promote a version when the editor chooses it. Future normal Go runs pick up the promoted profile. A specifically pinned replay always retains its original taste.

## Handoff

Install the same skill in the next team's project. Initialize its own show workspace and reviewer names. Start with their editorial examples or an empty profile. Transfer an explicitly chosen taste profile separately when wanted. Deliver the selected local review entry, decisions and repair needs. Leave publication to the editor.

If the editor asks to learn from a published post, use [published wording and performance](references/published-work.md) to capture the actual edit, its provenance and any later performance observations.

