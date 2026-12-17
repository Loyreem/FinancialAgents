'use strict';
const $ = id => document.getElementById(id);
const form = $('config'), fields = form.elements;
const info = {
  macd: ['MACD',9,'信号周期','快慢均线固定为 12 和 26。向上交叉做多，向下交叉做空。'],
  rsi: ['RSI',14,'RSI 周期','RSI 从下方穿过 30 做多，从上方穿过 70 做空。'],
  turtle: ['海龟',20,'通道周期','价格超过前 N 根最高价做多，跌破前 N 根最低价做空。简化版不加仓。']
};
const modes = {close:'收盘确认',preview:'盘中触发'};
const fmt = n => n.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
const stamp = t => new Date(t*60000).toISOString().slice(5,16).replace('T',' ');
const tone = n => n > 0 ? 'up' : n < 0 ? 'down' : '';
const pct = r => fmt(r.pnl/r.capital*100)+'%';
const grid = (a,b,c,d,color,width=1) => `<line x1="${a}" y1="${b}" x2="${c}" y2="${d}" stroke="${color}" stroke-width="${width}"/>`;
let current, offset=0, selected=-1;
const count=78;
function rule(reset) {
  const s=info[fields.strategy.value];
  if(reset) fields.namedItem('length').value=s[1];
  $('lookback').textContent=s[2];
  $('rule').textContent=s[3];
}
fields.strategy.onchange=()=>rule(true);
rule(false);
function axes(min,max,height){
  const range=(max-min)||1, y=v=>16+(max-v)/range*(height-35);
  let markup='';
  for(let i=0;i<=4;i++){
    const v=max-range*i/4,top=y(v);
    markup+=grid(2,top,812,top,'#e9eef6')+`<text x="896" y="${top+4}" text-anchor="end">${fmt(v)}</text>`;
  }
  return [y,markup];
}
function svg(content,height){
  return `<svg viewBox="0 0 900 ${height}" xmlns="http://www.w3.org/2000/svg">${content}</svg>`;
}
function equityChart(){
  const points=current.curve,vals=points.map(v=>v[1]);
  const min=Math.min(...vals),max=Math.max(...vals);
  const [y,axis]=axes(min-.5,max+.5,154);
  const pts=points.map((v,i)=>[2+i*810/(points.length-1),y(v[1])].join(',')).join(' ');
  $('curve').innerHTML=svg(axis+`<defs><linearGradient id="fade" x2="0" y2="1"><stop stop-color="#2469d9" stop-opacity=".24"/><stop offset="1" stop-color="#2469d9" stop-opacity=".01"/></linearGradient></defs>
    <polygon points="2,135 ${pts} 812,135" fill="url(#fade)"/>
    <polyline points="${pts}" fill="none" stroke="#2469d9" stroke-width="2"/>
    <text x="2" y="152">${stamp(points[0][0])}</text><text x="812" y="152" text-anchor="end">${stamp(points.at(-1)[0])}</text>`,158);
}
function candles(){
  offset=Math.max(0,Math.min(offset,current.bars.length-count));
  const bars=current.bars.slice(offset,offset+count), n=bars.length, period=current.config.period;
  const x=i=>(i+.5)*810/n, w=Math.min(22,510/n);
  const low=Math.min(...bars.map(b=>b[3])),high=Math.max(...bars.map(b=>b[2]));
  const pad=(high-low)*.14+1;
  const [y,axis]=axes(low-pad,high+pad,272);
  let out=axis;
  bars.forEach(([t,o,h,l,c],i)=>{
    const col=c>=o?'#089778':'#de6254';
    out+=`<g><title>${stamp(t)} UTC　开 ${o}　高 ${h}　低 ${l}　收 ${c}</title>`+
      grid(x(i),y(l),x(i),y(h),col,1.3)+
      `<rect x="${x(i)-w/2}" y="${y(Math.max(o,c))}" width="${w}" height="${Math.max(1,Math.abs(y(c)-y(o)))}" fill="${col}"/></g>`;
    if(i%Math.max(1,Math.ceil(n/6))===0)out+=`<text x="${Math.max(0,x(i)-18)}" y="270">${stamp(t)}</text>`;
  });
  current.trades.forEach((trade,k)=>{
    for(const open of [true,false]){
      const t=open?trade.opened:trade.closed, i=Math.floor((t-bars[0][0])/period);
      if(i<0||i>=n)continue;
      const col=open?'#2058c9':'#ac5c11',price=open?trade.entry:trade.price;
      const px=x(i),py=open?y(bars[i][3])+12:y(bars[i][2])-12;
      const shape=!open?'0,-6 6,0 0,6 -6,0':trade.side===1?'0,-6 -6,5 6,5':'0,6 -6,-5 6,-5';
      out+=`<g transform="translate(${px},${py})" data-trade="${k}" style="cursor:pointer">
      <title>第 ${k+1} 笔 · ${open?'开仓':trade.reason} ${stamp(t)}　${fmt(price)}</title>
      ${k===selected?'<circle r="9" fill="none" stroke="'+col+'"/>':''}
      <polygon points="${shape}" fill="${col}"/></g>`;
    }
  });
  $('bars').innerHTML=svg(out,276);
  $('dates').textContent=stamp(bars[0][0])+' — '+stamp(bars.at(-1)[0]+period-1)+' UTC';
}
function selectTrade(k,focus=true){
  selected=k;
  document.querySelectorAll('#trades tr').forEach((r,i)=>r.classList.toggle('active',k===i));
  const t=current.trades[k];
  $('detail').textContent=t ? `第 ${k+1} 笔 · 信号分钟 ${stamp(t.trigger)} UTC · ${t.qty} BTC · 止损 ${fmt(t.stop)} · 止盈 ${fmt(t.take)} · 手续费 ${fmt(t.fees)} · 资金费 ${fmt(t.funding)}`:'该区间没有成交，可修改日期或策略。';
  if(t && focus) offset=Math.floor((t.opened-current.bars[0][0])/current.config.period)-16;
  candles();
}
$('bars').onclick=e=>{const g=e.target.closest('[data-trade]');if(g)selectTrade(+g.dataset.trade,false)};
$('prev').onclick=()=>{offset-=60;candles()};
$('next').onclick=()=>{offset+=60;candles()};
$('latest').onclick=()=>{offset=current.bars.length;candles()};
function render(r){
  current=r;
  const c=r.config;
  for(const [k,v] of Object.entries(c))fields.namedItem(k).value=v;
  rule(false);
  $('caption').textContent=info[c.strategy][0]+' · '+c.period+' 分钟 · '+modes[c.mode]+' · '+c.start+' 至 '+c.end;
  const items=[['净收益率',pct(r),tone(r.pnl)],['净盈亏',fmt(r.pnl),tone(r.pnl)],
    ['最大回撤',fmt(r.drawdown)+'%',''],['手续费',fmt(r.fees),''],['资金费',fmt(r.funding),'']];
  $('kpis').innerHTML=items.map(([k,v,cls])=>`<div class="kpi">${k}<b class="${cls}">${v}</b></div>`).join('');
  $('num').textContent=r.trades.length+' 笔';
  $('trades').innerHTML=r.trades.map((t,i)=>`<tr data-trade="${i}"><td class="${t.side===1?'up':'down'}">${i+1} · ${t.side===1?'多':'空'}</td>
    <td>${stamp(t.opened)}</td><td>${fmt(t.entry)}</td><td>${stamp(t.closed)}</td><td>${fmt(t.price)}</td><td>${t.reason}</td>
    <td class="${tone(t.net)}">${fmt(t.net)}</td></tr>`).join('');
  $('trades').onclick=e=>{const tr=e.target.closest('tr');if(tr) selectTrade(+tr.dataset.trade)};
  offset=r.bars.length-count;
  equityChart();
  selectTrade(r.trades.length-1);
  $('trades').parentElement.scrollTop=$('trades').parentElement.scrollHeight;
}
async function request(cfg){
  const result=await fetch('/run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(cfg)});
  const body=await result.json();
  if(!result.ok)throw Error(body.error||'参数有误');
  return body;
}
async function run(compare=false){
  const cfg=Object.fromEntries(new FormData(form));
  for(const key of ['period','length','stop','take','fee','slip','size'])cfg[key]=Number(cfg[key]);
  $('message').textContent='正在按分钟回放…';
  $('compare').hidden=true;
  $('demo').disabled=form.querySelector('button').disabled=true;
  try{
    if(compare){
      const runs=await Promise.all(['close','preview'].map(mode=>request({strategy:'rsi',length:14,mode})));
      const box=$('compare');
      box.innerHTML='<h2>同一组 RSI 参数，仅改变信号确认方式</h2><em>2026 年 10 月 · 1 小时 · 点击结果切换到对应明细</em><br>';
      for(const r of runs){
        const btn=document.createElement('button');
        btn.textContent=modes[r.config.mode]+'　'+pct(r)+'　'+r.trades.length+' 笔';
        btn.onclick=()=>render(r);
        box.append(btn);
      }
      box.hidden=false;
      render(runs[0]);
    }else render(await request(cfg));
    $('message').textContent='';
  }catch(e){$('message').textContent='回测未更新 · '+e.message}
  finally{$('demo').disabled=form.querySelector('button').disabled=false}
}
form.onsubmit=e=>{e.preventDefault();run()};
$('demo').onclick=()=>run(true);
run();
