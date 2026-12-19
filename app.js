/* ============================================================
   股票终端 前端引擎 (SPA)
   - 数据全部来自 server.py(/api/*)；file:// 打开无法连后端(自动提示)
   - 世界地图: Leaflet(CARTO 暗色瓦片)+ 聚合; 离线回退 SVG
   - 指数详情: 指数K线 + 成分股实时解析
   - 另类指数: 详情显示"数据依据"(成分特征+来源, 可追溯)
   - K线图: 叠加短线情绪/资金标注(具体买卖点文字)
   ============================================================ */
"use strict";
const UP="#ef4b4b", DOWN="#15b86a", MUTED="#8b97a7", GOLD="#f0a020";
const fmt=(n,d=2)=>n==null||isNaN(n)?"-":Number(n).toLocaleString("zh-CN",{maximumFractionDigits:d,minimumFractionDigits:0});
const colOf=v=>v>=0?UP:DOWN, sign=v=>(v>=0?"+":"")+fmt(v);
const clamp=(x,lo=0,hi=100)=>Math.max(lo,Math.min(hi,x));

/* ---------- 网络获取(失败回退本地演示) ---------- */
const DEMO_NOTE = "（本机未启动后端 / 离线，显示演示数据）";
let LIVE_SEEN = false;          // 只要曾经连上过后端, 就不因某个 demo 源轻易熄灭
let LAST_ONLINE = 0;            // 最后一次成功请求的时间戳
const LIVE_PATHS = ["/api/quote","/api/kline","/api/world","/api/index_detail","/api/health"];

/* ---------- 前端 SWR 缓存: 二次跳转秒开 ----------
   - api(): 命中新鲜缓存直接秒回; 陈旧(≤5分钟)则先秒回旧值+后台刷新(下次轮询/跳转即最新)
   - apiFresh(): 强制走网络(liveRefresh 轮询用, 保证真实时), 成功后回填缓存
   - 未列入 _API_TTL 的路径不缓存, 行为与原来完全一致 */
const _API_CACHE = new Map();      // key -> {t, data}
const _API_INFLIGHT = new Map();   // key -> Promise (并发同请求合并)
const _API_TTL = [
  ["/api/index_detail", 30000], ["/api/index_quote", 10000],
  ["/api/world", 20000],        ["/api/quote", 10000],
  ["/api/orderbook", 8000],     ["/api/kline", 20000],
  ["/api/sources", 300000],     ["/api/sectors", 45000],
  ["/api/market_sentiment", 60000], ["/api/market_report", 120000],
  ["/api/alt", 60000],          ["/api/market_news", 60000],
  ["/api/thhots", 90000],       ["/api/northbound", 90000],
  ["/api/social", 90000],
];
const _API_STALE_MAX = 5*60*1000;  // 陈旧容忍上限: 超过则必须走网络
function _apiTTL(path){ for(const [p,t] of _API_TTL){ if(path.startsWith(p)) return t; } return 0; }
function _apiKey(path,params){ return path+"?"+JSON.stringify(params||{}); }
async function api(path,params={},retry=1){
  const ttl=_apiTTL(path);
  if(!ttl) return _apiFetch(path,params,retry);
  const key=_apiKey(path,params);
  const c=_API_CACHE.get(key);
  if(c){
    const age=Date.now()-c.t;
    if(age<ttl) return c.data;                 // 新鲜: 秒回
    if(age<_API_STALE_MAX){                    // 陈旧可用: 秒回旧值 + 后台刷新
      _apiRevalidate(path,params,key);
      return c.data;
    }
  }
  if(_API_INFLIGHT.has(key)) return _API_INFLIGHT.get(key);
  const p=_apiFetch(path,params,retry).then(j=>{
    if(j!=null) _API_CACHE.set(key,{t:Date.now(),data:j});
    _API_INFLIGHT.delete(key); return j;
  }).catch(()=>{ _API_INFLIGHT.delete(key); return null; });
  _API_INFLIGHT.set(key,p);
  return p;
}
function _apiRevalidate(path,params,key){
  if(_API_INFLIGHT.has(key)) return;
  const p=_apiFetch(path,params,0).then(j=>{
    if(j!=null) _API_CACHE.set(key,{t:Date.now(),data:j});
    _API_INFLIGHT.delete(key); return j;
  }).catch(()=>{ _API_INFLIGHT.delete(key); });
  _API_INFLIGHT.set(key,p);
}
async function apiFresh(path,params={},retry=1){   // 轮询专用: 永远走网络, 成功回填缓存
  const j=await _apiFetch(path,params,retry);
  if(j!=null && _apiTTL(path)) _API_CACHE.set(_apiKey(path,params),{t:Date.now(),data:j});
  return j;
}
function apiInvalidate(prefix){                     // 使某类缓存失效(下次 api() 走网络)
  for(const k of _API_CACHE.keys()){ if(k.startsWith(prefix)) _API_CACHE.delete(k); }
}
async function _apiFetch(path,params={},retry=1){
  async function _once(){
    const u=new URL(location.origin+path);
    Object.keys(params).forEach(k=>u.searchParams.set(k,params[k]));
    const ctrl=new AbortController();
    const to=setTimeout(()=>ctrl.abort(),20000);   // 20s: 给慢接口更宽容时间
    try{
      const r=await fetch(u,{signal:ctrl.signal}); if(!r.ok) throw 0;
      const j=await r.json();
      LAST_ONLINE = Date.now();
      // 全局实时灯: 只有核心行情/心跳接口能点亮; demo 源不熄灭(避免 akshare 未装导致整灯灭)
      if(j){
        const src = (j.source||"");
        const isLive = src.includes("live") || src==="merged" || path==="/api/health";
        if(isLive && LIVE_PATHS.some(p=>path.startsWith(p))){
          LIVE_SEEN = true; setLive(true);
        }
      }
      return j;
    }finally{ clearTimeout(to); }
  }
  try{ return await _once(); }
  catch(e){
    // 连接失败/超时 → 若此前从未见过 live, 标演示; 否则保持现状, 仅调暗提示
    if(retry>0 && !(e && e.name==="AbortError")){
      try{ await new Promise(r=>setTimeout(r,400)); return await _apiFetch(path,params,retry-1); }catch(_){}
    }
    if(!LIVE_SEEN) setLive(false);
    return null;
  }
}
function setLive(on){ document.getElementById("live").classList.toggle("on",on);
  document.getElementById("liveTxt").textContent=on?"实时数据":"演示数据"; }
async function apiPost(path, body={}){
  const ctrl=new AbortController();
  const to=setTimeout(()=>ctrl.abort(),20000);
  try{
    const r=await fetch(location.origin+path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body),signal:ctrl.signal});
    try{ return await r.json(); }catch(e){ return {ok:r.ok}; }
  }catch(e){ return {ok:false,note:String(e)}; }
  finally{ clearTimeout(to); }
}

/* ---------- 骨架屏占位（消除白块观感） ---------- */
const _SK_W=[96,72,84,60,100,78,90,66,88,54];   // 行宽错落，更自然
function skRows(n=6, tall=false){
  let s='<div class="sk-list">';
  for(let i=0;i<n;i++) s+=`<div class="sk-row${tall?' tall':''}" style="width:${_SK_W[i%_SK_W.length]}%"></div>`;
  return s+'</div>';
}
function skCards(n=8){
  let s='<div class="sk-cards">';
  for(let i=0;i<n;i++) s+=`<div class="sk-card${i%3?'':' sm'}"></div>`;
  return s+'</div>';
}
function skTable(n=8){
  let s='<div class="sk-table"><div class="sk-thead" style="width:100%"></div>';
  for(let i=0;i<n;i++) s+=`<div class="sk-row" style="width:${_SK_W[i%_SK_W.length]}%"></div>`;
  return s+'</div>';
}
function skBox(sm=false){ return `<div class="sk-box${sm?' sm':''}"></div>`; }

/* ---------- 市场实时状态(交易日 / 数据基准 / 盘中自动刷新) ---------- */
let MKT = null;            // 最近一次 /api/market_status
function setMkt(m){ MKT = m; renderMarketBar(); startLiveRefresh();
  // 市场状态确定后若处于非交易时段, 立即用已缓存的题材热点数据重绘提示语(避免首屏错过休市说明)
  if(MKT && !MKT.inSession && window._lastThhots && document.getElementById("thhots")){
    renderThhots(document.getElementById("thhots"), window._lastThhots);
  }
}
function renderMarketBar(){
  const el = document.getElementById("marketbar"); if(!el) return;
  if(!MKT){ el.innerHTML = '<span class="mb-dot muted"></span><span class="muted">市场状态加载中…</span>'; return; }
  const rt = MKT.inSession;
  const ic = rt ? "🟢" : (MKT.isWeekday ? "🟡" : "🌙");
  const basis = rt
    ? `数据基准: <b>${MKT.dataAsOfLabel}</b>（盘中实时）`
    : `数据基准: <b>${MKT.dataAsOfLabel}</b>`;
  el.innerHTML = `<span class="mb-dot ${rt?'on':''}"></span>
    <b class="${rt?'up':'muted'}">${ic} ${MKT.sessionLabel}</b>
    <span class="mb-sep">·</span><span>${basis}</span>
    <span class="mb-sep">·</span><span class="muted">当前 ${MKT.now}</span>
    ${rt?'<span class="mb-tag">盘中每 15 秒自动刷新真实数据</span>':''}`;
}
async function fetchMkt(){
  try{ const m = await api("/api/market_status"); if(m) setMkt(m); }catch(e){}
}
// 盘中: 每 25s 重拉可见的动态数据(板块/情绪/另类/指数短线); 非盘中: 每 120s 轻量刷新
function startLiveRefresh(){
  const period = (MKT && MKT.inSession) ? 15000 : 120000;
  if(window.__liveTimer) clearInterval(window.__liveTimer);
  window.__liveTimer = setInterval(liveRefresh, period);
}
async function liveRefresh(){
  if(!MKT) return;
  const h = location.hash;
  if(h === "#/" || h === "" || h === "#"){
    // 世界地图指数实时刷新(美股夜盘/其他市场开盘时涨跌幅同步跳动)
    if(document.getElementById("map")){ try{ const w=await apiFresh("/api/world"); if(w&&w.indices) updateWorldMap(w.indices); }catch(e){} }
    if(document.getElementById("sectors")){ try{ const s=await apiFresh("/api/sectors"); if(s) renderSectors(document.getElementById("sectors"), s); }catch(e){} }
    if(document.getElementById("emotion")){ try{ const e=await apiFresh("/api/market_sentiment"); if(e) renderEmotion(document.getElementById("emotion"), e); }catch(e){} }
    // 每日报告: 后台生成完成前持续重拉(占位→成品自动替换); 就绪后每 tick 也轻量刷新(读缓存, 秒回)
    if(document.getElementById("dailyReport")){ try{ const r=await apiFresh("/api/market_report"); if(r) renderDailyReport(document.getElementById("dailyReport"), r); }catch(e){} }
    if(document.getElementById("altHome")){ try{ const a=await apiFresh("/api/alt"); if(a){ renderAltGrid(document.getElementById("altHome"), a.indices); const ts=document.getElementById("altHomeTs"); if(ts) ts.textContent="更新时间: "+(a.updatedAt||"")+" · 数据基准 "+(a.dataAsOfLabel||""); } }catch(e){} }
    if(document.getElementById("marketNews")){ try{ const mn=await apiFresh("/api/market_news"); if(mn) renderMarketNews(document.getElementById("marketNews"), mn); }catch(e){} }
    if(document.getElementById("thhots")){ try{ const t=await apiFresh("/api/thhots"); if(t) renderThhots(document.getElementById("thhots"), t); }catch(e){} }
    if(document.getElementById("northbound")){ try{ const n=await apiFresh("/api/northbound"); if(n) renderNorthbound(document.getElementById("northbound"), n); }catch(e){} }
    if(document.getElementById("social")){ try{ renderSocial(await apiFresh("/api/social")); }catch(e){} }
    if(document.getElementById("srcs")){ try{ const s=await api("/api/sources"); if(s) document.getElementById("srcs").innerHTML=s.map(x=>`<div class="row"><span class="k">${x.name}</span><span>${x.region} · ${x.type} · <span class="${x.status==='live'?'up':x.status==='model'?'muted':'muted'}"><span class="src-dot" style="background:${x.status==='live'?'#15b86a':x.status==='merged'?'#3b82f6':'#888'}"></span>${x.status==='live'?'实时':x.status==='merged'?'已合并':x.status==='model'?'模型':'演示'}</span></span></div>`).join(""); }catch(e){} }
  } else if(h.startsWith("#/index/")){
    const idx = h.split("/")[2];
    // 指数点位+成分股实时报价(腾讯批量, 轻量): 头部 #iv 与 #cons 表格同步跳动
    try{
      const codes=(window._idxCons||[]).filter(c=>["A","HK","US"].includes(c.market)).map(c=>c.code+":"+c.market).join(",");
      const iq=await apiFresh("/api/index_quote",{idx,codes});
      if(iq){
        const iv=document.getElementById("iv");
        if(iv&&iq.value!=null){ iv.innerHTML=`<b style="color:${colOf(iq.changePct||0)}">${fmt(iq.value)}</b> <span style="color:${colOf(iq.changePct||0)};font-size:15px">${sign(iq.change||0)} (${sign(iq.changePct||0)}%)</span>`; }
        if(iq.constituents&&iq.constituents.length&&window._idxCons){
          const map={}; iq.constituents.forEach(c=>{map[c.code]=c;});
          window._idxCons.forEach(c=>{const u=map[c.code]; if(u&&u.price!=null){c.price=u.price;c.changePct=u.changePct;c.source=u.source;}});
          renderCons(window._idxCons);
        }
      }
    }catch(e){}
    const stEl = document.getElementById("idxSt");
    if(stEl){ try{ const d=await api("/api/index_detail",{idx}); if(d&&d.shortTerm){ const st=d.shortTerm; const col=c=>c==="偏多"?"#ef4b4b":c==="偏空"?"#15b86a":"#888";
      stEl.innerHTML=`<div class="row"><span class="k">趋势</span><b style="color:${col(st.trend)}">${st.trend}</b></div>
        <div class="row"><span class="k">综合判定</span><b style="color:${col(st.summary)}">${st.summary}</b></div>
        <div class="row"><span class="k">RSI</span><b>${st.rsi}</b></div>
        <div class="row"><span class="k">MACD柱</span><b style="color:${colOf(st.macd)}">${sign(st.macd)}</b></div>`; } }catch(e){} }
  } else if(h.startsWith("#/stock/")){
    await refreshStockLive();
  }
}
// 个股页实时刷新: 重新拉行情/盘口并重绘 K线(分时/各周期), 让股价"跳动"
async function refreshStockLive(){
  if(!S || !S.code) return;
  const code = S.code;
  try{ const q = await apiFresh("/api/quote",{code,market:S.market}); if(q){ S.floatShares=q.floatShares||0; updateStockHeader(q); } }catch(e){}
  try{ const ob = await apiFresh("/api/orderbook",{code,market:S.market}); if(ob) renderOrderbook(ob); }catch(e){}
  try{ apiInvalidate("/api/kline"); if(S.an) await renderChart(S.an); }catch(e){}
}
function updateStockHeader(qq){
  const px=document.getElementById("px"); if(px){ px.textContent=fmt(qq.price); px.style.color=colOf(qq.change); }
  const chg=document.getElementById("chg"); if(chg){ chg.textContent=`${sign(qq.change)} (${sign(qq.changePct)}%)`; chg.style.color=colOf(qq.change); }
  const qr=document.getElementById("qrow"); if(qr) qr.innerHTML=stockStatsHtml(qq);
  if(qq.name){ S.name=qq.name; const nm=document.getElementById("nm"); if(nm) nm.textContent=qq.name; }
}
/* 个股头部摘要: 英文用简写标签 + M/B 紧凑单位, 中文保持原样 */
function _fmtBig(v){
  const en=window.jzLang&&window.jzLang()==="en";
  if(v==null||isNaN(v)) return "—";
  if(en) return v>=1e9?(v/1e9).toFixed(2)+"B":v>=1e6?(v/1e6).toFixed(2)+"M":v>=1e3?(v/1e3).toFixed(1)+"K":String(Math.round(v));
  return v>=1e8?(v/1e8).toFixed(0)+"亿":v>=1e4?(v/1e4).toFixed(0)+"万":String(Math.round(v));
}
function stockStatsHtml(qq){
  const en=window.jzLang&&window.jzLang()==="en";
  const L=en?{o:"Open",pc:"Prev",hi:"High",lo:"Low",vol:"Vol",amt:"Amt",turn:"Turn",pe:"PE",pb:"PB",mc:"Mkt Cap"}
           :{o:"今开",pc:"昨收",hi:"最高",lo:"最低",vol:"成交量",amt:"成交额",turn:"换手",pe:"PE",pb:"PB",mc:"总市值"};
  return [[L.o,fmt(qq.open)],[L.pc,fmt(qq.prevClose)],[L.hi,fmt(qq.high)],[L.lo,fmt(qq.low)],
    [L.vol,_fmtBig(qq.volume)],[L.amt,_fmtBig(qq.amount)],[L.turn,(qq.turnover||0)+"%"],[L.pe,fmt(qq.pe)],[L.pb,fmt(qq.pb)],[L.mc,_fmtBig(qq.marketCap)]]
    .map(([k,val])=>`<span class="kv"><span class="k">${k}</span> <b>${val}</b></span>`).join("");
}


/* ---------- 技术指标 ---------- */
function MA(a,n){const o=[];for(let i=0;i<a.length;i++){if(i<n-1){o.push(null);continue;}let s=0;for(let j=i-n+1;j<=i;j++)s+=a[j];o.push(s/n);}return o;}
function RSI(a,n=14){let g=0,l=0;for(let i=1;i<a.length;i++){const d=a[i]-a[i-1];if(d>0)g+=d;else l-=d;}g/=n;l/=n;return l?100-100/(1+g/l):50;}
function MACD(a){const ema=(s,n)=>{const k=2/(n+1);let o=[s[0]];for(let i=1;i<s.length;i++)o.push(o[i-1]*k+s[i]*(1-k));return o;};
  const ef=ema(a,12),es=ema(a,26);const dif=ef.map((x,i)=>x-es[i]);const dea=ema(dif,9);
  const macd=dif.map((x,i)=>(x-dea[i])*2);return{dif,dea,macd};}
function KDJ(a,n=9){const k=[50],d=[50];for(let i=n;i<a.length;i++){let hh=-1e9,ll=1e9;for(let j=i-n+1;j<=i;j++){hh=Math.max(hh,a[j]);ll=Math.min(ll,a[j]);}
  const rsv=hh>ll?(a[i]-ll)/(hh-ll)*100:50;k.push(k[k.length-1]*2/3+rsv/3);d.push(d[d.length-1]*2/3+k[k.length-1]/3);}
  const j=k.map((x,i)=>3*x-2*d[i]);return{k,d,j};}
function BOLL(a,n=20){const mid=MA(a,n);const up=[],low=[];for(let i=0;i<a.length;i++){if(i<n-1){up.push(null);low.push(null);continue;}
  let s=0;for(let j=i-n+1;j<=i;j++)s=(a[j]-mid[i])**2;const sd=Math.sqrt(s/n);up.push(mid[i]+2*sd);low.push(mid[i]-2*sd);}return{mid,up,low};}
// 当日均价(VWAP): 基于全天累计成交量加权, 返回与输入等长的数组。
// 必须在「全天」序列上计算, 再切片, 这样滚轮缩放后均价线仍是真实的全天VWAP而非局部均值。
function _vwap(arr){let cp=0,vv=0;return arr.map(d=>{cp+=(d.c||0)*(d.v||0);vv+=(d.v||0);return vv?cp/vv:(d.c||0);});}

/* ---------- Canvas 绘图: K线 / 分时折线 + 短线标注 + tooltip ---------- */
function setupCanvas(cv,h){const dpr=window.devicePixelRatio||1;const w=cv.clientWidth||800;
  cv.width=w*dpr;cv.height=h*dpr;const ctx=cv.getContext("2d");ctx.scale(dpr,dpr);return{ctx,w,h};}
function _hhmm(t){const s=String(t);return s.slice(-5);}
function _timePos(t){   // 交易时间 -> [0,1]: 9:30-11:30 占左半, 13:00-15:00 占右半, 11:30 正好到一半
  const hm=_hhmm(t).split(":");if(hm.length<2)return 0;
  const mins=(parseInt(hm[0],10)||0)*60+(parseInt(hm[1],10)||0);
  let pos;
  if(mins<=690) pos=(mins-570)/240;            // 9:30(570)->0 , 11:30(690)->0.5
  else if(mins>=780) pos=(120+(mins-780))/240; // 13:00(780)->0.5 , 15:00(900)->1
  else pos=0.5;                                // 午休区间(无数据) 夹在 0.5
  return Math.max(0,Math.min(1,pos));
}
function _noonBreak(series,i){ if(i<=0)return false; const a=_hhmm(series[i-1].t),b=_hhmm(series[i].t); return !!a && !!b && a<="11:30" && b>="13:00"; }
function drawChart(cv,series,opt={}){
  const {ctx,w,h}=setupCanvas(cv,opt.h||430);ctx.clearRect(0,0,w,h);
  if(!series.length)return;
  const padL=8,padR=60,padT=10;const volH=Math.min(80,h*0.20);
  const subH=opt.sub?Math.min(110,h*0.24):0;const chartH=h-volH-subH-padT-6;
  const isTime=opt.type==="time";
  const vals=isTime?series.map(x=>x.c):series.map(x=>x.c);
  const lows=series.map(x=>isTime?x.c:x.l),highs=series.map(x=>isTime?x.c:x.h);
  let min=Math.min(...lows),max=Math.max(...highs);
  if(!isTime&&opt.sub==="BOLL"){const bb=BOLL(series.map(x=>x.c));min=Math.min(min,...bb.low.filter(x=>x));max=Math.max(max,...bb.up.filter(x=>x));}
  const pad=(max-min)*0.08||1;min-=pad;max+=pad;
  // 统一按可见数据的索引线性映射x轴：滚轮缩放后图形始终占满画布，
  // 价格线/VWAP/成交量/坐标轴标签完全一致，避免时间映射导致的错位空白。
  const x = i=>padL+(w-padL-padR)*(i/(series.length-1||1));
  const y=v=>padT+chartH*(1-(v-min)/(max-min));
  ctx.strokeStyle="#1c2330";ctx.fillStyle=MUTED;ctx.font="11px sans-serif";
  for(let g=0;g<=4;g++){const v=min+(max-min)*g/4;const yy=y(v);ctx.beginPath();ctx.moveTo(padL,yy);ctx.lineTo(w-padR,yy);ctx.stroke();ctx.fillText(fmt(v,2),w-padR+4,yy+3);}
  const cls=series.map(x=>x.c);
  if(!isTime){
    const ma5=MA(cls,5),ma10=MA(cls,10),ma20=MA(cls,20);
    const drawMA=(ma,col)=>{ctx.strokeStyle=col;ctx.beginPath();ma.forEach((v,i)=>{if(v==null)return;const yy=y(v);i?ctx.lineTo(x(i),yy):ctx.moveTo(x(i),yy);});ctx.stroke();};
    if(opt.showMA!==false){drawMA(ma5,GOLD);drawMA(ma10,"#3b82f6");drawMA(ma20,DOWN);}
  }
  // 分时折线: 价格线 + 当日均价线(VWAP)
  if(isTime){
    // 价格线(午休断线: 11:30->13:00 不连)
    ctx.strokeStyle=UP;ctx.lineWidth=2;ctx.beginPath();
    cls.forEach((v,i)=>{ if(i===0||_noonBreak(series,i)) ctx.moveTo(x(i),y(v)); else ctx.lineTo(x(i),y(v)); });
    ctx.stroke();
  // 当日均价(VWAP): 优先使用由全天序列算出的切片(缩放后仍是真实全天VWAP),
  // 否则(直接调用)在可见切片上算累计, 保证图形与数据始终一致。
  let avg;
  if(opt._vw) avg=opt._vw;
  else { let cumPV=0,cumV=0; avg=[]; series.forEach((d,i)=>{cumPV+=d.c*d.v;cumV+=d.v;avg.push(cumV?cumPV/cumV:d.c);}); }
    ctx.strokeStyle=GOLD;ctx.lineWidth=1.5;ctx.setLineDash([4,3]);ctx.beginPath();
    avg.forEach((v,i)=>{ if(i===0||_noonBreak(series,i)) ctx.moveTo(x(i),y(v)); else ctx.lineTo(x(i),y(v)); });
    ctx.stroke();ctx.setLineDash([]);
  }else{
    // 蜡烛宽度: 随可见根数自适应, 但设上限, 避免根数少时(如年K/放大到底)蜡烛超大变形
    const bw=Math.min(opt.maxBW||18,Math.max(1.5,(w-padL-padR)/series.length*0.7));
    series.forEach((d,i)=>{const c=d.c>=d.o?UP:DOWN;const xx=x(i);
      ctx.strokeStyle=c;ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(xx,y(d.h));ctx.lineTo(xx,y(d.l));ctx.stroke();
      ctx.fillStyle=c;const yo=y(d.o),yc=y(d.c);ctx.fillRect(xx-bw/2,Math.min(yo,yc),bw,Math.max(1,Math.abs(yc-yo)));});
  }
  if(!isTime&&opt.sub==="BOLL"){const bb=BOLL(cls);ctx.strokeStyle=GOLD;ctx.beginPath();bb.up.forEach((v,i)=>v!=null&&(i?ctx.lineTo(x(i),y(v)):ctx.moveTo(x(i),y(v))));ctx.stroke();
    ctx.strokeStyle=DOWN;ctx.beginPath();bb.low.forEach((v,i)=>v!=null&&(i?ctx.lineTo(x(i),y(v)):ctx.moveTo(x(i),y(v))));ctx.stroke();}
  const vy0=h-subH-6;const volMax=Math.max(...series.map(x=>x.v))||1;
  series.forEach((d,i)=>{
    // 分时图: 用当前价 vs 前一分钟价格决定成交量红绿(避免 o=c 全红)
    const c=isTime?(i===0?UP:(d.c>=series[i-1].c?UP:DOWN)):(d.c>=d.o?UP:DOWN);
    const vh=volH*d.v/volMax;ctx.fillStyle=c;ctx.globalAlpha=.5;ctx.fillRect(x(i)-1,vy0-vh,2,vh);
  });ctx.globalAlpha=1;
  if(!isTime&&opt.sub&&opt.sub!=="BOLL"){const sy0=h-16,syH=subH-14;let vals,mn,mx;
    if(opt.sub==="MACD"){const m=MACD(cls);vals=m.macd;mn=Math.min(...vals,...m.dif,...m.dea);mx=Math.max(...vals,...m.dif,...m.dea);}
    if(opt.sub==="KDJ"){const k=KDJ(cls);vals=k.j;mn=Math.min(...k.k,...k.d,...k.j);mx=Math.max(...k.k,...k.d,...k.j);}
    if(opt.sub==="RSI"){vals=cls.map((_,i)=>RSI(cls.slice(0,i+1)));mn=0;mx=100;}
    const sy=v=>sy0-syH*((v-mn)/((mx-mn)||1));
    ctx.strokeStyle="#2a3340";ctx.beginPath();ctx.moveTo(padL,sy0-syH/2);ctx.lineTo(w-padR,sy0-syH/2);ctx.stroke();
    if(opt.sub==="MACD"){const m=MACD(cls);ctx.fillStyle="#888";series.forEach((_,i)=>{const v=m.macd[i];if(v==null)return;ctx.fillStyle=v>=0?UP:DOWN;ctx.fillRect(x(i)-1,sy0-Math.max(1,syH*Math.abs(v)/((mx-mn)||1)),2,Math.max(1,syH*Math.abs(v)/((mx-mn)||1)));});
      ctx.strokeStyle=GOLD;ctx.beginPath();m.dif.forEach((v,i)=>i?ctx.lineTo(x(i),sy(v)):ctx.moveTo(x(i),sy(v)));ctx.stroke();
      ctx.strokeStyle="#3b82f6";ctx.beginPath();m.dea.forEach((v,i)=>i?ctx.lineTo(x(i),sy(v)):ctx.moveTo(x(i),sy(v)));ctx.stroke();}
    else{const arr=opt.sub==="KDJ"?KDJ(cls).j:cls.map((_,i)=>RSI(cls.slice(0,i+1)));
      ctx.strokeStyle=opt.sub==="KDJ"?GOLD:"#3b82f6";ctx.beginPath();arr.forEach((v,i)=>i?ctx.lineTo(x(i),sy(v)):ctx.moveTo(x(i),sy(v)));ctx.stroke();}
    ctx.fillStyle=MUTED;ctx.fillText(opt.sub,w-padR+4,sy0-syH+10);}
  // 短线标注: 保存位置到 meta 供 hover tooltip 使用
  const meta=[];
  if(opt.annotations){ctx.textAlign="center";
    opt.annotations.forEach(an=>{
      const xx=x(an.i),dir=an.dir||-1;      // dir=-1 向上箭头, dir=1 向下箭头
      const ay=dir<0?padT+8:vy0-12;          // 箭头 Y
      // 加大箭头
      ctx.fillStyle=an.color;ctx.beginPath();
      if(dir<0){ctx.moveTo(xx,ay);ctx.lineTo(xx-8,ay+14);ctx.lineTo(xx+8,ay+14);ctx.closePath();}
      else{ctx.moveTo(xx,ay);ctx.lineTo(xx-8,ay-14);ctx.lineTo(xx+8,ay-14);ctx.closePath();}
      ctx.fill();
      // 文字框
      ctx.font="bold 13px sans-serif";const tw=ctx.measureText(an.text).width+12;
      let tx=xx;tx=Math.max(tw/2+4,Math.min(w-padR-tw/2-4,tx));
      const ty=dir<0?padT+18:vy0-32;const th=20;
      ctx.fillStyle="rgba(10,14,21,.92)";ctx.strokeStyle=an.color;ctx.lineWidth=1;
      ctx.beginPath();ctx.roundRect(tx-tw/2,ty,tw,th,4);ctx.fill();ctx.stroke();
      ctx.fillStyle=an.color;ctx.fillText(an.text,tx,ty+14);
      meta.push({x:tx,y:ty,w:tw,h:th,an});});
    ctx.textAlign="left";}
  // 火箭信号(看涨🚀红 / 回避💚绿): 在其对应 K 线底部下方标注
  if(opt.rockets&&opt.rockets.length){
    ctx.textAlign="center";
    opt.rockets.forEach(rk=>{
      const d=series[rk.i]; if(!d)return;
      const xx=x(rk.i);
      const yy=Math.min(y(d.l)+16, padT+chartH-4);
      ctx.font="16px sans-serif";
      ctx.fillStyle=rk.dir==="up"?UP:DOWN;
      ctx.fillText(rk.emoji||(rk.dir==="up"?"🚀":"💚"), xx, yy);
      if(rk.text){ctx.font="bold 10px sans-serif";const tx=Math.max(padL+20,Math.min(w-padR-24,xx));ctx.fillText(window.jzT?jzT(rk.text):rk.text,tx,yy+12);}
    });
    ctx.textAlign="left";
  }
  cv._chartMeta={xMap:x,yMap:y,min,max,meta,annotations:opt.annotations||[],
                 padL,padR,w,n:series.length,series,type:opt.type,prevClose:opt.prevClose,
                 vy0:h-subH-6,volH,chartH:h-volH-subH-padT-6,padT};
  // 坐标轴标签
  ctx.fillStyle=MUTED;ctx.font="10px sans-serif";const step=Math.max(1,Math.floor(series.length/6));
  const lbl=t=>{if(opt.type==="time")return String(t).slice(-5);          // 分时: HH:MM
    if(opt.type==="min")return String(t).length>5?String(t):String(t);   // 分钟(可能含日期)
    return String(t).slice(0,10);};                                       // 日/周/月/年: 日期
  for(let i=0;i<series.length;i+=step){ctx.fillText(lbl(series[i].t),x(i),h-6);}
  // 分时图例
  if(isTime){ctx.font="11px sans-serif";ctx.fillStyle=UP;ctx.fillText(window.jzT?jzT("— 价格"):"— 价格",w-padR-50,padT+12);ctx.fillStyle=GOLD;ctx.fillText(window.jzT?jzT("- - 均价(VWAP)"):"- - 均价(VWAP)",w-padR-50,padT+26);}
}

/* ---------- 缩放/平移封装(所有K线通用) ---------- */
const CHART_MINBARS=12, CHART_DEFVIEW=150;
function drawChartV(cv,series,opt={}){
  cv._series=series; cv._opt=opt;
  if(!cv._zoom||cv._zoom._len!==series.length){
    cv._zoom={count:Math.min(series.length||1,opt.defView||CHART_DEFVIEW),end:series.length,_len:series.length};
  }
  _renderChartV(cv);
  if(!cv._zoomBound){cv._zoomBound=true;_bindZoom(cv);}
}
function _renderChartV(cv){
  const s=cv._series,z=cv._zoom,opt=cv._opt||{};
  if(!s||!s.length){drawChart(cv,[],opt);return;}
  z.count=Math.max(CHART_MINBARS,Math.min(s.length,z.count));
  z.end=Math.max(z.count,Math.min(s.length,z.end));
  const start=Math.max(0,z.end-z.count);
  let sopt=Object.assign({},opt);
  if(opt.rockets){ // 缩放后把绝对索引映射到可见切片
    sopt.rockets=opt.rockets.filter(r=>r.i>=start&&r.i<z.end).map(r=>Object.assign({},r,{i:r.i-start}));
  }
  if(opt.type==="time"){ sopt._vw=_vwap(s).slice(start,z.end); } // 全天VWAP切片, 保证缩放后均价线真实
  drawChart(cv,s.slice(start,z.end),sopt);
}
function _bindZoom(cv){
  cv.style.cursor="grab";
  cv.addEventListener("wheel",e=>{
    const z=cv._zoom,s=cv._series;if(!z||!s)return;
    e.preventDefault();
    const f=e.deltaY>0?1.18:0.85;                 // 上滚放大(减少根数), 下滚缩小
    z.count=Math.round(z.count*f);
    _renderChartV(cv);
  },{passive:false});
  let drag=null;
  cv.addEventListener("mousedown",e=>{drag={x:e.clientX,end:cv._zoom.end};cv.style.cursor="grabbing";});
  window.addEventListener("mousemove",e=>{
    if(!drag)return;const z=cv._zoom,s=cv._series;if(!z||!s)return;
    const w=cv.clientWidth||800;const perBar=(w-68)/z.count;
    const shift=Math.round((e.clientX-drag.x)/perBar);
    z.end=Math.max(z.count,Math.min(s.length,drag.end-shift));
    _renderChartV(cv);
  });
  window.addEventListener("mouseup",()=>{if(drag){drag=null;cv.style.cursor="grab";}});
  _bindChartTooltip(cv);
}
function _ensureTooltip(){
  let el=document.getElementById("chart-tooltip");
  if(!el){el=document.createElement("div");el.id="chart-tooltip";document.body.appendChild(el);}
  return el;
}
function _bindChartTooltip(cv){
  const tip=_ensureTooltip();
  // 十字光标 overlay(canvas), 覆盖在 K线图之上, 不拦截鼠标
  let xh=cv._xhair;
  if(!xh){
    xh=document.createElement("canvas");
    xh.id="chart-xhair"; xh.style.position="absolute"; xh.style.pointerEvents="none"; xh.style.zIndex="6";
    cv.parentNode.style.position="relative";
    cv.parentNode.insertBefore(xh,cv.nextSibling);
    cv._xhair=xh;
  }
  function sizeXh(){
    const dpr=window.devicePixelRatio||1, w=cv.clientWidth||800, h=cv.clientHeight||430;
    if(xh.width!==Math.round(w*dpr)||xh.height!==Math.round(h*dpr)){
      xh.width=Math.round(w*dpr); xh.height=Math.round(h*dpr);
      xh.style.width=w+"px"; xh.style.height=h+"px";
      xh.getContext("2d").setTransform(dpr,0,0,dpr,0,0);
    }
    xh.style.left=cv.offsetLeft+"px"; xh.style.top=cv.offsetTop+"px";
  }
  function clearXh(){ const xc=xh.getContext("2d"); xc.clearRect(0,0,cv.clientWidth,cv.clientHeight); }
  function drawXh(mx,my){
    sizeXh(); const xc=xh.getContext("2d"), w=cv.clientWidth, h=cv.clientHeight;
    xc.clearRect(0,0,w,h);
    xc.strokeStyle="rgba(220,225,235,.5)"; xc.lineWidth=1; xc.setLineDash([4,3]);
    xc.beginPath(); xc.moveTo(mx,0); xc.lineTo(mx,h); xc.stroke();
    xc.beginPath(); xc.moveTo(0,my); xc.lineTo(w,my); xc.stroke(); xc.setLineDash([]);
  }
  cv.addEventListener("mousemove",e=>{
    const rect=cv.getBoundingClientRect();
    const mx=e.clientX-rect.left,my=e.clientY-rect.top;
    const meta=cv._chartMeta;
    // 1) 短线标注(箭头)优先
    if(meta&&meta.meta&&meta.meta.length){
      for(const m of meta.meta){ if(mx>=m.x&&mx<=m.x+m.w&&my>=m.y&&my<=m.y+m.h){
        tip.innerHTML=`<b style="color:${m.an.color}">${m.an.text}</b><br><span style="color:#c9d1d9;font-size:12px;line-height:1.4">${m.an.reason}</span>`;
        tip.style.display="block"; tip.style.left=(e.clientX+12)+"px"; tip.style.top=(e.clientY-12)+"px";
        drawXh(mx,my); return; } }
    }
    if(!meta||!meta.series||!meta.series.length){ tip.style.display="none"; clearXh(); return; }
    const {padL,padR,n,series}=meta;
    let idx=Math.round((mx-padL)/((cv.clientWidth-padL-padR)||1)*(n-1));
    idx=Math.max(0,Math.min(n-1,idx));
    const d=series[idx]; if(!d){ tip.style.display="none"; clearXh(); return; }
    drawXh(mx,my);
    const yc=meta.yMap(d.c), xc=xh.getContext("2d");
    xc.fillStyle="#e6b800"; xc.beginPath(); xc.arc(meta.xMap(idx),yc,3,0,7); xc.fill();
    const isTime = meta.type === "time";
    const flat = (d.o===d.c && d.c===d.h && d.l===d.h); // 单值棒(分时/部分分钟数据): 开=收=高=低
    const pc = meta.prevClose || d.o;
    const chgPct = (pc ? (d.c - pc) / pc * 100 : 0);
    const col = chgPct >= 0 ? UP : DOWN;
    const vWan = d.v/1e4, estAmt = (d.o+d.c+d.h+d.l)/4*d.v*100;
    let html = `<div style="font-weight:700;color:${col}">${d.t}</div><div style="font-size:12px;line-height:1.55;color:#c9d1d9">`;
    if (isTime) {
      // 分时: 单价为单值, 显示价格/均价(VWAP)/涨跌(对昨收), 不再列开收高低(数值相同易混淆)
      let cumPV=0, cumV=0;
      for (let k=0;k<=idx;k++){ cumPV+=series[k].c*series[k].v; cumV+=series[k].v; }
      const vwap = cumV ? cumPV/cumV : d.c;
      html += `价格 <b>${fmt(d.c,2)}</b><br>`+
              `均价(VWAP) <b>${fmt(vwap,2)}</b><br>`+
              `涨跌 <b style="color:${col}">${(chgPct>=0?"+":"")+chgPct.toFixed(2)}%</b><br>`+
              `成交量 ${fmt(vWan,0)}万<br>`+
              `估算成交额 ${(estAmt/1e8).toFixed(2)}亿`;
    } else if (flat) {
      html += `价 <b>${fmt(d.c,2)}</b><br>`+
              `成交量 ${fmt(vWan,0)}万<br>`+
              `估算成交额 ${(estAmt/1e8).toFixed(2)}亿`;
    } else {
      html += `开 <b>${fmt(d.o,2)}</b>　收 <b>${fmt(d.c,2)}</b><br>`+
              `高 ${fmt(d.h,2)}　低 ${fmt(d.l,2)}<br>`+
              `涨跌 <b style="color:${col}">${(chgPct>=0?"+":"")+chgPct.toFixed(2)}%</b><br>`+
              `成交量 ${fmt(vWan,0)}万<br>`+
              `估算成交额 ${(estAmt/1e8).toFixed(2)}亿`;
    }
    html += `</div>`;
    tip.innerHTML=html; tip.style.display="block";
    tip.style.left=(e.clientX+14)+"px"; tip.style.top=(e.clientY+14)+"px";
  });
  cv.addEventListener("mouseleave",()=>{ tip.style.display="none"; clearXh(); });
}
function chartZoom(id,dir){const cv=document.getElementById(id);if(!cv||!cv._zoom)return;
  cv._zoom.count=Math.round(cv._zoom.count*(dir<0?0.7:1.4));_renderChartV(cv);}
function chartReset(id){const cv=document.getElementById(id);if(!cv||!cv._zoom||!cv._series)return;
  cv._zoom.count=Math.min(cv._series.length,(cv._opt&&cv._opt.defView)||CHART_DEFVIEW);
  cv._zoom.end=cv._series.length;_renderChartV(cv);}

/* ---------- 短线标注计算(带 hover 依据) ---------- */
function computeAnnotations(series,dims){
  const cls=series.map(x=>x.c);if(cls.length<30)return[];
  const ma5=MA(cls,5),ma20=MA(cls,20);const m=MACD(cls);const rsi=RSI(cls);const out=[];
  for(let i=series.length-2;i>series.length-70&&i>1;i--){
    if(ma5[i]>ma20[i]&&ma5[i-1]<=ma20[i-1]){
      out.push({i,text:"均线金叉↑",color:UP,dir:-1,
        reason:`MA5(${fmt(ma5[i],2)}) 上穿 MA20(${fmt(ma20[i],2)})，短期趋势转强，上行概率增加`});break;}
    if(ma5[i]<ma20[i]&&ma5[i-1]>=ma20[i-1]){
      out.push({i,text:"均线死叉↓",color:DOWN,dir:1,
        reason:`MA5(${fmt(ma5[i],2)}) 下穿 MA20(${fmt(ma20[i],2)})，短期趋势走弱，注意回落风险`});break;}
  }
  for(let i=series.length-2;i>series.length-70&&i>1;i--){
    if(m.dif[i]>m.dea[i]&&m.dif[i-1]<=m.dea[i-1]){
      out.push({i,text:"MACD金叉↑",color:UP,dir:-1,
        reason:`DIF(${fmt(m.dif[i],3)}) 上穿 DEA(${fmt(m.dea[i],3)})，动能转多`});break;}
  }
  if(rsi<30)out.push({i:series.length-1,text:`RSI超卖↑`,color:UP,dir:1,
    reason:`RSI=${rsi.toFixed(0)}<30，进入超卖区，短期或有反弹`});
  else if(rsi>70)out.push({i:series.length-1,text:`RSI超买↓`,color:DOWN,dir:-1,
    reason:`RSI=${rsi.toFixed(0)}>70，进入超买区，���高需谨慎`});
  const vols=series.map(x=>x.v);const avgV=vols.slice(-30).reduce((a,b)=>a+b,0)/30;
  if(vols[vols.length-1]>avgV*2)out.push({i:series.length-1,text:"放量异动↑",color:GOLD,dir:-1,
    reason:`成交量${fmt(vols[vols.length-1]/1e4,0)}万，约为30日均量${fmt(avgV/1e4,0)}万的${(vols[vols.length-1]/avgV).toFixed(1)}倍，资金异动明显`});
  if(dims){if(dims.capital>=60)out.push({i:series.length-1,text:"资金偏多↑",color:UP,dir:-1,
    reason:`资金维度得分 ${dims.capital}/100，主力资金/机构情绪偏强`});
    if(dims.sentiment<=35)out.push({i:series.length-1,text:"情绪偏弱↓",color:DOWN,dir:1,
      reason:`情绪维度得分 ${dims.sentiment}/100，市场恐慌/观望情绪较浓`});}
  if(window.jzT) return out.slice(0,5).map(o=>Object.assign({},o,{text:jzT(o.text),reason:jzT(o.reason)}));
  return out.slice(0,5);
}

/* ---------- 世界地图(Leaflet 优先, SVG 回退) ---------- */
const MAJOR_IDX = new Set(["usSPX","usIXIC","usDJI","hkHSI","sh000001","sz399001","sz399006","jpN225","ukFTSE","deDAX","frCAC","krKOSPI","twTWII","inSENSEX","euSX5E","chSMI","sh000300","sh000016"]);
let _map=null;
let _landGJ=null;   // 离线陆地轮廓(本地 world-land.geo.json, 仅海岸线剪影, 无国界线)
async function _loadLand(){
  if(_landGJ) return _landGJ;
  try{ const r=await fetch("/world-land.geo.json"); if(r.ok) _landGJ=await r.json(); }catch(e){}
  return _landGJ;
}
function drawWorldLeaflet(indices){
  const el=document.getElementById("map");
  if(!el) return;   // 防御: 快速切走时 #map 可能已被卸载, 避免 Leaflet 抛 "Map container not found"
  if(typeof L==="undefined"){drawWorldSVG(el,indices);return;}
  if(_map){_map.remove();_map=null;}
  // 离线底图: 不再加载任何外部瓦片(旧版境外瓦片经常加载失败, 地图出现大片黑块)。
  // 深色海洋背景 + 本地陆地剪影, 秒开且永不缺块。
  _map=L.map(el,{worldCopyJump:true,minZoom:2,maxZoom:7,zoomControl:false,attributionControl:false}).setView([22,55],2);
  L.control.zoom({position:'topright'}).addTo(_map);
  el.style.background="#0a0e15";
  // 经纬网格线(淡色), 提供方位感
  const grat=[];
  for(let lon=-180;lon<=180;lon+=30) grat.push([[ -85,lon],[85,lon]]);
  for(let lat=-60;lat<=80;lat+=20) grat.push([[lat,-180],[lat,180]]);
  L.polyline(grat,{color:"#13202f",weight:1,interactive:false}).addTo(_map);
  _loadLand().then(gj=>{
    if(!gj||!_map) return;
    const land=L.geoJSON(gj,{style:{color:"#23344c",weight:1,fillColor:"#15233a",fillOpacity:1},interactive:false}).addTo(_map);
    try{land.bringToBack();}catch(e){}   // 陆地垫底, 不盖指数标记
  });
  const cluster=L.markerClusterGroup({maxClusterRadius:42,spiderfyOnMaxZoom:true});
  const markers=[];
  window._worldMarkers={}; window._worldMode="leaflet";   // 供 liveRefresh 实时更新地图
  indices.forEach(ix=>{
    const c=ix.changePct>=0?UP:DOWN; const major=MAJOR_IDX.has(ix.id);
    const m=L.circleMarker([ix.lat,ix.lon],{radius:major?8:5,color:c,fillColor:c,fillOpacity:.85,weight:2});
    const tip=window.jzMapLabel?jzMapLabel(ix.name,sign(ix.changePct)+"%"):`${ix.name} ${sign(ix.changePct)}%`;
    m.bindTooltip(tip,{permanent:false,direction:"top",className:"mk-tip",opacity:0.95,offset:[0,-6]});
    m.bindPopup(`<b>${ix.name}</b><br>${window.jzT?jzT("涨跌幅:"):"涨跌幅:"} <span style="color:${c}">${sign(ix.changePct)}%</span>`+(ix.holiday?"<br><i>"+(window.jzT?jzT("休市·显示上一交易日"):"休市·显示上一交易日")+"</i>":""));
    m.on("click",()=>{location.hash="#/index/"+ix.id;});
    m._ix=ix; m._major=major; m._perm=false;
    window._worldMarkers[ix.id]=m;
    markers.push(m); cluster.addLayer(m);
  });
  _map.addLayer(cluster);
  // 缩放分层: z<4 只显示主要指数标签；z>=4 显示全部，但用不同方向减少重叠
  function applyZoom(){
    if(!_map) return;
    const z=_map.getZoom();
    markers.forEach((m,i)=>{
      const tip=window.jzMapLabel?jzMapLabel(m._ix.name,sign(m._ix.changePct)+"%"):`${m._ix.name} ${sign(m._ix.changePct)}%`;
      const showLabel=(z>=4)||m._major;
      if(showLabel){
        if(!m._perm){
          // 相邻标记错开方向，降低贴太近时的重叠
          const dirs=["top","bottom","left","right"];
          const dir=dirs[i%dirs.length];
          m.unbindTooltip();
          m.bindTooltip(tip,{permanent:true,direction:dir,className:"mk-tip",opacity:0.95,offset:[0,-6]});
          m._perm=true;
        }
      }else{
        if(m._perm){ m.unbindTooltip(); m.bindTooltip(tip,{permanent:false,direction:"top",className:"mk-tip",opacity:0.95,offset:[0,-6]}); m._perm=false; }
      }
      const show=(z>=3)||m._major;
      m.setStyle({opacity:show?1:0,fillOpacity:show?0.85:0});
    });
  }
  _map.on("zoomend",applyZoom);
  setTimeout(()=>{applyZoom();_map.invalidateSize();},260);
}
const CONTINENTS=[[[-168,65],[-140,70],[-95,70],[-80,62],[-60,48],[-80,25],[-97,18],[-105,23],[-123,40],[-130,55]],
  [[-80,8],[-60,10],[-35,-5],[-40,-23],[-58,-35],[-72,-50],[-75,-20]],
  [[-10,36],[0,50],[20,55],[40,68],[60,70],[100,75],[140,70],[160,62],[140,45],[120,30],[100,20],[78,8],[60,25],[40,35],[20,32]],
  [[-17,15],[10,37],[32,32],[43,12],[40,-5],[25,-34],[18,-34],[12,-5],[8,5]],
  [[113,-22],[130,-12],[145,-15],[153,-28],[140,-38],[118,-35]]];
function drawWorldSVG(svg,indices){
  const W=1000,H=500;const proj=(lon,lat)=>[(lon+180)/360*W,(90-lat)/180*H];
  const esc=t=>String(t).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
  let s=`<svg viewBox="0 0 ${W} ${H}" class="svgmap" preserveAspectRatio="xMidYMid meet"><rect width="${W}" height="${H}" fill="#0a0e15"/>`;
  for(let lon=-150;lon<=150;lon+=30){const[x]=proj(lon,0);s+=`<line x1="${x}" y1="0" x2="${x}" y2="${H}" stroke="#13202f"/>`;}
  CONTINENTS.forEach(c=>{const pts=c.map(([lo,la])=>proj(lo,la).map(n=>n.toFixed(0)).join(",")).join(" ");
    s+=`<polygon points="${pts}" fill="#15233a" stroke="#23344c"/>`;});
  // 标签避让: 主要指数优先; 每条标签先算包围盒, 与已放置的标签/圆点重叠就换方向或只留圆点(悬停 <title> 看全名)
  const boxes=[]; let dots="", labels="";
  const _mc=document.createElement("canvas").getContext("2d"); _mc.font="12px system-ui,sans-serif";
  const tw=t=>Math.ceil(_mc.measureText(String(t)).width)+1;
  const hit=b=>boxes.some(o=>!(b.x2<=o.x1||b.x1>=o.x2||b.y2<=o.y1||b.y1>=o.y2));
  const order=indices.slice().sort((a,b)=>(MAJOR_IDX.has(b.id)?1:0)-(MAJOR_IDX.has(a.id)?1:0));
  const pts=order.map(ix=>{const[x,y]=proj(ix.lon,ix.lat);return {ix,x,y,major:MAJOR_IDX.has(ix.id)};});
  pts.forEach(p=>{const c=p.ix.changePct>=0?UP:DOWN;const r=p.major?6:3.5;
    dots+=`<g style="cursor:pointer" onclick="location.hash='#/index/${p.ix.id}'"><circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="${r}" fill="${c}" stroke="#0a0e15" stroke-width="1"/></g>`;});
  const majorPts=pts.filter(p=>p.major);
  // 主要指数标签: 只与已放置标签避让(允许盖在圆点上, 文字有描边仍可读), 多方向 + 多层偏移找空位
  majorPts.forEach(p=>{ const ix=p.ix;
    const text=window.jzMapLabel?window.jzMapLabel(ix.name,sign(ix.changePct)+"%"):`${ix.name} ${sign(ix.changePct)}%`;
    const w=tw(text), x=p.x, y=p.y, pad=2;
    const dys=[0,-16,16,-32,32,-48,48,-64,64,-80,80];
    const cands=[];
    dys.forEach(d=>{ cands.push([x+9,y+4+d]); cands.push([x-w-9,y+4+d]); });
    dys.forEach(d=>{ cands.push([x-w/2,y+4+d-16]); cands.push([x-w/2,y+4+d+16]); });
    let placedOne=false;
    for(const [tx,ty] of cands){
      const b={x1:tx-pad,x2:tx+w+pad,y1:ty-14-pad,y2:ty+4+pad};
      if(b.x1<2||b.x2>W-2||b.y1<2||b.y2>H-2) continue;
      if(hit(b)) continue;
      boxes.push(b);
      labels+=`<g style="cursor:pointer" onclick="location.hash='#/index/${ix.id}'"><title>${esc(text)}</title><text x="${tx.toFixed(1)}" y="${ty.toFixed(1)}" fill="#dbe4ef" font-size="12" font-family="system-ui,sans-serif" stroke="#0a0e15" stroke-width="3" paint-order="stroke" stroke-linejoin="round">${esc(text)}</text></g>`;
      placedOne=true; break;
    }
    if(!placedOne){
      const tx=x+9, ty=y+4;
      labels+=`<g style="cursor:pointer" onclick="location.hash='#/index/${ix.id}'"><title>${esc(text)}</title><text x="${tx.toFixed(1)}" y="${ty.toFixed(1)}" fill="#dbe4ef" font-size="12" font-family="system-ui,sans-serif" stroke="#0a0e15" stroke-width="3" paint-order="stroke" stroke-linejoin="round">${esc(text)}</text></g>`;
    }
  });
  s+=dots+labels+`</svg>`;svg.innerHTML=s;
  window._worldMode="svg";               // SVG 回退模式: 刷新时整体重绘
}
// 实时更新世界地图(不重建地图, 只改颜色/提示/气泡; SVG 回退则整体重绘) —— 由 liveRefresh 调用
function updateWorldMap(indices){
  if(!indices||!indices.length) return;
  if(window._worldMode==="svg"){
    const el=document.getElementById("map"); if(el) drawWorldSVG(el,indices);
    return;
  }
  const mk=window._worldMarkers||{};
  indices.forEach(ix=>{
    const m=mk[ix.id]; if(!m) return;
    const c=ix.changePct>=0?UP:DOWN;
    m._ix=ix;
    m.setStyle({color:c,fillColor:c});
    const tip=window.jzMapLabel?jzMapLabel(ix.name,sign(ix.changePct)+"%"):`${ix.name} ${sign(ix.changePct)}%`;
    try{ const tt=m.getTooltip(); if(tt) tt.setContent(tip); }catch(e){}
    try{ m.setPopupContent(`<b>${ix.name}</b><br>${window.jzT?jzT("涨跌幅:"):"涨跌幅:"} <span style="color:${c}">${sign(ix.changePct)}%</span>`+(ix.holiday?"<br><i>"+(window.jzT?jzT("休市·显示上一交易日"):"休市·显示上一交易日")+"</i>":"")); }catch(e){}
  });
}

/* ---------- 主页 ---------- */
async function viewHome(){
  const v=document.getElementById("view");
  const RT = (MKT && MKT.inSession) ? '<span class="live-tag">实时</span>' : '';
  v.innerHTML=`<div class="home-grid">
    <div class="card span2 map-card"><h3>🌍 世界主要指数 <span class="sub">当日涨跌幅 · 点击标记进入指数详情</span></h3>
      <div class="map-wrap"><div id="map"></div></div>
      <div class="note" style="margin-top:8px">支持鼠标滚轮缩放 / 拖拽; 放大后每个指数常显涨跌幅。真实行情来自腾讯财经。</div>
      <div class="emotion-report-row" style="margin-top:14px">
        <div class="emotion-col">
          <h3 style="font-size:15px;margin-bottom:10px">🌡️ 每日总情绪 <span class="sub">五维+社媒合成 · 表情分级</span></h3>
          <div id="emotion">${skRows(3)}</div>
        </div>
        <div class="report-col">
          <h3 style="font-size:15px;margin-bottom:10px">📋 每日报告 <span class="sub">盘前/盘中/收盘 · 10分钟更新</span></h3>
          <div id="dailyReport">${skRows(4)}</div>
        </div>
      </div>
      <details class="section-collapse" style="margin-top:14px"><summary>📡 数据源状态 <span>展开/收起</span></summary>
        <div id="srcs" style="margin-top:8px"></div>
        <div class="note" style="margin-top:8px">行情/盘口/K线/指数 = 实时(腾讯财经); 社媒情感 = 模型聚合(标注状态)。</div></details>
    </div>
    <div class="card span2"><h3>📊 A股板块热度 <span class="sub">前5热 / 前5冷 · 涨跌幅·领涨股·成分股(显示名字, 点击进个股)·另类指数</span></h3>
      <div id="sectors">${skCards(8)}</div></div>
    <div class="col-stack">
      <div class="card"><h3>🔥 社媒情绪实时聚合 ${RT} <span class="sub">StockTwits/Reddit/雪球/百度/X·小红书·抖音</span></h3>
        <div id="social" class="social-box">${skRows(6)}</div></div>
      <div class="card"><h3>📰 一手快讯 ${RT} <span class="sub">财联社/新浪/同花顺 · 点击条目问财解读</span></h3>
        <div id="marketNews">${skRows(6)}</div></div>
    </div>
    <div class="col-stack">
      <div class="card"><h3>🔥 题材热点(同花顺) ${RT} <span class="sub">当日强势股 + 题材归因 · 零鉴权</span></h3>
        <div id="thhots">${skRows(6)}</div></div>
      <div class="card"><h3>🌊 北向资金(沪深股通) ${RT} <span class="sub">同花顺 hexin 实时净买入</span></h3>
        <div id="northbound">${skRows(4)}</div></div>
    </div>
    <div class="card span2"><h3>🧭 另类人群指数 <span class="sub">由市场情绪引擎五维合成 · 点击查看"数据依据"</span></h3>
      <div class="alt-grid" id="altHome"></div><div class="note" id="altHomeTs"></div></div>
  </div>`;
  // 并发拉取首页所有模块数据, 渲染各自容器(单请求失败不影响其他), 显著缩短首屏时间
  const [world, srcs, emo, report, sec, alt, social, mn, th, nb] = await Promise.all([
    api("/api/world"), api("/api/sources"), api("/api/market_sentiment"),
    api("/api/market_report"), api("/api/sectors"), api("/api/alt"),
    api("/api/social"), api("/api/market_news"), api("/api/thhots"), api("/api/northbound")
  ]);
  drawWorldLeaflet(world?world.indices:[]);
  if(srcs)document.getElementById("srcs").innerHTML=srcs.map(s=>`<div class="row"><span class="k">${s.name}</span>
    <span>${s.region} · ${s.type} · <span class="${s.status==='live'?'up':s.status==='model'?'muted':'muted'}">
    <span class="src-dot" style="background:${s.status==='live'?'#15b86a':s.status==='merged'?'#3b82f6':'#888'}"></span>${s.status==='live'?'实时':s.status==='merged'?'已合并':s.status==='model'?'模型':'演示'}</span></span></div>`).join("");
  renderEmotion(document.getElementById("emotion"),emo);
  renderDailyReport(document.getElementById("dailyReport"),report);
  renderSectors(document.getElementById("sectors"),sec);
  if(alt){renderAltGrid(document.getElementById("altHome"),alt.indices);
    const ts=document.getElementById("altHomeTs"); if(ts&&alt.updatedAt) ts.textContent="更新时间: "+alt.updatedAt+" · 数据基准 "+(alt.dataAsOfLabel||"");}
  renderSocial(social);
  if (mn) renderMarketNews(document.getElementById("marketNews"), mn);
  if(th) window._lastThhots = th;
  renderThhots(document.getElementById("thhots"), th);
  renderNorthbound(document.getElementById("northbound"), nb);
  // 情绪/报告自愈: 服务端首次启动时这两项在后台计算, 首屏可能只拿到占位。
  // 未就绪则每 5s 单独重拉(最多 2 分钟), 不依赖 liveRefresh 的长周期(非盘中 120s)。
  (function retrySlow(n){
    if(n<=0) return;
    setTimeout(async ()=>{
      const h=location.hash; if(h!=="#/"&&h!==""&&h!=="#") return;
      let again=false;
      const eEl=document.getElementById("emotion");
      if(eEl && !window._emotionReady){ try{const e=await api("/api/market_sentiment"); renderEmotion(eEl,e);}catch(e){} if(!window._emotionReady) again=true; }
      const rEl=document.getElementById("dailyReport");
      if(rEl && !window._reportReady){ try{const r=await api("/api/market_report"); if(r) renderDailyReport(rEl,r);}catch(e){} if(!window._reportReady) again=true; }
      if(again) retrySlow(n-1);
    },5000);
  })(24);
}
/* 资讯统一跳转: 有原文 url → 终端内置阅读页(#/article, 提取正文展示+原文外链);
   无 url(同花顺片段/demo) → 问财解读页。绝不原地跳转/回主页。 */
function newsHref(x){
  if(x && x.url) return `#/article?u=${encodeURIComponent(x.url)}&t=${encodeURIComponent(x.title||"")}&s=${encodeURIComponent(x.src||"")}`;
  return `#/nl?q=${encodeURIComponent(x&&x.title||"")}`;
}
function newsHint(x){ return (x && x.url) ? "点击阅读全文(终端内置) ↗" : "点击问财解读 ↗"; }
function renderMarketNews(el, mn){
  if(!el) return;
  if(!mn || !mn.news || !mn.news.length){ el.innerHTML='<div class="note">暂无一手快讯</div>'; return; }
  const tagcls = t => t==="利好" ? "利好" : (t==="利空" ? "利空" : "中性");
  el.innerHTML = mn.news.slice(0,12).map(x=>{
    return `<a class="news-item ${tagcls(x.sentiment)} news-link" href="${newsHref(x)}">
    <span class="tag ${tagcls(x.sentiment)}">${x.sentiment}</span> <b>${x.title}</b>
    <div class="note">${x.time||""} · ${x.src} · ${newsHint(x)}</div></a>`;
  }).join("")
    + `<div class="muted" style="margin-top:8px">数据来源: ${mn.source} · 更新于 ${mn.updatedAt||"—"}</div>`;
}
/* ---------- 内置资讯阅读页 ---------- */
async function viewArticle(){
  const v=document.getElementById("view");
  const qp=hashQuery();
  const url=qp.get("u")||"", title=qp.get("t")||"", src=qp.get("s")||"";
  if(!url){ v.innerHTML='<div class="card"><div class="note">缺少文章链接</div></div>'; return; }
  const nlq=encodeURIComponent(title);
  v.innerHTML=`<div class="card article-card">
    <div class="row" style="justify-content:space-between;flex-wrap:wrap;gap:8px">
      <a href="javascript:history.back()" class="chip">← 返回</a>
      <span>
        <a class="chip" href="#/nl?q=${nlq}">🤖 问财解读</a>
        <a class="chip" href="${url}" target="_blank" rel="noopener">🌐 原文网页 ↗</a>
      </span></div>
    <h2 class="article-title" style="margin:12px 0 4px">${title||"资讯正文"}</h2>
    <div class="muted" style="margin-bottom:12px">${src?("来源: "+src+" · "):""}<span class="code" style="word-break:break-all">${url}</span></div>
    <div id="artBody">${skRows(8)}</div></div>`;
  const d=await api("/api/article",{url});
  const box=document.getElementById("artBody"); if(!box) return;
  if(!d || d.source!=="live-extract" || !(d.paragraphs||[]).length){
    box.innerHTML=`<div class="note" style="background:#f5a62318;border:1px solid #f5a62344;padding:10px;border-radius:6px">
      ⚠ ${d&&d.note?d.note:"正文提取失败"}<br>
      <a href="${url}" target="_blank" rel="noopener" style="color:#f0a020">→ 点此打开原文网页查看</a></div>`;
    return;
  }
  box.innerHTML=`${(d.title&&d.title!==title)?`<div class="muted" style="margin-bottom:8px">原文标题: ${d.title}</div>`:""}
    <div class="article-body">${d.paragraphs.map(p=>`<p>${p}</p>`).join("")}</div>
    <div class="muted" style="margin-top:12px">正文由终端自动提取(抓取于 ${d.fetchedAt||"—"}) · 如有排版缺失请看 <a href="${url}" target="_blank" rel="noopener" style="color:#f0a020">原文网页 ↗</a></div>`;
}
function renderThhots(el, d){
  if(!el) return;
  if(!d || d.source!=="live-10jqka" || !d.rows || !d.rows.length){
    el.innerHTML=`<div class="note">${d&&d.note?d.note:"题材热点(同花顺)加载中或暂不可用"}</div>`; return;
  }
  const mkSector=(t,n=null)=>`<a class="chip" href="#/sector/${encodeURIComponent(t)}" title="进入 ${t} 板块">${t}${n!=null?(' <b>'+n+'</b>'):''}</a>`;
  const mkTag=(t)=>`<a class="tagmini" href="#/sector/${encodeURIComponent(t)}" title="进入 ${t} 板块">${t}</a>`;
  const themes=(d.topThemes||[]).slice(0,10).map(([t,n])=>mkSector(t,n)).join("");
  const inSession = MKT && MKT.inSession;
  // 非交易时段: 后端已用腾讯实时涨跌幅替换同花顺的收盘快照0%, 这里展示真实最近收盘涨跌幅 + 提示语
  const offHint = (MKT && !inSession)
    ? `<div class="note" style="margin-bottom:8px;background:#f5a62318;border:1px solid #f5a62344;padding:6px 8px;border-radius:6px">${MKT.sessionLabel||'非交易时段'}：当前展示最近收盘价涨跌幅（${MKT.dataAsOfLabel||''}），盘中自动切换为实时涨跌幅。</div>`
    : '';
  const rows=d.rows.slice(0,14).map(x=>{
    const pct=x.change_pct||0;
    const col=colOf(pct);
    const tags=(x.tags||[]).slice(0,4).map(t=>mkTag(t)).join(" ");
    return `<div class="th-row">
      <a href="#/stock/${x.code}" class="nm">${x.name}</a>
      <b class="chg" style="color:${col}">${sign(pct)}%</b>
      <span class="tg">${tags||"—"}</span></div>`;
  }).join("");
  el.innerHTML=`<div class="note" style="margin-bottom:6px">${d.date} · 当日强势股 <b>${d.count}</b> 只 · 题材归因(人工运营 tags)</div>
    ${offHint}
    <div class="scrollx" style="margin-bottom:8px">🔝 热门题材: ${themes}</div>${rows}
    <div class="muted" style="margin-top:6px">来源: 同花顺(10jqka) · 更新于 ${d.updatedAt}</div>`;
}
function renderNorthbound(el, d){
  if(!el) return;
  if(!d || d.source!=="live-hexin" || (d.hgt==null && d.sgt==null)){
    el.innerHTML=`<div class="note">${d&&d.note?d.note:"北向资金暂不可用(上游断供或非交易日)"}</div>`; return;
  }
  const v=x=>x==null?"—":(x>=0?"+":"")+x.toFixed(2)+"亿";
  const col=x=>x==null?"#888":x>=0?DOWN:UP;
  el.innerHTML=`<div class="row"><span class="k">沪股通(北向)</span><b style="color:${col(d.hgt)}">${v(d.hgt)}</b></div>
    <div class="row"><span class="k">深股通(北向)</span><b style="color:${col(d.sgt)}">${v(d.sgt)}</b></div>
    <div class="note" style="margin-top:6px">${d.time?("时点 "+d.time+" · "):""}来源: 同花顺 hexin · ${d.note}</div>`;
}
function renderEmotion(el,ms){
  if(!el)return;
  window._emotionReady = !!ms;
  if(!ms){el.innerHTML='<div class="note">情绪计算中, 稍候自动显示…</div>';return;}
  const e=ms.emotion||{level:"—",emoji:"😐",desc:""};
  const col=ms.fear_greed>=65?"#ef2f3a":ms.fear_greed>=45?"#f5a623":ms.fear_greed>=30?"#e0c000":"#15b86a";
  el.innerHTML=`<div style="display:flex;align-items:center;gap:20px">
    <div style="font-size:66px;line-height:1">${e.emoji}</div>
    <div style="flex:1"><div style="font-size:22px;font-weight:700;color:${col}">${e.level} · 市场${ms.environment} ${ms.realtime?'<span class="live-tag">实时</span>':''}</div>
      <div class="bar" style="width:260px;margin:10px 0"><i style="width:${ms.fear_greed}%;background:${col}"></i></div>
      <div class="muted">情绪指数 <b style="color:${col}">${ms.fear_greed}</b>/100 · ${e.desc||""}${ms.social&&ms.social.score!=null?(" · 社媒看多 "+ms.social.score):""}
        · 更新于 ${ms.updatedAt||"—"} · 数据基准: <b>${ms.dataAsOfLabel||"—"}</b></div></div></div>`;
}
function renderDailyReport(el,r){
  if(!el)return;
  // 就绪标记: 未就绪(占位/生成中)时 liveRefresh 每 15s 自动重拉直到拿到成品
  window._reportReady = !!(r && r.sections && r.sections.length);
  if(!r || !r.sections || !r.sections.length){
    el.innerHTML=`<div class="note">${r&&r.summary?r.summary:"报告后台生成中, 稍候自动显示…"}</div>`;return;}
  const dirColor = r.signals && r.signals.direction==='偏多'?'#ef2f3a':(r.signals&&r.signals.direction==='偏空'?'#15b86a':'#f5a623');
  const dirBadge = r.signals && r.signals.direction ? `<span class="pill" style="background:${dirColor}22;color:${dirColor};border:1px solid ${dirColor}44">${r.signals.direction} ${r.signals.score||''}</span>` : '';
  const secHtml = (r.sections||[]).map(s=>{
    const tags = (s.tags||[]).map(t=>`<span class="tagmini">${t}</span>`).join('');
    return `<div class="report-sec"><div class="report-sec-title">${s.title}</div><div class="report-sec-body">${s.body}</div><div class="report-sec-tags">${tags}</div></div>`;
  }).join('');
  el.innerHTML=`<div class="report-head">
      <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">
        <b style="font-size:16px;color:#f0a020">${r.report_type||'市场报告'}</b>
        ${dirBadge}
        <span class="muted" style="font-size:11px">更新于 ${r.updatedAt||'—'} · ${r.dataAsOfLabel||r.dataAsOf||'—'}</span>
      </div>
      <div class="report-summary">${r.summary||''}</div>
    </div>
    <div class="report-body">${secHtml}</div>`;
}
function renderSectors(el,sec){
  if(!el)return;
  if(!sec){el.innerHTML='<div class="note">加载失败</div>';return;}
  const card=(x,isHot)=>{
    const col=colOf(x.changePct);
    const comp=(x.composition||[]).slice(0,8).map(c=>{const cc=typeof c==="object"?c.code:c; const nm=typeof c==="object"?c.name:c;
      return `<a class="chip" href="#/stock/${cc}" title="${nm}" onclick="event.stopPropagation()">${nm}</a>`;}).join(" ");
    const safeName = encodeURIComponent(x.name);
    return `<div class="sec-card ${isHot?'hot':'cold'}" onclick="location.hash='#/sector/${safeName}'" title="进入 ${x.name} 板块">
      <div class="sec-h"><b>${x.name}</b><span style="color:${col};font-weight:700">${sign(x.changePct)}%</span>
        <span class="pill">另类 ${x.altIndex}</span></div>
      <div class="muted" style="margin:2px 0">领涨: ${x.lead||"—"} ${x.leadPct?("("+sign(x.leadPct)+"%)"):""}</div>
      <div class="sec-bar"><i style="width:${x.altIndex}%;background:${isHot?'#ef2f3a':'#15b86a'}"></i></div>
      <div class="muted" style="margin:5px 0">${x.reason||""}</div>
      <div class="scrollx">${comp||'<span class="muted">—</span>'}</div></div>`;
  };
  const isLive = sec.isLive || (sec.source||"").startsWith("live-");
  const isDemo = sec.isDemo || !isLive;
  const srcLabel = sec.source==='live-akshare'?'akshare 实时板块排行'
                   :(sec.source==='live-eastmoney'?'东方财富直连实时板块'
                   :(sec.source==='live-tencent-proxy'?'腾讯行情(成分股代理计算)'
                   :'演示(未接入真实行情)'));
  const warn = isDemo ? `<div class="demo-warn">⚠ 演示数据（非真实板块涨跌）：${sec.demoNote||"本机未接入 akshare 且东方财富直连失败，请安装 akshare 或检查网络后重启。"}</div>` : "";
  el.innerHTML=`<div class="sec-title hot">🔥 最热门板块 (前5) ${sec.realtime?'<span class="live-tag">实时</span>':''}</div>
    <div class="sec-grid" id="secGridTop">${(sec.top||[]).map(x=>card(x,true)).join("")}</div>
    <div class="sec-title cold" style="margin-top:16px">🧊 最冷门板块 (前5)</div>
    <div class="sec-grid" id="secGridBottom">${(sec.bottom||[]).map(x=>card(x,false)).join("")}</div>
    ${warn}
    <div class="muted" style="margin-top:8px">数据来源: ${srcLabel}
      · 更新于 ${sec.updatedAt||"—"} · 数据基准: <b>${sec.dataAsOfLabel||"—"}</b></div>`;
}
function renderSocial(s){
  const el=document.getElementById("social"); if(!el) return;
  if(!s){el.innerHTML='<div class="note">加载失败</div>';return;}
  const st = s.status==="live"?"实时(已接入源拉取)":(s.score!=null?"实时(部分)":"模型/未接入");
  const rows=(s.sources||[]).map(x=>{
    const col=x.status==="live"?"#15b86a":(x.status==="risk"?"#f5a623":"#888");
    const val=x.score!=null?(`看多 ${x.score}`):"—";
    return `<div class="row"><span class="k"><span class="src-dot" style="background:${col}"></span>${x.name}</span>
      <b style="color:${col}">${val}</b><span class="muted" style="font-size:11px">${x.note}</span></div>`;
  }).join("");
  const risk=(s.sources||[]).filter(x=>x.status==="risk");
  const riskBanner = risk.length ? `<div class="risk-banner">⚠ ${risk.map(x=>x.name).join("、")} 触发风控/登录失效 → 请到 <a href="#/settings" style="color:#f5a623">设置</a> 页重新拉取 cookie</div>` : "";
  const basis = s.dataAsOfLabel ? ` · 数据基准: <b>${s.dataAsOfLabel}</b>` : "";
  el.innerHTML=`${riskBanner}<div class="row"><span class="k">全球社媒情绪综合</span><b style="color:${s.score!=null?'#3b82f6':'#888'}">${s.score!=null?s.score:'—'}</b>
    <span class="muted">状态: ${st} · 更新于 ${s.updatedAt||'—'}${basis}</span></div>${rows}`;
}
function renderAltGrid(el,indices){
  el.innerHTML=indices.map(x=>`<div class="alt-card" onclick="location.hash='#/alt/${x.id}'">
    <div class="em">${x.emoji}</div><div class="nm">${x.name}</div>
    <div class="sc" style="color:${x.color}">${x.score}</div>
    <span class="lv">${x.level}</span><div class="bar"><i style="width:${x.score}%"></i></div>
    <div class="note" style="margin-top:6px">${x.crowd}</div></div>`).join("");
}

/* ---------- 指数详情 ---------- */
async function viewIndex(idx){
  const v=document.getElementById("view");
  window._idxCons=null;   // 切页先清空, 防止 liveRefresh 用上一个指数的成分股
  // 秒开骨架: 点击地图标记立即出页面框架(不再白屏等慢接口), 数据到达后填充
  v.innerHTML=`<div class="card"><div class="stock-head">
    <span class="nm">${idx}</span><span class="pill">${idx}</span>
    <span class="big muted" style="font-size:14px">行情加载中…</span></div>
    <div class="note">正在拉取指数行情与成分股(首次可能需数秒, 海外指数走全球数据源)…</div>
    ${skRows(8)}</div>`;
  // 并发: 轻量实时报价先行(腾讯, 亚秒级) + 详情(可能慢)
  const quickP=api("/api/index_quote",{idx}).catch(()=>null);
  const d=await api("/api/index_detail",{idx});
  if(location.hash!=="#/index/"+idx) return;   // 用户已切走, 放弃渲染
  if(!d||d.error){v.innerHTML=`<div class="card">未找到该指数</div>`;return;}
  // 若腾讯实时点位已到且详情里的点位更旧/为空, 用实时值覆盖
  try{ const iq=await quickP; if(iq&&iq.value!=null){ d.value=iq.value; d.change=iq.change; d.changePct=iq.changePct; } }catch(e){}
  const ivHtml=d.value!=null
    ? `<b style="color:${colOf(d.changePct||0)}">${fmt(d.value)}</b> <span style="color:${colOf(d.changePct||0)};font-size:15px">${sign(d.change||0)} (${sign(d.changePct||0)}%)</span>`
    : `<span class="muted" style="font-size:14px">点位数据加载中</span>`;
  v.innerHTML=`<div class="card"><div class="stock-head">
    <span class="nm">${d.name}</span><span class="pill">${d.id}</span><span class="pill">${d.region}</span>
    <span class="pill">${d.kind==="cn"?"A股指数":"全球指数"}</span>
    <span id="iv" class="big">${ivHtml}</span></div>
    <div class="note">${d.note} · 成分股 ${d.count||0} 只 · 数据来源: ${d.source==='live-tencent'?'腾讯实时':(d.source==='live-akshare'?'akshare 实时':'演示')} · 更新于 ${d.updatedAt||"—"} · 数据基准: <b>${d.dataAsOfLabel||"—"}</b></div>
    <div class="kline-tabs" id="ptabs"><button data-p="分时">分时</button><button data-p="1分">1分</button><button data-p="5分">5分</button><button data-p="15分">15分</button><button data-p="30分">30分</button><button data-p="60分">60分</button><button data-p="日K" class="active">日K</button><button data-p="周K">周K</button><button data-p="月K">月K</button></div>
    <div class="zoom-bar"><span class="note">缩放:</span>
      <button onclick="chartZoom('chart',1)">－</button>
      <button onclick="chartZoom('chart',-1)">＋</button>
      <button onclick="chartReset('chart')">复位</button>
      <span class="note" style="margin-left:6px">鼠标滚轮缩放 · 拖动平移</span></div>
    <canvas id="chart" style="height:420px"></canvas>
    <div class="note" style="margin:8px 0 0">🚀红色火箭=看涨介入信号 · 💚绿色火箭=回避/看跌信号（综合技术+情绪+消息+人群，由后端在日K对应根标注）</div></div>
  <div class="card" style="margin-top:16px"><h3>📈 短线指标 <span class="sub">技术面(该指数 K线)+市场情绪</span></h3>
    <div id="idxSt"></div></div>
  <div class="card" style="margin-top:16px"><h3>📦 成分股 <span class="sub">共 ${d.count||0} 只 · 点击进入个股(A/港/美)</span></h3>
    <div id="cons"></div></div>`;
  let series=d.kline||[]; let curPeriod="日K";
  const draw=()=>{
    const type=curPeriod==="分时"?"time":(["1分","5分","15分","30分","60分"].includes(curPeriod)?"min":null);
    drawChartV(document.getElementById("chart"),series,{
      type, sub: type?null:"MACD", showMA:!type, h:420,
      defView: type==="time"?240:(type==="min"?120:120), maxBW:16, rockets:(d.signals)||[]});
  };
  draw();
  document.querySelectorAll("#ptabs button").forEach(b=>b.onclick=async()=>{
    document.querySelectorAll("#ptabs button").forEach(x=>x.classList.remove("active"));b.classList.add("active");
    curPeriod=b.dataset.p;
    if(curPeriod==="日K"||curPeriod==="周K"||curPeriod==="月K"){
      const nd=await api("/api/index_detail",{idx}); if(nd&&nd.kline)series=nd.kline;
    }else{
      const k=await api("/api/kline",{code:idx,period:curPeriod}); series=k&&k.bars?k.bars:[];
    }
    document.getElementById("chart")._zoom=null; draw();
  });
  window._idxCons=d.constituents||[];   // 供 liveRefresh 实时刷新成分股报价
  renderCons(window._idxCons);
  const st=d.shortTerm||{}; const stEl=document.getElementById("idxSt");
  if(stEl){
    if(st.summary){
      const col=c=>c==="偏多"?"#ef2f3a":c==="偏空"?"#15b86a":"#888";
      stEl.innerHTML=`<div class="row"><span class="k">趋势</span><b style="color:${col(st.trend)}">${st.trend}</b></div>
        <div class="row"><span class="k">综合判定</span><b style="color:${col(st.summary)}">${st.summary}</b></div>
        <div class="row"><span class="k">RSI</span><b>${st.rsi}</b></div>
        <div class="row"><span class="k">MACD柱</span><b style="color:${colOf(st.macd)}">${sign(st.macd)}</b></div>`;
    } else stEl.innerHTML='<div class="note">样本不足，无法给出短线指标</div>';
  }
}
function renderCons(list){
  const el=document.getElementById("cons");
  if(!list.length){el.innerHTML=`<div class="note">该指数成分股接口未覆盖, 仅展示指数行情。</div>`;return;}
  el.innerHTML=`<table class="tbl"><thead><tr><th>代码</th><th>名称</th><th>市场</th><th>最新价</th><th>涨跌幅</th></tr></thead><tbody>`+
    list.map(c=>{const clickable=['A','HK','US'].includes(c.market);
      return `<tr ${clickable?`onclick="location.hash='#/stock/${c.code}'" style="cursor:pointer"`:'style="cursor:default;opacity:.85"'}>
      <td>${c.code}</td><td>${c.name}</td><td>${c.market}</td>
      <td>${fmt(c.price)}</td><td style="color:${colOf(c.changePct)}">${sign(c.changePct)}%</td></tr>`;}).join("")+`</tbody></table>`;
}

/* ---------- 自建板块页 ---------- */
async function viewSector(name){
  const v=document.getElementById("view");
  v.innerHTML=`<div class="card"><div class="stock-head">
      <span class="nm">${escapeHtml(decodeURIComponent(name))}</span>
      <span class="pill">板块</span><span id="s_chg" class="big"></span>
      <span id="s_alt" class="pill"></span></div>
    <div id="s_lead" class="row" style="border:none;flex-wrap:wrap;gap:12px"></div>
    <div class="note" id="s_note"></div></div>
    <div class="card" style="margin-top:16px"><h3>📈 板块分时 <span class="sub">成分股等权合成 · 鼠标滚轮缩放 · 拖动平移</span></h3>
      <div class="kline-tabs" id="s_ptabs"><button data-p="分时" class="active">分时</button></div>
      <div class="zoom-bar"><span class="note">缩放:</span>
        <button onclick="chartZoom('schart',1)">－</button>
        <button onclick="chartZoom('schart',-1)">＋</button>
        <button onclick="chartReset('schart')">复位</button>
        <span class="note" style="margin-left:6px">支持鼠标滚轮缩放 · 按住拖动平移</span></div>
      <canvas id="schart" style="height:380px"></canvas>
      <div class="note" style="margin-top:6px">板块无独立指数行情, 分时由前排成分股等权合成(以昨收为基准), 反映板块整体强弱。</div></div>
    <div class="card" style="margin-top:16px"><h3>📦 成分股 <span class="sub">龙头已标识 · 点击进个股</span></h3>
      <div id="s_stocks">${skTable(8)}</div></div>`;
  const d=await api("/api/sector_detail",{name:decodeURIComponent(name)});
  if(!d || d.isEmpty){
    document.getElementById("s_stocks").innerHTML=`<div class="note">${d&&d.note?d.note:"暂无该板块数据"}</div>`;
    const sc=document.getElementById("schart"); if(sc) sc.style.display="none";
    return;
  }
  // 板块分时图(可缩放, 与时间轴一致: 11:30 只占一半)
  try{
    const sd=await api("/api/kline",{name:decodeURIComponent(name),period:"分时"});
    const sseries=sd&&sd.bars?sd.bars:[];
    drawChartV(document.getElementById("schart"),sseries,{type:"time",h:380,defView:240,maxBW:16});
  }catch(e){ const sc=document.getElementById("schart"); if(sc) sc.style.display="none"; }
  const col=colOf(d.changePct);
  document.getElementById("s_chg").innerHTML=`${sign(d.changePct)}%`;
  document.getElementById("s_chg").style.color=col;
  document.getElementById("s_alt").innerHTML=`另类指数 ${d.altIndex}`;
  document.getElementById("s_alt").style.background=colOf(d.changePct-0)==UP?"rgba(239,75,75,.16)":"rgba(21,184,106,.16)";
  document.getElementById("s_alt").style.color=col;
  document.getElementById("s_lead").innerHTML=`<span class="k">领涨:</span> <b style="color:${col}">${d.leadName||"—"}</b> ${d.leadPct!=null?('('+sign(d.leadPct)+'%)'):''}
    <span class="k" style="margin-left:12px">成分股:</span> <b>${d.count}</b> 只
    <span class="k" style="margin-left:12px">展示:</span> <b>${d.stocks.length}</b> 只`;
  document.getElementById("s_note").textContent=d.note||"";
  const rows=d.stocks.map(s=>{
    const c=colOf(s.changePct);
    const leaderBadge=s.isLeader?`<span class="pill" style="background:rgba(240,160,32,.18);color:#f0a020;border-color:rgba(240,160,32,.5)">龙头</span>`:'';
    const mc=s.marketCap?_fmtBig(s.marketCap):'—';
    return `<tr onclick="location.hash='#/stock/${s.code}'" style="cursor:pointer">
      <td><b>${s.name}</b> ${leaderBadge}</td><td>${s.code}</td>
      <td style="color:${c}">${sign(s.changePct)}%</td>
      <td>${fmt(s.price)}</td><td>${mc}</td><td>${s.turnover!=null?s.turnover+'%':'—'}</td></tr>`;
  }).join("");
  document.getElementById("s_stocks").innerHTML=`<div style="overflow:auto"><table class="tbl"><thead>
    <tr><th>名称</th><th>代码</th><th>涨跌幅</th><th>最新价</th><th>总市值</th><th>换手</th></tr></thead><tbody>${rows||'<tr><td colspan="6" class="note">无数据</td></tr>'}</tbody></table></div>`;
}

/* ---------- 个股详情 ---------- */
const PERIODS=["分时","1分","5分","15分","30分","60分","日K","周K","月K","年K"];
let S={code:"000858",name:"五粮液",market:"A",period:"日K",sub:"MACD",showMA:true};
async function viewStock(code){
  S.code=code;S.market=code.length===6&&/^\d+$/.test(code)?"A":(_marketOf(code));
  const v=document.getElementById("view");
  // 先查存在性, 不存在直接报错
  const q0=await api("/api/quote",{code,market:S.market});
  if(q0 && q0.source==="not-found"){
    v.innerHTML=`<div class="card" style="text-align:center;padding:40px 20px"><div style="font-size:48px;margin-bottom:12px">⚠️</div>
      <h2>未找到股票: ${code}</h2>
      <p style="color:var(--muted)">该代码在 A股/港股/美股 中均不存在，或本机后端未连上实时行情。<br>请检查代码是否正确，然后重新双击 run.bat 启动后端。</p>
      <a href="#/" class="chip">返回首页</a></div>`;
    return;
  }
  v.innerHTML=`<div class="card"><div class="stock-head">
    <span class="nm" id="nm">${code}</span><span class="pill" id="cd">${code}</span>
    <span class="pill" id="mk">${S.market}</span><span id="px" class="big"></span><span id="chg" class="big"></span>
    <button id="fav" class="chip fav-btn" type="button" title="加入/移除自选">☆ 自选</button></div>
    <div class="qrow" id="qrow"></div>
    <div class="sector-row">
      <span class="muted">所属板块:</span>
      <div class="sector-chips">${(q0.sectors&&q0.sectors.length)?q0.sectors.map(s=>{
        const r=s.rank||3; const title=r===1?'主行业(最相关)':r===2?'当日热点题材(相关)':'兜底/弱相关';
        return `<a class="chip rank-${r}" href="#/sector/${encodeURIComponent(s.name)}" title="${title} · 点击进入${s.name}板块">${s.name}</a>`;
      }).join(""):'<span class="muted">—</span>'}</div></div>
    <div class="kline-tabs" id="ptabs">${PERIODS.map(p=>`<button data-p="${p}" class="${p===S.period?'active':''}">${p}</button>`).join("")}</div>
    <div class="seg" style="margin-bottom:8px">副图: ${["MACD","KDJ","RSI","BOLL"].map(s=>`<button data-s="${s}" class="${s===S.sub?'active':''}">${s}</button>`).join("")}
      <button data-s="none" class="${S.sub==='none'?'active':''}">无</button>
      <label style="margin-left:10px;color:var(--muted)"><input type="checkbox" id="maChk" ${S.showMA?'checked':''}> MA</label>
      <span class="note" style="margin-left:8px">🟢K线内标注=短线情绪/资金信号</span></div>
    <div class="zoom-bar"><span class="note">缩放:</span>
      <button onclick="chartZoom('chart',1)" title="缩小/看更多">－</button>
      <button onclick="chartZoom('chart',-1)" title="放大/看更少">＋</button>
      <button onclick="chartReset('chart')">复位</button>
      <span class="note" style="margin-left:6px">支持鼠标滚轮缩放 · 按住拖动平移</span></div>
    <canvas id="chart" style="height:430px"></canvas></div>
  <div class="grid cols-2" style="margin-top:16px"><div>
    <div class="card"><h3>📊 盘口 <span class="sub">点击任意档位查看盘口详情</span></h3>
      <div class="ob" id="ob" onclick="location.hash='#/orderbook/${code}'"></div>
      <div class="note">点击盘口任意一行 → 跳转盘口详情页(委比/委差/逐档分析)。</div></div>
    <div class="card section-collapse" style="margin-top:16px"><details open><summary>📰 资讯 / 舆情 <span>展开/收起</span></summary>
      <div class="body"><div id="news"></div><a class="chip" href="#/news/${code}">查看完整资讯页 →</a></div></details></div>
    <div class="card section-collapse" style="margin-top:16px"><details><summary>📑 财报 / 研报 <span>展开/收起</span></summary>
      <div class="body"><div id="fin"></div><a class="chip" href="#/report/${code}">查看完整研报页 →</a></div></details></div>
  </div><div>
    <div class="card"><h3>🎯 综合投资建议 <span class="sub">技术+情绪+另类(data-analysis-plus)</span></h3>
      <div id="rec"></div><a class="chip" href="#/analysis/${code}">查看完整分析页 →</a></div>
    <div class="card section-collapse" style="margin-top:16px"><details open><summary>🧭 另类人群指数(本股) <span>展开/收起</span></summary>
      <div class="body"><div class="alt-grid" id="altStock"></div><div class="note" id="altTs"></div></div></details></div>
  </div></div>
  <div class="card" style="margin-top:16px"><h3>🧩 深度数据（A股全栈 · a-stock-data）</h3>
    <div class="seg" id="deepTabs">${["资金流向","龙虎榜","研报","公告","财报三表"].map((t,i)=>`<button data-t="${t}" class="${i===0?'active':''}">${t}</button>`).join("")}</div>
    <div id="deepBody" style="margin-top:10px"><div class="note">点击标签加载…</div></div></div>`;
  const q=q0;const qq=q||{name:code,price:0,change:0,changePct:0,prevClose:0,open:0,high:0,low:0,volume:0,amount:0,turnover:0,marketCap:0,pe:0,pb:0,source:"demo"};
  S.name=qq.name;document.getElementById("nm").textContent=qq.name;
  S.floatShares=qq.floatShares||0;   // 供 K线十字光标计算单根换手率
  document.getElementById("px").textContent=fmt(qq.price);document.getElementById("px").style.color=colOf(qq.change);
  document.getElementById("chg").textContent=`${sign(qq.change)} (${sign(qq.changePct)}%)`;document.getElementById("chg").style.color=colOf(qq.change);
  document.getElementById("qrow").innerHTML=stockStatsHtml(qq);
  // 并行拉取各面板(个股/盘口/资讯/财报/分析/另类), 大幅降低等待
  const [ob,news,fin,an,alt]=await Promise.all([
    api("/api/orderbook",{code,market:S.market}),
    api("/api/news",{code,market:S.market}),
    api("/api/finance",{code,market:S.market}),
    api("/api/analyze",{code,market:S.market}),
    api("/api/alt",{code,market:S.market}),
  ]);
  renderOrderbook(ob);
  if(ob && ob.source==="not-found"){ const oc=document.getElementById("ob"); if(oc&&oc.closest(".card")) oc.closest(".card").style.display="none"; }
  renderNews(news); renderFinance(fin);
  const rec=an?an.recommend:null; S.an=an;
  if(rec)document.getElementById("rec").innerHTML=
    `<div style="font-size:22px;font-weight:700;color:${colOf(rec.score-50)}">${rec.verdict} <span class="muted" style="font-size:14px">(${rec.score}/100)</span></div>
     <div class="bar" style="margin:8px 0"><i style="width:${rec.score}%"></i></div>
     <div class="note">${rec.reasons.map(r=>"• "+String(r).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;")).join("<br>")}</div>`;
  if(alt){ renderAltGrid(document.getElementById("altStock"),alt.indices);
    const ts=document.getElementById("altTs"); if(ts&&alt.updatedAt) ts.textContent="更新时间: "+alt.updatedAt+" · 数据基准 "+(alt.dataAsOfLabel||""); }
  await renderChart(an);
  document.querySelectorAll("#ptabs button").forEach(b=>b.onclick=()=>{S.period=b.dataset.p;
    document.querySelectorAll("#ptabs button").forEach(x=>x.classList.remove("active"));b.classList.add("active");renderChart(an);});
  document.querySelectorAll(".seg button").forEach(b=>b.onclick=()=>{S.sub=b.dataset.s==="none"?false:b.dataset.s;
    document.querySelectorAll(".seg button").forEach(x=>x.classList.remove("active"));b.classList.add("active");renderChart(an);});
  document.getElementById("maChk").onchange=e=>{S.showMA=e.target.checked;renderChart(an);};
  const favBtn=document.getElementById("fav");
  const isFav=getFav().some(x=>x.code===code);
  favBtn.textContent=(isFav?"★":"☆")+" 自选";
  favBtn.onclick=e=>{e.preventDefault();e.stopPropagation();toggleFav(code,qq.name,S.market);};
  // 深度数据标签页（按需加载，避免首页轮询东财）
  S.deepTab = S.deepTab || "资金流向";
  document.querySelectorAll("#deepTabs button").forEach(b=>b.onclick=()=>{
    S.deepTab=b.dataset.t; document.querySelectorAll("#deepTabs button").forEach(x=>x.classList.remove("active"));
    b.classList.add("active"); loadDeep(code, b.dataset.t);
  });
  loadDeep(code, S.deepTab);
}

async function loadDeep(code, tab){
  const box=document.getElementById("deepBody"); if(!box) return;
  box.innerHTML=skRows(6);
  if(tab==="财报三表"){
    box.innerHTML=`<div class="seg" id="finType">${["lrb","fzb","llb"].map(t=>`<button data-f="${t}" class="${t==='lrb'?'active':''}">${t==='lrb'?'利润表':t==='fzb'?'资产负债表':'现金流量表'}</button>`).join("")}</div><div id="finBox" style="margin-top:10px"></div>`;
    const loadFin=async (f)=>{ const d=await api("/api/sinafin",{code,type:f}); renderFinanceTable(document.getElementById("finBox"),d,f); };
    document.querySelectorAll("#finType button").forEach(b=>b.onclick=()=>{ document.querySelectorAll("#finType button").forEach(x=>x.classList.remove("active")); b.classList.add("active"); loadFin(b.dataset.f); });
    loadFin("lrb"); return;
  }
  const ep={ "资金流向":"/api/fundflow","龙虎榜":"/api/dragon","研报":"/api/reports","公告":"/api/ann" }[tab];
  if(!ep){box.innerHTML='<div class="note">未实现</div>';return;}
  const d=await api(ep,{code});
  if(tab==="资金流向") return renderDeepFlow(box,d);
  if(tab==="龙虎榜") return renderDeepDragon(box,d);
  if(tab==="研报") return renderDeepReports(box,d);
  if(tab==="公告") return renderDeepAnn(box,d);
}
function renderDeepFlow(box,d){
  if(!d || d.source!=="live-eastmoney" || (!d.minute.length && !d.d120.length)){
    box.innerHTML=`<div class="note">${d&&d.note?d.note:"资金流向暂不可用"}</div>`; return;
  }
  const wan=x=>x==null?"—":(x/1e4).toFixed(0)+"万";
  const col=x=>x==null?"#888":x>=0?DOWN:UP;
  const recent=(d.d120||[]).slice(-8).reverse().map(r=>`<div class="row"><span class="k">${r.date}</span><b style="color:${col(r.main_net)}">主力 ${(r.main_net/1e4).toFixed(0)}万</b><span class="muted" style="font-size:11px">超大 ${(r.super_net/1e4).toFixed(0)}万</span></div>`).join("");
  box.innerHTML=`<div class="row"><span class="k">今日主力净流入</span><b style="color:${col(d.main_net_today)}">${wan(d.main_net_today)}</b></div>
    <div class="row"><span class="k">近20日主力累计</span><b style="color:${col(d.main_net_20d)}">${wan(d.main_net_20d)}</b></div>
    <div class="note" style="margin:6px 0">近8日主力净流入(元):</div>${recent}
    <div class="muted" style="margin-top:6px">来源: 东方财富 push2(限流) · ${d.updatedAt}</div>`;
}
function renderDeepDragon(box,d){
  if(!d || d.source!=="live-eastmoney" || !d.records.length){
    box.innerHTML=`<div class="note">${d&&d.note?d.note:"该票近期无龙虎榜记录(或接口不可用)"}</div>`; return;
  }
  const recs=d.records.map(r=>`<div class="row"><span class="k">${r.date}</span><b>${r.reason}</b><span class="muted">净买 ${r.net_buy}万 · 换手 ${r.turnover}%</span></div>`).join("");
  const buy=(d.seats.buy||[]).map(s=>`<div class="row"><span class="k">${s.name}</span><b style="color:${colOf(s.net)}">净 ${s.net}万</b><span class="muted">买${s.buy_amt}/卖${s.sell_amt}万</span></div>`).join("");
  const sell=(d.seats.sell||[]).map(s=>`<div class="row"><span class="k">${s.name}</span><b style="color:${colOf(s.net)}">净 ${s.net}万</b><span class="muted">买${s.buy_amt}/卖${s.sell_amt}万</span></div>`).join("");
  const inst=d.institution;
  box.innerHTML=`<div class="note">上榜 ${d.records.length} 次 · 机构净 ${inst.net_amt}万(买${inst.buy_amt}/卖${inst.sell_amt})</div>
    <div style="font-weight:700;margin-top:8px">买入席位 TOP5</div>${buy||'<div class="note">—</div>'}
    <div style="font-weight:700;margin-top:8px">卖出席位 TOP5</div>${sell||'<div class="note">—</div>'}
    <div style="font-weight:700;margin-top:8px">上榜记录</div>${recs}
    <div class="muted" style="margin-top:6px">来源: 东方财富 datacenter · ${d.updatedAt}</div>`;
}
function renderDeepReports(box,d){
  if(!d || d.source!=="live-eastmoney" || !d.reports.length){
    box.innerHTML=`<div class="note">${d&&d.note?d.note:"研报暂不可用"}</div>`; return;
  }
  const rows=d.reports.slice(0,12).map(r=>{const q=encodeURIComponent(r.title);
    return `<a class="news-item report-link" href="https://so.eastmoney.com/news/s?keyword=${q}" target="_blank" rel="noopener"><b>${r.title}</b>
    <div class="note">${r.date} · ${r.org} · ${r.rating} · 一致预期EPS ${r.eps_cur}/${r.eps_next} · 东财原文 ↗</div></a>`;}).join("");
  box.innerHTML=rows+`<div class="muted" style="margin-top:6px">来源: 东方财富 reportapi · ${d.updatedAt}</div>`;
}
function renderDeepAnn(box,d){
  if(!d || d.source!=="live-cninfo" || !d.anns.length){
    box.innerHTML=`<div class="note">${d&&d.note?d.note:"公告暂不可用"}</div>`; return;
  }
  const rows=d.anns.slice(0,12).map(a=>`<div class="news-item"><a href="${a.url}" target="_blank" style="color:#58a6ff">${a.title}</a>
    <div class="note">${a.date} · ${a.type}</div></div>`).join("");
  box.innerHTML=rows+`<div class="muted" style="margin-top:6px">来源: 巨潮 cninfo · ${d.updatedAt}</div>`;
}
function renderFinanceTable(box,d,type){
  if(!box) return;
  if(!d || d.source!=="live-sina" || !d.rows || !d.rows.length){
    box.innerHTML=`<div class="note">${d&&d.note?d.note:"财报暂不可用"}</div>`; return;
  }
  const keys=Object.keys(d.rows[0]).filter(k=>k!=="报告期");
  const head=`<tr><th>报告期</th>${keys.map(k=>`<th>${k}</th>`).join("")}</tr>`;
  const body=d.rows.map(r=>`<tr><td>${r["报告期"]}</td>${keys.map(k=>`<td>${r[k]}</td>`).join("")}</tr>`).join("");
  box.innerHTML=`<div style="overflow:auto"><table class="tbl"><thead>${head}</thead><tbody>${body}</tbody></table></div>
    <div class="muted" style="margin-top:6px">来源: 新浪财报三表(${type}) · ${d.updatedAt}</div>`;
}
async function renderChart(an){
  const cv=document.getElementById("chart");if(!cv)return;
  const kl=await api("/api/kline",{code:S.code,period:S.period,market:S.market});
  const series=kl?(kl.bars||kl):[];
  const prev=await api("/api/quote",{code:S.code,market:S.market});const pc=prev?prev.prevClose:0;
  let anns=[];
  if(S.period==="日K"&&an){const dims=an.dimensions;anns=computeAnnotations(series,dims);}
  const type=S.period==="分时"?"time":(["1分","5分","15分","30分","60分"].includes(S.period)?"min":null);
  // 默认可见根数按周期区分, 保证各周期蜡烛比例协调
  const defView=({"分时":240,"1分":150,"5分":120,"15分":100,"30分":90,"60分":80,"日K":120,"周K":100,"月K":90,"年K":22})[S.period]||120;
  drawChartV(cv,series,{type,sub:S.sub,showMA:S.showMA,prevClose:pc,h:430,annotations:anns,
              rockets:(kl&&kl.signals)||[],defView,maxBW:16});
}
function renderOrderbook(ob){
  const box=document.getElementById("ob"); if(!box) return;
  if(!ob || ob.source==="not-found" || (!ob.asks && !ob.bids)){
    box.innerHTML='<div class="note">该市场暂无盘口数据(代码不存在或接口未覆盖)</div>'; return;
  }
  const oob=ob;const maxv=Math.max(...oob.asks.map(x=>x.vol||0),...oob.bids.map(x=>x.vol||0),1);
  let html="";oob.asks.slice().reverse().forEach((a,i)=>{const w=oob.asks.length-i;
    html+=`<div class="line" data-side="卖" data-px="${a.price}"><span class="muted">卖${w}</span><span class="px down">${fmt(a.price)}</span>
      <span class="vol"><i style="width:${100-(a.vol||0)/maxv*100}%;background:${DOWN}"></i><span>${fmt(a.vol||0)}</span></span></div>`;});
  html+=`<div class="line" style="background:#11161f"><span class="muted">现价</span><span class="px" style="color:${colOf(oob.price)}">${fmt(oob.price)}</span><span class="muted"></span></div>`;
  oob.bids.forEach((b,i)=>{html+=`<div class="line" data-side="买" data-px="${b.price}"><span class="muted">买${i+1}</span><span class="px up">${fmt(b.price)}</span>
      <span class="vol"><i style="width:${100-(b.vol||0)/maxv*100}%;background:${UP}"></i><span>${fmt(b.vol||0)}</span></span></div>`;});
  html += ob.source==="demo"?'<div class="note">（演示盘口 · 本机联网+装 akshare 后转实时）</div>':'';
  box.innerHTML=html;
}
function renderNews(nn){const n=nn?nn.news:[];document.getElementById("news").innerHTML=n.slice(0,6).map(x=>{
  return `<a class="news-item ${x.sentiment} news-link" href="${newsHref(x)}"><span class="tag ${x.sentiment}">${x.sentiment}</span> <b>${x.title}</b>
   <div class="note">${x.time} · ${x.src} · ${newsHint(x)}</div></a>`;
}).join("")||'<div class="note">暂无资讯</div>';}
function renderFinance(ff){const f=ff?ff.finance:null;if(!f){document.getElementById("fin").innerHTML='<div class="note">暂无财报</div>';return;}
  document.getElementById("fin").innerHTML=
    `<div class="row"><span class="k">报告期</span><b>${f.reportDate}</b></div>
     <div class="row"><span class="k">营收</span><b>${(f.revenue/1e8).toFixed(2)}亿 (${sign(f.revenueYoY)}%)</b></div>
     <div class="row"><span class="k">净利润</span><b>${(f.netProfit/1e8).toFixed(2)}亿 (${sign(f.netProfitYoY)}%)</b></div>
     <div class="row"><span class="k">ROE / 毛利率</span><b>${f.roe}% / ${f.grossMargin}%</b></div>
     <div class="row"><span class="k">负债率 / EPS</span><b>${f.debtRatio}% / ${f.eps}</b></div>`;}

/* ---------- 另类指数详情(显示数据依据) ---------- */
async function viewAlt(id,code){
  const v=document.getElementById("view");
  const alt=await api("/api/alt",code?{code,market:_marketOf(code)}:{});
  const list=alt?alt.indices:[];
  const x=list.find(a=>a.id===id)||list[0];
  if(!x){v.innerHTML=`<div class="card">未找到该指数</div>`;return;}
  const ev=(x.evidence||[]).map(e=>`<div class="ev"><span>${e.label} <span class="muted">(${e.feature})</span></span>
    <b>权重 ${e.weight} · 值 ${e.value} · <span style="color:${colOf(e.value-50)}">${colOf(e.value-50)==UP?'看涨':'看跌'}</span></b>
    <span class="muted" style="font-size:11px">来源: ${e.src}</span></div>`).join("");
  v.innerHTML=`<div class="card"><div class="stock-head">
    <span class="em" style="font-size:30px">${x.emoji}</span><span class="nm">${x.name}</span>
    <span class="sc" style="color:${x.color};font-size:26px">${x.score}</span><span class="lv">${x.level}</span>
    <span class="pill">${x.polarity==='fear'?'恐慌型':'热度型'}</span></div>
    <div class="bar" style="margin:12px 0"><i style="width:${x.score}%"></i></div>
    <div class="row"><span class="k">人群画像</span><b>${x.crowd}</b></div>
    <div class="row"><span class="k">合成逻辑</span><b>${x.desc}</b></div>
    <div class="row"><span class="k">关联板块</span><b>${(x.sectors||[]).join("、")||"市场级"}</b></div>
    <div class="warn">⚠️ 该指数为<strong>模型合成</strong>(市场情绪引擎), 非直接行情数据。下方"数据依据"列出每个成分特征的取值与来源, 可逐项目追溯；行情类特征(涨跌家数/北向/技术)为真实 akshare 数据, 社媒/搜索类为聚合模型。</div>
    <h3 style="margin-top:14px">🔍 数据依据(可追溯)</h3>
    <div class="evidence-box">${ev||'<div class="note">无成分特征</div>'}</div>
    <h3 style="margin-top:16px">📦 内含成分股(点击跳转)</h3>
    <div class="scrollx">${(x.stocks&&x.stocks.length)?x.stocks.map(s=>`<span class="chip" ${s.code&&s.market&&['A','HK','US'].includes(s.market)?`onclick="location.hash='#/stock/${s.code}'"`:''}>${s.name}${s.code?(' '+s.code):''}</span>`).join(""):'<span class="muted">市场级综合指标, 无单一成分股</span>'}</div>
  </div>`;
}

/* ---------- 盘口详情 ---------- */
async function viewOrderbook(code){
  const v=document.getElementById("view");const ob=await api("/api/orderbook",{code,market:_marketOf(code)});
  const qq=(await api("/api/quote",{code,market:_marketOf(code)}))||{name:code,price:0,change:0,source:"demo"};
  let html="";const maxv=Math.max(...(ob?ob.asks:[]).map(x=>x.vol||0),...(ob?ob.bids:[]).map(x=>x.vol||0),1);
  if(ob){(ob.asks||[]).slice().reverse().forEach((a,i)=>{const w=ob.asks.length-i;html+=`<div class="row"><span class="k">卖${w}</span><span class="down">${fmt(a.price)}</span><span>${fmt(a.vol||0)} 手</span><span class="bar" style="flex:1"><i style="width:${(a.vol||0)/maxv*100}%;background:${DOWN}"></i></span></div>`;});
    (ob.bids||[]).forEach((b,i)=>{html+=`<div class="row"><span class="k">买${i+1}</span><span class="up">${fmt(b.price)}</span><span>${fmt(b.vol||0)} 手</span><span class="bar" style="flex:1"><i style="width:${(b.vol||0)/maxv*100}%;background:${UP}"></i></span></div>`;});}
  const bidV=(ob?ob.bids:[]).reduce((s,b)=>s+(b.vol||0),0),askV=(ob?ob.asks:[]).reduce((s,a)=>s+(a.vol||0),0);
  const wbi=(bidV-askV)/(bidV+askV)*100;
  v.innerHTML=`<div class="card"><div class="stock-head"><span class="nm">${qq.name}</span><span class="pill">${code}</span>
    <span class="big" style="color:${colOf(qq.change)}">${fmt(ob?ob.price:0)}</span></div>
    <h3>📊 盘口五档</h3>${html}
    <div class="row"><span class="k">委比</span><b style="color:${colOf(wbi)}">${sign(wbi)}%</b></div>
    <div class="row"><span class="k">委差(手)</span><b>${fmt(bidV-askV)}</b></div>
    <div class="note" style="margin-top:10px">委比>0 买方占优, <0 卖方占优。返回 <a href="#/stock/${code}">个股页</a>。</div></div>`;
}

/* ---------- 资讯 / 研报 / 分析 ---------- */
async function viewNews(code){const v=document.getElementById("view");
  const nn=(await api("/api/news",{code,market:_marketOf(code)}))||{news:[]};
  v.innerHTML=`<div class="card"><h3>📰 ${code} 资讯 / 舆情 <span class="sub">情感分类参考 topnews(利好/利空/中性)</span></h3>
    <div style="margin-bottom:8px">${["利好","利空","中性"].map(t=>`<span class="chip">${t} ${nn.news.filter(n=>n.sentiment===t).length}</span>`).join("")}</div>
    ${nn.news.map(n=>{return `<a class="news-item ${n.sentiment} news-link" href="${newsHref(n)}"><span class="tag ${n.sentiment}">${n.sentiment}</span> <b>${n.title}</b>
      <div class="note">${n.time} · ${n.src} · ${newsHint(n)}</div></a>`;}).join("")||'<div class="note">暂无资讯</div>'}</div>`;}
async function viewReport(code){const v=document.getElementById("view");
  const ff=(await api("/api/finance",{code,market:_marketOf(code)}))||{finance:null};
  const f=ff.finance;
  v.innerHTML=`<div class="card"><h3>📑 ${code} 财报 / 研报</h3>
    ${f?`<div class="row"><span class="k">报告期</span><b>${f.reportDate}</b></div>
     <div class="row"><span class="k">营业收入</span><b>${(f.revenue/1e8).toFixed(2)} 亿 (${sign(f.revenueYoY)}%)</b></div>
     <div class="row"><span class="k">净利润</span><b>${(f.netProfit/1e8).toFixed(2)} 亿 (${sign(f.netProfitYoY)}%)</b></div>
     <div class="row"><span class="k">ROE</span><b>${f.roe}%</b></div><div class="row"><span class="k">毛利率</span><b>${f.grossMargin}%</b></div>
     <div class="row"><span class="k">资产负债率</span><b>${f.debtRatio}%</b></div><div class="row"><span class="k">EPS</span><b>${f.eps}</b></div>`:'<div class="note">暂无财报</div>'}
    <div class="note" style="margin-top:10px">实时模式数据源: 东方财富/同花顺研报(参考 data-analysis-plus 与 westock-data)。</div></div>`;}
async function viewAnalysis(code){const v=document.getElementById("view");
  const a=await api("/api/analyze",{code,market:_marketOf(code)});
  if(!a){v.innerHTML=`<div class="card">分析失败</div>`;return;}
  const dims=a.dimensions;
  v.innerHTML=`<div class="grid cols-2">
    <div class="card"><h3>🎯 ${a.quote.name}(${code}) 综合投资建议</h3>
      <div style="font-size:24px;font-weight:700;color:${colOf(a.recommend.score-50)}">${a.recommend.verdict} <span class="muted" style="font-size:15px">${a.recommend.score}/100</span></div>
      <div class="bar" style="margin:10px 0"><i style="width:${a.recommend.score}%"></i></div>
      <div class="note">${a.recommend.reasons.map(r=>"• "+String(r).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;")).join("<br>")}</div>
      <h3 style="margin-top:16px">🧭 另类人群指数</h3>
      <div class="alt-grid">${a.indices.map(x=>`<div class="alt-card" onclick="location.hash='#/alt/${x.id}'"><div class="em">${x.emoji}</div>
        <div class="nm">${x.name}</div><div class="sc" style="color:${x.color}">${x.score}</div>
        <span class="lv">${x.level}</span><div class="bar"><i style="width:${x.score}%"></i></div></div>`).join("")}</div></div>
    <div><div class="card"><h3>📐 五维分析(market-sentiment)</h3>
      ${Object.entries(dims).filter(([k])=>k!=="sub").map(([k,val])=>`<div class="row"><span class="k">${({sentiment:"情绪面",crowd:"人群面",capital:"资金面",sector:"板块面",technical:"技术面"})[k]}</span><b style="color:${colOf(val-50)}">${val}</b></div>`).join("")}
      <div class="row"><span class="k">散户活跃</span><b>${dims.sub.retail}</b></div><div class="row"><span class="k">机构活跃</span><b>${dims.sub.institutional}</b></div></div>
      <div class="card" style="margin-top:16px"><h3>📊 技术信号</h3>
        <div class="row"><span class="k">结论</span><b>${a.tech.summary} (${a.tech.score})</b></div>
        <div class="row"><span class="k">RSI</span><b>${a.tech.rsi}</b></div><div class="row"><span class="k">MACD柱</span><b>${a.tech.macd}</b></div>
        <div class="note" style="margin-top:8px">${(a.tech.signals||[]).map(s=>String(window.jzT?jzT(String(s)):s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;")).join((window.jzLang&&jzLang()==="en")?"; ":"；")}</div></div>
      <div class="card" style="margin-top:16px"><h3>💰 估值分位(valuation-analysis)</h3><div id="val"></div></div>
    </div></div>`;
  const val=await api("/api/valuation",{code,market:_marketOf(code)});
  if(val)document.getElementById("val").innerHTML=
    `<div class="row"><span class="k">PE(TTM)</span><b>${fmt(val.pe)}</b><span class="muted">${(window.jzT?jzT("分位"):"分位")} ${val.pe_percentile!=null?val.pe_percentile+"%":"n/a"}</span></div>
     <div class="row"><span class="k">PB</span><b>${fmt(val.pb)}</b><span class="muted">${(window.jzT?jzT("分位"):"分位")} ${val.pb_percentile!=null?val.pb_percentile+"%":"n/a"}</span></div>
     <div class="note">${val.note}</div>`;
}

/* ---------- 市场情绪页 ---------- */
async function viewMS(){
  const v=document.getElementById("view");
  const d=await api("/api/market_sentiment");
  if(!d){v.innerHTML=`<div class="card">加载失败</div>`;return;}
  const fg=d.fear_greed;const col=fg>=60?DOWN:fg<=40?UP:GOLD;
  v.innerHTML=`<div class="grid cols-2">
    <div class="card"><h3>🌡️ 市场情绪温度计 <span class="sub">恐惧贪婪指数(market-sentiment 合并入口)</span></h3>
      <div class="gauge"><div class="num" style="color:${col}">${fg}</div>
        <div><div style="font-size:18px;font-weight:700">市场环境: <span style="color:${col}">${d.environment}</span></div>
        <div class="bar" style="margin-top:8px;width:220px"><i style="width:${fg}%"></i></div>
        <div class="note">0=极度恐慌, 100=极度贪婪。更新于 ${d.updatedAt||"—"} · 数据基准: <b>${d.dataAsOfLabel||"—"}</b></div></div></div>
      <h3 style="margin-top:16px">📊 五维</h3>
      ${Object.entries(d.dims).filter(([k])=>k!=="sub").map(([k,val])=>`<div class="row"><span class="k">${({sentiment:"情绪面",crowd:"人群面",capital:"资金面",sector:"板块面",technical:"技术面"})[k]}</span><b style="color:${colOf(val-50)}">${val}</b></div>`).join("")}
    </div>
    <div class="card"><h3>🧭 另类人群指数</h3><div class="alt-grid" id="msAlt"></div></div>
  </div>
  <div class="card" style="margin-top:16px"><h3>🔥 社媒情绪实时聚合 <span class="sub">StockTwits / Reddit / 雪球 / 百度 / X·小红书·抖音 · 每 10 分钟刷新</span></h3>
    <div id="social" class="social-box">${skRows(6)}</div></div>`;
  renderAltGrid(document.getElementById("msAlt"),d.indices);
  renderSocial(d.social || await api("/api/social"));
}

/* ---------- 自选 / 关于 ---------- */
function getFav(){try{return JSON.parse(localStorage.getItem("fav")||"[]");}catch(e){return[];}}
function toggleFav(code,name,market){
  if(!code)return;
  const f=getFav();
  const i=f.findIndex(x=>x.code===code);
  if(i>=0)f.splice(i,1);
  else f.push({code,name:name||code,market:market||"A"});
  localStorage.setItem("fav",JSON.stringify(f));
  // 如果当前在个股页，只刷新按钮状态；否则按路由重渲染
  const h=location.hash.replace(/^#\/?/,"").split("?")[0];
  if(h.startsWith("stock/")){
    const btn=document.getElementById("fav");
    if(btn){
      const nowIn=getFav().some(x=>x.code===code);
      btn.textContent=(nowIn?"★":"☆")+" 自选";
    }
    viewWatch();
  }else{
    renderView();
  }
}
async function viewWatch(){const v=document.getElementById("view");const f=getFav();
  v.innerHTML=`<div class="card"><h3>⭐ 我的自选</h3>
    ${f.length?f.map(s=>`<div class="row"><a href="#/stock/${s.code}"><b>${escapeHtml(s.name)}</b> ${s.code}</a>
      <button class="chip fav-btn-sm" type="button" data-code="${s.code}" data-name="${escapeHtml(s.name)}" data-market="${s.market||'A'}">移除</button></div>`).join(""):'<div class="note">暂无自选。在个股页点击 ☆ 自选 添加。</div>'}</div>`;
  v.querySelectorAll(".fav-btn-sm").forEach(b=>{
    b.onclick=e=>{e.preventDefault();e.stopPropagation();toggleFav(b.dataset.code,b.dataset.name,b.dataset.market);};
  });
}
/* ---------- 量化筛选 / 策略回测 ---------- */
let _QFIELDS=null, _QSTRATS=null;
function qFieldOptions(){
  if(!_QFIELDS) return "";
  const F=_QFIELDS.fields;
  const o=g=>Object.keys(F).filter(k=>F[k].group===g).map(k=>`<option value="${k}">${F[k].label}</option>`).join("");
  const grp=(g,label)=>`<optgroup label="${label}">${o(g)}</optgroup>`;
  return grp("spot","快照指标")+grp("tech","技术指标")+grp("fin","财务指标")+grp("sentiment","情绪量化");
}
function qWireRow(row){
  const F=_QFIELDS.fields;
  const fsel=row.querySelector(".c-field"), osel=row.querySelector(".c-op"), vsel=row.querySelector(".c-val");
  function fillVal(){
    const t=F[fsel.value].type;
    if(t==="bool") vsel.innerHTML=`<select class="c-v"><option value="1">成立</option><option value="0">不成立</option></select>`;
    else vsel.innerHTML=`<input class="c-v" type="number" step="any" placeholder="数值${F[fsel.value].unit?('('+F[fsel.value].unit+')'):''}"/>`;
  }
  function fillOp(){
    const t=F[fsel.value].type;
    const ops=t==="bool"?[["eq","="]]:[["gt",">"],["gte","≥"],["lt","<"],["lte","≤"],["eq","="],["between","介于"]];
    osel.innerHTML=ops.map(o=>`<option value="${o[0]}">${o[1]}</option>`).join("");
  }
  fsel.onchange=()=>{fillOp();fillVal();};
  row.querySelector(".c-del").onclick=()=>row.remove();
  fillOp();fillVal();
}
function qCollect(box){
  const F=_QFIELDS.fields; const conds=[];
  for(const r of box.querySelectorAll(".cond-row")){
    const f=r.querySelector(".c-field").value, op=r.querySelector(".c-op").value;
    const raw=r.querySelector(".c-v").value;
    if(F[f].type==="bool"){ if(raw==="")continue; conds.push({field:f,op:"eq",value:raw==="1"?1:0}); continue; }
    if(raw==="")continue;
    let val = op==="between"? raw.split("~").map(Number) : Number(raw);
    conds.push({field:f,op,value:val});
  }
  return conds;
}
async function viewQuant(){
  const v=document.getElementById("view");
  v.innerHTML=`<div class="card">
    <h3>📊 量化筛选 / 策略回测 <span class="muted" style="font-size:12px">（完全本地·免费·真实数据：akshare→腾讯/东方财富/新浪）</span></h3>
    <div class="tabs" id="qTabs">
      <button class="tab active" data-t="screen">量化筛选</button>
      <button class="tab" data-t="bt">策略回测</button>
    </div>
    <div id="qScreen" class="q-pane"></div>
    <div id="qBt" class="q-pane" style="display:none"></div>
  </div>`;
  v.querySelectorAll("#qTabs .tab").forEach(b=>b.onclick=()=>{
    v.querySelectorAll("#qTabs .tab").forEach(x=>x.classList.toggle("active",x===b));
    document.getElementById("qScreen").style.display=b.dataset.t==="screen"?"block":"none";
    document.getElementById("qBt").style.display=b.dataset.t==="bt"?"block":"none";
  });
  if(!_QFIELDS){ const f=await api("/api/quant/fields"); if(f&&f.fields) _QFIELDS=f; }
  if(!_QSTRATS){ const s=await api("/api/quant/strategies"); if(s&&s.strategies) _QSTRATS=s.strategies; }
  renderScreen();
  renderBacktest();
}
function renderScreen(){
  const el=document.getElementById("qScreen");
  if(!_QFIELDS){ el.innerHTML='<div class="note">指标目录加载失败，请刷新</div>'; return; }
  el.innerHTML=`<div class="note">全市场 A 股实时筛选：先用 <b>快照类</b> 指标（PE/PB/市值/换手…）秒级过滤，再叠加 <b>技术/财务</b> 指标对候选集算 K 线。技术层候选上限 250 只（接口限速）。</div>
    <div id="condBox"></div>
    <div style="margin:10px 0">
      <button class="chip" id="addCond">+ 添加条件</button>
      <button class="btn" id="runScreen">开始筛选</button>
      <span class="muted" id="screenStat"></span>
    </div>
    <div id="screenRes"></div>`;
  const box=document.getElementById("condBox");
  function addCondRow(){
    const row=document.createElement("div"); row.className="cond-row";
    row.innerHTML=`<select class="c-field">${qFieldOptions()}</select><select class="c-op"></select><span class="c-val"></span><button class="chip c-del">×</button>`;
    box.appendChild(row); qWireRow(row);
  }
  addCondRow();
  document.getElementById("addCond").onclick=addCondRow;
  document.getElementById("runScreen").onclick=async()=>{
    const conds=qCollect(box);
    if(!conds.length){ document.getElementById("screenStat").textContent="请至少填一个条件"; return; }
    document.getElementById("screenStat").textContent="筛选中…";
    const d=await apiPost("/api/quant/screen",{conditions:conds,limit:60});
    renderScreenRes(d);
  };
}
function renderScreenRes(d){
  const box=document.getElementById("screenRes");
  if(!d){ box.innerHTML='<div class="note">请求失败</div>'; return; }
  if(d.source==="fail"){ box.innerHTML=`<div class="note">⚠ ${escapeHtml(d.note||'筛选失败')}</div>`; return; }
  const stat=document.getElementById("screenStat");
  if(stat) stat.textContent=`扫描 ${d.total_scanned} 只 · 命中 ${d.matched_total} 只${d.capped?('（候选上限'+d.candidate_count+'）'):''}`;
  if(!d.matched||!d.matched.length){ box.innerHTML='<div class="note">无符合条件的个股，放宽条件试试</div>'; return; }
  let html=`<table class="qtab"><thead><tr><th>代码</th><th>名称</th><th>价</th><th>涨%</th><th>PE</th><th>PB</th><th>总市值(亿)</th><th>命中理由</th><th>投资建议</th></tr></thead><tbody>`;
  for(const m of d.matched){
    html+=`<tr onclick="location.hash='#/stock/${m.code}'" style="cursor:pointer">
      <td>${m.code}</td><td>${escapeHtml(m.name)}</td><td>${fmt(m.price)}</td>
      <td style="color:${colOf(m.change_pct)}">${sign(m.change_pct)}</td>
      <td>${fmt(m.pe)}</td><td>${fmt(m.pb)}</td><td>${fmt(m.total_mv)}</td>
      <td class="q-reason">${m.reasons.map(escapeHtml).join("；")}</td>
      <td class="q-advice">${escapeHtml(m.advice)}</td></tr>`;
  }
  html+="</tbody></table>";
  html+=`<div class="q-row" style="margin-top:8px"><button class="chip" onclick="exportScreen()">📥 导出 Excel</button></div>`;
  if(d.note) html+=`<div class="note">${escapeHtml(d.note)}</div>`;
  _QSCREEN_LAST=d.matched;
  box.innerHTML=html;
}
function renderBacktest(){
  const el=document.getElementById("qBt");
  if(!_QSTRATS){ el.innerHTML='<div class="note">策略加载失败</div>'; return; }
  const presets=_QSTRATS.map(s=>`<option value="${s.id}">${s.name} — ${s.desc}</option>`).join("");
  const today=new Date().toISOString().slice(0,10);
  const y5=new Date(Date.now()-5*365*864e5).toISOString().slice(0,10);
  el.innerHTML=`<div class="note">策略回测：选预设 / AI 生成 / 自定义买卖条件，对股票池在历史区间（≤5年）逐日回测，给出总收益/年化/最大回撤/夏普/胜率。</div>
   <div class="q-row"><label>AI 生成：</label><input id="btText" placeholder="描述需求，如：低估值价值投资 / RSI超卖反转 / 均线多头趋势" style="flex:1"/>
     <button class="chip" id="btGen">生成策略</button></div>
   <div class="q-row"><label>预设：</label><select id="btPreset">${presets}</select>
     <button class="chip" id="btUsePreset">填入条件</button></div>
   <div id="btConds"></div>
   <div class="q-row"><label>股票池：</label><textarea id="btUniv" rows="2" placeholder="代码逗号/空格分隔，如 600519 000858 300750；留空默认回测示例 600519"></textarea></div>
   <div class="q-row"><label>区间：</label><input id="btStart" type="date" value="${y5}"/> ~ <input id="btEnd" type="date" value="${today}"/>
     <label>最大持仓：</label><input id="btMax" type="number" value="5" style="width:60px"/>
     <button class="btn" id="btRun">运行回测</button><span class="muted" id="btStat"></span></div>
   <div id="btRes"></div>`;
  document.getElementById("btConds").innerHTML=`<div class="q-cond-block"><b>买入条件（全部满足）：</b><div id="btEntry"></div><button class="chip" id="btAddEntry">+ 条件</button></div>
    <div class="q-cond-block"><b>卖出条件（全部满足）：</b><div id="btExit"></div><button class="chip" id="btAddExit">+ 条件</button></div>`;
  document.getElementById("btAddEntry").onclick=()=>addBtCondEmpty("btEntry");
  document.getElementById("btAddExit").onclick=()=>addBtCondEmpty("btExit");
  addBtCondWith("btEntry",{field:"rsi_oversold",op:"eq",value:1});
  addBtCondWith("btExit",{field:"rsi_overbought",op:"eq",value:1});
  document.getElementById("btUsePreset").onclick=()=>{
    const s=_QSTRATS.find(x=>x.id===document.getElementById("btPreset").value);
    if(s) fillBtFromStrategy({entry:s.entry,exit:s.exit,name:s.name});
  };
  document.getElementById("btGen").onclick=async()=>{
    const txt=document.getElementById("btText").value.trim(); if(!txt)return;
    document.getElementById("btStat").textContent="生成中…";
    const d=await apiPost("/api/quant/generate",{text:txt});
    if(d&&d.strategy){ fillBtFromStrategy(d.strategy); document.getElementById("btStat").textContent=d.explain||"已生成"; }
    else document.getElementById("btStat").textContent="生成失败";
  };
  document.getElementById("btRun").onclick=async()=>{
    const entry=qCollect(document.getElementById("btEntry"));
    const exit=qCollect(document.getElementById("btExit"));
    if(!entry.length||!exit.length){ document.getElementById("btStat").textContent="需同时定义买卖条件"; return; }
    const univ=document.getElementById("btUniv").value.trim();
    const universe=univ? univ.split(/[\s,，]+/).filter(Boolean):["600519"];
    const strat={name:"自定义策略",entry,exit,universe,
      start:document.getElementById("btStart").value,end:document.getElementById("btEnd").value,
      max_positions:Number(document.getElementById("btMax").value)||1,initial_capital:100000};
    document.getElementById("btStat").textContent="回测中…（拉取历史K线，请稍候）";
    const d=await apiPost("/api/quant/backtest",{strategy:strat});
    renderBtRes(d);
  };
}
function addBtCondEmpty(boxId){
  const box=document.getElementById(boxId);
  const row=document.createElement("div"); row.className="cond-row";
  row.innerHTML=`<select class="c-field">${qFieldOptions()}</select><select class="c-op"></select><span class="c-val"></span><button class="chip c-del">×</button>`;
  box.appendChild(row); qWireRow(row);
}
function addBtCondWith(boxId,c){
  const box=document.getElementById(boxId);
  const row=document.createElement("div"); row.className="cond-row";
  row.innerHTML=`<select class="c-field">${qFieldOptions()}</select><select class="c-op"></select><span class="c-val"></span><button class="chip c-del">×</button>`;
  box.appendChild(row); qWireRow(row);
  row.querySelector(".c-field").value=c.field;
  row.querySelector(".c-field").dispatchEvent(new Event("change"));
  row.querySelector(".c-op").value=c.op;
  const v=row.querySelector(".c-v");
  if(v.tagName==="SELECT") v.value=String(c.value);
  else v.value=Array.isArray(c.value)?c.value.join("~"):c.value;
}
function fillBtFromStrategy(st){
  document.getElementById("btEntry").innerHTML=""; document.getElementById("btExit").innerHTML="";
  (st.entry||[]).forEach(c=>addBtCondWith("btEntry",c));
  (st.exit||[]).forEach(c=>addBtCondWith("btExit",c));
}
function qEquitySVG(eq){
  const W=720,H=240,pad=34;
  const vs=eq.map(e=>e.v); const min=Math.min(...vs),max=Math.max(...vs);
  const x=i=>pad+(W-2*pad)*i/(eq.length-1);
  const y=v=>H-pad-(H-2*pad)*(v-min)/((max-min)||1);
  const pts=eq.map((e,i)=>`${x(i).toFixed(1)},${y(e.v).toFixed(1)}`).join(" ");
  const by=y(eq[0].v);
  return `<svg viewBox="0 0 ${W} ${H}" class="q-svg" preserveAspectRatio="none">
    <line x1="${pad}" y1="${by}" x2="${W-pad}" y2="${by}" stroke="#555" stroke-dasharray="4"/>
    <polyline fill="none" stroke="#f0a020" stroke-width="2" points="${pts}"/></svg>`;
}
function metric(label,val,color){ return `<div class="q-metric"><div class="q-mv" style="color:${color||'#e6edf3'}">${val}</div><div class="q-ml">${label}</div></div>`; }
function renderBtRes(d){
  const box=document.getElementById("btRes");
  if(!d){ box.innerHTML='<div class="note">请求失败</div>'; return; }
  if(!d.ok){ box.innerHTML=`<div class="note">⚠ ${escapeHtml(d.note||'回测失败')}</div>`; return; }
  const m=d.metrics;
  const cards=`<div class="q-metrics">
    ${metric("总收益",m.total_return+"%",colOf(m.total_return))}
    ${metric("年化",m.cagr+"%",colOf(m.cagr))}
    ${metric("最大回撤",m.max_drawdown+"%","#ef4b4b")}
    ${metric("夏普",m.sharpe,"")}
    ${metric("胜率",m.win_rate+"%","")}
    ${metric("交易次数",m.trade_count,"")}
    ${metric("盈亏比",m.profit_factor,"")}
    ${metric("买入持有基准",m.buyhold_return+"%",colOf(m.buyhold_return))}
  </div>`;
  const eq=(d.equity&&d.equity.length>1)?qEquitySVG(d.equity):"";
  let trades="";
  if(d.trades&&d.trades.length){
    trades=`<div class="q-sub">最近 ${d.trades.length} 笔交易</div><table class="qtab"><thead><tr><th>代码</th><th>买入日</th><th>买入</th><th>卖出日</th><th>卖出</th><th>收益%</th><th>持有(日)</th></tr></thead><tbody>`+
      d.trades.map(t=>`<tr><td>${t.symbol}</td><td>${t.entry_date}</td><td>${fmt(t.entry)}</td><td>${t.exit_date}</td><td>${fmt(t.exit)}</td><td style="color:${colOf(t.ret)}">${sign(t.ret)}</td><td>${fmt(t.hold_days,0)}</td></tr>`).join("")+`</tbody></table>`;
  }
  _QBT_LAST=d;
  box.innerHTML=cards+`<div class="q-sub">策略：${escapeHtml(d.strategy)} ｜ 区间 ${d.start}~${d.end} ｜ 股票池 ${d.universe_size} 只
    <button class="chip" style="margin-left:8px" onclick="exportBacktest()">📥 导出 Word 报告</button></div>`+eq+trades;
}

/* ---------- 宏观简报 / 财经简报 / 短线诊断（新装 skill 能力移植, skills_ext.py） ---------- */
async function viewBrief(){
  const v=document.getElementById("view");
  v.innerHTML=`<div class="card"><h3>📊 宏观简报 · 每日财经 · 短线诊断</h3>
    <div class="tabs">
      <span class="tab active" data-t="macro">宏观日报</span>
      <span class="tab" data-t="daily">财经简报</span>
      <span class="tab" data-t="stg">短线诊断</span>
    </div>
    <div id="briefBody"><div class="note">加载中…</div></div></div>`;
  const tabs=v.querySelectorAll(".tab");
  tabs.forEach(t=>t.onclick=()=>{tabs.forEach(x=>x.classList.remove("active"));t.classList.add("active");
    const k=t.dataset.t; if(k==="macro")renderMacro(); else if(k==="daily")renderDaily(); else renderStrength();});
  renderMacro();
}
async function renderMacro(){
  const box=document.getElementById("briefBody");
  box.innerHTML='<div class="note">拉取宏观数据中…</div>';
  const d=await api("/api/macro");
  if(!d||!d.items){ box.innerHTML='<div class="note">宏观数据不可用</div>'; return; }
  let html=`<div class="note">共 ${d.total} 项核心指标，${d.live_count} 项已获取真实数据 · 更新于 ${d.updated||"-"}</div><div class="macro-grid">`;
  for(const it of d.items){
    const val=it.value!=null?`${it.value}${it.unit||""}`:"待发布";
    html+=`<div class="macro-item">
      <div class="macro-head"><b>${escapeHtml(it.name)}</b><span class="macro-val" style="color:${it.value!=null?'#f0a020':'#888'}">${escapeHtml(String(val))}</span></div>
      ${it.date?`<div class="macro-date">${escapeHtml(String(it.date))}</div>`:""}
      <div class="macro-doc">${escapeHtml(it.explain)}</div>
      <div class="macro-read">📖 ${escapeHtml(it.read)}</div></div>`;
  }
  html+=`</div><div class="note">${escapeHtml(d.disclaimer||"")}</div>`;
  box.innerHTML=html;
}
async function renderDaily(){
  const box=document.getElementById("briefBody");
  box.innerHTML='<div class="note">聚合今日简报中…</div>';
  const d=await api("/api/daily_brief");
  if(!d||!d.sections){ box.innerHTML='<div class="note">简报不可用</div>'; return; }
  let html=`<div class="note">${d.date} 每日简报 · 聚合市场情绪 + 今日要闻 + 宏观速览</div>`;
  for(const s of d.sections){
    html+=`<div class="q-sub" style="margin-top:10px"><b>${escapeHtml(s.title)}</b></div>`;
    if(s.type==="sentiment"&&s.data){
      const ms=s.data;
      html+=`<div class="note">情绪温度 ${ms.temperature!=null?ms.temperature:(ms.score!=null?ms.score:"-")} ｜ ${escapeHtml(ms.summary||ms.label||ms.level||"")}</div>`;
    }else if(s.type==="news"&&Array.isArray(s.data)){
      html+=s.data.map(n=>`<div class="brief-news">· ${escapeHtml(n.title||n.text||String(n))}${n.time?`<span class="muted"> ${escapeHtml(n.time)}</span>`:""}</div>`).join("");
    }else if(s.type==="macro"&&Array.isArray(s.data)){
      html+=s.data.map(m=>`<div class="brief-news">· ${escapeHtml(m.name)}：<b style="color:#f0a020">${m.value}${m.unit||""}</b> <span class="muted">${escapeHtml(m.read||"")}</span></div>`).join("");
    }
  }
  html+=`<div class="note">${escapeHtml(d.note||"")}</div>`;
  box.innerHTML=html;
}
async function renderStrength(){
  const box=document.getElementById("briefBody");
  box.innerHTML=`<div class="note">短线强度诊断（五维评分 0-100）：相对大盘30 + 量能20 + 日内趋势20 + 资金流20 + 筹码10。输入最多 20 只代码。</div>
    <div class="q-row"><input id="stgCodes" placeholder="代码逗号/空格分隔，如 600519 000858 300750" style="flex:1"/>
      <button class="btn" id="stgRun">诊断</button><span class="muted" id="stgStat"></span></div>
    <div id="stgRes"></div>`;
  document.getElementById("stgRun").onclick=async()=>{
    const raw=document.getElementById("stgCodes").value.trim(); if(!raw)return;
    const codes=raw.split(/[\s,，]+/).filter(Boolean);
    document.getElementById("stgStat").textContent="诊断中…";
    const d=await apiPost("/api/strength",{codes});
    document.getElementById("stgStat").textContent="";
    renderStrengthRes(d);
  };
}
function renderStrengthRes(d){
  const box=document.getElementById("stgRes");
  if(!d||!d.ok){ box.innerHTML=`<div class="note">⚠ ${escapeHtml((d&&d.note)||"诊断失败")}</div>`; return; }
  let html=`<div class="q-sub">大盘：沪 <span style="color:${colOf(d.market.sh_pct)}">${sign(d.market.sh_pct)}</span> ｜ 深 <span style="color:${colOf(d.market.sz_pct)}">${sign(d.market.sz_pct)}</span> ｜ 平均强度 <b>${d.avg_score}</b> ｜ ${escapeHtml(d.judgment)}</div>`;
  for(const s of d.stocks){
    if(!s.ok){ html+=`<div class="note">${s.code}：${escapeHtml(s.note||"不可用")}</div>`; continue; }
    const col=s.score>=60?"#ef4b4b":(s.score>=40?"#f0a020":"#3fb950");
    html+=`<div class="stg-card">
      <div class="stg-head" onclick="location.hash='#/stock/${s.code}'" style="cursor:pointer">
        <b>${s.code} ${escapeHtml(s.name)}</b>
        <span>现价 ${fmt(s.price)}（<span style="color:${colOf(s.pct)}">${sign(s.pct)}</span>）</span>
        <span class="stg-score" style="color:${col}">${s.score}<small>/100 ${escapeHtml(s.level)}</small></span></div>
      <div class="stg-dims">${s.components.map(c=>`<div class="stg-dim"><span>${escapeHtml(c.dim)} ${c.score}/${c.max}</span><span class="muted">${escapeHtml(c.detail)}</span></div>`).join("")}</div>
      <div class="stg-sug">💡 ${escapeHtml(s.suggestion)}</div></div>`;
  }
  html+=`<div class="note">${escapeHtml(d.note||"")}</div>`;
  box.innerHTML=html;
}
/* ---------- 导出（xlsx/docx, 纯本地生成） ---------- */
function dlB64(res){
  if(!res||!res.ok){ alert("导出失败"); return; }
  const bin=atob(res.b64); const arr=new Uint8Array(bin.length);
  for(let i=0;i<bin.length;i++)arr[i]=bin.charCodeAt(i);
  const blob=new Blob([arr],{type:res.mime});
  const a=document.createElement("a"); a.href=URL.createObjectURL(blob); a.download=res.filename;
  document.body.appendChild(a); a.click(); setTimeout(()=>{URL.revokeObjectURL(a.href);a.remove();},800);
}
let _QSCREEN_LAST=null,_QBT_LAST=null;
async function exportScreen(){
  if(!_QSCREEN_LAST||!_QSCREEN_LAST.length){ alert("请先运行筛选"); return; }
  dlB64(await apiPost("/api/export/screen",{matched:_QSCREEN_LAST}));
}
async function exportBacktest(){
  if(!_QBT_LAST){ alert("请先运行回测"); return; }
  dlB64(await apiPost("/api/export/backtest",{backtest:_QBT_LAST}));
}

/* ---------- 智能问财（NeoData + 平安资讯） ---------- */
async function viewNL(){
  const v=document.getElementById("view");
  v.innerHTML=`<div class="card"><h3>🤖 智能问财（NeoData 自然语言金融搜索）</h3>
    <div class="note">一句话查股价 / 资金流向 / 财报 / 板块 / 宏观 / 外汇 / 大宗商品。示例：「贵州茅台最新股价」「白酒板块今天资金流向如何？」</div>
    <div class="search" style="margin:8px 0">
      <input id="nlQ" placeholder="输入金融问题，回车查询" autocomplete="off"/>
      <button id="nlGo">问财</button></div>
    <div id="nlRes" class="nl-res"><div class="note">输入问题后点「问财」。</div></div></div>
  <div class="card" style="margin-top:16px"><h3>📰 资讯问答（平安证券 · 需 API Key）</h3>
    <div class="note">自然语言检索新闻/研报/快讯。未配置 PINGAN_SKILL_APIKEY 时会提示无法使用。</div>
    <div class="search" style="margin:8px 0">
      <input id="nsQ" placeholder="输入资讯问题，如：澜起科技最近有什么消息" autocomplete="off"/>
      <button id="nsGo">查资讯</button></div>
    <div id="nsRes" class="nl-res"><div class="note">输入问题后点「查资讯」。</div></div></div>`;
  const run=async()=>{const q=document.getElementById("nlQ").value.trim();if(!q)return;
    const box=document.getElementById("nlRes");box.innerHTML='<div class="note">查询中…</div>';
    const d=await api("/api/nlquery",{q});renderNL(box,d);};
  // 支持从快讯/资讯点击跳转: #/nl?q=关键词 → 自动预填并查询
  const _hm=location.hash.match(/#\/nl\?(.*)/);
  const _preset=_hm?new URLSearchParams(_hm[1]).get("q")||"":"";
  if(_preset) document.getElementById("nlQ").value=_preset;
  document.getElementById("nlGo").onclick=run;
  document.getElementById("nlQ").onkeydown=e=>{if(e.key==="Enter")run();};
  const runNs=async()=>{const q=document.getElementById("nsQ").value.trim();if(!q)return;
    const box=document.getElementById("nsRes");box.innerHTML='<div class="note">查询中…</div>';
    const d=await api("/api/news_search",{q});renderNS(box,d);};
  document.getElementById("nsGo").onclick=runNs;
  document.getElementById("nsQ").onkeydown=e=>{if(e.key==="Enter")runNs();};
  if(_preset) run();
}
function renderNL(box,d){
  if(!d){box.innerHTML='<div class="note">无结果</div>';return;}
  if(d.source!=="live-neodata"){box.innerHTML=`<div class="note">⚠ ${d.note||"NeoData 暂不可用。若提示 TOKEN_EXPIRED，请在「设置」或对话中重新鉴权一次。"}</div>`;return;}
  renderNLContent(box,d);
}
function renderNS(box,d){
  if(!d){box.innerHTML='<div class="note">无结果</div>';return;}
  if(d.source!=="live-pingan"){
    const msg=(d.raw||d.note||"平安证券资讯查询暂不可用");
    box.innerHTML=`<div class="note">⚠ ${msg.includes("API Key")||msg.includes("PINGAN")? "未配置 PINGAN_SKILL_APIKEY（设置环境变量后可用）" : msg.slice(0,200)}</div>`;return;
  }
  renderNLContent(box,d);
}
function renderNLContent(box,d){
  const src=d.source==='live-neodata'?'NeoData':(d.source==='live-pingan'?'平安证券':'未知');
  const used=d.used_query&&d.used_query!==d.query?`（实际采用: ${d.used_query}）`:'';
  const ents=(d.entities||[]).map(e=>`<a class="chip" href="#/stock/${e.code||e.name}">${e.name}${e.code&&e.code!==e.name?(' '+e.code):''}</a>`).join("");
  let body='';
  const texts=d.texts||[];
  const tables=d.tables||[];
  if(!texts.length && !tables.length){ body='<div class="note">返回内容为空</div>'; }
  else{
    // 文本段落：逐段处理
    body=texts.map(t=>formatAnswerBlock(t)).join('');
    // 独立表格
    body+=tables.map(tbl=>renderMarkdownTable(tbl)).join('');
  }
  box.innerHTML=`<div class="nl-head"><b>查询:</b> ${d.query}${used} · <span class="pill">来源 ${src}</span></div>
    ${ents?`<div class="nl-ents">识别实体: ${ents}</div>`:''}
    <div class="nl-body">${body}</div>`;
}
function formatAnswerBlock(t){
  if(!t) return '';
  // 若文本本身就是 Markdown 表格，转成 HTML 表格
  const tableHtml=extractMarkdownTable(t);
  if(tableHtml) return tableHtml;
  let html=escapeHtml(t).replace(/\\n/g,'\n');
  // 按行拆分，对每一行高亮
  const lines=html.split('\n').map(line=>{
    // 高亮【关键词】
    line=line.replace(/【([^】]+)】/g,'<span class="hl-keyword">【$1】</span>');
    // 高亮带单位的数字（% / 亿 / 万 / 元 / 股 / 份），按单位着色涨跌幅
    line=line.replace(/([+-]?\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*([%亿万元股份])/g,(m,n,u)=>{
      const num=parseFloat(n.replace(/,/g,''));
      let color='';
      if(!isNaN(num) && u==='%'){
        color=num>0?'up':(num<0?'down':'muted');
      }
      return `<b class="${color?color:'hl-num'}">${n}${u}</b>`;
    });
    // 高亮价格 xxxx.xx元
    line=line.replace(/(\d{1,3}(?:,\d{3})*\.\d{1,2})\s*元/g,'<b class="hl-num">$1元</b>');
    // 高亮 URL
    line=line.replace(/(https?:\/\/[^\s，。；]+)/g,'<a class="hl-link" href="$1" target="_blank" rel="noopener">$1 ↗</a>');
    return `<p>${line}</p>`;
  }).join('');
  return `<div class="nl-block">${lines}</div>`;
}
function extractMarkdownTable(s){
  // 简单提取 | a | b |\n|---|---| 形式的 Markdown 表格
  const lines=s.replace(/\\n/g,'\n').split('\n').map(l=>l.trim()).filter(l=>l.startsWith('|'));
  if(lines.length<2) return '';
  const rows=lines.map(l=>l.split('|').slice(1,-1).map(c=>c.trim()));
  if(rows.length<2) return '';
  const sep=rows[1];
  if(!sep.every(c=>c.replace(/[-:]/g,'').length===0)) return '';
  const head=rows[0];
  const body=rows.slice(2);
  const thead=`<thead><tr>${head.map(h=>`<th>${escapeHtml(h)}</th>`).join('')}</tr></thead>`;
  const tbody=`<tbody>${body.map(r=>`<tr>${r.map((c,i)=>`<td>${colorizeCell(c,i,head)}</td>`).join('')}</tr>`).join('')}</tbody>`;
  return `<div class="nl-table-wrap"><table class="tbl nl-table">${thead}${tbody}</table></div>`;
}
function renderMarkdownTable(tbl){
  // tbl 是二维数组
  if(!Array.isArray(tbl) || tbl.length<1) return '';
  const head=tbl[0];
  const body=tbl.slice(1);
  const thead=`<thead><tr>${head.map(h=>`<th>${escapeHtml(String(h))}</th>`).join('')}</tr></thead>`;
  const tbody=`<tbody>${body.map(r=>`<tr>${r.map((c,i)=>`<td>${colorizeCell(String(c),i,head)}</td>`).join('')}</tr>`).join('')}</tbody>`;
  return `<div class="nl-table-wrap"><table class="tbl nl-table">${thead}${tbody}</table></div>`;
}
function colorizeCell(s,idx,head){
  let html=escapeHtml(String(s));
  // 若列名含涨跌/涨幅/变动，着色
  const h=(head[idx]||'');
  if(/涨|跌|变动|净流|幅度|变化/.test(h)){
    const num=parseFloat(String(s).replace(/[+%，,]/g,''));
    if(!isNaN(num)){
      const color=num>0?'up':(num<0?'down':'muted');
      html=`<b class="${color}">${html}</b>`;
    }
  }
  return html;
}
function formatAnswerText(t){
  return escapeHtml(t).replace(/\\n/g,'<br>').replace(/;/g,'<br>• ').replace(/【([^】]+)】/g,'<b style="color:#f0a020">【$1】</b>');
}
function escapeHtml(s){return (s||"").replace(/[&<>]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;"}[c]));}
async function viewAbout(){const v=document.getElementById("view");const s=await api("/api/sources");
  v.innerHTML=`<div class="card"><h3>📡 数据源与方法论</h3>
    <p class="note">本终端统一入口整合了以下已安装技能:</p>
    <div class="row"><span class="k">westock-data</span><b>行情/盘口/板块 数据 backbone</b></div>
    <div class="row"><span class="k">market-sentiment</span><b>五维+另类指数合成引擎(直接复用 synthesis.py)</b></div>
    <div class="row"><span class="k">topnews</span><b>资讯情感分类(利好/利空/中性)</b></div>
    <div class="row"><span class="k">data-analysis-plus</span><b>多源→加权结论推导</b></div>
    <div class="row"><span class="k">valuation-analysis</span><b>相对估值 PE/PB 分位</b></div>
    <div class="row"><span class="k">web-design-layout</span><b>暗色设计系统</b></div>
    <h3 style="margin-top:16px">实时边界</h3>
    <div class="note">行情/盘口/K线/指数/成分股/涨跌家数/北向 = 真实(akshare, 你本机联网时)。<br>
    社媒情感/搜索热度 = 模型聚合(标注 model), 非实时抓取, 因此另类指数属"模型合成"而非行情, 但其行情类输入可追溯至 akshare。</div>
    ${s?`<h3 style="margin-top:16px">接口状态</h3>`+s.map(x=>`<div class="row"><span class="k">${x.name}</span><b>${x.status==='live'?'实时':x.status==='merged'?'已合并':x.status==='model'?'模型':'演示'}</b></div>`).join(""):""}
  </div>`;}

/* ---------- 设置: Cookie 管理 ---------- */
async function viewSettings(){
  const v=document.getElementById("view");
  v.innerHTML=bgSettingsHtml()+`<div class="card"><h3>💾 本地配置备份(自选股 + 背景) <span class="sub">存在浏览器 localStorage, 换机/换浏览器即空 → 用此备份恢复</span></h3>
    <div class="note">自选股(fav) 与背景(bgConf) 只存在你当前浏览器本地, 部署到新机器或换浏览器会丢失。点「导出」存成 JSON 备份, 到新环境点「导入」即可恢复(与后端 data_manager.py 互补, 它管的是 K线/指数等后端落盘数据)。</div>
    <div class="cookie-actions">
      <button class="btn primary" id="expPresets">⬇ 导出本地配置</button>
      <button class="btn" id="impPresets">⬆ 导入本地配置</button>
      <input type="file" id="impPresetsFile" accept="application/json,.json" style="display:none">
      <span id="presetsMsg" class="muted"></span>
    </div>
  </div>`+`<div class="card"><h3>🍪 Cookie 管理 <span class="sub">社媒(雪球/小红书/抖音)登录态 · 自动拉取与手动保存</span></h3>
    <div class="note">在 Chrome/Edge 登录对应平台后, 点「从浏览器读取」即可自动抓取已登录 cookie(本机解密, 不上传任何服务器);
    保存后刷新/重启都不会失效, 直到该网站 cookie 自然过期(届时再来点一下即可)。也可手动粘贴。</div>
    <div id="cookieList"></div>
    <div class="note" style="margin-top:8px">浏览器自动读取状态: <span id="bcState" class="muted">检测中…</span></div>
  </div>`;
  bindBgSettings();
  // 本地配置(自选股+背景) 导出/导入 接线
  const expBtn=document.getElementById("expPresets");
  if(expBtn) expBtn.onclick=()=>exportLocalPresets();
  const impBtn=document.getElementById("impPresets");
  const impFile=document.getElementById("impPresetsFile");
  if(impBtn&&impFile){
    impBtn.onclick=()=>impFile.click();
    impFile.onchange=()=>{
      const f=impFile.files&&impFile.files[0];
      if(!f)return;
      const msg=document.getElementById("presetsMsg");
      importLocalPresetsFromFile(f,(ok,data)=>{
        if(ok){
          const favN=(data&&data.fav&&data.fav.length)||0;
          const bgOk=!!(data&&data.bgConf&&data.bgConf.type);
          msg.textContent=`✅ 已恢复 自选股 ${favN} 条`+(bgOk?" + 背景配置":"");
          if(typeof viewWatch==="function") viewWatch();
        }else{
          msg.textContent="❌ 解析失败, 请确认是用「导出本地配置」生成的 JSON";
        }
        impFile.value="";
      });
    };
  }
  const st = await api("/api/cookie_status");
  const bcState = document.getElementById("bcState");
  if(bcState) bcState.textContent = (st && st.browserCookie) ? "✅ 已就绪(可从 Chrome/Edge 自动读取)" : "⚠ 浏览器 cookie 库未安装(后台安装中, 稍后重试; 或手动粘贴)";
  const list = document.getElementById("cookieList");
  if(list && st){
    list.innerHTML = (st.cookies||[]).map(c=>`
      <div class="cookie-row" data-p="${c.platform}">
        <div class="cookie-head"><b>${c.platform}</b> <span class="muted">${c.domain}</span>
          <span class="pill ${c.configured?'ok':'no'}">${c.configured?'已配置':'未配置'}</span></div>
        <div class="cookie-actions">
          <button class="btn" data-act="chrome" data-p="${c.platform}">从 Chrome 读取</button>
          <button class="btn" data-act="edge" data-p="${c.platform}">从 Edge 读取</button>
          <a class="btn ghost" href="${c.loginUrl}" target="_blank" rel="noopener">去登录 ↗</a>
        </div>
        <textarea class="cookie-ta" placeholder="或在此粘贴 ${c.domain} 的 Cookie 字符串…"></textarea>
        <div class="cookie-actions">
          <button class="btn primary" data-act="save" data-p="${c.platform}">保存手动粘贴</button>
          <span class="cookie-msg muted"></span>
        </div>
      </div>`).join("");
    list.querySelectorAll("button[data-act]").forEach(b=>{
      b.onclick = async ()=>{
        const p=b.dataset.p, act=b.dataset.act, row=b.closest(".cookie-row"), msg=row.querySelector(".cookie-msg");
        if(act==="save"){
          const ta=row.querySelector(".cookie-ta"); const val=ta.value.trim();
          if(!val){ msg.textContent="请先粘贴 cookie"; return; }
          msg.textContent="保存中…";
          const r=await apiPost("/api/cookie_save",{platform:p,cookie:val});
          msg.textContent = (r&&r.ok)?"✅ 已保存, 重启也有效":"❌ 保存失败";
          setTimeout(viewSettings,500);
        } else {
          msg.textContent="读取中…(请确认已在该浏览器登录)";
          const r=await api("/api/cookie_harvest",{platform:p,browser:act});
          msg.textContent = (r&&r.ok)?("✅ "+(r.note||"已读取")):"❌ "+(r?r.note:"读取失败(未登录/浏览器未装)");
          setTimeout(viewSettings,800);
        }
      };
    });
  }
}

/* ---------- 自定义背景 ---------- */
const BG_PRESETS=[
  {id:"none",   name:"默认(无背景)", css:""},
  {id:"deepsea",name:"深海",   css:"linear-gradient(135deg,#0a1628 0%,#0d2137 45%,#0a2c3d 100%)"},
  {id:"aurora", name:"极光",   css:"linear-gradient(135deg,#071a12 0%,#0b2b2f 40%,#123a2e 75%,#0a1f33 100%)"},
  {id:"nebula", name:"星云",   css:"radial-gradient(ellipse at 20% 10%,#2a1a4a 0%,#141028 45%,#0a0e1c 100%)"},
  {id:"dawn",   name:"晨曦",   css:"linear-gradient(160deg,#2b1a12 0%,#3a2415 35%,#1c1420 70%,#0e0f1c 100%)"},
  {id:"graphite",name:"石墨",  css:"linear-gradient(135deg,#15181d 0%,#1e232b 50%,#12151b 100%)"},
];
function bgConf(){ try{return JSON.parse(localStorage.getItem("bgConf")||"{}");}catch(e){return{};} }
function saveBgConf(c){ localStorage.setItem("bgConf",JSON.stringify(c)); applyBg(); }
function applyBg(){
  const c=bgConf(), layer=document.getElementById("bgLayer");
  if(!layer)return;
  document.documentElement.style.setProperty("--bg-dim", (c.dim==null?62:c.dim)/100);
  if(c.type==="image" && c.data){
    layer.style.backgroundImage=`url(${c.data})`;
    document.body.classList.add("custom-bg");
  }else if(c.type==="preset" && c.id && c.id!=="none"){
    const p=BG_PRESETS.find(x=>x.id===c.id);
    layer.style.backgroundImage=p?p.css:"";
    document.body.classList.toggle("custom-bg",!!(p&&p.css));
  }else{
    layer.style.backgroundImage="";
    document.body.classList.remove("custom-bg");
  }
}
/* ---------- 本地配置(自选股+背景) 导出/导入 ---------- */
// 注意: 自选股(fav) 与背景(bgConf) 仅存于当前浏览器 localStorage, 换机/换浏览器即空。
// 提供一键导出/导入, 解决"部署到新环境后预设数据丢失"的问题(与后端 data_manager.py 互补)。
function exportLocalPresets(){
  const data = {
    meta: { tool:"jiuzhang-algor", type:"local-presets", exported_at: new Date().toISOString() },
    fav: getFav(),
    bgConf: bgConf()
  };
  const blob = new Blob([JSON.stringify(data, null, 2)], {type:"application/json"});
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  const ts = new Date().toISOString().slice(0,19).replace(/[:T]/g,"-");
  a.href = url; a.download = `jiuzhang_presets_${ts}.json`;
  document.body.appendChild(a); a.click(); a.remove();
  URL.revokeObjectURL(url);
}
function importLocalPresetsFromFile(file, onDone){
  const reader = new FileReader();
  reader.onload = ()=>{
    try{
      const data = JSON.parse(reader.result);
      if(Array.isArray(data.fav)){
        localStorage.setItem("fav", JSON.stringify(data.fav));
        if(typeof refreshFav==="function") refreshFav();
      }
      if(data.bgConf && typeof data.bgConf==="object"){
        localStorage.setItem("bgConf", JSON.stringify(data.bgConf));
        applyBg();
      }
      onDone && onDone(true, data);
    }catch(e){ onDone && onDone(false, null, e); }
  };
  reader.readAsText(file);
}

function bgSettingsHtml(){
  const c=bgConf();
  return `<div class="card"><h3>🎨 自定义背景 <span class="sub">全站生效 · 所有页面/板块自动适配透明度与比例</span></h3>
    <div class="bg-presets">${BG_PRESETS.map(p=>`
      <div class="bg-preset ${(c.type==='preset'&&c.id===p.id)||(!c.type&&p.id==='none')?'active':''}" data-bg="${p.id}"
        style="background:${p.css||'#0a0e15'}"><span class="bp-name">${p.name}</span></div>`).join("")}
      <div class="bg-preset ${c.type==='image'?'active':''}" id="bgUpload"
        style="background:${c.type==='image'&&c.data?`url(${c.data}) center/cover`:'#16202e'}">
        <span class="bp-name">📁 上传图片</span></div>
    </div>
    <div class="bg-ctrl">
      <label>暗化程度(保证文字可读): <b id="dimVal">${c.dim==null?62:c.dim}%</b></label>
      <input type="range" id="bgDim" min="20" max="88" value="${c.dim==null?62:c.dim}">
      <button class="btn" id="bgReset">恢复默认</button>
    </div>
    <input type="file" id="bgFile" accept="image/*" style="display:none">
    <div class="note">上传的图片仅保存在本机浏览器(localStorage), 不上传服务器; 建议 2MB 以内, 会自动压缩适配屏幕比例。</div>
  </div>`;
}
function bindBgSettings(){
  const root=document.getElementById("view"); if(!root)return;
  root.querySelectorAll(".bg-preset[data-bg]").forEach(d=>d.onclick=()=>{
    saveBgConf({...bgConf(),type:"preset",id:d.dataset.bg,data:null}); viewSettings();
  });
  const up=root.querySelector("#bgUpload"), file=root.querySelector("#bgFile");
  if(up&&file){
    up.onclick=()=>file.click();
    file.onchange=()=>{
      const f=file.files[0]; if(!f)return;
      const img=new Image(), rd=new FileReader();
      rd.onload=()=>{img.src=rd.result;};
      img.onload=()=>{
        // 压缩到最长边 1920, JPEG 0.82, 控制 localStorage 体积
        const M=1920, r=Math.min(1,M/Math.max(img.width,img.height));
        const cv=document.createElement("canvas");
        cv.width=Math.round(img.width*r); cv.height=Math.round(img.height*r);
        cv.getContext("2d").drawImage(img,0,0,cv.width,cv.height);
        let data=cv.toDataURL("image/jpeg",0.82);
        if(data.length>3.5e6){ data=cv.toDataURL("image/jpeg",0.6); }
        try{ saveBgConf({...bgConf(),type:"image",data}); viewSettings(); }
        catch(e){ alert("图片太大, 浏览器存储不下, 请换小一点的图片"); }
      };
      rd.readAsDataURL(f);
    };
  }
  const dim=root.querySelector("#bgDim"), dv=root.querySelector("#dimVal");
  if(dim) dim.oninput=()=>{ dv.textContent=dim.value+"%"; saveBgConf({...bgConf(),dim:+dim.value}); };
  const rs=root.querySelector("#bgReset");
  if(rs) rs.onclick=()=>{ saveBgConf({}); viewSettings(); };
}

/* ---------- 路由 ---------- */
function _marketOf(c){if(/^\d{6}$/.test(c))return"A";if(/^\d{1,5}$/.test(c))return"HK";return"US";}
async function renderView(){
  const hFull=location.hash.replace(/^#\/?/,"");
  // 关键: 先剥离 ?query 再按 / 拆分, 否则 "#/nl?q=xx" 会被当成未知路由落回主页(用户报过的 bug)
  const qi=hFull.indexOf("?");
  const h=qi>=0?hFull.slice(0,qi):hFull;
  const parts=h.split("/").filter(Boolean);
  document.querySelectorAll("#nav a").forEach(a=>a.classList.toggle("active",a.dataset.r===parts[0]||(parts.length===0&&a.dataset.r==="home")));
  if(parts[0]==="stock"&&parts[1])return viewStock(parts[1]);
  if(parts[0]==="index"&&parts[1])return viewIndex(parts[1]);
  if(parts[0]==="sector"&&parts[1])return viewSector(parts[1]);
  if(parts[0]==="alt")return viewAlt(parts[1],parts[2]);
  if(parts[0]==="orderbook"&&parts[1])return viewOrderbook(parts[1]);
  if(parts[0]==="news"&&parts[1])return viewNews(parts[1]);
  if(parts[0]==="report"&&parts[1])return viewReport(parts[1]);
  if(parts[0]==="analysis"&&parts[1])return viewAnalysis(parts[1]);
  if(parts[0]==="ms")return viewMS();
  if(parts[0]==="watch")return viewWatch();
  if(parts[0]==="quant")return viewQuant();
  if(parts[0]==="brief")return viewBrief();
  if(parts[0]==="nl")return viewNL();
  if(parts[0]==="article")return viewArticle();
  if(parts[0]==="settings")return viewSettings();
  if(parts[0]==="about")return viewAbout();
  return viewHome();
}
/* 从当前 hash 提取查询参数(支持 #/xxx?a=1&b=2) */
function hashQuery(){
  const i=location.hash.indexOf("?");
  return new URLSearchParams(i>=0?location.hash.slice(i+1):"");
}
/* ---------- 搜索 ---------- */
function initSearch(){
  const inp=document.getElementById("code"),sug=document.getElementById("sug");
  let active=-1,last=[];
  const go=()=>{const q=inp.value.trim();if(!q)return;doSearch(q);sug.style.display="none";active=-1;};
  document.getElementById("go").onclick=go;
  inp.onkeydown=e=>{
    if(e.key==="Enter"){if(active>=0 && last[active]){pick(last[active]);}else{go();}}
    else if(e.key==="ArrowDown"){e.preventDefault();active=Math.min(active+1,last.length-1);hl();}
    else if(e.key==="ArrowUp"){e.preventDefault();active=Math.max(active-1,-1);hl();}
    else if(e.key==="Escape"){sug.style.display="none";active=-1;}
  };
  const hl=()=>{
    sug.querySelectorAll(".sitem").forEach((d,i)=>d.classList.toggle("active",i===active));
    const cur=sug.querySelector(".sitem.active"); if(cur) cur.scrollIntoView({block:"nearest"});
  };
  const pick=x=>{
    if(!x)return;
    if(x.kind==="index") location.hash="#/index/"+x.code;
    else if(x.kind==="sector") location.hash="#/sector/"+encodeURIComponent(x.code);
    else location.hash="#/stock/"+x.code;
    inp.value=x.name; sug.style.display="none"; active=-1;
  };
  let debounceTimer=null;
  inp.oninput=()=>{
    const q=inp.value.trim(); active=-1;
    clearTimeout(debounceTimer);
    if(!q){sug.style.display="none";return;}
    debounceTimer=setTimeout(async()=>{
      const r=await api("/api/search",{q});
      if(!r || !r.length){sug.innerHTML='<div class="sfoot">未找到匹配，回车直接查询</div>';sug.style.display="block";last=[];return;}
      last=r;
      // 分组: 股票 / 板块 / 指数
      const groups={stock:[],sector:[],index:[]};
      r.forEach(x=>{if(groups[x.kind])groups[x.kind].push(x);});
      const gname={stock:"股票",sector:"板块 / 题材",index:"指数"};
      let html="";
      ["stock","index","sector"].forEach(k=>{
        const arr=groups[k]; if(!arr.length)return;
        html+=`<div class="sgroup">${gname[k]}</div>`;
        html+=arr.map(x=>{
          const tag=k==='index'?'指数':(k==='sector'?'板块':'股票');
          return `<div class="sitem" data-c="${x.code}" data-k="${x.kind}" data-n="${escapeHtml(x.name)}">
            <span class="scode">${x.code}</span>
            <span class="sname">${escapeHtml(x.name)}</span>
            <span class="stag ${k}">${tag}</span></div>`;
        }).join("");
      });
      html+=`<div class="sfoot">↑↓ 选择 · Enter 跳转 · 可搜代码/名称/拼音/板块/指数</div>`;
      sug.innerHTML=html; sug.style.display="block";
      sug.querySelectorAll(".sitem").forEach(d=>d.onclick=()=>{
        const kind=d.dataset.k, code=d.dataset.c, name=d.dataset.n;
        pick({kind,code,name});
      });
    }, 220);
  };
  document.addEventListener("click",e=>{if(!e.target.closest(".search")){sug.style.display="none";active=-1;}});
}
function doSearch(q){
  q=(q||"").trim(); if(!q)return;
  // 指数别名(直接匹配)
  const known=[{c:"道琼斯",id:"usDJI"},{c:"纳斯达克",id:"usIXIC"},{c:"标普500",id:"usSPX"},{c:"恒生指数",id:"hkHSI"},{c:"上证综指",id:"sh000001"},{c:"深证成指",id:"sz399001"}];
  const hit=known.find(x=>q===x.c||q.toLowerCase()===x.id.toLowerCase());
  if(hit){location.hash="#/index/"+hit.id;return;}
  // 纯代码(6位数字 / 港股 hk / 美股字母 / 短数字)直接跳转, 最快
  if(/^(\d{6}|hk\d+|us[A-Za-z]+|[A-Za-z]{1,5}\d{0,6}|\d{1,5})$/i.test(q)){
    location.hash="#/stock/"+q.toUpperCase(); return;
  }
  // 中文名 / 模糊: 调搜索接口解析为真实代码/板块/指数
  api("/api/search",{q}).then(r=>{
    if(r && r.length){
      const f=r[0];
      if(f.kind==="index") location.hash="#/index/"+f.code;
      else if(f.kind==="sector") location.hash="#/sector/"+encodeURIComponent(f.code);
      else location.hash="#/stock/"+f.code;
    }else{
      location.hash="#/stock/"+q;   // 兜底: 仍进入(后端会判定 not-found 并提示)
    }
  });
}
window.addEventListener("hashchange",renderView);
// 轻量心跳: 检测后端是否存活, 断线时给出明确提示但不因单个慢请求闪烁
async function heartbeat(){
  try{
    const j=await api("/api/health");
    if(j && j.ok){ LIVE_SEEN=true; setLive(true); return; }
  }catch(e){}
  // 任何请求超过 35s 没成功 → 判为离线, 切演示
  if(Date.now() - LAST_ONLINE > 35000) setLive(false);
}
/* ---------- 吉祥物: 拖拽 / 吸附 / 眨眼 / 气泡问答 ---------- */
function initMascot(){
  const el=document.getElementById("mascot"), bubble=document.getElementById("mascotBubble");
  const body=document.getElementById("mbBody"), input=document.getElementById("mbInput"), send=document.getElementById("mbSend");
  if(!el)return;
  el.classList.add("float");
  // 眨眼动画(每 4~7 秒随机)
  setInterval(()=>{
    el.classList.add("blink");
    setTimeout(()=>el.classList.remove("blink"),600);
  }, 4000 + Math.random()*4000);

  // 拖拽 (position:fixed 坐标系, 记录按下点相对桌宠左上角的偏移 → 指针始终贴住桌宠)
  let drag=false, moved=false, offX=0, offY=0;
  const homeTop=()=>Math.round(window.innerHeight*0.38);   // 右侧停靠位
  const dock=()=>{
    el.style.transition="all .35s cubic-bezier(.34,1.56,.64,1)";
    el.style.left="auto"; el.style.right="8px"; el.style.top=homeTop()+"px";
    setTimeout(()=>el.style.transition="transform .2s", 400);
  };
  const start=(e)=>{
    if(e.target.closest(".mascot-bubble"))return;
    drag=true; moved=false; el.classList.add("dragging"); el.classList.remove("float");
    const t=e.touches?e.touches[0]:e;
    const r=el.getBoundingClientRect();
    offX=t.clientX-r.left; offY=t.clientY-r.top;   // 关键: 指针在桌宠内的偏移
    e.preventDefault();
  };
  const move=(e)=>{
    if(!drag)return;
    const t=e.touches?e.touches[0]:e;
    moved=true;
    // fixed 定位: 直接用视口坐标 - 偏移, 并限制在窗口内
    const w=el.offsetWidth, h=el.offsetHeight;
    const x=Math.max(0,Math.min(window.innerWidth-w, t.clientX-offX));
    const y=Math.max(0,Math.min(window.innerHeight-h, t.clientY-offY));
    el.style.left=x+"px"; el.style.top=y+"px"; el.style.right="auto";
    if(e.cancelable)e.preventDefault();
  };
  const end=()=>{
    if(!drag)return; drag=false; el.classList.remove("dragging"); el.classList.add("float");
    const r=el.getBoundingClientRect();
    // 靠近右边缘(<150px)或靠近原停靠位 → 自动吸附回右侧
    const nearRight=(window.innerWidth-r.right)<150;
    const nearHome=Math.hypot(r.left-(window.innerWidth-r.width-8), r.top-homeTop())<150;
    if(nearRight || nearHome) dock();
    setTimeout(()=>{moved=false;},50);   // 拖完瞬间不触发 click
  };
  window.addEventListener("resize",()=>{ if(!drag && el.style.right!=="auto") el.style.top=homeTop()+"px"; });
  el.addEventListener("mousedown",start);
  el.addEventListener("touchstart",start,{passive:false});
  window.addEventListener("mousemove",move);
  window.addEventListener("touchmove",move,{passive:false});
  window.addEventListener("mouseup",end);
  window.addEventListener("touchend",end);

  // 点击 mascot 打开/关闭气泡
  el.addEventListener("click",e=>{
    if(drag || moved || e.target.closest(".mascot-bubble"))return;
    bubble.classList.toggle("open");
    if(bubble.classList.contains("open")) input.focus();
  });
  bubble.querySelector(".mb-close").onclick=e=>{e.stopPropagation();bubble.classList.remove("open");};

  // 对话
  const addMsg=(text,isBot,html=false)=>{
    const d=document.createElement("div"); d.className="mb-msg "+(isBot?"bot":"user");
    d[html?"innerHTML":"textContent"]=text; body.appendChild(d); body.scrollTop=body.scrollHeight;
  };
  const ask=async(q)=>{
    if(!q)return;
    addMsg(q,false); input.value="";
    try{
      const r=await api("/api/nlquery",{q});
      let ans=(r&&r.answer)?r.answer:(r&&r.text?r.text:"我暂时没看懂，换个问法试试？");
      ans=ans.replace(/\n/g,"<br>");
      addMsg(ans,true,true);
    }catch(e){
      addMsg("网络开小差了，请稍后再试～",true);
    }
  };
  send.onclick=()=>ask(input.value.trim());
  input.onkeydown=e=>{if(e.key==="Enter")ask(input.value.trim());};
  body.addEventListener("click",e=>{
    const a=e.target.closest(".quick"); if(a) ask(a.dataset.q);
  });
}

window.addEventListener("DOMContentLoaded",()=>{
  if(location.protocol==="file:")document.getElementById("filewarn").style.display="block";
  applyBg();initSearch();initMascot();renderView();
  fetchMkt();                                   // 载入市场状态(交易日/数据基准)
  setInterval(fetchMkt, 15000);                 // 每 15s 同步一次市场状态
  heartbeat();                                  // 启动即心跳一次
  setInterval(heartbeat, 10000);                // 每 10s 心跳
});
// 社媒聚合轮询: 后台刷新完成后自动更新界面, 避免一直显示"后台聚合中…"
setInterval(()=>{
  const el=document.getElementById("social");
  if(el){ api("/api/social").then(renderSocial).catch(()=>{}); }
}, 8000);
