"use strict";

const $ = (selector, parent = document) => parent.querySelector(selector);
const esc = value => String(value).replace(/[&<>"']/g, char => ({"&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"})[char]);
const num = value => value.toLocaleString("ko-KR");
const won = value => `${num(value)}원`;
const levels = {minimum:"최소", recommended:"권장", high:"최고"};
const games = {fortnite:"Fortnite", valorant:"VALORANT"};
const parts = {cpu:"CPU", gpu:"GPU", ram:"RAM", storage:"SSD", psu:"파워", board:"보드", case:"케이스"};
const states = {PASS:"조건 충족", FAIL:"조건 미충족", UNKNOWN:"확인 필요"};
const checks = {
  availability:"가상 판매 상태", socket:"CPU 소켓", ddr:"메모리 규격", ram_slots:"메모리 슬롯", ram_capacity:"메모리 용량 한도",
  initial_boot:"기본 구성 부팅 가정", psu_watt:"파워 정격 출력", gpu_connectors:"GPU 전원 커넥터", cpu_power:"CPU 보조 전원",
  gpu_length:"GPU 길이", gpu_height:"GPU 높이", gpu_thickness:"GPU 두께", gpu_size:"케이스 장착 여유",
  psu_fit:"파워 장착 공간", board_fit:"메인보드 장착 규격", storage_fit:"SSD 인터페이스", storage_ports:"SATA 포트·전원",
  storage_bay:"드라이브 베이", cpu_game:"게임 CPU 사양", gpu_game:"게임 GPU 사양", game_ram:"게임 RAM 사양",
  game_vram:"게임 VRAM 사양", game_storage:"게임 저장장치 사양", directx:"DirectX", os:"운영체제",
  os_build:"운영체제 빌드", tpm_enabled:"TPM 활성화", tpm_version:"TPM 버전", secure_boot:"보안 부팅", instruction_support:"CPU 명령어"
};
const starters = [
  ["비용 비교", "40만원으로 포트나이트 권장 사양을 맞춰줘", "M3 17h4v4H3z M10 11h4v10h-4z M17 4h4v17h-4z"],
  ["장착 호환성", "PC004에 GTX 960을 장착할 수 있어?", "M4 6h16v12H4z M8 18v3m4-3v3m4-3v3 M8 10h8v4H8z"],
  ["교체 제한", "파워 교체 없이 30만원으로 발로란트 할 수 있어?", "M13 2 5 14h6l-1 8 9-13h-7z"]
];
const initial = () => ({mode:"",game:null,level:"recommended",budget:null,excluded:[],pc:null,focusPc:null,gpu:null,limit:3});
let context = initial();
const thread = $("#thread");
const message = $("#message");

function budgetIn(text) {
  const cleaned = text.replaceAll(",", "");
  const man = cleaned.match(/(\d+(?:\.\d+)?)\s*만(?:\s*(\d)\s*천)?/);
  if (man) return Math.round(Number(man[1])*10000 + Number(man[2] || 0)*1000);
  const single = cleaned.match(/(\d+)\s*(천\s*원|원)|(?:예산(?:은|을|이)?\s*)(\d{4,})|\b(\d{5,})\b/);
  if (!single) return null;
  return Number(single[1] || single[3] || single[4]) * (/천/.test(single[2] || "") ? 1000 : 1);
}
function modelIn(text) {
  const token=text.match(/(?:gtx|rtx|rx|gt)[\s-]*\d{3,4}(?:\s*(?:super|ti|xt|슈퍼|수퍼))?/i)?.[0];
  const normalize=s=>s.toLowerCase().replace(/^(geforce|radeon)/,"").replace(/[\s-]/g,"").replace(/슈퍼|수퍼/,"super");
  return Object.entries(snapshot.gpus).find(([id,gpu])=>text.includes(id.toLowerCase()) ||
    (token && normalize(gpu.gpu_chip)===normalize(token)))?.[0];
}
function respond(raw, previous) {
  const text = raw.toLowerCase().replace(/\s+/g," ").trim();
  const next = {...previous, excluded:[...previous.excluded]};
  const game = /포트나이트|포나|포트나잇|fortnite/.test(text) ? "fortnite" : /발로란트|발로|valorant/.test(text) ? "valorant" : null;
  let budget = budgetIn(text);
  if (budget !== null && /(?:만원|만\s*원|천\s*원|원)(?:만|을|을\s*더)?\s*(?:더\s*)?(?:늘려|올려|추가|줄여|낮춰|빼)/.test(text) && !/(?:으로|로)\s*(?:늘려|올려|줄여|낮춰)/.test(text)) {
    if (previous.budget === null) return {ctx:previous,text:"기준 예산이 아직 없어요. 변경 후 총예산을 알려주세요."};
    budget=previous.budget+(/줄여|낮춰|빼/.test(text)?-budget:budget);
  }
  if (budget !== null && (!Number.isSafeInteger(budget) || budget<=0 || /-\s*\d/.test(text)))
    return {ctx:previous,text:"총예산을 0원보다 큰 금액으로 알려주세요."};
  const pcMatch = text.match(/\bpc\s*0*(\d+)\b/i) || text.match(/피씨\s*0*(\d+)/);
  const gpu = modelIn(text);
  const level = /최소\s*사양|저사양/.test(text) ? "minimum" : /최고|고사양|고급|에픽|144\s*(?:fps|프레임)/.test(text) ? "high" : /권장/.test(text) ? "recommended" : null;
  const price = /본체\s*(?:가격|값)|가장\s*싼\s*(?:매물|본체)|(?:저렴|저가).*매물|매물.*(?:가격순|싼\s*순)/.test(text) && !game;
  const requestedTab = /근거|출처|왜|검증|이유/.test(text) ? "checks" : /부품\s*(?:구성|목록)|구성\s*보여|뭘\s*바꿔/.test(text) ? "parts" : "cost";
  const exclusion = /(없이|제외|금지|그대로|유지|말고|하지\s*마|안\s*(?:바|갈)|안\s*하)/.test(text);
  const release = /허용|해제|바꿔도|교체해도/.test(text);
  const kinds = Object.entries({psu:/파워|전원공급|psu/,gpu:/그래픽|gpu/,ram:/램|ram|메모리/,storage:/ssd|저장장치/}).filter(([,re])=>re.test(text)).map(([k])=>k);
  const unknownGpu = /\b(?:gtx|rtx|rx)\s*[- ]?\d/i.test(text) && !gpu;
  if (unknownGpu || /배그|배틀그라운드|오버워치|리그\s*오브|롤(?:은|을|도|로|\s|$)|minecraft|마인크래프트|사이버펑크/.test(text))
    return {ctx:previous, text:"이 요청에 맞는 데모 데이터가 없어요. 게임은 Fortnite와 VALORANT를 비교할 수 있고, GPU 장착은 데이터셋에 수록된 모델로 확인할 수 있어요."};
  if (/(cpu|메인보드|케이스).{0,6}(교체|바꿔)/i.test(text) && !exclusion)
    return {ctx:previous,text:"이 데모에서는 CPU, 메인보드, 케이스를 고정해요. GPU, RAM, SSD, 파워 교체 조건으로 비교할 수 있어요."};
  if (game) {
    next.game = game;
    if (previous.mode !== "game") next.pc = null;
    next.mode = "game";
  }
  if (budget !== null) next.budget = budget;
  if (level) next.level = level;
  if (pcMatch) next.pc = `PC${pcMatch[1].padStart(3,"0")}`;
  if (gpu) next.gpu = gpu;
  if (release) next.excluded = next.excluded.filter(k=>!kinds.includes(k));
  else if (exclusion) next.excluded = [...new Set([...next.excluded,...kinds])];
  if (price) {next.mode="price"; next.pc=null;}
  if (gpu || (!game && /장착|끼울|꽂|호환/.test(text) && (pcMatch || previous.mode !== "game"))) next.mode="fit";
  if (!next.mode && (pcMatch || /그래픽카드|gpu/.test(text))) next.mode="fit";
  if (!next.mode && (budget !== null || level || /게임|예산|추천/.test(text))) next.mode="game";
  const count = text.match(/(\d+)\s*(?:개|대)/);
  if (count) next.limit=Math.max(1,Math.min(snapshot.listings.length,Number(count[1])));
  if (/전체\s*(?:후보|매물)|다른\s*매물/.test(text)) next.pc=null;
  const recognized = game || budget !== null || level || pcMatch || gpu || price || (kinds.length && (exclusion || release)) ||
    requestedTab !== "cost" || count || /게임|장착|호환|예산|추천|전체 후보|다른 매물|후보 비교/.test(text);
  if (!recognized || !next.mode)
    return {ctx:previous,text:"게임 구성, 본체 가격, GPU 장착 여부를 확인할 수 있어요. 예를 들어 “40만원으로 포트나이트 권장 사양을 맞춰줘”라고 물어보세요."};
  if (next.pc && !snapshot.fit[next.pc]) return {ctx:{...next,pc:null},text:`${next.pc}은 판매 가능한 시연 매물에서 찾지 못했어요. 다른 매물 번호를 알려주세요.`};
  if (next.mode === "fit") {
    if (!next.pc && !pcMatch && previous.focusPc) next.pc=previous.focusPc;
    if (!next.pc || !next.gpu) return {ctx:next,text:!next.pc?"어느 매물에 장착할까요? PC004처럼 매물 번호를 알려주세요.":"장착할 그래픽카드 모델을 알려주세요. 예를 들어 GTX 960을 입력할 수 있어요."};
    return {ctx:next,kind:"fit"};
  }
  if (next.mode === "price") return {ctx:next,kind:"price"};
  if (!next.game) return {ctx:next,text:"어떤 게임을 실행할까요? 포트나이트와 발로란트 중 하나를 알려주세요."};
  if (next.budget === null) return {ctx:next,text:`${games[next.game]} ${levels[next.level]} 사양으로 볼게요. 본체와 교체 부품을 합쳐 얼마까지 생각하세요?`};
  return {ctx:next,kind:"game",tab:requestedTab};
}
function moneyMetric(label,value) {
  return `<div><small>${label}</small><strong>${num(value)}<span class="unit">원</span></strong></div>`;
}
function reasons(row) {
  return Object.entries(row.checks).filter(([,s])=>s!=="PASS").map(([key,s])=>`${checks[key] || key} ${states[s]}`);
}
function checkList(row) {
  return Object.entries(row.checks).map(([key,s])=>`<div class="check"><span>${esc(checks[key] || key)}</span><span>${states[s]}</span></div>`).join("");
}
function source(id) {
  const data=snapshot.sources[id];
  if (!data) return "";
  const title = data.url.startsWith("https://") ? `<a href="${esc(data.url)}" target="_blank" rel="noopener noreferrer">${esc(data.title)} ↗</a>` : esc(data.title);
  return `<div class="source"><b>${title}</b><p>${esc(data.location)}</p></div>`;
}
function excludedBy(row,ctx) {
  const list=reasons(row);
  if (row.total>ctx.budget) list.push(`예산 ${won(row.total-ctx.budget)} 초과`);
  for (const k of ctx.excluded) if (row.upgrades.includes(k)) list.push(`${parts[k]} 교체 제한`);
  return list;
}
function disclosure(rows,ctx) {
  if (!rows.length) return "";
  return `<details><summary>다른 예시 구성의 제외·미확인 사유 (${rows.length})</summary>${rows.map(r=>
    `<div class="item"><b>${r.id} · ${won(r.total)}</b><p>${esc(excludedBy(r,ctx).join(" · "))}</p></div>`).join("")}</details>`;
}
function chart(rows,ctx,selected) {
  const colors={base:"본체",gpu:"GPU",ram:"RAM",storage:"SSD",psu:"파워"};
  const scale=Math.max(ctx.budget,...rows.map(r=>r.total),1);
  const bars=rows.map(r=>{
    const segments=["base",...r.upgrades].map(k=>`<i class="${k}" style="width:${100*(k==="base"?r.base:r.config[k].cost)/scale}%"></i>`).join("");
    return `<button type="button" class="chart-row" data-pc="${r.id}" aria-pressed="${selected===r.id}" aria-label="${r.id} 구성 보기 ${won(r.total)}"><span class="pc">${r.id}</span><span class="track" style="--budget:${100*ctx.budget/scale}%">${segments}</span><span class="amount">${won(r.total)}</span></button>`;
  }).join("");
  return `<div class="legend">${Object.keys(colors).filter(k=>k==="base" || rows.some(r=>r.upgrades.includes(k))).map(k=>`<span class="key"><i class="${k}"></i>${colors[k]}</span>`).join("")}</div>${bars}<p class="hint">점선은 예산 ${won(ctx.budget)}입니다. 매물 행을 누르면 상세 구성이 바뀝니다.</p>`;
}
function gameAnswer(host,ctx,initialTab) {
  const examples=snapshot.goals[`${ctx.game}_${ctx.level}`].filter(r=>!ctx.pc || r.id===ctx.pc);
  const pass=examples.filter(r=>!excludedBy(r,ctx).length);
  const held=examples.filter(r=>!pass.includes(r));
  const limits=ctx.excluded.map(k=>`${parts[k]} 유지`).join(" · ");
  const scope=`${games[ctx.game]} ${levels[ctx.level]} · 예산 ${won(ctx.budget)}${limits ? " · "+limits : ""}`;
  if (!pass.length) {
    host.innerHTML=`<p class="answer">${examples.length?"현재 조건을 충족하는 시연 구성이 없어요.":"이 매물에는 해당 게임의 시연 구성이 준비되어 있지 않아요."}</p><div class="result"><p class="scope">${scope} · 예시 ${examples.length}개</p>${disclosure(held,ctx)}</div>`;
    return;
  }
  const best=pass[0];
  let selected=(initialTab!=="cost" && pass.find(r=>r.id===ctx.focusPc)) || best, tab=initialTab;
  ctx.focusPc=selected.id;
  host.innerHTML=`<p class="answer">이 조건을 충족한 예시 중 <b>${best.id}</b>의 총비용이 <b>${won(best.total)}</b>으로 가장 낮아요. ${best.upgrades.length?best.upgrades.map(k=>parts[k]).join("·")+" 교체 비용을 포함한 금액이에요.":"기존 부품을 그대로 사용할 수 있어요."}</p><p class="scope">${scope} · 준비된 구성 ${examples.length}개 비교</p><div class="result"></div>`;
  const panel=$(".result",host);
  function render() {
    const r=selected;
    let content;
    if (tab==="cost") content=chart(pass,ctx,r.id)+disclosure(held,ctx);
    else if (tab==="parts") content=Object.entries(r.config).map(([k,p])=>
      `<div class="part"><small>${parts[k]}</small><div>${p.cost?`<p>${esc(p.before)} →</p>`:""}<b>${esc(p.after)}</b></div><small>${p.cost?won(p.cost):"유지"}</small></div>`).join("");
    else {
      const ids=new Set([ctx.game==="fortnite"?"SRC_FN":"SRC_VAL",...Object.values(r.config).map(p=>p.source)]);
      const rules=snapshot.rules.filter(rule=>rule.game===ctx.game && rule.level===ctx.level);
      content=`<p class="sub">가상 부팅 및 케이스 조건을 적용한 고정 구성 검사입니다.</p>${checkList(r)}<details><summary>검사 기준 및 출처</summary>${rules.map(rule=>`<p class="code">${esc(rule.id)} · ${esc(rule.location)}</p>`).join("")}${[...ids].map(source).join("")}</details>`;
    }
    panel.innerHTML=`<div class="result-head"><h3>${r.id} 구성 분석</h3><span class="badge">예시 조건 충족</span></div><div class="sub">${esc(r.cpu)} · ${esc(r.config.gpu.after)}</div><div class="metrics">${moneyMetric("최종 비용",r.total)}${moneyMetric("본체 가격",r.base)}${moneyMetric("교체 비용",r.extra)}</div><p class="sub">예산 잔액 ${won(ctx.budget-r.total)}</p><div class="tabs">${Object.entries({cost:"비용 비교",parts:"부품 구성",checks:"검증 근거"}).map(([k,label])=>`<button class="tab" data-tab="${k}" aria-pressed="${k===tab}">${label}</button>`).join("")}</div><div class="content">${content}</div>`;
  }
  panel.addEventListener("click",e=>{
    const control=e.target.closest("[data-tab],[data-pc]");
    if (!control) return;
    if (control.dataset.tab) tab=control.dataset.tab;
    if (control.dataset.pc) {
      selected=pass.find(r=>r.id===control.dataset.pc);
      ctx.focusPc=selected.id;
    }
    const selector=control.dataset.tab ? `[data-tab="${tab}"]` : `[data-pc="${selected.id}"]`;
    render(); $(selector,panel)?.focus({preventScroll:true});
  });
  render();
}
function fitAnswer(host,ctx) {
  const row=snapshot.fit[ctx.pc][ctx.gpu], gpu=snapshot.gpus[ctx.gpu];
  const listing=snapshot.listings.find(r=>r.id===ctx.pc);
  const keepGpu=listing.gpu===gpu.gpu_chip;
  const blocked=ctx.excluded.includes("gpu")&&!keepGpu;
  const over=ctx.budget!==null && row.total>ctx.budget;
  const verdict=blocked?"GPU 유지 조건과 충돌해요.":over?"설정한 총예산을 초과해요.":row.status==="PASS"?"가상 구성의 장착 조건을 충족해요.":row.status==="FAIL"?"기존 부품을 유지하면 장착 조건을 충족하지 못해요.":"장착 여부를 확인할 정보가 더 필요해요.";
  host.innerHTML=`<p class="answer"><b>${ctx.pc}</b>에 <b>${esc(gpu.gpu_chip)}</b> 구성을 확인했어요. ${verdict}</p><div class="result"><div class="result-head"><h3>GPU 장착 검사</h3><span class="badge">${states[row.status]}</span></div><div class="metrics">${moneyMetric("최종 비용",row.total)}${moneyMetric("본체 가격",listing.base)}${moneyMetric("교체 비용",row.total-listing.base)}</div><p class="sub">${esc(gpu.exact_model)} · ${esc(reasons(row).join(" · ") || "가상 하드웨어 조건 충족")}</p><details><summary>장착 조건과 근거 보기</summary>${checkList(row)}${source(gpu.source_id)}</details></div>`;
}
function priceAnswer(host,ctx) {
  const rows=snapshot.listings.filter(r=>ctx.budget===null || r.base<=ctx.budget).slice(0,ctx.limit);
  const scale=Math.max(1,...rows.map(r=>r.base));
  host.innerHTML=`<p class="answer">${rows.length?`교체 비용을 제외한 본체 가격순으로 ${rows.length}개를 골랐어요.`:"예산 안에 있는 가상 본체가 없어요."}</p><div class="result"><h3>본체 가격 비교</h3><p class="scope">판매 가능 매물 ${snapshot.listings.length}개${ctx.budget!==null?" · 예산 "+won(ctx.budget):""}</p>${rows.map(r=>`<div class="item"><div><b>${r.id}</b><p>${esc(r.cpu)} · ${esc(r.gpu)}</p><i class="price-bar" style="width:${100*r.base/scale}%"></i></div><strong>${won(r.base)}</strong></div>`).join("")}</div>`;
}
function send(text,previous=context) {
  const trimmed=text.trim();
  if (!trimmed) return;
  const result=respond(trimmed,previous);
  context=result.ctx;
  document.body.classList.add("chatting");
  $("#welcome").hidden=$("#starters").hidden=true;
  $("#new").hidden=false;
  const user=document.createElement("p");
  user.className="user-msg";user.textContent=trimmed;
  const reply=document.createElement("article");
  reply.className="reply";
  reply.innerHTML='<div class="reply-head"><span class="spark" aria-hidden="true">✧</span>PC RESCUE</div><div class="answer-body"></div>';
  const host=$(".answer-body",reply);
  if (result.kind==="game") gameAnswer(host,context,result.tab);
  else if (result.kind==="fit") fitAnswer(host,context);
  else if (result.kind==="price") priceAnswer(host,context);
  else {const p=document.createElement("p");p.className="answer";p.textContent=result.text;host.append(p);}
  const quick=result.kind==="game"?["예산을 35만원으로 바꿔줘",context.excluded.includes("psu")?"파워 교체 허용":"파워는 그대로 써","검증 근거 보여줘"]:
    result.kind==="fit"?["같은 매물에 GTX 1050 Ti는?"]:result.kind==="price"?["본체 가격으로 5대 보여줘"]:
    result.text?.includes("얼마까지")?["30만원","40만원"]:result.text?.includes("어떤 게임")?["포트나이트","발로란트"]:[];
  if (result.kind) {
    const log=document.createElement("details");
    const activity={game:"게임과 목표 사양에 해당하는 고정 구성을 읽고 예산과 교체 제한을 적용했습니다.",fit:"매물과 GPU 식별자로 저장된 장착 검사 결과를 조회했습니다.",price:"판매 가능 매물의 본체 가격 순위에서 요청 범위를 표시했습니다."};
    log.innerHTML=`<summary>데모 처리 기록</summary><p class="sub">데이터셋 v${snapshot.version} · ${activity[result.kind]}</p>`;
    reply.append(log);
  }
  if (quick.length) {
    const follow=document.createElement("div");follow.className="follow";
    for (const q of quick) {const btn=document.createElement("button");btn.textContent=q;btn.onclick=()=>send(q,result.ctx);follow.append(btn);}
    reply.append(follow);
  }
  thread.append(user,reply);
  message.value="";$("#send").disabled=true;
  message.placeholder="예산을 바꾸거나, 방금 본 구성에 대해 이어서 물어보세요.";
  message.focus({preventScroll:true});
  requestAnimationFrame(()=>user.scrollIntoView({block:"start"}));
}
$("#prompts").innerHTML=starters.map(([label,text,path],index)=>`<button class="prompt" data-start="${index}"><div class="card-top"><span class="icon"><svg aria-hidden="true" viewBox="0 0 24 24"><path d="${path}"/></svg></span><strong>${label}</strong><span aria-hidden="true">↗</span></div><p>${text}</p></button>`).join("");
$("#prompts").onclick=e=>{const btn=e.target.closest("[data-start]");if(btn)send(starters[Number(btn.dataset.start)][1]);};
$("#version").textContent=`DATASET v${snapshot.version}`;
message.addEventListener("input",()=>{$("#send").disabled=!message.value.trim();});
message.addEventListener("keydown",e=>{
  if(e.key==="Enter" && !e.shiftKey && !e.isComposing && e.keyCode!==229){e.preventDefault();send(message.value);}
});
$("#composer").onsubmit=e=>{e.preventDefault();send(message.value);};
$("#new").onclick=()=>{
  context=initial();thread.replaceChildren();document.body.classList.remove("chatting");
  $("#new").hidden=true;$("#welcome").hidden=$("#starters").hidden=false;
  message.value="";$("#send").disabled=true;message.placeholder="예산, 게임, 궁금한 부품을 자유롭게 물어보세요.";
  window.scrollTo(0,0);message.focus({preventScroll:true});
};
$("[data-open]").onclick=()=>$("dialog").showModal();
$("#close").onclick=()=>$("dialog").close();
