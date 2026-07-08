/* IBD Research Lab — 프론트엔드 로직 */
const $ = (id) => document.getElementById(id);
const API = "";

/* ── 시계 ── */
setInterval(() => {
  $("clock").textContent = new Date().toLocaleTimeString("ko-KR", { hour12: false });
}, 1000);

/* ── 탭 전환 (클릭 + F1~F5 키) ── */
const tabs = document.querySelectorAll("#tabs button");
function activate(screen) {
  tabs.forEach((b) => b.classList.toggle("active", b.dataset.screen === screen));
  document.querySelectorAll(".screen").forEach((s) =>
    s.classList.toggle("active", s.id === "screen-" + screen));
}
tabs.forEach((b) => b.addEventListener("click", () => activate(b.dataset.screen)));
const FKEYS = { F1: "extract", F2: "pipeline", F3: "altdata", F4: "dd", F5: "deck",
                F6: "mkt", F7: "news", F8: "eqty", F9: "bond", F10: "deal" };
document.addEventListener("keydown", (e) => {
  if (FKEYS[e.key]) { e.preventDefault(); activate(FKEYS[e.key]); }
});

/* ── 상태바 헬스체크 ── */
fetch(API + "/api/health").then((r) => r.json()).then((h) => {
  $("st-api").innerHTML = 'API: <span class="ok">ONLINE</span>';
  $("st-ocr").innerHTML = h.ocr_available
    ? 'OCR: <span class="ok">TESSERACT READY</span>'
    : 'OCR: <span class="bad">OFF (영역 감지만)</span>';
  $("st-cv").textContent = "OpenCV: " + h.opencv;
}).catch(() => { $("st-api").innerHTML = 'API: <span class="bad">OFFLINE</span>'; });

/* ── 공통 헬퍼 ── */
async function post(url, formData, spinId, errId) {
  $(spinId).classList.add("on");
  $(errId).textContent = "";
  try {
    const res = await fetch(API + url, { method: "POST", body: formData || new FormData() });
    if (!res.ok) throw new Error((await res.json()).detail || res.statusText);
    return await res.json();
  } catch (e) {
    $(errId).textContent = "ERROR: " + e.message;
    throw e;
  } finally {
    $(spinId).classList.remove("on");
  }
}
async function sampleAsFile(name) {
  const blob = await (await fetch(API + "/api/samples/" + name)).blob();
  return new File([blob], name, { type: "image/png" });
}
const b64img = (b64) => "data:image/png;base64," + b64;
const fmt = (v) => (v === null || v === undefined) ? "—"
  : typeof v === "number" ? v.toLocaleString() : v;

/* ══ F1 EXTRACT ══ */
let lastTables = null;
async function runExtract(file) {
  const fd = new FormData();
  fd.append("file", file);
  fd.append("page", Math.max(0, ($("extract-page").value | 0) - 1));
  fd.append("do_ocr", $("extract-ocr").checked);
  const r = await post("/api/extract/table", fd, "extract-spin", "extract-err");
  $("extract-img").src = b64img(r.overlay_png_b64);
  lastTables = r.tables;
  let html = `<div class="kv">
    <span class="k">감지된 표</span><span class="v">${r.n_tables}개</span>
    <span class="k">텍스트 블록</span><span class="v">${r.n_text_blocks}개</span>
    <span class="k">OCR</span><span class="v">${r.ocr_enabled ? "ON" : "OFF"}</span>
    ${r.pdf_pages ? `<span class="k">PDF 페이지</span><span class="v">${r.page + 1} / ${r.pdf_pages}</span>` : ""}
  </div>`;
  for (const t of r.tables) {
    html += `<p style="margin-top:10px;color:var(--amber)">TABLE ${t.id} — ${t.n_rows}행 × ${t.n_cols}열</p>`;
    html += '<table class="data">';
    t.data.forEach((row, ri) => {
      html += "<tr>" + row.map((c) =>
        ri === 0 ? `<th>${c || "·"}</th>` : `<td>${c || "·"}</td>`).join("") + "</tr>";
    });
    html += "</table>";
  }
  if (!r.tables.length) html += '<p class="hint">격자형 표가 감지되지 않았습니다. 텍스트 블록 감지 결과는 오버레이 참조.</p>';
  $("extract-out").innerHTML = html;
  $("btn-extract-csv").style.display = r.tables.length ? "inline-block" : "none";
}
$("extract-file").addEventListener("change", (e) => e.target.files[0] && runExtract(e.target.files[0]));
$("btn-extract-run").addEventListener("click", () => {
  const f = $("extract-file").files[0];
  if (f) runExtract(f); else $("extract-err").textContent = "파일을 먼저 선택하세요.";
});
$("btn-extract-sample").addEventListener("click", async () =>
  runExtract(await sampleAsFile("ir_alpha_semicon.png")));
$("btn-extract-csv").addEventListener("click", () => {
  if (!lastTables) return;
  let csv = "";
  lastTables.forEach((t) => {
    csv += `Table ${t.id}\n`;
    t.data.forEach((row) => { csv += row.map((c) => `"${(c || "").replace(/"/g, '""')}"`).join(",") + "\n"; });
    csv += "\n";
  });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob(["﻿" + csv], { type: "text/csv" }));
  a.download = "extracted_tables.csv";
  a.click();
});

/* ══ F2 PIPELINE ══ */
function renderPipeline(r) {
  let html = `<div class="kv" style="margin-bottom:8px">
    <span class="k">처리 기업</span><span class="v">${r.n_companies}개사</span>
    <span class="k">추출 데이터포인트</span><span class="v">${r.n_datapoints}개</span>
    <span class="k">BEAT / INLINE / MISS</span>
    <span class="v"><span class="pos">${r.verdict_summary.BEAT || 0}</span> / ${r.verdict_summary.INLINE || 0} / <span class="neg">${r.verdict_summary.MISS || 0}</span></span>
  </div>`;
  html += `<table class="data"><tr><th>COMPANY</th><th>METRIC</th><th>Q1</th><th>Q2</th><th>QoQ %</th><th>CONSENSUS</th><th>SURPRISE %</th><th>VERDICT</th></tr>`;
  for (const row of r.table) {
    const qoqCls = row.qoq_pct > 0 ? "pos" : row.qoq_pct < 0 ? "neg" : "";
    const surCls = row.surprise_pct > 0 ? "pos" : row.surprise_pct < 0 ? "neg" : "";
    const vCls = (row.verdict || "").toLowerCase();
    html += `<tr><td>${row.company}</td><td>${row.metric}</td>
      <td class="num">${fmt(row.prev_q)}</td><td class="num">${fmt(row.curr_q)}</td>
      <td class="num ${qoqCls}">${fmt(row.qoq_pct)}</td>
      <td class="num">${fmt(row.consensus)}</td>
      <td class="num ${surCls}">${fmt(row.surprise_pct)}</td>
      <td><span class="badge ${vCls}">${row.verdict || "—"}</span></td></tr>`;
  }
  html += "</table>";
  html += '<p style="margin-top:12px;color:var(--amber)">PER-COMPANY EXTRACTION OVERLAY</p><div class="grid2">';
  for (const d of r.details) {
    html += `<div><p class="hint">${d.company} — 표 ${d.n_tables}개, 지표 ${d.metrics_found.length}개 추출</p>
      <img class="result-img" src="${b64img(d.overlay_png_b64)}"></div>`;
  }
  html += "</div>";
  $("pipeline-out").innerHTML = html;
}
$("btn-pipeline-run").addEventListener("click", async () =>
  renderPipeline(await post("/api/pipeline/run", null, "pipeline-spin", "pipeline-err")));
$("pipeline-files").addEventListener("change", async (e) => {
  const fd = new FormData();
  [...e.target.files].forEach((f) => fd.append("files", f));
  renderPipeline(await post("/api/pipeline/run", fd, "pipeline-spin", "pipeline-err"));
});

/* ══ F3 ALTDATA ══ */
async function runTanks(file) {
  const fd = new FormData();
  if (file) fd.append("file", file);
  const r = await post("/api/altdata/tanks", fd, "tanks-spin", "tanks-err");
  $("tanks-img").src = b64img(r.overlay_png_b64);
  let html = `<div class="kv" style="margin-top:8px">
    <span class="k">감지 탱크</span><span class="v">${r.n_tanks}기</span>
    <span class="k">평균 저장률 추정</span><span class="v">${(r.avg_fill_estimate * 100).toFixed(1)}%</span>
    <span class="k">시그널</span><span class="v" style="color:var(--yellow)">${r.signal}</span></div>`;
  html += '<table class="data"><tr><th>#</th><th>반지름(px)</th><th>그림자비율</th><th>저장률 추정</th></tr>';
  r.tanks.forEach((t, i) => {
    const cls = t.fill_estimate > 0.6 ? "pos" : t.fill_estimate < 0.3 ? "neg" : "";
    html += `<tr><td>${i + 1}</td><td class="num">${t.radius}</td>
      <td class="num">${(t.shadow_ratio * 100).toFixed(1)}%</td>
      <td class="num ${cls}">${(t.fill_estimate * 100).toFixed(0)}%</td></tr>`;
  });
  html += "</table>";
  $("tanks-out").innerHTML = html;
}
$("btn-tanks-sample").addEventListener("click", () => runTanks(null));
$("tanks-file").addEventListener("change", (e) => e.target.files[0] && runTanks(e.target.files[0]));

async function runVehicles(file) {
  const fd = new FormData();
  if (file) fd.append("file", file);
  const r = await post("/api/altdata/vehicles", fd, "veh-spin", "veh-err");
  $("veh-img").src = b64img(r.overlay_png_b64);
  $("veh-out").innerHTML = `<div class="kv" style="margin-top:8px">
    <span class="k">감지 차량</span><span class="v">${r.n_vehicles}대</span>
    <span class="k">활용</span><span class="v">${r.occupancy_note}</span></div>`;
}
$("btn-veh-sample").addEventListener("click", () => runVehicles(null));
$("veh-file").addEventListener("change", (e) => e.target.files[0] && runVehicles(e.target.files[0]));

/* ══ F4 DD ══ */
async function runDD(file, sampleName) {
  const fd = new FormData();
  if (file) fd.append("file", file);
  if (sampleName) fd.append("sample", sampleName);
  const r = await post("/api/dd/analyze", fd, "dd-spin", "dd-err");
  $("dd-img").src = b64img(r.overlay_png_b64);
  const q = r.quality;
  let html = `<p><span class="badge ${r.status === "PASS" ? "pass" : "review"}">${r.status}</span></p>
  <div class="kv" style="margin-top:10px">
    <span class="k">기울기</span><span class="v">${r.skew_angle_deg}° ${r.deskew_applied ? "(보정됨)" : ""}</span>
    <span class="k">선명도</span><span class="v ${q.sharpness_ok ? "pos" : "neg"}">${q.sharpness} ${q.sharpness_ok ? "OK" : "LOW"}</span>
    <span class="k">대비</span><span class="v ${q.contrast_ok ? "pos" : "neg"}">${q.contrast} ${q.contrast_ok ? "OK" : "LOW"}</span>
    <span class="k">서명</span><span class="v ${r.n_signatures ? "pos" : "neg"}">${r.n_signatures}건 감지</span>
    <span class="k">도장</span><span class="v ${r.n_stamps ? "pos" : "neg"}">${r.n_stamps}건 감지</span>
    <span class="k">체크박스</span><span class="v">${r.n_checkboxes}개 (체크 ${r.checkboxes.filter((b) => b.checked).length})</span>
    <span class="k">pHash</span><span class="v" style="font-size:10px">${r.phash.slice(0, 32)}…</span>
  </div>`;
  html += r.issues.length
    ? '<ul class="issues">' + r.issues.map((i) => `<li>${i}</li>`).join("") + "</ul>"
    : '<p class="okmsg" style="margin-top:8px">모든 검사 통과 — 이슈 없음</p>';
  $("dd-out").innerHTML = html;
}
$("btn-dd-signed").addEventListener("click", () => runDD(null, "dd_contract_scan.png"));
$("btn-dd-unsigned").addEventListener("click", () => runDD(null, "dd_contract_unsigned.png"));
$("dd-file").addEventListener("change", (e) => e.target.files[0] && runDD(e.target.files[0], null));

/* ══ F5 DECK ══ */
function renderDeck(r) {
  let html = "";
  if (r.duplicates.length) {
    html += '<p style="color:var(--red)">DUPLICATE ALERT</p><table class="data"><tr><th>SLIDE A</th><th>SLIDE B</th><th>HAMMING</th><th>판정</th></tr>';
    r.duplicates.forEach((d) => {
      html += `<tr><td>${d.a}</td><td>${d.b}</td><td class="num">${d.hamming}</td><td class="neg">${d.verdict}</td></tr>`;
    });
    html += "</table>";
  } else {
    html += '<p class="okmsg">중복 슬라이드 없음</p>';
  }
  html += '<div class="grid2" style="margin-top:12px">';
  for (const s of r.slides) {
    html += `<div class="panel"><div class="panel-head">${s.name}
        <span class="badge ${s.status === "PASS" ? "pass" : "review"}">${s.status}</span></div>
      <div class="panel-body">
      <img class="result-img" src="${b64img(s.overlay_png_b64)}">
      <div class="kv" style="margin-top:8px">
        <span class="k">해상도</span><span class="v ${s.resolution_ok ? "pos" : "neg"}">${s.resolution[0]}×${s.resolution[1]}</span>
        <span class="k">선명도</span><span class="v ${s.sharpness_ok ? "pos" : "neg"}">${s.sharpness}</span>
        <span class="k">표 / 차트막대 / 로고후보</span><span class="v">${s.n_tables} / ${s.n_chart_bars} / ${s.n_logo_candidates}</span>
      </div>
      ${s.issues.length ? '<ul class="issues">' + s.issues.map((i) => `<li>${i}</li>`).join("") + "</ul>" : ""}
      </div></div>`;
  }
  html += "</div>";
  $("deck-out").innerHTML = html;
}
$("btn-deck-sample").addEventListener("click", async () =>
  renderDeck(await post("/api/deck/audit", null, "deck-spin", "deck-err")));
$("deck-files").addEventListener("change", async (e) => {
  const fd = new FormData();
  [...e.target.files].forEach((f) => fd.append("files", f));
  renderDeck(await post("/api/deck/audit", fd, "deck-spin", "deck-err"));
});
