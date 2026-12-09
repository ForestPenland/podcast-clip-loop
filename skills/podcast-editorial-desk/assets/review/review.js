"use strict";
const $ = (id) => document.getElementById(id);
const choices = Array.from(document.querySelectorAll("[data-verdict]"));
const labels = {keep:"Keep", rework:"Rework", pass:"Pass"};
const state = {reviewer:"", clips:[], index:0, choice:"", markers:[], dirty:false, saving:false, pendingSave:null, hasFeedback:false};
try { state.reviewer = localStorage.getItem("editorial-reviewer") || ""; } catch {}
const current = () => state.clips[state.index];
const msg = (text) => { $("notice").textContent = text; };
const clock = (seconds) => {
  const n = Math.max(0, Math.floor(seconds || 0));
  const mm = Math.floor(n / 60);
  return String(mm).padStart(2,"0") + ":" + String(n % 60).padStart(2,"0");
};
async function api(path, body) {
  const opts = body ? {method:"POST", headers:{"Content-Type":"application/json","X-Desk-Request":"review"}, body:JSON.stringify(body)} : {};
  const response = await fetch(path, opts);
  const data = await response.json();
  if (!response.ok) {
    const err = new Error(data.error || "Could not contact the desk.");
    err.status = response.status;
    throw err;
  }
  return data;
}
function updateProgress() {
  const done = state.clips.filter(c => c.vote).length;
  $("progress-label").textContent = done + " of " + state.clips.length + " reviewed";
  $("progress").max = Math.max(state.clips.length, 1);
  $("progress").value = done;
}
function updatePosition() {
  $("position").textContent = (state.index + 1) + " / " + state.clips.length;
  $("prev").disabled = state.index === 0;
  $("next").disabled = state.index === state.clips.length - 1;
}
function updateHeadline() {
  const clip = current();
  $("clip-title").textContent = clip.title;
  $("wording-open").disabled = !clip.wording_version;
  const status = {works:"Works", rewrite:"Needs a rewrite"};
  $("wording-state").textContent = clip.wording ? "Saved · " + status[clip.wording.verdict] : "";
}
function openHeadline() {
  if (state.saving || !current()?.wording_version) return;
  if (!state.reviewer) { identity("wording"); return; }
  const clip = current();
  $("wording-title").textContent = clip.title;
  $("wording-form").querySelectorAll("[name=wording]").forEach(r => { r.checked = r.value === clip.wording?.verdict; });
  $("suggested-title").value = clip.wording?.suggested_title || "";
  $("wording-note").value = clip.wording?.note || "";
  $("wording-error").textContent = "";
  $("wording-reload").hidden = true;
  if (!$("wording-dialog").open) $("wording-dialog").showModal();
}
function updateSavedState() {
  const vote = current()?.vote;
  $("saved-state").textContent = state.dirty ? "Unsaved changes" : vote ? "Saved · revision " + vote.revision : "";
  $("reveal").hidden = !vote || state.dirty || Boolean($("attribution").textContent);
}
function markDirty() {
  state.dirty = true;
  $("attribution").textContent = "";
  updateSavedState();
}
function safeToLeave() {
  return !state.saving && (!state.dirty || window.confirm("Discard the unsaved changes to this review?"));
}
function drawChoices() {
  choices.forEach(b => b.setAttribute("aria-pressed", String(b.dataset.verdict === state.choice)));
}
function drawMarkers() {
  $("markers").replaceChildren();
  state.markers.forEach((m, i) => {
    const li = document.createElement("li"), jump = document.createElement("button"), body = document.createElement("span"), remove = document.createElement("button");
    jump.type = remove.type = "button";
    jump.textContent = clock(m.time);
    jump.setAttribute("aria-label", "Seek to " + clock(m.time));
    jump.onclick = () => { $("video").currentTime = m.time; $("video").focus(); };
    body.textContent = m.text;
    remove.textContent = "Remove";
    remove.setAttribute("aria-label", "Remove note at " + clock(m.time));
    remove.onclick = () => { state.markers.splice(i, 1); markDirty(); drawMarkers(); };
    li.append(jump, body, remove);
    $("markers").append(li);
  });
}
function appendMarker() {
  const text = $("marker-text").value.trim();
  if (!text) return;
  if (state.markers.length >= 100) throw new Error("This clip already has 100 timecoded notes.");
  state.markers.push({time:Math.round(($("video").currentTime || 0)*1000)/1000, text});
  $("marker-text").value = "";
  markDirty();
  drawMarkers();
}
function renderCard() {
  const clip = current();
  const video = $("video");
  $("card").hidden = !clip; $("empty").hidden = Boolean(clip);
  $("reviewer-open").textContent = state.reviewer || "Set reviewer";
  $("reviewer-open").setAttribute("aria-label", state.reviewer ? "Change reviewer, " + state.reviewer : "Set reviewer");
  updateProgress();
  state.dirty = false;
  if (!clip) return;
  updatePosition();
  updateHeadline();
  $("episode").textContent = [clip.episode, clip.date].filter(Boolean).join(" · ");
  $("episode").hidden = !$("episode").textContent;
  $("time").textContent = "00:00";
  video.pause();
  video.removeAttribute("poster");
  if (clip.poster) video.poster = clip.poster;
  if (clip.media) video.src = clip.media; else video.removeAttribute("src");
  video.load();
  video.hidden = !clip.media; $("no-media").hidden = Boolean(clip.media);
  $("save").disabled = $("save-next").disabled = !clip.media;
  $("marker-text").disabled = $("add-marker").disabled = !clip.media;
  state.choice = clip.vote?.verdict || "";
  $("note").value = clip.vote?.note || "";
  $("edit").value = clip.vote?.suggested_edit || "";
  $("marker-text").value = "";
  state.markers = (clip.vote?.markers || []).map(m => ({...m}));
  $("attribution").textContent = "";
  $("reload").hidden = true;
  drawChoices(); drawMarkers(); updateSavedState();
}
async function loadQueue(preserveKey, preserveDraft = false) {
  const data = await api("/api/queue?reviewer=" + encodeURIComponent(state.reviewer));
  state.clips = data.clips;
  state.hasFeedback = data.has_feedback;
  const found = state.clips.findIndex(c => c.key === preserveKey);
  const pending = state.clips.findIndex(c => !c.vote);
  state.index = found >= 0 ? found : Math.max(0, pending);
  $("show-title").textContent = data.title;
  document.title = data.title + " · Editorial Desk";
  if (preserveDraft && found >= 0 && !current().vote) {
    $("reviewer-open").textContent = state.reviewer;
    $("reviewer-open").setAttribute("aria-label", "Change reviewer, " + state.reviewer);
    updateProgress();
    updatePosition();
    updateHeadline();
    return true;
  }
  renderCard();
  return false;
}
function navigate(index) {
  if (index < 0 || index >= state.clips.length || index === state.index || !safeToLeave()) return;
  state.index = index; msg(""); renderCard(); window.scrollTo(0,0);
}
function identity(pendingSave = null) {
  if (state.saving) return;
  state.pendingSave = pendingSave;
  $("reviewer-name").value = state.reviewer;
  $("reviewer-dialog").showModal();
  $("reviewer-name").focus();
}
async function save(next) {
  if (state.saving || !current()?.media) return;
  if (!state.choice) { msg("Choose Keep, Rework, or Pass."); choices[0].focus(); return; }
  if (!state.reviewer) { identity(next); return; }
  state.saving = true; $("review-form").inert = true; $("save").disabled = $("save-next").disabled = true;
  try {
    appendMarker();
    const clip = current();
    clip.vote = await api("/api/vote", {key:clip.key, reviewer:state.reviewer, verdict:state.choice,
      revision:clip.vote?.revision || 0, note:$("note").value, suggested_edit:$("edit").value, markers:state.markers});
    state.hasFeedback = true;
    state.dirty = false; $("reload").hidden = true;
    updateProgress(); updateSavedState();
    let message = "Decision saved.";
    if (next) {
      const stillOpen = state.clips.findIndex((c,i) => i > state.index && !c.vote && c.media);
      const target = stillOpen >= 0 ? stillOpen : state.clips.findIndex(c => !c.vote && c.media);
      if (target >= 0) { state.index = target; renderCard(); window.scrollTo(0,0); }
      else message = "Decision saved. All available clips reviewed.";
    }
    msg(message);
  } catch (err) {
    msg(err.message);
    if (err.status === 409) $("reload").hidden = false;
  } finally { state.saving = false; $("review-form").inert = false; $("save").disabled = $("save-next").disabled = !current()?.media; }
}
function drawQueue() {
  const list = $("queue-list");
  list.replaceChildren();
  const f = $("filter").value;
  state.clips.forEach((clip,i) => {
    const verdict = clip.vote?.verdict;
    if (f !== "all" && !(f === "pending" && !verdict) && !(f === "reviewed" && verdict) && f !== verdict) return;
    const li = document.createElement("li"), b = document.createElement("button"), name = document.createElement("span"), badge = document.createElement("span");
    b.type = "button"; name.textContent = clip.title;
    badge.className = "verdict"; badge.textContent = labels[verdict] || "Unreviewed";
    b.onclick = () => { $("queue-dialog").close(); navigate(i); };
    b.append(name,badge); li.append(b); list.append(li);
  });
  if (!list.childElementCount) {
    const li = document.createElement("li"); li.textContent = "No clips match this filter."; list.append(li);
  }
  $("export").hidden = !state.reviewer || !state.hasFeedback;
  $("export").href = "/api/export?reviewer=" + encodeURIComponent(state.reviewer);
}
choices.forEach(b => b.onclick = () => {state.choice = b.dataset.verdict; markDirty(); drawChoices();});
["note","edit","marker-text"].forEach(id => $(id).oninput = markDirty);
$("add-marker").onclick = () => { try { appendMarker(); } catch (err) { msg(err.message); } };
$("marker-text").onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); $("add-marker").click(); } };
$("video").ontimeupdate = () => { $("time").textContent = clock($("video").currentTime); };
$("video").onerror = () => { if (current()?.media) msg("This browser could not play the local video. Check the file and codec."); };
$("prev").onclick = () => navigate(state.index - 1);
$("next").onclick = () => navigate(state.index + 1);
$("review-form").onsubmit = e => { e.preventDefault(); save(true); };
$("save").onclick = () => save(false);
$("reviewer-open").onclick = () => identity();
$("queue-open").onclick = () => { drawQueue(); $("queue-dialog").showModal(); };
$("filter").onchange = drawQueue;
$("wording-open").onclick = openHeadline;
$("wording-dialog").oncancel = e => { if (state.saving) e.preventDefault(); };
$("wording-form").onsubmit = async e => {
  e.preventDefault();
  if (state.saving) return;
  const clip = current(), form = e.currentTarget;
  const verdict = new FormData(form).get("wording");
  state.saving = true; form.inert = true;
  try {
    clip.wording = await api("/api/wording", {key:clip.key, wording_version:clip.wording_version,
      reviewer:state.reviewer, revision:clip.wording?.revision || 0, verdict,
      suggested_title:$("suggested-title").value, note:$("wording-note").value});
    state.hasFeedback = true;
    updateHeadline(); $("wording-dialog").close(); msg("Headline review saved.");
  } catch (err) {
    $("wording-error").textContent = err.message;
    $("wording-reload").hidden = err.status !== 409;
  } finally { state.saving = false; form.inert = false; }
};
$("wording-reload").onclick = async () => {
  try {
    const clip = current();
    const data = await api("/api/queue?reviewer=" + encodeURIComponent(state.reviewer));
    const latest = data.clips.find(c => c.key === clip.key);
    if (!latest?.wording_version) throw new Error("This export is no longer available. Close the dialog and reload the desk.");
    Object.assign(clip, {title:latest.title, wording_version:latest.wording_version, wording:latest.wording});
    state.hasFeedback = data.has_feedback;
    updateHeadline(); openHeadline();
  } catch (err) { $("wording-error").textContent = err.message; }
};
document.querySelectorAll("[data-close]").forEach(b => b.onclick = () => $(b.dataset.close).close());
$("identity-form").onsubmit = async e => {
  e.preventDefault();
  const name = $("reviewer-name").value.trim();
  if (!name) return;
  const pending = state.pendingSave;
  if (pending === null && state.reviewer !== name && !safeToLeave()) return;
  const changed = state.reviewer !== name, wasAnonymous = !state.reviewer;
  state.reviewer = name;
  try { localStorage.setItem("editorial-reviewer", name); } catch {}
  $("reviewer-dialog").close(); msg("");
  try {
    if (changed) {
      const retained = await loadQueue(pending !== null ? current()?.key : null, pending !== null && wasAnonymous);
      if (!retained && pending !== null && pending !== "wording") { msg("This reviewer has an existing decision. Check it before saving changes."); return; }
    }
    if (pending === "wording") openHeadline();
    else if (pending !== null) await save(pending);
  } catch (err) { msg(err.message); }
};
$("reveal").onclick = async () => {
  try {
    const data = await api("/api/reveal?reviewer=" + encodeURIComponent(state.reviewer) + "&key=" + current().key);
    $("attribution").textContent = [data.model || "Model unrecorded", data.run_id].filter(Boolean).join(" · ");
    $("reveal").hidden = true;
  } catch (err) { msg(err.message); }
};
$("reload").onclick = async () => {
  if (!safeToLeave()) return;
  try { await loadQueue(current()?.key); msg("Saved review reloaded."); } catch (err) { msg(err.message); }
};
window.addEventListener("beforeunload", e => { if (state.dirty) { e.preventDefault(); e.returnValue = ""; } });
loadQueue().catch(err => msg(err.message));
