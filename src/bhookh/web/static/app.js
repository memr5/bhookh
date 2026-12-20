const RK="bhookh.recent_searches.v1",AK="bhookh.selected_address.v1",MAX_R=10;
const STAGES=["parsing","checking_swiggy","checking_zomato","synthesizing"];
const DISC="Prices, delivery/surge fees, taxes, and coupon availability are live point-in-time estimates from Swiggy Food and Zomato. bhookh Phase 1 is strictly read-only and never places orders.";
const st={filters:{dietary:"any",max_budget_inr:null,fast_delivery:false},addr:rLS(AK),status:null,lastQ:"",ctx:null,ctrl:null,done:new Set(),recent:rRec()};
const $=id=>document.getElementById(id),show=(n,on)=>n&&n.classList.toggle("hidden",!on);
function el(t,a={},...kids){
  const n=document.createElement(t);
  for(const[k,v]of Object.entries(a||{})){
    if(v==null||v===false)continue;
    if(k==="class")n.className=v;
    else if(k==="text")n.textContent=String(v);
    else if(k[0]==="o"&&k[1]==="n"&&typeof v==="function")n.addEventListener(k.slice(2),v);
    else n.setAttribute(k,v===true?"":String(v));
  }
  for(const c of kids.flat())if(c!=null&&c!==false)n.append(c instanceof Node?c:document.createTextNode(String(c)));
  return n;
}
function pDec(r){
  if(r==null)return null;const s=String(r).trim();if(!/^-?\d+(\.\d+)?$/.test(s))return null;
  const neg=s[0]==="-",[ir,fr=""]=(neg?s.slice(1):s).split(".");
  return{neg,i:ir.replace(/^0+(?=\d)/,"")||"0",f:fr.length===0?"00":fr.length===1?fr+"0":fr.slice(0,2)};
}
const gINR=d=>d.length<=3?d:`${d.slice(0,-3).replace(/\B(?=(\d{2})+(?!\d))/g,",")},${d.slice(-3)}`;
export function formatINR(r){const p=pDec(r);return p?`${p.neg?"−":""}₹${gINR(p.i)}.${p.f}`:"—";}
const isZ=r=>{const p=pDec(r);return!p||(/^0+$/.test(p.i)&&/^0+$/.test(p.f));};
const isPos=r=>{const p=pDec(r);return!!p&&!p.neg&&!isZ(r);};
const clB=r=>{const p=pDec(r);return!p||p.neg||isZ(r)?null:`${p.i}.${p.f}`;};
function safeUrl(r){if(!r||typeof r!=="string")return null;try{const u=new URL(r.trim());return u.protocol==="https:"||u.protocol==="http:"?u.href:null;}catch{return null;}}
const nF=f=>({dietary:f&&(f.dietary==="veg"||f.dietary==="non_veg")?f.dietary:"any",max_budget_inr:f&&f.max_budget_inr?clB(f.max_budget_inr):null,fast_delivery:Boolean(f&&f.fast_delivery)});
function rLS(k){try{const v=localStorage.getItem(k);return v&&v.trim()?v.trim():null;}catch{return null;}}
function sAddr(v){st.addr=v&&v.trim()?v.trim():null;try{st.addr?localStorage.setItem(AK,st.addr):localStorage.removeItem(AK);}catch{}uAddr();}
function rRec(){try{const a=JSON.parse(localStorage.getItem(RK)||"[]");return Array.isArray(a)?a.filter(x=>x&&typeof x.query==="string"&&x.query.trim()).slice(0,MAX_R).map(x=>({query:x.query.trim(),filters:nF(x.filters),timestamp:typeof x.timestamp==="string"?x.timestamp:""})):[];}catch{return[];}}
const fK=f=>{const n=nF(f);return`${n.dietary}|${n.max_budget_inr||""}|${n.fast_delivery?1:0}`;};
function sRec(q,f){
  const t=q.trim();if(!t)return;const cf=nF(f),dk=`${t.toLowerCase()}::${fK(cf)}`;
  st.recent=[{query:t,filters:cf,timestamp:new Date().toISOString()},...st.recent.filter(e=>`${e.query.toLowerCase()}::${fK(e.filters)}`!==dk)].slice(0,MAX_R);
  try{localStorage.setItem(RK,JSON.stringify(st.recent));}catch{}rRecUI();
}
function rRecUI(){
  const b=$("recent-chips");b.replaceChildren();show($("recent-section"),st.recent.length>0);
  for(const e of st.recent){
    const tg=[e.filters.dietary==="veg"?"Veg":"",e.filters.max_budget_inr?`≤${formatINR(e.filters.max_budget_inr)}`:"",e.filters.fast_delivery?"Fast":""].filter(Boolean);
    const lbl=tg.length?`${e.query} (${tg.join(", ")})`:e.query;
    b.append(el("button",{class:"recent-chip",type:"button",title:lbl,text:lbl,onclick:()=>{$("query-input").value=e.query;st.filters=nF(e.filters);sChips();runCmp(e.query,null);}}));
  }
}
function sChips(){
  $("chip-veg").setAttribute("aria-pressed",String(st.filters.dietary==="veg"));
  $("chip-fast").setAttribute("aria-pressed",String(st.filters.fast_delivery));
  const hb=Boolean(st.filters.max_budget_inr);
  $("chip-budget").setAttribute("aria-pressed",String(hb));
  $("chip-budget-label").textContent=hb?`≤ ${formatINR(st.filters.max_budget_inr)}`:"Budget cap";
  $("budget-input").value=hb?st.filters.max_budget_inr.replace(/\.00$/,""):"";
}
const stC=s=>s==="connected"?"status-connected":s==="expired"?"status-warn":"status-off";
function fAddr(sel){
  if(!sel||!st.status?.platforms)return null;const n=sel.toLowerCase();
  for(const p of st.status.platforms)for(const a of p.addresses||[]){
    if([a.address_id,a.label,a.building_or_society,a.display_name,a.formatted_address].filter(Boolean).some(x=>{const s=String(x).toLowerCase();return s===n||s.includes(n);}))return a;
  }return null;
}
function uAddr(){
  const m=fAddr(st.addr);
  $("active-address-label").textContent=st.addr?(m?.label||st.addr):"Platform default";
  $("active-address-sub").textContent=st.addr?(m?.formatted_address||m?.display_name||"Custom address selector"):"Tap to choose address & status";
}
function rStatus(){
  const d=st.status;if(!d)return;const mp=Object.fromEntries((d.platforms||[]).map(p=>[p.platform,p]));
  for(const[id,k]of[["badge-swiggy","swiggy"],["badge-zomato","zomato"]]){const p=mp[k];$(id).className=`status-badge ${p?stC(p.status):"status-off"}`;$(id).title=p?`${p.display_name}: ${p.status}`:k;}
  show($("zero-auth-notice"),!d.any_connected);uAddr();
  if(d.last_refreshed_at){const dt=new Date(d.last_refreshed_at);$("status-refreshed-at").textContent=`${d.cached?"Cached":"Updated"} • ${isNaN(dt.getTime())?d.last_refreshed_at:dt.toLocaleString()}`;}
  const w=$("refresh-warning");if(d.refresh_warning){w.textContent=d.refresh_warning;show(w,true);}else show(w,false);
  $("platform-status-list").replaceChildren(...(d.platforms||[]).map(p=>el("div",{class:"platform-status-item"},
    el("div",{class:"platform-status-top"},el("span",{class:"platform-status-name",text:p.display_name}),el("span",{class:`status-badge ${stC(p.status)}`,text:p.status.replaceAll("_"," ")})),
    p.detail?el("div",{class:"platform-status-detail",text:p.detail}):null,
    p.saved_addresses_count!=null?el("div",{class:"platform-status-detail",text:`${p.saved_addresses_count} saved address(es)`}):null,
    p.login_command?el("code",{class:"inline-code",text:p.login_command}):null)));
  $("use-default-address").classList.toggle("is-selected",!st.addr);
  const al=$("saved-addresses-list");al.replaceChildren();
  for(const p of d.platforms||[])for(const a of p.addresses||[]){
    const sel=a.label||a.display_name||a.address_id,on=Boolean(st.addr&&st.addr.toLowerCase()===String(sel).toLowerCase());
    al.append(el("button",{class:`address-option${on?" is-selected":""}`,type:"button",onclick:()=>{sAddr(sel);rStatus();cSheets();}},
      el("span",{class:"address-opt-title",text:`${a.label||a.display_name||"Saved"} · ${p.display_name}`}),
      el("span",{class:"address-opt-desc",text:a.formatted_address||a.building_or_society||a.address_id})));
  }
  if(!al.children.length)al.append(el("p",{class:"sheet-help",text:"No saved addresses returned yet."}));
  $("custom-address-input").value=st.addr||"";
}
async function loadStatus(){try{const r=await fetch("/api/status",{headers:{Accept:"application/json"}});if(r.ok){st.status=await r.json();rStatus();}}catch{}}
async function refStatus(){
  const b=$("refresh-status-btn");b.disabled=true;b.textContent="Refreshing…";
  try{const r=await fetch("/api/status/refresh",{method:"POST",headers:{Accept:"application/json"}});if(!r.ok)throw new Error(`HTTP ${r.status}`);st.status=await r.json();rStatus();}
  catch(e){const w=$("refresh-warning");w.textContent=`Could not refresh (${e?.message||"network error"}). Showing previous status.`;show(w,true);}
  finally{b.disabled=false;b.textContent="Refresh";}
}
const oSheet=id=>{show($("sheet-backdrop"),true);show($(id),true);document.body.style.overflow="hidden";};
const cSheets=()=>{for(const id of["sheet-backdrop","bill-sheet","address-sheet"])show($(id),false);document.body.style.overflow="";};
function bCard(title,q){
  const card=el("div",{class:"bill-card"},el("div",{class:"bill-card-head"},el("strong",{text:title}),el("span",{class:"status-badge",text:q.status.replaceAll("_"," ")})));
  if(q.status!=="available"||!q.cost){card.append(el("p",{class:"banner-body",text:q.status_reason||"Quote unavailable."}));return card;}
  const c=q.cost,rw=(l,v,cl="")=>el("div",{class:`bill-row ${cl}`.trim()},el("span",{text:l}),el("strong",{text:v}));
  card.append(rw("Item subtotal",formatINR(c.item_subtotal_inr)),rw("Packaging fee",formatINR(c.packaging_fee_inr)),rw("Delivery fee",formatINR(c.delivery_fee_inr)));
  if(isPos(c.surge_fee_inr))card.append(rw("Surge / rain fee",formatINR(c.surge_fee_inr)));
  card.append(rw("Platform fee",formatINR(c.platform_fee_inr)),rw("Taxes & GST",formatINR(c.taxes_gst_inr)));
  if(c.coupon)card.append(rw(`Coupon ${c.coupon.code}${c.coupon.description?` (${c.coupon.description})`:""}`,`−${formatINR(c.coupon.discount_inr)}`,"bill-row-discount"));
  card.append(rw("Final payable total",formatINR(c.final_payable_inr),"bill-row-total"));
  if(c.nearby_threshold_offer)card.append(el("div",{class:"threshold-note",text:c.nearby_threshold_offer}));
  return card;
}
const dDot=v=>v===true?el("span",{class:"diet-dot diet-veg","aria-label":"Veg"}):v===false?el("span",{class:"diet-dot diet-nonveg","aria-label":"Non-veg"}):null;
function qCol(q,win){
  const sw=q.platform==="swiggy",lbl=sw?"Swiggy Food":"Zomato";
  const col=el("div",{class:`quote-col ${sw?"is-swiggy":"is-zomato"}${win?" is-winner":""}`},
    el("div",{class:"platform-head"},el("span",{class:"platform-tag",text:sw?"Swiggy":"Zomato"}),win?el("span",{class:"winner-pill",text:"Cheaper"}):null));
  if(q.status!=="available"||!q.cost){
    col.append(el("div",{class:"quote-unavail"},el("strong",{text:q.status.replaceAll("_"," ")}),el("span",{text:q.status_reason||`${lbl} unavailable.`}),q.status==="auth_required"?el("code",{class:"inline-code",text:`bhookh auth login ${q.platform}`}):null),el("span",{class:"cart-btn cart-btn-disabled",text:"Unavailable"}));
    return col;
  }
  const mt=[q.rating!=null?`★ ${q.rating}`:"",q.eta_minutes||"",q.distance_km!=null?`${q.distance_km} km`:""].filter(Boolean);
  if(mt.length)col.append(el("div",{class:"quote-meta",text:mt.join(" · ")}));
  col.append(el("div",{class:"quote-price",text:formatINR(q.cost.final_payable_inr)}));
  if(q.items?.length)col.append(el("ul",{class:"quote-items"},q.items.map(it=>el("li",{class:"quote-item"},dDot(it.is_veg),el("span",{text:`${it.quantity}× ${it.platform_item_name}${it.variant?` (${it.variant})`:""} — ${formatINR(it.unit_price_inr)}`})))));
  if(q.cost.coupon)col.append(el("div",{class:"quote-coupon",text:`${q.cost.coupon.code}: −${formatINR(q.cost.coupon.discount_inr)}`}));
  if(q.missing_items?.length)col.append(el("div",{class:"quote-missing",text:`Missing: ${q.missing_items.join(", ")}`}));
  const u=safeUrl(q.cart_url);
  col.append(u?el("a",{class:`cart-btn ${sw?"cart-btn-swiggy":"cart-btn-zomato"}`,href:u,target:"_blank",rel:"noopener noreferrer",text:`Open ${sw?"Swiggy":"Zomato"} cart`}):el("span",{class:"cart-btn cart-btn-disabled",text:`Cart link unavailable — open ${lbl} manually`}));
  return col;
}
function cCard(c){
  const miss=Boolean((c.swiggy?.missing_items?.length||0)+(c.zomato?.missing_items?.length||0));
  const tie=!miss&&!c.cheaper_platform&&c.savings_inr!=null&&isZ(c.savings_inr);
  const win=!miss&&(c.cheaper_platform==="swiggy"||c.cheaper_platform==="zomato");
  return el("article",{class:"cmp-card"},
    el("div",{},el("h3",{class:"cmp-title",text:c.canonical_restaurant_name}),c.branch_locality?el("div",{class:"cmp-locality",text:c.branch_locality}):null),
    win?el("div",{class:"winner-banner"},el("span",{text:`${c.cheaper_platform==="swiggy"?"Swiggy Food":"Zomato"} wins`}),c.savings_inr?el("span",{text:`Save ${formatINR(c.savings_inr)}`}):null)
      :tie?el("div",{class:"tie-banner",text:"Tie — exact same total on both platforms"})
      :miss?el("div",{class:"tie-banner",text:"Incomplete cart — winner suppressed due to missing item(s)"}):null,
    (c.variant_mismatch_warnings||[]).map(w=>el("div",{class:"variant-warning",text:`⚠ ${w}`})),
    el("div",{class:"quote-grid"},qCol(c.swiggy,win&&c.cheaper_platform==="swiggy"),qCol(c.zomato,win&&c.cheaper_platform==="zomato")),
    el("button",{class:"bill-toggle",type:"button",text:"View itemized bill breakdown",onclick:()=>{$("bill-sheet-title").textContent=c.canonical_restaurant_name;$("bill-sheet-subtitle").textContent=c.branch_locality||"Itemized landed cost";$("bill-sheet-body").replaceChildren(bCard("Swiggy Food",c.swiggy),bCard("Zomato",c.zomato));oSheet("bill-sheet");}}));
}
function rResult(res){
  show($("progress-section"),false);show($("skeleton-section"),false);show($("error-banner"),false);
  $("disclaimer-text").textContent=res.disclaimer||DISC;show($("disclaimer-box"),true);
  if(res.read_only_refusal){$("refusal-message").textContent=res.read_only_refusal;show($("refusal-banner"),true);}else show($("refusal-banner"),false);
  if(res.clarification_needed){st.ctx=st.lastQ;$("clarification-question").textContent=res.clarification_question||"Could you clarify your request?";$("clarification-input").value="";show($("clarification-error"),false);show($("clarification-card"),true);}
  else{st.ctx=null;show($("clarification-card"),false);}
  const nt=$("notices-section");nt.replaceChildren(...(res.partial_availability_notices||[]).map(n=>el("div",{class:"notice-pill",text:n})));show(nt,nt.children.length>0);
  const pts=res.resolved_address_label?[`Address: ${res.resolved_address_label}`]:Object.entries(res.resolved_addresses||{}).map(([k,v])=>`${k==="swiggy"?"Swiggy":"Zomato"}: ${v}`);
  $("resolved-address-bar").textContent=pts.join(" · ");show($("resolved-address-bar"),pts.length>0);
  const ls=$("results-section");ls.replaceChildren();
  if(res.comparisons?.length){ls.append(...res.comparisons.map(cCard));show(ls,true);}
  else if(!res.clarification_needed&&!res.read_only_refusal){ls.append(el("div",{class:"empty-results",text:"No matching restaurant quotes found. Try broadening your query."}));show(ls,true);}
  else show(ls,false);
}
function setStep(stage,msg){
  $("progress-message").textContent=msg||"Checking live prices…";
  const i=STAGES.indexOf(stage);if(i>=0)for(let k=0;k<i;k++)st.done.add(STAGES[k]);
  for(const n of document.querySelectorAll(".stepper .step")){const s=n.getAttribute("data-stage");n.classList.toggle("done",st.done.has(s)&&s!==stage);n.classList.toggle("active",s===stage);}
}
function showErr(msg,retry=true){show($("progress-section"),false);show($("skeleton-section"),false);$("error-message").textContent=msg||"Something went wrong.";show($("retry-btn"),retry!==false);show($("error-banner"),true);}
function pFrame(f){
  if(!f.trim())return;let ev="message";const dl=[];
  for(const l of f.split(/\r?\n/)){if(l.startsWith("event:"))ev=l.slice(6).trim();else if(l.startsWith("data:"))dl.push(l.slice(5).trimStart());}
  if(!dl.length)return;let p;try{p=JSON.parse(dl.join("\n"));}catch{return;}
  const t=p.event||ev;
  if(t==="progress")setStep(p.stage,p.message);else if(t==="result"&&p.result)rResult(p.result);else if(t==="error")showErr(p.message,p.retryable!==false);
}
async function runCmp(raw,ctx=null){
  const q=String(raw??"").trim();
  if(!q){$("query-error").textContent="Please enter a dish, craving, or restaurant to compare.";show($("query-error"),true);$("query-input").focus();return;}
  show($("query-error"),false);
  if(!navigator.onLine){showErr("You are offline — live prices require an internet connection.",true);return;}
  if(st.ctrl)st.ctrl.abort();const ctrl=new AbortController();st.ctrl=ctrl;st.lastQ=q;
  if(!ctx){st.ctx=null;sRec(q,st.filters);}
  for(const id of["welcome-state","error-banner","refusal-banner","clarification-card","notices-section","resolved-address-bar","results-section","disclaimer-box"])show($(id),false);
  st.done.clear();for(const n of document.querySelectorAll(".stepper .step"))n.classList.remove("active","done");
  setStep("parsing","Understanding your craving and filters…");show($("progress-section"),true);show($("skeleton-section"),true);
  try{
    const res=await fetch("/api/compare",{method:"POST",headers:{"Content-Type":"application/json",Accept:"text/event-stream"},body:JSON.stringify({query:q,address:st.addr||null,prior_context:ctx||null,filters:nF(st.filters)}),signal:ctrl.signal});
    if(!res.ok){let m=`Request failed (HTTP ${res.status}).`;try{const j=await res.json();if(typeof j?.detail==="string")m=j.detail;}catch{}showErr(m,true);return;}
    const rd=res.body.getReader(),dc=new TextDecoder();let buf="";
    while(true){const{value,done}=await rd.read();if(done)break;buf+=dc.decode(value,{stream:true});const pts=buf.split(/\r?\n\r?\n/);buf=pts.pop()??"";for(const f of pts)pFrame(f);}
    pFrame(buf);
    if(!$("skeleton-section").classList.contains("hidden"))showErr("The connection ended before prices finished loading.",true);
  }catch(e){if(e?.name!=="AbortError")showErr("Network interruption while checking live prices. Your query is preserved — tap Retry.",true);}
  finally{if(st.ctrl===ctrl)st.ctrl=null;}
}
const syncOff=()=>show($("offline-banner"),!navigator.onLine);
function init(){
  sChips();rRecUI();uAddr();syncOff();
  window.addEventListener("online",syncOff);window.addEventListener("offline",syncOff);
  $("search-form").addEventListener("submit",e=>{e.preventDefault();runCmp($("query-input").value,null);});
  $("query-input").addEventListener("input",()=>show($("query-error"),false));
  $("chip-veg").addEventListener("click",()=>{st.filters.dietary=st.filters.dietary==="veg"?"any":"veg";sChips();});
  $("chip-fast").addEventListener("click",()=>{st.filters.fast_delivery=!st.filters.fast_delivery;sChips();});
  $("chip-budget").addEventListener("click",()=>{const o=$("budget-panel").classList.contains("hidden");show($("budget-panel"),o);$("chip-budget").setAttribute("aria-expanded",String(o));});
  for(const b of document.querySelectorAll(".budget-preset"))b.addEventListener("click",()=>{const v=b.getAttribute("data-budget");st.filters.max_budget_inr=v?clB(v):null;sChips();show($("budget-panel"),false);$("chip-budget").setAttribute("aria-expanded","false");});
  $("budget-apply").addEventListener("click",()=>{st.filters.max_budget_inr=clB($("budget-input").value);sChips();show($("budget-panel"),false);$("chip-budget").setAttribute("aria-expanded","false");});
  for(const b of document.querySelectorAll(".suggestion-chip"))b.addEventListener("click",()=>{const q=b.getAttribute("data-query")||"";$("query-input").value=q;runCmp(q,null);});
  $("clear-recent").addEventListener("click",()=>{st.recent=[];try{localStorage.removeItem(RK);}catch{}rRecUI();});
  $("retry-btn").addEventListener("click",()=>runCmp(st.lastQ||$("query-input").value,st.ctx));
  $("clarification-form").addEventListener("submit",e=>{e.preventDefault();const r=$("clarification-input").value.trim();if(!r){$("clarification-error").textContent="Please enter your clarification reply.";show($("clarification-error"),true);return;}show($("clarification-error"),false);runCmp(r,st.ctx||st.lastQ);});
  const oA=()=>{rStatus();oSheet("address-sheet");};
  $("address-trigger").addEventListener("click",oA);$("badge-swiggy").addEventListener("click",oA);$("badge-zomato").addEventListener("click",oA);
  $("refresh-status-btn").addEventListener("click",refStatus);
  $("use-default-address").addEventListener("click",()=>{sAddr(null);rStatus();cSheets();});
  $("custom-address-form").addEventListener("submit",e=>{e.preventDefault();sAddr($("custom-address-input").value.trim()||null);rStatus();cSheets();});
  $("sheet-backdrop").addEventListener("click",cSheets);
  for(const b of document.querySelectorAll("[data-close-sheet]"))b.addEventListener("click",cSheets);
  document.addEventListener("keydown",e=>{if(e.key==="Escape")cSheets();});
  if("serviceWorker"in navigator)navigator.serviceWorker.register("/sw.js").catch(()=>{});
  loadStatus();
}
init();
