"use strict";
(() => {
  const repo = "https://github.com/rtl-ai/silicon-arena";
  const source = "https://raw.githubusercontent.com/rtl-ai/silicon-arena/main/docs/leaderboard.json";
  const $ = id => document.getElementById(id);
  const fmt = n => n.toLocaleString("en-US");
  const baseline = 4069;
  const validInt = n => Number.isSafeInteger(n) && n > 0;
  const validSha = s => typeof s === "string" && /^[a-f0-9]{40}$/.test(s);
  const CHANNELS = ["GitHub","Search","OpenChallengeList","Project site","Social","Community","Other"];
  function validate(data) {
    if (data.schema_version !== 1 || data.challenge !== "inference-002" ||
        data.baseline !== baseline || !Array.isArray(data.records)) throw Error("contract");
    const seen = new Set(), paths = new Set();
    for (const r of data.records) {
      if (!validInt(r.pr) || !validInt(r.ci_run) || !validInt(r.cells) ||
          typeof r.author !== "string" || !/^[A-Za-z0-9][A-Za-z0-9-]{0,38}$/.test(r.author) || r.author.toLowerCase() === "rtl-ai" ||
          !/^submissions\/[A-Za-z0-9][A-Za-z0-9_-]{0,79}\/dot8\.sv$/.test(r.path) ||
          !validSha(r.merge_sha) || !validSha(r.head_sha) || !validSha(r.judge_sha) ||
          !/^[a-f0-9]{64}$/.test(r.rtl_sha256) ||
          r.reference_sha256 !== "a41f047a8bebbce72cf331b7fcad1d61d4f9e6e6ff6b854a1cbfbd1a274b3ab5" ||
          r.vectors_sha256 !== "10fdd1936a39fbfc1006889a8162b5be347cee37caa02ef5c6c587706f7d3b6a" ||
          r.vectors !== 75540 || r.exact_proof !== true || r.negative_control !== true ||
          !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(r.merged_at) ||
          !(r.model === null || (typeof r.model === "string" && /^[A-Za-z0-9 .+_-]{1,64} \(self-reported\)$/.test(r.model))) ||
          !(r.effort === undefined || r.effort === null || (typeof r.effort === "string" && /^[A-Za-z0-9][A-Za-z0-9 .+_-]{0,63}$/.test(r.effort))) ||
          !(r.discovery === undefined || r.discovery === null || CHANNELS.includes(r.discovery)) || seen.has(r.pr) || paths.has(r.path)) throw Error("record");
      seen.add(r.pr); paths.add(r.path);
    }
    return data.records.slice().sort((a,b) => a.cells-b.cells || a.merged_at.localeCompare(b.merged_at) || a.pr-b.pr);
  }
  function link(label, href) {
    const a = document.createElement("a");
    a.textContent = label; a.href = href; return a;
  }
  // Voluntary statements predating the structured fields, tied to original PR heads.
  const disclosures = new Map([
    ["d1c77e9ce89c0e253b2bfdab98cbc43221432704",31],
    ["aa918c1c6ddaca372ec33eecbe8aab556a56ff9d",34],
    ["9c75553d00287e68c0f47f43459f5db43414e982",36],
    ["03803eaf2d15ed395b56596aae972849f836b98b",38]
  ]);
  const credited = r => disclosures.get(r.head_sha) === r.pr;
  function render(records) {
    const fragment = document.createDocumentFragment();
    let rank = 0, last = null;
    records.forEach((r, i) => {
      if (r.cells !== last) rank = i + 1;
      last = r.cells;
      const row = document.createElement("tr");
      row.classList.toggle("winner",rank===1);
      row.insertCell().textContent = String(rank);
      const author = row.insertCell();
      author.append(link(r.author, "https://github.com/" + r.author), document.createElement("br"));
      const model = document.createElement("small");
      model.textContent = (r.model || (credited(r) ? "OpenAI Codex (self-reported)" : "Model not recorded"))
        + (r.effort ? " · effort " + r.effort : "") + (CHANNELS.includes(r.discovery) ? " · via " + r.discovery : ""); author.append(model);
      const cell = row.insertCell(); cell.className = "num"; cell.textContent = fmt(r.cells);
      const bar = document.createElement("div"), fill = document.createElement("span");
      bar.className = "bar"; fill.style.width = Math.min(100, 100*r.cells/baseline) + "%";
      bar.append(fill); cell.append(bar);
      const delta = row.insertCell(); delta.className = "num";
      const pct = 100*(r.cells/baseline-1);
      delta.textContent = (pct > 0 ? "+" : "") + pct.toFixed(2) + "%";
      row.insertCell().textContent = r.merged_at.slice(0,10);
      row.insertCell().append(link("PR #" + r.pr, repo + "/pull/" + r.pr), " · ",
        link("CI", repo + "/actions/runs/" + r.ci_run), " · ",
        link("RTL", repo + "/blob/" + r.merge_sha + "/" + r.path));
      fragment.append(row);
    });
    $("records").replaceChildren(fragment);
    $("gauge").style.width = Math.min(100, 100*(records[0]?.cells || 0)/baseline)+"%";
    $("best").textContent = records.length ? fmt(records[0].cells) : "—";
    $("reduction").textContent = records.length ? (100*(1-records[0].cells/baseline)).toFixed(2)+"%" : "—";

    $("contributors").textContent = fmt(new Set(records.map(r => r.author.toLowerCase())).size);
  }
  async function load(url, check) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 12000);
    try {
      const response = await fetch(url, {cache:"no-store", credentials:"omit", signal:controller.signal});
      if (!response.ok) throw Error("unavailable");
      return check(await response.json());
    } finally { clearTimeout(timer); }
  }
  async function current(file, check) {
    try { return [await load(source.replace("leaderboard.json",file),check), "Main branch"]; }
    catch { return [await load(file,check), "Deployed snapshot"]; }
  }
  current("leaderboard.json",validate).then(([all,origin]) => {
    $("entries").textContent = fmt(all.length);
    const accounts = new Map();
    const channels = new Map();
    for (const r of all) {
      const key = r.author.toLowerCase();
      if (!accounts.has(key)) accounts.set(key,r);
    }
    for (const r of [...all].sort((a,b)=>a.merged_at.localeCompare(b.merged_at))) {
      const key = r.author.toLowerCase();
      const channel = r.discovery || (r.pr === 36 && credited(r) ? "OpenChallengeList" : null);
      if (CHANNELS.includes(channel)
          && !channels.has(key)) channels.set(key,channel);
    }
    const refresh = () => render($("scope").selectedIndex ? [...accounts.values()] : all);
    $("scope").onchange = refresh;
    refresh();
    $("status").textContent = origin + " · Verified after merge";
    const counts = new Map();
    channels.forEach(channel => counts.set(channel, (counts.get(channel)||0)+1));
    $("discovery").textContent = channels.size
      ? [...counts].map(([name,count]) => name+" · "+count).join("   /   ")+" — one report per account."
      : "No optional discovery reports yet. Referral traffic cannot identify individual entrants.";
    if (all.some(r=>r.pr===36 && credited(r))) {
      $("discovery").append(" ",link("Source · PR #36 ↗",repo+"/pull/36"));
    }
  }).catch(() => { $("status").textContent = "Verified data unavailable. Check the repository."; });

  function experiments(data) {
    if (data.schema !== 1 || !Array.isArray(data.records)) throw Error("schema");
    for (const r of data.records) {
      if (!validInt(r.run) || !validInt(r.artifact) || !/^[a-f0-9]{64}$/.test(r.prompt)
          || typeof r.model !== "string" || !["Cloudflare","OpenRouter"].includes(r.provider)
          || !["schedule","workflow_dispatch"].includes(r.event) || typeof r.date !== "string"
          || !Array.isArray(r.attempts) || !r.attempts.length
          || r.attempts.some(x => !validInt(x) && !["model_error","rejected"].includes(x))) throw Error("log");
    }
    return data.records;
  }
  function row(id,values) {
    const tr = $(id).insertRow();
    values.forEach(value => tr.insertCell().append(value));
    return tr;
  }
  current("models.json",experiments).then(([all,origin]) => {
    for (const hash of new Set(all.map(r=>r.prompt))) {
      const dates=all.filter(r=>r.prompt===hash).map(r=>r.date.slice(0,10)).sort();
      $("prompt").add(new Option(hash.slice(0,8)+" · "+dates[0]+" – "+dates.at(-1),hash));
    }
    function refresh() {
      const logs = all.filter(r => (!$("provider").selectedIndex || r.provider === $("provider").value)
        && (!$("event").value || r.event === $("event").value)
        && (!$("prompt").value || r.prompt === $("prompt").value));
      const groups = new Map();
      $("history").replaceChildren();
      $("modelsBody").replaceChildren();
      let total = 0;
      logs.forEach(r => {
        if (!groups.has(r.model)) groups.set(r.model,{model:r.model,provider:r.provider,logs:0,first:0,scores:[],rejected:0,errors:0,best:Infinity});
        const g = groups.get(r.model);
        g.logs++;
        if (validInt(r.attempts[0])) g.first++;
        for (const x of r.attempts) {
          total++;
          if (validInt(x)) { g.scores.push(x); g.best=Math.min(g.best,x); }
          else if (x==="rejected") g.rejected++;
          else g.errors++;
        }
        const evidence = link(r.date.slice(0,10)+" ↗",repo+"/actions/runs/"+r.run);
        evidence.title = r.date+" · "+r.event;
        row("history",[evidence,r.model,r.prompt.slice(0,12),r.attempts.map(x=>validInt(x)?fmt(x):x).join(" → ")]);
      });
      [...groups.values()].sort((a,b)=>a.best-b.best || a.model.localeCompare(b.model)).forEach(g => {
        const n=g.scores.length, replies=n+g.rejected;
        const title=document.createElement("div"), sub=document.createElement("small");
        sub.textContent=g.provider;
        title.append(g.model.split("/").pop().replace(/:free$/,""),document.createElement("br"),sub);
        row("modelsBody",[title,n?fmt(g.best):"—",n?fmt(Math.round(g.scores.reduce((a,b)=>a+b,0)/n)):"—",
          replies?n+" / "+replies+" · "+(100*n/replies).toFixed(1)+"%":"—",g.first+" / "+g.logs+" · "+(100*g.first/g.logs).toFixed(1)+"%",g.rejected,g.errors]);
      });
      $("summary").textContent = origin+" · "+groups.size+" models · "+logs.length+" logs · "+total+" attempts";
    }
    for (const id of ["provider","event","prompt"]) $(id).onchange=refresh;
    refresh();
  }).catch(()=> { $("summary").textContent="Model logs unavailable."; });
})();
