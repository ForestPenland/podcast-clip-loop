# Scout the most-snipped episodes of a show

“Go snip the three most snipped episodes for Podcast X” requests three source **episodes**. Choose the moments inside them with the show's editorial skill. Use the connected Snipd MCP for discovery and the show's own sources for production.

## Find the episodes

1. Match the requested show to its publisher and RSS feed. Get its Snipd show ID from a verified Snipd show link or the user's followed shows. For a show with a similar name, check publisher, feed and episode identities before proceeding. Following a show is a separate account action.
2. Call `shows_episodes` for that show, followed or unfollowed. For three episodes, substitute its UUID in this tool input:

   ```json
   {"show_id":"SHOW_UUID","sort":"most_snipped","limit":3,"offset":0,"include_archived":true,"ai_processed_only":false,"include_ai_episode_details":false}
   ```

   Read `data.episodes` in the returned order. Omitting play-status and title filters includes all listening states and titles. The server ranks them even with AI details off, keeping this lookup free. Leave numeric counts unknown unless returned. Enabling AI episode details costs credits and is unnecessary for the top-three order. Save the source episode IDs, titles and `share_url` values.
3. Default to all available publication dates. For a requested **publication** window, the current tool has no date parameter. Check each returned `publish_ts` and follow `data.next_offset` in order until the first N qualifying episodes or the end, within the authorized scope. A request for saves **made during** a window is a different statistic. Report it as unavailable unless the service supplies it for the requested show.
4. Report the scope as community snips **within this show**. A global Discover list or a partial unsorted sample cannot establish that ranking. If fewer episodes exist, return the available number. Preserve the service's order for equal counts and flag a known tie at the cutoff.

## Match each episode to its video

Check the publisher episode page, its linked video player, and any official video enclosure. If needed, search the show's official video channel using the episode number, guest and distinctive title words. A video title or release date can differ from the podcast's. Check the channel or publisher identity and match the content using the guest, episode notes, runtime and a spoken anchor as available. A trailer, Short or third-party repost does not establish a full-episode match.

Keep a ranked episode on the list if its video is missing or ambiguous. Record the reason and continue with the other episodes. When a usable local master exists, bind it. When the operator requests capture from the official watch page, use the tab-capture workflow below for eligible public playback. A local audio audition is an intermediate edit. Deliver the camera MP4 when the capture succeeds.

## Capture the selected passage

Find the opening and closing words on the official video clock. Leave several seconds on either side for trimming. From the skill directory, use the local recorder with the verified watch URL, start and end in seconds, and a new output path. Automated tab selection uses an existing desktop Chrome install and the optional Python Playwright package. Install the latter in the project's Python environment with `python -m pip install playwright` if needed.

```sh
python scripts/capture_watch.py "https://www.youtube.com/watch?v=VIDEO_ID" 120 175 "BATCH/sources/camera/take.webm"
```

The recorder opens the watch page in an isolated Chrome session, records the selected tab's picture and sound, and saves a JSON trace of the player clock beside the WebM. Use ordinary playback for the selected source and intended use. If the automated recorder is unavailable, the included [manual tab recorder](../assets/recorder/recorder.html) accepts a browser-tab selection with shared audio. Record any playback or access blocker in the source manifest.

Verify speech at both ends and inspect the capture for ads, visible controls, frozen frames and audio gaps. If an otherwise playable watch page stops partway through a long passage, record shorter 25–35 second windows with 5–8 seconds of common speech. Align the overlapping audio before joining. Keep one continuous copy of the speech and cut both pictures on that same clock. Measure each take's picture bounds separately. Inspect the frames on both sides of the join to catch changes in player layout, then play it with sound. Retain both capture traces.

If audio scouting used a different edition, line up the same spoken words or correlate the audio at several points before binding the take. Use the [source clock and bind instructions](operator.md#batch-size-and-source-clocks), finish the edits, and play each decoded MP4 in the local review desk. Keep source recordings separate from the final exports and record the capture method and intended distribution scope.

## Run the selected batch

In the private show workspace, give this selection its own folder, for example `scouting/snipd/2026-12-09-top-three/`. Keep **catalog.json** there. At its top level record the Snipd show ID, publisher/feed, observed UTC time, ordering and scope. In its `episodes` array, include only the selected IDs in rank order. For each row:

- Use the same stable `id`, `title`, `date` and publisher `url` as the show's source catalog. For an RSS source, reuse the episode ID from the desk inventory or its `pipeline_sources.feed_items` reader, which derives IDs from publisher GUIDs. Record the Snipd episode ID, rank, reported count if available, official video URL and match evidence alongside these fields. Keep missing evidence explicit.
- Carry through existing train/holdout labels and authorized production inputs. The desk reads `transcript`, `transcripts`, inline `cues`, `enclosure`, `enclosure_type`, `media` and the verified media clock mapping as applicable. Rebase local file paths to the new catalog or use absolute paths. Keep watch-page URLs in the evidence fields. The `media` field takes the actual authorized media.

Only create the batch desk once. From the skill directory, substitute absolute paths, the real show slug, requested episode count and actual model ID:

```sh
python scripts/desk.py --workspace "BATCH" init --show SHOW_SLUG --title "SHOW TITLE" --catalog "BATCH/catalog.json" --limit 3
python scripts/desk.py --workspace "BATCH" go --model MODEL
```

Before the first Go, carry over the show's applicable clip quotas, local tool paths and authorized source settings into the batch desk. For its editorial brief, copy the show's active taste markdown (`scripts/taste.py --workspace SHOW active --profile PROFILE`) or the existing starter brief into this batch and point `starter_taste` in the batch settings to that file. Use a generic brief if the show has none. Leave the parent desk's catalog, session, feedback and settings in place.

Go freezes this batch's catalog and prepares the usual selector packets. Follow the skill's normal submit, finish, quality-check and review steps in **BATCH**. On a retry, reuse that workspace, catalog and model. The existing session resumes even if Snipd's live counts have changed. Use a new batch folder for a fresh ranking. Report ranked episodes, verified full-video links, completed clips and source gaps individually. Retain only the discovery evidence needed for this batch.

[Snipd MCP and authentication](https://www.snipd.com/mcp) · [Official tool reference](https://github.com/snipd-app/snipd-mcp#what-the-agent-can-do) · [Snipd data-use terms](https://www.snipd.com/terms-of-use) · [Desk source settings](operator.md)
