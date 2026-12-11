// The recorder's sheet connection and on-page controls: transport fallback, plain-words diagnosis, settings form, a socket that opened before the script, and a manager with no GM_ functions.
const { chromium } = require("playwright"); const fs = require("fs"); const assert = require("assert");
const src = fs.readFileSync("tools/pll_recorder.user.js", "utf8").replace("// ==UserScript==", "//").replace("// ==/UserScript==", "//");
const URL = "https://script.google.com/macros/s/AKfycbTEST_123/exec";
async function page(b, init) {
  const p = await (await b.newContext()).newPage(); const errs = []; p.on("pageerror", e => errs.push(e.message));
  await p.route("https://racing.mdesigns.dk/**", r => r.fulfill({ contentType: "text/html", body: "<body></body>" }));
  await p.addInitScript(init); await p.goto("https://racing.mdesigns.dk/live"); p.errs = errs; return p;
}
const gm = `window.__store={pll_app_url:"${URL}",pll_app_key:"k"};window.GM_getValue=(k,d)=>(k in window.__store?window.__store[k]:d);window.GM_setValue=(k,v)=>{window.__store[k]=v};window.GM_registerMenuCommand=(n,f)=>{(window.__menu=window.__menu||{})[n]=f};window.unsafeWindow=window;`;
const ctlText = p => p.evaluate(() => [...document.querySelectorAll("[data-pll-ui]")].filter(e => /PLL auto runner/.test(e.innerText)).map(e => e.innerText).join("\n"));
const clickCtl = (p, label) => p.evaluate(l => [...document.querySelectorAll("[data-pll-ui] button")].find(b => b.textContent === l).click(), label);
(async () => {
  const b = await chromium.launch();
  // 1. manager answers: connected
  let p = await page(b, gm + `window.GM_xmlhttpRequest=o=>setTimeout(()=>o.onload({status:200,responseText:JSON.stringify({ok:true,version:"1.0",sheet:"PLLRanked"})}),5);`);
  await p.evaluate(src); await p.waitForTimeout(900); await clickCtl(p, "Test sheet"); await p.waitForTimeout(600);
  assert.match(await ctlText(p), /Connected: the sheet script answered and accepted the key \(PLLRanked\)/); assert.deepStrictEqual(p.errs, []);
  // 2. manager refuses the request: the page's own request takes over
  p = await page(b, gm + `window.GM_xmlhttpRequest=o=>setTimeout(()=>o.onerror&&o.onerror({}),5);window.__fetched=0;window.fetch=async()=>{window.__fetched++;return{status:200,text:async()=>JSON.stringify({ok:true})}};`);
  await p.evaluate(src); await p.waitForTimeout(900); await clickCtl(p, "Test sheet"); await p.waitForTimeout(600);
  assert.match(await ctlText(p), /Connected/); assert.strictEqual(await p.evaluate(() => window.__fetched), 1);
  // 3. nothing connects: a reason in plain words
  p = await page(b, gm + `window.GM_xmlhttpRequest=o=>setTimeout(()=>o.onerror&&o.onerror({}),5);window.fetch=async()=>{throw new Error("Failed to fetch")};`);
  await p.evaluate(src); await p.waitForTimeout(900); await clickCtl(p, "Test sheet"); await p.waitForTimeout(600);
  assert.match(await ctlText(p), /Not connected: no connection \(.*refused or lost the request.*Failed to fetch/s);
  // 4. Google sign-in page instead of the script: the access setting is named
  p = await page(b, gm + `window.GM_xmlhttpRequest=o=>setTimeout(()=>o.onload({status:200,responseText:'<html><a href="https://accounts.google.com/ServiceLogin">Sign in</a></html>'}),5);`);
  await p.evaluate(src); await p.waitForTimeout(900); await clickCtl(p, "Test sheet"); await p.waitForTimeout(600);
  assert.match(await ctlText(p), /Who has access to Anyone/);
  // 5. wrong key, and an older script that does not know "ping"
  p = await page(b, gm + `window.GM_xmlhttpRequest=o=>setTimeout(()=>o.onload({status:200,responseText:JSON.stringify({ok:false,error:"bad key"})}),5);`);
  await p.evaluate(src); await p.waitForTimeout(900); await clickCtl(p, "Test sheet"); await p.waitForTimeout(600);
  assert.match(await ctlText(p), /key is wrong/);
  p = await page(b, gm + `window.GM_xmlhttpRequest=o=>setTimeout(()=>o.onload({status:200,responseText:JSON.stringify({ok:false,error:"no id"})}),5);`);
  await p.evaluate(src); await p.waitForTimeout(900); await clickCtl(p, "Test sheet"); await p.waitForTimeout(600);
  assert.match(await ctlText(p), /older version/);
  // 6. settings form: saves the sheet and runner settings, rejects a bad URL, accepts the Workspace URL form
  p = await page(b, gm + `window.GM_xmlhttpRequest=o=>setTimeout(()=>o.onload({status:200,responseText:JSON.stringify({ok:true})}),5);`);
  await p.evaluate(src); await p.waitForTimeout(900); await clickCtl(p, "Settings"); await p.waitForTimeout(200);
  const fill = (i, v) => p.evaluate(([i, v]) => { const e = document.querySelectorAll("[data-pll-ui] input")[i]; e.value = v; }, [i, v]);
  await fill(0, "https://example.com/exec"); await clickCtl(p, "Save");
  assert.match(await p.evaluate(() => document.body.innerText), /must start with https:\/\/script\.google\.com/);
  await fill(0, "https://script.google.com/a/macros/team.example.com/s/AKfycbW_1/exec"); await fill(1, "secret"); await fill(3, "Albert Park Circuit"); await fill(9, "3"); await clickCtl(p, "Save");
  const st = await p.evaluate(() => window.__store);
  assert.strictEqual(st.pll_app_url, "https://script.google.com/a/macros/team.example.com/s/AKfycbW_1/exec"); assert.strictEqual(st.pll_app_key, "secret");
  assert.strictEqual(st.pll_run_map, "Albert Park Circuit"); assert.strictEqual(st.pll_run_direct, true); assert.strictEqual(st.pll_run_max, 3);
  assert.match(await ctlText(p), /map: Albert Park Circuit/);
  // 7. the runner buttons say what is missing instead of doing nothing
  p = await page(b, gm.replace('pll_app_url:"' + URL + '",pll_app_key:"k"', "") + `window.GM_xmlhttpRequest=()=>{};`);
  await p.evaluate(src); await p.waitForTimeout(900); await clickCtl(p, "Start new");
  assert.match(await ctlText(p), /needs the sheet URL and key \(Settings\) and the map to test \(Settings\)/);
  // 8. a socket the page opened BEFORE the script ran is picked up as soon as it sends
  p = await page(b, gm + `window.GM_xmlhttpRequest=()=>{};window.WebSocket=class{constructor(u){this.url=u;this.readyState=1;this.L=[];window.__ws=this}addEventListener(t,f){this.L.push(f)}send(d){window.__sent=(window.__sent||[]).concat(d)}};window.__early=new WebSocket("wss://racing.mdesigns.dk/rt?room=E");`);
  await p.evaluate(src);
  await p.evaluate(() => { const w = window.__early; w.send(JSON.stringify({ type: "input", pace: "push" })); w.L.forEach(f => f({ data: JSON.stringify({ type: "hello", room: "E", myIdx: 0, laps: 3, track: { name: "T", length: 1000 }, racers: [{ name: "a" }] }) })); w.L.forEach(f => f({ data: JSON.stringify({ type: "snapshot", tick: 1, s: [10] }) })); w.send(JSON.stringify({ type: "input", defend: true })); });
  const early = await p.evaluate(() => ({ rec: !!window.__pllRec, n: window.__pllRec && window.__pllRec.n, inputs: window.__pllRec && window.__pllRec.inputs.map(i => i.msg), sent: window.__sent.length }));
  assert.deepStrictEqual(early, { rec: true, n: 1, inputs: [{ type: "input", defend: true }], sent: 2 });
  // 9. no GM_ functions at all (a reformatted copy, another manager): the script still loads and keeps its settings
  p = await page(b, `window.GM_xmlhttpRequest=undefined;`);
  await p.evaluate(src); await p.waitForTimeout(900);
  assert.deepStrictEqual(p.errs, []); assert.match(await ctlText(p), /PLL auto runner/);
  await clickCtl(p, "Settings"); await p.evaluate(() => { document.querySelectorAll("[data-pll-ui] input")[3].value = "Monza"; });
  await p.evaluate(() => { document.querySelectorAll("[data-pll-ui] input")[0].value = "https://script.google.com/macros/s/AKfycbX_1/exec"; document.querySelectorAll("[data-pll-ui] input")[1].value = "kk"; });
  await clickCtl(p, "Save"); assert.strictEqual(await p.evaluate(() => localStorage.getItem("pll_gm_pll_run_map")), '"Monza"');
  // 10. a race the script heard nothing from does not hang for twenty minutes: it is worked around (see recorder_recovery_test), and when that keeps happening the runner stops and says why
  p = await page(b, gm + `window.GM_xmlhttpRequest=()=>{};window.__store.pll_runner=JSON.stringify({on:true,stage:"racing",count:0,t:Date.now()-100000,fails:{nosignal:2}});`);
  await p.evaluate(src); await p.waitForTimeout(3500);
  assert.match(await ctlText(p), /stopped: the race started but this script heard nothing from it/);
  // 11. a runner left on by an old session does not start moving on its own
  p = await page(b, gm + `window.GM_xmlhttpRequest=()=>{};window.__store.pll_runner=JSON.stringify({on:true,stage:"racing",count:0,t:Date.now()-3*3600*1000});`);
  await p.evaluate(src); await p.waitForTimeout(3500);
  assert.match(await ctlText(p), /Runner: off/);
  console.log("recorder connection test ok"); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
