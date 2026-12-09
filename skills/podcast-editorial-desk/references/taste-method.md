# Teach the desk an editor’s taste

The editor watches a cut, names the decision they would repeat or change, and marks where it happens. The next selection run can use that judgment. Each draft has its own digest. The desk changes the active profile only when an operator promotes or rolls back a version.

## Where the method comes from

Mike Taylor tested writing instructions against his published work, using content briefs, unseen examples and blinded comparisons with presentation order reversed. He found that a skill’s effect depended on the generating model. His published companion is called *write-like-me*. The desk adapts the experiment to choosing and trimming recorded conversation. [Every essay](https://every.to/also-true-for-humans/how-i-finally-got-ai-to-write-like-me) · [Taylor’s linked companion](https://gist.github.com/hammer-mt/200d26db9beebc42b6c81486c48cd4a1)

Taylor’s personal benchmark guide also describes turning feedback on actual work into concrete checks. Here the team supplies the source moments, near-misses and editorial decisions. One editor can maintain a personal profile while a second profile preserves the team’s examples, including disagreements. [Personal benchmark guide](https://every.to/also-true-for-humans/how-to-create-your-own-personal-ai-benchmark)

## Set up a show

Keep one show per workspace. Use durable episode IDs across the source catalog, model runs and review cards. Start with a focused sample of recent work in the same format. Include approved pieces and plausible alternatives from training episodes. Record who approved a clip or which official release demonstrates the choice. Public view counts establish reach and age, while an editor’s review supplies the preference label. The review queue starts without votes.

Run these PowerShell examples from the portable skill directory. Replace the paths and IDs with the ones the desk returns. Python uses its standard library.

~~~powershell
$ws = 'C:\PodcastDesk\Show'
python scripts/taste.py --workspace $ws split --catalog catalog.json --holdout 0.2
~~~

The split command accepts the pipeline snapshot in place of the catalog. It pins each whole episode, including every clip from that episode. The first split assigns a reproducible sample. Later calls keep all existing assignments. To reserve particular recent episodes, set their catalog field to `"split":"holdout"` before the first call. Use stable, distinct IDs for different episodes. Exclude from the holdout any episode already used to write a brief, example or custom baseline. A new workspace with different IDs cannot detect prior exposure.

## Compare wording on one cut

Collect a few official episode titles and Shorts from the show. Label the format and save the source links in the show's calibration. Note what makes each example recognizable, such as the surprising object in a transaction or a question the speakers actually resolve. A full-episode title may cover several stories. Test only a promise the selected passage can satisfy.

Pin the source span, spoken words, original MP4 digest and existing headline. Put the existing line and two alternatives on identical copies of the opening frame. Keep type size, framing, audio and presentation time fixed. Shuffle the variants and hide their authors from an independent reviewer when available. At phone width, check each line against four questions.

- What concrete detail would make a cold viewer stop?
- Which specific choice in a show-native example supports this wording for a Short?
- Where does the speaker deliver the promised answer, and what is left to discover?
- Which cue supports each number and each claim about who does or receives what?

Keep the variants together with the chosen wording, concrete edit reason, reviewer origin and any uncertainty. Reject an unsupported promise. Preserve ties and all-rejected results. When rewording a finished clip, pin the revised export and exact displayed title so later notes refer to the version a viewer saw. Views, retention and click data belong to the published version and require their own comparison.

A producer can choose **Review headline**, mark **Works** or **Needs a rewrite**, optionally propose wording and explain why, then choose **Save headline**. The export records title judgments under `wording_feedback` and revisions under `wording_history`. A title-only judgment leaves the clip’s Keep / Rework / Pass decision open. Use only eligible training episodes and the named reviewer’s explicit calls to draft a personal wording rule. A proposed replacement enters the test pool until someone actually chooses it. An AI preference stays attributed to the model.

## Turn reviews into a draft

1. In the review desk, enter your reviewer name, play the clip, and choose Keep, Rework or Pass. Add the reason. For a revision, give the precise trim, caption correction or exchange to restore. A timestamp marks a position within this cut. The source window in the export maps it back to the episode.
2. Export the reviews and extract the training corpus. The desk uses the latest review by each editor for each cut. It filters out held-out and unassigned episodes, and reports how many were excluded. Give only this filtered corpus to the skill author. The raw feedback export can contain held-out critiques.
3. Have the skill author compare keeps with near-misses and propose checks another editor can apply. Cite the exact training evidence IDs. One observation can support a narrow edit. Broader rules need corroborating examples, and conflicting judgments belong to their individual reviewers until the team decides how to resolve them.
4. Build a draft and inspect its generated SKILL.md. With no rules file, the generator creates an example-based draft. Rules and evidence are inspectable text. A draft should still be tested on a second run before a team adopts it.

~~~powershell
python scripts/review.py --workspace $ws --export feedback.json
python scripts/taste.py --workspace $ws corpus --profile show-social --feedback feedback.json
python scripts/taste.py --workspace $ws draft --profile show-social --feedback feedback.json --rules revisions.json
~~~

Add `--reviewer "Editor name"` to both taste commands for a personal profile. Omit it for the team. Use different profile names for personal, team, AI-only and deliberately synthetic evidence. Review-desk votes are assumed to be entered by a human unless the importing operator specifies `--kind ai` or `--kind synthetic`. Programmatic imports can set each row’s `evidence_kind`, and the compiler rejects a mixture. A nickname alone cannot establish who authored a vote.

The following rule illustrates the shape of `revisions.json`. Supply real evidence IDs from the corpus. The example is invented.

~~~json
[
  {
    "rule": "When the payoff quotes a margin, keep the line that defines which costs the founder counted.",
    "evidence": ["ev-replace-with-a-training-evidence-id"]
  }
]
~~~

Each draft is a complete proposed version. Start from the current instructions and edits, retain checks that still have support, revise or remove contradicted checks, and cite the current training evidence for every retained rule. This makes a deletion as deliberate as an addition. Changing training examples, scope, origin or rules changes the version digest. Rebuilding the same material yields the same version.

## Compare models or test a revision

For a **model comparison**, run two selectors on one snapshot with the same taste text. For a **taste comparison**, run the same model and model configuration twice. Freeze the second snapshot from the first with only the new taste file changed. Use the draft path from the compiler to evaluate a proposed revision before promotion. A strong baseline can be the desk’s general selection instructions alone or the currently active team skill. Keep operator prompts, inference settings and source adapters consistent and record their identities in the run label or receipt.

~~~powershell
python scripts/pipeline.py --workspace $ws freeze --from-snapshot BASE_SNAPSHOT --taste 'DRAFT_SKILL_PATH'
python scripts/taste.py --workspace $ws pair --profile show-social --run-a BASE_RUN --run-b CHALLENGER_RUN
~~~

The command verifies the frozen pool, settings, model IDs, taste digests, source coverage and completed decisions for ready episodes. It refuses a comparison that changes both model and taste. The ballot covers every ready held-out episode, even when a run selected nothing. Its cards contain the proposed title, exact interval and transcript. This evaluates selection and trims. Check caption layout, delivery, framing, sound and timing on the rendered files in the review desk.

For a reference-based test, supply `--gold heldout-references.json`. A separate editor should prepare this file before model decisions and retain identifying evidence privately. Use an official or editor-approved reference cut that the skill authors and selectors have never seen. Without a reference, report blinded preference. Sample reference schema follows.

~~~json
{
  "episode-id": {
    "description": "Exact source interval, approved opening and payoff, plus the qualifying phrase the editor kept.",
    "source": "Local reference or creator-provided source with timecode",
    "reviewer": "Reference editor"
  }
}
~~~

Give each independent reviewer only the generated ballot. Keep model identities, private state, previous judgments and run folders with the coordinator. Each episode appears twice with sides flipped. The order and case IDs are randomized. Output wording or an editor’s familiarity with the episode can still reveal a condition. Note any such clue in the vote reason. Separate human, AI-only and synthetic reviewers. A second model performing a review may judge textual choices but cannot supply a listener vote.

Record each case ID from the ballot exactly once in a votes file. Each choice is `left`, `right`, `tie` or `insufficient`. The scorer requires a complete ballot and locks the reviewer’s votes at unblinding.

~~~json
{
  "trial": "trial-id-from-ballot",
  "reviewer": "Independent reviewer label",
  "reviewer_kind": "human",
  "votes": [
    {"case_id": "opaque-id-from-ballot", "choice": "tie", "reason": "Both versions keep the source qualification."}
  ]
}
~~~

~~~powershell
python scripts/taste.py --workspace $ws score --ballot 'BALLOT_PATH' --votes votes.json --out comparison.json
~~~

Read A wins, B wins, ties, insufficient evidence and order disagreement per held-out episode per reviewer. Two empty selections count as insufficient. An unsupported preference between identical cards or a result that flips when sides swap counts as order disagreement. One abstention makes the episode insufficient. Read the recorded reasons behind losses. The report preserves source coverage, snapshot and selection digests, packet runtime and provider usage where supplied. Empty measurements mean unavailable. Avoid pooling human and AI verdicts or multiplying the sample size by counting the mirrored presentations as independent.

Keep held-out notes with the evaluator. The skill author may use training examples and critique to draft the next revision. Once an author has studied a holdout’s judgments, reserve fresh, unseen episodes for the next confirmation. An external profile’s earlier reading history and a hosted model’s training corpus are outside the desk’s visibility. A few wins establish a local preference on those cases and leave broader fit open.

## Activate, undo and hand over

~~~powershell
python scripts/taste.py --workspace $ws promote --profile show-social --version VERSION_ID --reason 'Editor selected after trial …'
$skill = python scripts/taste.py --workspace $ws active --profile show-social
python scripts/pipeline.py --workspace $ws freeze --from-snapshot BASE_SNAPSHOT --taste $skill
python scripts/taste.py --workspace $ws history --profile show-social
python scripts/taste.py --workspace $ws rollback --profile show-social --version PRIOR_ACTIVE_ID --reason 'Restore prior approved trims'
python scripts/taste.py --workspace $ws export --profile show-social --out show-social.json
python scripts/taste.py --workspace 'C:\PodcastDesk\TeamCopy' import --file show-social.json
~~~

Promotion records an operator decision and reason. Review the trial outcome before promoting. The desk permits an explicitly provisional first version before comparative evidence exists. Rollback selects a previously active version and preserves history. Existing snapshots stay bound to their original text. Import verifies the digest, restores the same SKILL.md and creates a draft in the destination workspace. Its training episode IDs are reserved there and an existing holdout conflict stops the import.

A portable profile includes the reviewer names, comments, markers, source references and training examples that explain its rules. Review the file before handing it to another team. It contains no media, votes from the held-out ballot or model credentials. A team starting its own show can use a fresh workspace and profile, populate its own reviews and run the same commands. The decisions to accept a cut, to adopt a preference and to share an export stay with its editors.
