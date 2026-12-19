// Run the page handlers with a small in-memory DOM and a scripted HTTP response.
const test = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {join} = require('node:path');
const vm = require('node:vm');
const {webcrypto} = require('node:crypto');
const source = readFileSync(join(__dirname, '..', 'static', 'app.js'), 'utf8');

async function page(respond) {
  const elements = {}, calls = [], buttons = [], rendered = [];
  const document = {
    getElementById(id) {return elements[id] ??= {};},
    createElement() {return {};}
  };
  elements.config = {elements:{strategy:{value:'rsi'}}, querySelector:()=>({})};
  elements.compare = {
    set innerHTML(value) {buttons.length=0;},
    append(button) {buttons.push(button);}
  };
  async function fetch(url, options) {
    if(url==='/preview')return {ok:true,json:async()=>({config:{mode:'close'}})};
    if(url==='/history') {
      calls.push('list');
      return {ok:true, json:async()=>[]};
    }
    const {mode}=JSON.parse(options.body);
    const id=options.headers['Idempotency-Key'];
    calls.push({mode,id});
    const status=respond(mode,calls.filter(c=>c.mode===mode).length);
    const result={config:{mode}, history:{id:mode==='close'?1:2}, pnl:10, capital:100, trades:[]};
    return {ok:status===200, status, json:async()=>status===200?result:{error:'test'}};
  }
  const context={document,fetch,rendered,AbortSignal,crypto:webcrypto,
    FormData: class extends Map {constructor(){super();}},
    setTimeout: fn=>setImmediate(fn)};
  vm.runInNewContext(source+'\nrender=r=>rendered.push(r.config.mode); drawHistory=()=>{};',context);
  await new Promise(resolve=>setImmediate(resolve)); // Allow initial preview to finish.
  calls.length=rendered.length=0;
  return {calls,buttons,rendered,click:elements.demo.onclick,message:elements.message};
}

test('only the failed mode retries, reusing its ID before refreshing history',async()=>{
  const p=await page((mode,n)=>mode==='preview' && n===1 ? 500 : 200);
  await p.click();
  assert.deepEqual(p.calls.map(c=>c.mode||c),['close','preview','preview','list']);
  assert.ok(p.calls[1].id);
  assert.equal(p.calls[1].id,p.calls[2].id);
  assert.notEqual(p.calls[0].id,p.calls[1].id);
  assert.equal(p.buttons.length,2);
  assert.equal(p.message.textContent,'');
  await p.click();
  assert.notEqual(p.calls[0].id,p.calls[4].id);
});

test('a lost response preserves the other result and permits a targeted manual retry',async()=>{
  const p=await page((mode,n)=>{
    if(mode==='close' && n<=2)throw new TypeError('connection lost');
    return 200;
  });
  await p.click();
  assert.deepEqual(p.rendered,['preview']);
  assert.match(p.message.textContent,/盘中触发 #2.*收盘确认/);
  await p.buttons.at(-1).onclick();
  assert.deepEqual(p.calls.map(c=>c.mode||c),['close','preview','close','list','close','list']);
  assert.equal(p.calls[0].id,p.calls[4].id);
  assert.equal(p.message.textContent,'');
});

test('invalid inputs do not trigger automatic retries',async()=>{
  const p=await page(()=>400);
  await p.click();
  assert.deepEqual(p.calls.map(c=>c.mode||c),['close','preview','list']);
  assert.deepEqual(p.rendered,[]);
  assert.match(p.message.textContent,/两项均未确认/);
});
