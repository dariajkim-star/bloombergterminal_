/* IBD Research Lab — 시장데이터 확장 (F6 MKT ~ XLS) */
/* 차트 팔레트: dataviz 검증 통과 (L밴드/채도/CVD ΔE42/대비) */
const PAL = ["#e65100", "#0288d1", "#d81b60"];
const INK = "#8a8a8a", GRID = "#222222";
const charts = {};

// 외부 텍스트(RSS 뉴스 제목, Yahoo 회사 정보)를 innerHTML에 넣기 전 이스케이프.
// 백엔드 XML 파서가 &lt;를 <로 풀어서 넘기므로 여기서 막지 않으면 제목 속 HTML이 실행된다.
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
// 링크는 http/https만 허용 (javascript: 등 차단)
const safeUrl = (u) => (/^https?:\/\//i.test(String(u ?? "").trim()) ? String(u).trim() : "#");

function lineChart(canvasId, labels, datasets, opts = {}) {
  if (charts[canvasId]) charts[canvasId].destroy();
  const ctx = $(canvasId).getContext("2d");
  charts[canvasId] = new Chart(ctx, {
    type: "line",
    data: {
      labels,
      datasets: datasets.map((d, i) => ({
        borderColor: d.color || PAL[i % PAL.length],
        backgroundColor: d.color || PAL[i % PAL.length],
        borderWidth: 2, pointRadius: 0, pointHitRadius: 12,
        pointHoverRadius: 5, tension: 0.1, spanGaps: true, ...d,
      })),
    },
    options: {
      responsive: true, maintainAspectRatio: false, animation: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: {
          display: datasets.length > 1,
          labels: { color: INK, boxWidth: 10, boxHeight: 10, font: { family: "IBM Plex Mono", size: 11 } },
        },
        tooltip: {
          backgroundColor: "#141414", borderColor: "#2a2a2a", borderWidth: 1,
          titleColor: "#e8e8e8", bodyColor: "#e8e8e8",
          titleFont: { family: "IBM Plex Mono" }, bodyFont: { family: "IBM Plex Mono" },
        },
      },
      scales: {
        x: { ticks: { color: INK, maxTicksLimit: 10, font: { family: "IBM Plex Mono", size: 10 } },
             grid: { color: GRID } },
        y: { ticks: { color: INK, font: { family: "IBM Plex Mono", size: 10 } },
             grid: { color: GRID },
             title: opts.yTitle
               ? { display: true, text: opts.yTitle, color: INK, font: { family: "IBM Plex Mono", size: 10 } }
               : undefined },
      },
    },
  });
}

function drawSpark(canvas, values) {
  const dpr = window.devicePixelRatio || 1;
  const w = 90, h = 26;
  canvas.width = w * dpr; canvas.height = h * dpr;
  const c = canvas.getContext("2d");
  c.scale(dpr, dpr);
  const min = Math.min(...values), max = Math.max(...values);
  const up = values[values.length - 1] >= values[0];
  c.strokeStyle = up ? "#00e676" : "#ff5252"; // 폴라리티 status 색
  c.lineWidth = 1.5;
  c.beginPath();
  values.forEach((v, i) => {
    const x = (i / (values.length - 1)) * (w - 4) + 2;
    const y = max === min ? h / 2 : h - 3 - ((v - min) / (max - min)) * (h - 6);
    if (i === 0) c.moveTo(x, y); else c.lineTo(x, y);
  });
  c.stroke();
}

async function getJSON(url, spinId, errId) {
  if (spinId) $(spinId).classList.add("on");
  if (errId) $(errId).textContent = "";
  try {
    const res = await fetch(API + url);
    if (!res.ok) throw new Error((await res.json()).detail || res.statusText);
    return await res.json();
  } catch (e) {
    if (errId) $(errId).textContent = "ERROR: " + e.message;
    throw e;
  } finally {
    if (spinId) $(spinId).classList.remove("on");
  }
}

/* ══ F6 MKT ══ */
let mktSymbols = null; // null = 기본 워치리스트

async function loadQuotes() {
  const qs = mktSymbols ? "?symbols=" + encodeURIComponent(mktSymbols.join(",")) : "";
  const r = await getJSON("/api/market/quotes" + qs, "mkt-spin", "mkt-err");
  $("mkt-asof").textContent = r.source;
  let html = '<div class="tablewrap"><table class="data"><tr>' +
    "<th>SYMBOL</th><th>NAME</th><th>LAST</th><th>CHG</th><th>CHG%</th>" +
    "<th>VOLUME</th><th>VOL×5D</th><th>10D</th><th>AS OF</th></tr>";
  for (const q of r.quotes) {
    if (q.error) {
      html += `<tr><td>${q.symbol}</td><td colspan="8" class="neg">${q.error}</td></tr>`;
      continue;
    }
    const cls = q.chg > 0 ? "pos" : q.chg < 0 ? "neg" : "";
    const surge = q.vol_surge && q.vol_surge >= 2 ? ' <span class="neg">급증</span>' : "";
    html += `<tr class="clickable" data-sym="${q.symbol}" data-label="${q.label}">
      <td>${q.symbol}</td><td>${q.label}</td>
      <td class="num">${fmt(q.last)}</td>
      <td class="num ${cls}">${q.chg > 0 ? "+" : ""}${fmt(q.chg)}</td>
      <td class="num ${cls}">${q.chg_pct > 0 ? "+" : ""}${q.chg_pct}%</td>
      <td class="num">${q.volume ? q.volume.toLocaleString() : "—"}</td>
      <td class="num">${q.vol_surge ? q.vol_surge + "x" + surge : "—"}</td>
      <td><canvas class="spark" data-spark="${q.spark.join(",")}"></canvas></td>
      <td>${q.asof}</td></tr>`;
  }
  html += "</table></div>";
  $("mkt-out").innerHTML = html;
  document.querySelectorAll("#mkt-out canvas.spark").forEach((cv) =>
    drawSpark(cv, cv.dataset.spark.split(",").map(Number)));
  document.querySelectorAll("#mkt-out tr.clickable").forEach((tr) =>
    tr.addEventListener("click", () => loadMktChart(tr.dataset.sym, tr.dataset.label)));
  // 상단 티커바 라이브 갱신
  const strip = r.quotes.filter((q) => !q.error).slice(0, 6).map((q) => {
    const c = q.chg_pct >= 0 ? "up" : "dn";
    return `<span class="tk">${q.label} <span class="${c}">${fmt(q.last)} ${q.chg_pct > 0 ? "+" : ""}${q.chg_pct}%</span></span>`;
  }).join("");
  if (strip) $("ticker").innerHTML = strip;
}

async function loadMktChart(sym, label) {
  $("mkt-chart-title").textContent = `PRICE CHART — ${label} (${sym}) · 6M`;
  const r = await getJSON(`/api/market/history?symbol=${encodeURIComponent(sym)}&period=6mo`, "mkt-spin", "mkt-err");
  lineChart("mkt-chart", r.series.map((s) => s.date.slice(0, 10)),
    [{ label: sym, data: r.series.map((s) => s.close) }]);
}

$("btn-mkt-refresh").addEventListener("click", () => loadQuotes().catch(() => {}));
$("btn-mkt-add").addEventListener("click", () => {
  const s = $("mkt-add").value.trim();
  if (!s) return;
  if (!mktSymbols) mktSymbols = ["005930.KS", "^KS11", "KRW=X", "CL=F", "^TNX", "BTC-USD"];
  mktSymbols.push(s);
  loadQuotes().catch(() => {});
});
setInterval(() => {
  if ($("screen-mkt").classList.contains("active") && $("mkt-auto").checked)
    loadQuotes().catch(() => {});
}, 60000);

/* ══ F7 NEWS ══ */
async function loadNews(cat, q) {
  const url = q ? `/api/news/headlines?q=${encodeURIComponent(q)}`
                : `/api/news/headlines?category=${cat}`;
  const r = await getJSON(url, "news-spin", "news-err");
  let html = `<p class="hint">"${esc(r.query)}" — ${esc(r.n)}건 · ${esc(r.source)}</p>`;
  for (const it of r.items) {
    const age = it.age_min === null ? "—"
      : it.age_min < 60 ? `${it.age_min}분 전`
      : it.age_min < 1440 ? `${Math.floor(it.age_min / 60)}시간 전`
      : `${Math.floor(it.age_min / 1440)}일 전`;
    const hot = it.age_min !== null && it.age_min < 60 ? " hot" : "";
    html += `<div class="newsitem"><span class="age${hot}">${age}</span>
      <a href="${esc(safeUrl(it.link))}" target="_blank" rel="noopener">${esc(it.title)}</a>
      <span class="src">${esc(it.source)}</span></div>`;
  }
  $("news-out").innerHTML = html;
}
document.querySelectorAll(".newscat").forEach((b) =>
  b.addEventListener("click", () => {
    document.querySelectorAll(".newscat").forEach((x) => x.classList.remove("active"));
    b.classList.add("active");
    loadNews(b.dataset.cat).catch(() => {});
  }));
$("btn-news-search").addEventListener("click", () => {
  const q = $("news-q").value.trim();
  if (q) loadNews(null, q).catch(() => {});
});
$("news-q").addEventListener("keydown", (e) => {
  if (e.key === "Enter") $("btn-news-search").click();
});

/* ══ F8 EQTY ══ */
function money(v, currency) {
  if (v === null || v === undefined) return "—";
  const abs = Math.abs(v);
  const unit = abs >= 1e12 ? [1e12, "T"] : abs >= 1e9 ? [1e9, "B"] : abs >= 1e6 ? [1e6, "M"] : [1, ""];
  return (v / unit[0]).toLocaleString(undefined, { maximumFractionDigits: 1 }) + unit[1] + (currency ? " " + currency : "");
}

async function loadEquity() {
  const ticker = $("eqty-ticker").value.trim();
  if (!ticker) return;
  const p = await getJSON(`/api/company/profile?ticker=${encodeURIComponent(ticker)}`, "eqty-spin", "eqty-err");
  const v = p.valuation, c = p.consensus;
  const upCls = (c.upside_pct || 0) >= 0 ? "pos" : "neg";
  $("eqty-profile").innerHTML = `
    <p style="color:var(--amber);font-size:15px">${esc(p.name)}
      <span class="hint">${esc(p.sector)} · ${esc(p.industry)}</span></p>
    <div class="statgrid">
      <div class="stat"><div class="sk">PRICE</div><div class="sv">${fmt(p.price)} ${p.currency || ""}</div></div>
      <div class="stat"><div class="sk">MKT CAP</div><div class="sv">${money(p.market_cap, p.currency)}</div></div>
      <div class="stat"><div class="sk">PER (T/F)</div><div class="sv">${fmt(v.per_trailing)} / ${fmt(v.per_forward)}</div></div>
      <div class="stat"><div class="sk">PBR</div><div class="sv">${fmt(v.pbr)}</div></div>
      <div class="stat"><div class="sk">EV/EBITDA</div><div class="sv">${fmt(v.ev_ebitda)}</div></div>
      <div class="stat"><div class="sk">BETA</div><div class="sv">${fmt(v.beta)}</div></div>
      <div class="stat"><div class="sk">TARGET (컨센서스)</div><div class="sv">${fmt(c.target_mean)}</div></div>
      <div class="stat"><div class="sk">UPSIDE</div><div class="sv ${upCls}">${c.upside_pct === null ? "—" : (c.upside_pct > 0 ? "+" : "") + c.upside_pct + "%"}</div></div>
      <div class="stat"><div class="sk">RECOMMENDATION</div><div class="sv">${esc(c.rec_label || "—")} <span class="hint">(${fmt(c.rec_mean)} · ${c.n_analysts || 0}명)</span></div></div>
      <div class="stat"><div class="sk">52W RANGE</div><div class="sv" style="font-size:13px">${fmt(p.range_52w.low)} ~ ${fmt(p.range_52w.high)}</div></div>
      <div class="stat"><div class="sk">내부자/기관 지분</div><div class="sv" style="font-size:13px">${fmt(p.ownership.insiders_pct)}% / ${fmt(p.ownership.institutions_pct)}%</div></div>
    </div>
    <p class="hint">${esc(p.summary)}</p>`;

  $("eqty-chart-title").textContent = `PRICE — ${ticker} · 1Y`;
  getJSON(`/api/company/chart?ticker=${encodeURIComponent(ticker)}`, null, "eqty-err")
    .then((ch) => lineChart("eqty-chart", ch.series.map((s) => s.date.slice(0, 10)),
      [{ label: ticker, data: ch.series.map((s) => s.close) }]))
    .catch(() => {});

  getJSON(`/api/company/financials?ticker=${encodeURIComponent(ticker)}`, null, "eqty-err")
    .then((f) => {
      let html = '<div class="tablewrap"><table class="data"><tr><th>기간</th><th>매출</th><th>YoY%</th><th>영업이익</th><th>OPM%</th><th>순이익</th><th>EBITDA</th></tr>';
      for (const a of f.annual) {
        const yoyCls = (a.revenue_yoy_pct || 0) >= 0 ? "pos" : "neg";
        html += `<tr><td>${a.period}</td>
          <td class="num">${money(a.revenue)}</td>
          <td class="num ${yoyCls}">${a.revenue_yoy_pct ?? "—"}</td>
          <td class="num">${money(a.operating_income)}</td>
          <td class="num">${a.op_margin_pct ?? "—"}</td>
          <td class="num">${money(a.net_income)}</td>
          <td class="num">${money(a.ebitda)}</td></tr>`;
      }
      $("eqty-fin").innerHTML = html + "</table></div>";
    }).catch(() => {});
}
$("btn-eqty-go").addEventListener("click", () => loadEquity().catch(() => {}));
$("eqty-ticker").addEventListener("keydown", (e) => { if (e.key === "Enter") loadEquity().catch(() => {}); });

$("btn-comps-go").addEventListener("click", async () => {
  const t = $("comps-tickers").value.trim();
  if (!t) return;
  const r = await getJSON(`/api/company/comps?tickers=${encodeURIComponent(t)}`, "comps-spin", "eqty-err");
  const cols = ["NAME", "PX_LAST", "CUR_MKT_CAP", "PE_RATIO", "PE_RATIO_FWD", "PX_TO_BOOK_RATIO", "EV_TO_EBITDA", "DVD_YLD", "BETA"];
  const heads = ["NAME", "PRICE", "MKT CAP", "PER", "PER(F)", "PBR", "EV/EBITDA", "DVD%", "BETA"];
  let html = `<div class="tablewrap"><table class="data"><tr><th>TICKER</th>${heads.map((h) => `<th>${h}</th>`).join("")}</tr>`;
  for (const row of r.table) {
    html += `<tr><td>${row.ticker}</td>` + cols.map((cName) => {
      const val = row[cName];
      return `<td class="num">${cName === "CUR_MKT_CAP" ? money(val) : fmt(val)}</td>`;
    }).join("") + "</tr>";
  }
  const s = r.stats;
  html += `<tr style="border-top:2px solid var(--amber-dim)"><td>MEDIAN</td><td></td><td></td><td></td>
    <td class="num" style="color:var(--yellow)">${s.PE_RATIO ? s.PE_RATIO.median : "—"}</td>
    <td class="num" style="color:var(--yellow)">${s.PE_RATIO_FWD ? s.PE_RATIO_FWD.median : "—"}</td>
    <td class="num" style="color:var(--yellow)">${s.PX_TO_BOOK_RATIO ? s.PX_TO_BOOK_RATIO.median : "—"}</td>
    <td class="num" style="color:var(--yellow)">${s.EV_TO_EBITDA ? s.EV_TO_EBITDA.median : "—"}</td><td></td><td></td></tr>`;
  $("comps-out").innerHTML = html + "</table></div>";
});

/* ══ F9 BOND ══ */
let bondLoaded = false;
async function loadBonds() {
  if (bondLoaded) return;
  bondLoaded = true;
  try {
    const y = await getJSON("/api/bonds/yield_curve", "bond-spin", "bond-err");
    const order = ["latest", "1m_ago", "1y_ago"];
    const names = { latest: "현재", "1m_ago": "1개월 전", "1y_ago": "1년 전" };
    const mats = y.curves.latest.points.map((p) => p.maturity_yr);
    lineChart("curve-chart", mats.map((m) => (m < 1 ? Math.round(m * 12) + "M" : m + "Y")),
      order.filter((k) => y.curves[k]).map((k, i) => ({
        label: `${names[k]} (${y.curves[k].date})`,
        data: mats.map((m) => {
          const pt = y.curves[k].points.find((pp) => pp.maturity_yr === m);
          return pt ? pt.yield_pct : null;
        }),
        color: PAL[i],
      })), { yTitle: "yield %" });
    $("bond-badge").innerHTML = `<span class="badge ${y.spread_2s10s_bp < 0 ? "review" : "pass"}">2s10s ${y.spread_2s10s_bp}bp</span>`;
    $("curve-out").innerHTML = `<div class="kv" style="margin-top:8px">
      <span class="k">커브 형태</span><span class="v">${y.curve_shape}</span>
      <span class="k">한국 10Y</span><span class="v">${y.kr_10y ? y.kr_10y.yield_pct + "% (" + y.kr_10y.date + ")" : "—"}</span>
      <span class="k">출처</span><span class="v">${y.source}</span></div>`;
  } catch (e) { /* 에러는 err div에 표시됨 */ }

  try {
    const s = await getJSON("/api/bonds/credit_spreads", "credit-spin", "credit-err");
    const order = ["IG_OAS", "BBB_OAS", "HY_OAS"];
    const dates = s.series.HY_OAS.map((p) => p.date);
    lineChart("credit-chart", dates,
      order.map((k, i) => ({
        label: k.replace("_OAS", ""),
        data: s.series[k].map((p) => p.bp),
        color: PAL[i],
      })), { yTitle: "OAS bp" });
    let html = '<table class="data" style="margin-top:8px"><tr><th>등급</th><th>OAS(bp)</th><th>1M 변화(bp)</th></tr>';
    for (const row of s.summary) {
      const cls = (row.chg_1m_bp || 0) > 0 ? "neg" : "pos"; // 스프레드 확대 = 크레딧 악화
      html += `<tr><td>${row.name.replace("_OAS", "")}</td>
        <td class="num">${row.oas_bp}</td>
        <td class="num ${cls}">${row.chg_1m_bp > 0 ? "+" : ""}${row.chg_1m_bp ?? "—"}</td></tr>`;
    }
    html += `</table><p class="hint">${s.note}</p>`;
    $("credit-out").innerHTML = html;
  } catch (e) { /* 에러는 err div에 표시됨 */ }
}

$("btn-iss-go").addEventListener("click", async () => {
  const r = await getJSON(`/api/bonds/issuance_estimate?rating=${$("iss-rating").value}&maturity_yr=${$("iss-tenor").value}`, null, "bond-err");
  $("iss-out").innerHTML = `<div class="statgrid">
    <div class="stat"><div class="sk">국채 ${r.maturity_yr}Y (보간)</div><div class="sv">${r.treasury_base_pct}%</div></div>
    <div class="stat"><div class="sk">${r.rating} 스프레드</div><div class="sv">+${r.credit_spread_pct}%p</div></div>
    <div class="stat"><div class="sk">추정 발행금리</div><div class="sv" style="color:var(--amber)">${r.est_coupon_pct}%</div></div>
  </div><p class="hint">${r.note}</p>`;
});

/* ══ F10 DEAL ══ */
let dealLoaded = false;
function leagueHtml(rows) {
  let html = '<table class="data"><tr><th>#</th><th>ADVISOR</th><th>USD mn</th><th>건수</th></tr>';
  for (const r of rows.slice(0, 10)) {
    html += `<tr><td>${r.rank}</td><td>${r.advisor}</td>
      <td class="num">${r.value_usd_m.toLocaleString()}</td><td class="num">${r.n_deals}</td></tr>`;
  }
  return html + "</table>";
}
async function loadDeals(sector) {
  const ma = await getJSON(`/api/deals/ma${sector ? "?sector=" + sector : ""}`);
  if (!dealLoaded) {
    const lg = await getJSON("/api/deals/league");
    $("league-ma").innerHTML = leagueHtml(lg.ma_advisory);
    $("league-und").innerHTML = leagueHtml(lg.underwriting) + `<p class="hint">${lg.method}</p>`;
    const sel = $("deal-sector");
    ma.sectors.forEach((sc) => {
      const o = document.createElement("option");
      o.value = sc; o.textContent = sc; sel.appendChild(o);
    });
    const ipo = await getJSON("/api/deals/ipo");
    let h = `<p class="hint">평균 첫날 수익률 ${ipo.avg_first_day_return_pct}%</p>
      <div class="tablewrap"><table class="data"><tr><th>상장일</th><th>기업</th><th>거래소</th><th>공모가</th><th>규모(USDmn)</th><th>첫날%</th><th>현재%</th><th>주관사</th></tr>`;
    for (const i of ipo.ipos) {
      const c1 = i.first_day_return_pct >= 0 ? "pos" : "neg";
      const c2 = i.current_vs_offer_pct >= 0 ? "pos" : "neg";
      h += `<tr><td>${i.listed}</td><td>${i.company}</td><td>${i.exchange}</td>
        <td class="num">${i.offer_price.toLocaleString()} ${i.currency}</td>
        <td class="num">${i.deal_size_usd_m.toLocaleString()}</td>
        <td class="num ${c1}">${i.first_day_return_pct > 0 ? "+" : ""}${i.first_day_return_pct}</td>
        <td class="num ${c2}">${i.current_vs_offer_pct > 0 ? "+" : ""}${i.current_vs_offer_pct}</td>
        <td>${i.bookrunners.join(", ")}</td></tr>`;
    }
    $("deal-ipo-out").innerHTML = h + "</table></div>";
    const dcm = await getJSON("/api/deals/dcm");
    let h2 = '<div class="tablewrap"><table class="data"><tr><th>발행일</th><th>발행사</th><th>종류</th><th>등급</th><th>규모(USDmn)</th><th>만기</th><th>쿠폰%</th><th>스프레드bp</th></tr>';
    for (const b of dcm.issues) {
      h2 += `<tr><td>${b.priced}</td><td>${b.issuer}</td><td>${b.type}</td><td>${b.rating}</td>
        <td class="num">${b.size_usd_m.toLocaleString()}</td><td class="num">${b.tenor_yr}Y</td>
        <td class="num">${b.coupon_pct}</td><td class="num">${b.spread_bp}</td></tr>`;
    }
    $("deal-dcm-out").innerHTML = h2 + "</table></div>";
  }
  const st = ma.ev_ebitda_stats;
  $("deal-stats").textContent = st.n
    ? `EV/EBITDA — 중앙값 ${st.median}x · 평균 ${st.mean}x · 범위 ${st.min}~${st.max}x (${st.n}건)`
    : "해당 조건 딜 없음";
  let html = '<div class="tablewrap"><table class="data"><tr><th>공시일</th><th>TARGET</th><th>ACQUIRER</th><th>섹터</th><th>EV(USDmn)</th><th>EV/EBITDA</th><th>지분%</th><th>대가</th><th>상태</th><th>매수측 자문</th><th>매도측 자문</th></tr>';
  for (const d of ma.deals) {
    const stCls = d.status === "Completed" ? "pos" : d.status === "Withdrawn" ? "neg" : "";
    html += `<tr><td>${d.announced}</td><td>${d.target}</td><td>${d.acquirer}</td><td>${d.sector}</td>
      <td class="num">${d.ev_usd_m.toLocaleString()}</td><td class="num">${d.ev_ebitda}x</td>
      <td class="num">${d.stake_pct}</td><td>${d.payment}</td><td class="${stCls}">${d.status}</td>
      <td>${d.advisors_buy.join(", ")}</td><td>${d.advisors_sell.join(", ")}</td></tr>`;
  }
  $("deal-ma-out").innerHTML = html + "</table></div>";
  dealLoaded = true;
}
$("deal-sector").addEventListener("change", (e) => loadDeals(e.target.value).catch(() => {}));

/* ══ XLS ══ */
let xlsRows = null;
function normTicker(raw) {
  // "005930 KS Equity" → 005930.KS / "AAPL US Equity" → AAPL
  let t = raw.replace(/\s+(equity|index|comdty|curncy|govt)$/i, "").trim();
  const m = t.match(/^(\S+)\s+(KS|KQ)$/i);
  if (m) return m[1] + "." + m[2].toUpperCase();
  return t.replace(/\s+US$/i, "");
}
function renderXlsTable(rows) {
  if (!rows || !rows.length) return '<p class="hint">결과 없음</p>';
  const cols = Object.keys(rows[0]);
  let html = `<div class="tablewrap"><table class="data"><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join("")}</tr>`;
  for (const r of rows) {
    html += `<tr>${cols.map((c) => `<td class="num">${esc(fmt(r[c]))}</td>`).join("")}</tr>`;
  }
  return html + "</table></div>";
}
async function runXls() {
  const cmd = $("xls-cmd").value.trim();
  $("xls-err").textContent = "";
  $("btn-xls-csv").style.display = "none";
  xlsRows = null;
  const fnMatch = cmd.match(/^(BDP|BDH|BDS|BQL)/i);
  if (!fnMatch) { $("xls-err").textContent = "지원 함수: BDP / BDH / BDS / BQL"; return; }
  const fn = fnMatch[1].toUpperCase();
  $("xls-spin").classList.add("on");
  try {
    if (fn === "BQL") {
      // BQL(...)는 바깥 괄호 제거, "BQL: ..."는 접두어만 제거
      const q = /^BQL\s*\(/i.test(cmd)
        ? cmd.replace(/^BQL\s*\(\s*/i, "").replace(/\)\s*$/, "")
        : cmd.replace(/^BQL\s*:\s*/i, "");
      const res = await fetch(API + "/api/excel/bql", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: q }),
      });
      if (!res.ok) throw new Error((await res.json()).detail);
      const r = await res.json();
      xlsRows = r.table;
      $("xls-out").innerHTML = `<p class="hint">BQL: ${esc(r.query)}</p>` + renderXlsTable(r.table);
      $("btn-xls-csv").style.display = "inline-block";
    } else {
      const args = [...cmd.matchAll(/"([^"]*)"|'([^']*)'/g)].map((m) => m[1] !== undefined ? m[1] : m[2]);
      if (!args.length) throw new Error('인자를 따옴표로 감싸세요: BDP("AAPL","PX_LAST")');
      const ticker = encodeURIComponent(normTicker(args[0]));
      if (fn === "BDP") {
        const r = await getJSON(`/api/excel/bdp?ticker=${ticker}&field=${encodeURIComponent(args[1] || "PX_LAST")}`);
        xlsRows = [r];
        $("xls-out").innerHTML = `<div class="statgrid"><div class="stat">
          <div class="sk">${esc(r.ticker)} · ${esc(r.field)}</div>
          <div class="sv" style="color:var(--amber)">${fmt(r.value)}</div></div></div>`;
      } else if (fn === "BDH") {
        const field = args[1] || "PX_LAST", start = args[2] || "", end = args[3] || "";
        const qs = start ? `&start=${start}&end=${end}` : "&period=1y";
        const r = await getJSON(`/api/excel/bdh?ticker=${ticker}&field=${encodeURIComponent(field)}${qs}`);
        xlsRows = r.rows;
        $("xls-out").innerHTML = `<p class="hint">${esc(r.ticker)} · ${esc(r.field)} · ${esc(r.n)}개 관측치 (최근 20개 표시, 전체는 CSV)</p>`
          + renderXlsTable(r.rows.slice(-20));
        $("btn-xls-csv").style.display = "inline-block";
      } else {
        const r = await getJSON(`/api/excel/bds?ticker=${ticker}&item=${encodeURIComponent(args[1] || "FINANCIALS_ANNUAL")}`);
        xlsRows = r.rows;
        $("xls-out").innerHTML = `<p class="hint">${esc(r.ticker)} · ${esc(r.item)}</p>` + renderXlsTable(r.rows);
        $("btn-xls-csv").style.display = "inline-block";
      }
    }
  } catch (e) {
    $("xls-err").textContent = "ERROR: " + e.message;
  } finally {
    $("xls-spin").classList.remove("on");
  }
}
$("btn-xls-run").addEventListener("click", runXls);
$("xls-cmd").addEventListener("keydown", (e) => { if (e.key === "Enter") runXls(); });
document.querySelectorAll(".xls-ex").forEach((b) =>
  b.addEventListener("click", () => { $("xls-cmd").value = b.textContent; runXls(); }));
$("btn-xls-csv").addEventListener("click", () => {
  if (!xlsRows || !xlsRows.length) return;
  const cols = Object.keys(xlsRows[0]);
  const csv = cols.join(",") + "\n"
    + xlsRows.map((r) => cols.map((c) => r[c]).join(",")).join("\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob(["﻿" + csv], { type: "text/csv" }));
  a.download = "terminal_data.csv";
  a.click();
});

$("xls-guide").innerHTML = `
<p class="hint">엑셀에서 애드인 없이 아래 수식을 붙여넣으면 이 서버에서 데이터를 직접 가져옵니다 (서버 실행 중이어야 함).</p>
<p style="color:var(--amber);margin-top:10px">현재가 (블룸버그 BDP 대응)</p>
<code class="xl">=NUMBERVALUE(WEBSERVICE("http://localhost:8600/api/excel/bdp?ticker=AAPL&amp;field=PX_LAST&amp;format=text"))</code>
<p style="color:var(--amber);margin-top:10px">삼성전자 PER</p>
<code class="xl">=NUMBERVALUE(WEBSERVICE("http://localhost:8600/api/excel/bdp?ticker=005930.KS&amp;field=PE_RATIO&amp;format=text"))</code>
<p style="color:var(--amber);margin-top:10px">시계열 CSV (BDH 대응) — 데이터 &gt; 웹에서 가져오기(파워쿼리)</p>
<code class="xl">http://localhost:8600/api/excel/bdh?ticker=CL=F&amp;field=PX_LAST&amp;start=2026-01-01&amp;end=2026-07-01&amp;format=csv</code>
<p style="color:var(--amber);margin-top:10px">지원 필드</p>
<code class="xl">PX_LAST PX_VOLUME CUR_MKT_CAP PE_RATIO PE_RATIO_FWD PX_TO_BOOK_RATIO EV_TO_EBITDA
DVD_YLD BETA PX_HIGH_52WK PX_LOW_52WK TARGET_PRICE REC_CONSENSUS NAME SECTOR INDUSTRY
TOT_REVENUE EBITDA TOT_DEBT FCF</code>
<p class="hint" style="margin-top:8px">WEBSERVICE()는 Windows 엑셀 2013+ 전용. F9로 재계산. 무료 소스(Yahoo Finance) 특성상 15~20분 지연 시세.</p>`;

/* ── 탭 진입 시 지연 로드 ── */
document.querySelectorAll("#tabs button").forEach((b) =>
  b.addEventListener("click", () => {
    const s = b.dataset.screen;
    if (s === "mkt" && !$("mkt-out").innerHTML) loadQuotes().catch(() => {});
    if (s === "news" && !$("news-out").innerHTML) loadNews("macro").catch(() => {});
    if (s === "bond") loadBonds();
    if (s === "deal" && !dealLoaded) loadDeals().catch(() => {});
  }));

/* 시작 시 상단 티커바를 라이브 데이터로 교체 */
loadQuotes().catch(() => {});
