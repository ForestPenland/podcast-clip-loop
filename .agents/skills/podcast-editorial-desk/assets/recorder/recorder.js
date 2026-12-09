(() => {
  "use strict";
  const el = id => document.getElementById(id);
  const preview = el("preview"), start = el("start"), stop = el("stop"), save = el("save");
  let stream, recorder, localUrl, savedUrl, interval, isFile = false;
  const say = message => { el("status").textContent = message; };
  function clearSource() {
    if (stream) stream.getTracks().forEach(track => track.stop());
    stream = undefined;
    preview.pause(); preview.srcObject = null; preview.removeAttribute("src"); preview.load();
    if (localUrl) URL.revokeObjectURL(localUrl);
    localUrl = undefined; isFile = false; start.disabled = true;
  }
  function finish() { if (recorder?.state === "recording") recorder.stop(); }
  el("tab").addEventListener("click", async () => {
    clearSource();
    try {
      const capture = await navigator.mediaDevices.getDisplayMedia({
        video:{displaySurface:"browser"}, audio:{echoCancellation:false,noiseSuppression:false,autoGainControl:false},
        surfaceSwitching:"exclude", selfBrowserSurface:"exclude"
      });
      stream = capture;
      if (capture.getVideoTracks()[0]?.getSettings().displaySurface !== "browser" || !capture.getAudioTracks().length) {
        clearSource(); throw Error("Choose a browser tab with Share tab audio enabled.");
      }
      preview.muted = true; preview.srcObject = capture; await preview.play();
      capture.getVideoTracks()[0].addEventListener("ended", () => {
        if (recorder?.state === "recording") finish();
        else { clearSource(); say("Tab sharing ended."); }
      },{once:true});
      start.disabled = false; say("Tab picture and audio are ready.");
    } catch (error) { clearSource(); say(error.message); }
  });
  el("file").addEventListener("change", async event => {
    clearSource();
    const file = event.target.files[0];
    if (!file) return;
    localUrl = URL.createObjectURL(file); isFile = true; preview.muted = false;
    preview.onloadedmetadata = () => { if (isFile) { start.disabled = false; say("Local video ready. Seek to the start of your excerpt."); } };
    preview.src = localUrl;
  });
  start.addEventListener("click", async () => {
    start.disabled = true;
    try {
      if (isFile) {
        if (preview.ended) preview.currentTime=0;
        stream = preview.captureStream(); await preview.play();
      }
      if (!stream?.getVideoTracks().length || !stream.getAudioTracks().length) throw Error("This source must have picture and audio.");
      const mimeType=["video/webm;codecs=vp9,opus","video/webm;codecs=vp8,opus","video/webm"].find(t=>MediaRecorder.isTypeSupported(t));
      if (!mimeType) throw Error("This browser cannot record a WebM with audio. Open the recorder in desktop Chrome or Edge.");
      const chunks=[];
      recorder=new MediaRecorder(stream,{mimeType,videoBitsPerSecond:6500000,audioBitsPerSecond:192000});
      recorder.ondataavailable=e=>{ if (e.data.size) chunks.push(e.data); };
      recorder.onstop=()=>{
        clearInterval(interval); const blob=new Blob(chunks,{type:mimeType});
        if (savedUrl) URL.revokeObjectURL(savedUrl);
        if (blob.size) { savedUrl=URL.createObjectURL(blob); save.href=savedUrl; save.hidden=false; }
        stop.disabled=true; el("tab").disabled=false; el("file").disabled=false;
        clearSource(); el("file").value="";
        say(blob.size ? "Recording ready to save." : "No recording data arrived. Choose the source again.");
      };
      recorder.onerror=e=>{say(e.error?.message || "Recording failed."); finish();};
      save.hidden=true; el("tab").disabled=true; el("file").disabled=true; stop.disabled=false;
      recorder.start(250);
      const since=performance.now(); el("clock").value="0:00"; say("Recording picture and audio.");
      interval=setInterval(()=>{
        const s=Math.floor((performance.now()-since)/1000);
        el("clock").value=Math.floor(s/60)+":"+String(s%60).padStart(2,"0");
        if(s>=180) finish();
      },250);
      if(isFile) preview.addEventListener("ended",finish,{once:true});
    } catch (error) { clearSource(); say(error.message); }
  });
  stop.addEventListener("click",finish);
  addEventListener("pagehide",()=>{finish(); if(stream) stream.getTracks().forEach(track=>track.stop());});
})();
