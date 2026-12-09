// Runs tools/pll_runner_core.js in a headless browser against a mock of the game's room form and lobby (labels as read from the real pages).
const { chromium } = require("playwright"); const fs = require("fs"); const assert = require("assert");
const core = fs.readFileSync("tools/pll_runner_core.js", "utf8");
const stats = { car: ["engine", "handling", "aero", "reliability"], driver: ["pace", "focus", "control", "racecraft", "intellect", "nerve"], crew: ["tyre gun", "fuel rig", "mechanics", "calm"] };
const budget = { car: 12, driver: 18, crew: 8 };
const lobby = `<div id=app></div><script>
var S={},B={car:12,driver:18,crew:8},G=${JSON.stringify(stats)};Object.keys(G).forEach(g=>G[g].forEach(n=>S[n]=1));window.__S=S;window.__log=[];
function left(g){return B[g]-G[g].reduce((a,n)=>a+S[n]-1,0)}
function draw(){var h='<label>Fuel load: auto (4.6 laps)<input type=range min=2 max=8 step=0.1 value=4.6 id=fuel></label><button>SOFT</button><button>MED</button><button class=h>HARD</button>';
Object.keys(G).forEach(g=>{h+='<div><span>'+g+'</span><span>'+left(g)+' points left</span></div>';G[g].forEach(n=>{h+='<div><span>'+n+'</span><b>'+S[n]+'</b><button aria-label="remove point from '+n+'">-</button><button aria-label="add point to '+n+'">+</button></div>'})});
h+='<button>Ready up</button><button>Start</button>';document.getElementById('app').innerHTML=h;
document.querySelectorAll('button[aria-label]').forEach(b=>b.onclick=()=>{var m=/^(add|remove) point (?:to|from) (.+)$/.exec(b.getAttribute('aria-label'));var n=m[2],g=Object.keys(G).find(k=>G[k].includes(n));
 if(m[1]=='add'&&S[n]<10&&left(g)>0)S[n]++;if(m[1]=='remove'&&S[n]>1)S[n]--;draw()});
document.querySelectorAll('button').forEach(b=>{if(['SOFT','MED','HARD'].includes(b.textContent))b.onclick=()=>window.__log.push('tyre '+b.textContent)});
document.getElementById('fuel').oninput=e=>window.__log.push('fuel '+e.target.value)}
S.engine=3;S.pace=4;draw();</script>`;     // a room that already has some points spent (as a real one may)
const dialog = `<button id=trig>Create room</button><div id=dlg><button id=open>OPEN Listed in the room browser</button><button id=priv onclick="window.__m=(window.__m||[]).concat('private')">PRIVATEInvite-only: joins by code</button><button id=mychar>MY CAR Everyone races their real build</button><button id=sp onclick="window.__m=(window.__m||[]).concat('sp')">SETUP POINTS Level playing field</button><label>PLAYER SEATS: 4<input type=range min=1 max=4 value=4 id=seats></label><label>BOTS: 2<input type=range min=0 max=3 value=2 id=bots></label><label>LAPS: 4<input type=range min=2 max=12 value=4 id=laps></label>
<select id=track><option value=a>Circuit de Catalunya · PIT LANE</option><option value=b>Albert Park Circuit · PIT LANE</option><option value=c>Albert Park2</option></select>
<label><input type=checkbox id=pit> Pit racing</label>
<label>CAR SETUP POINTS: 10<input type=range min=2 max=30 value=10 id=car></label><label>DRIVER SETUP POINTS: 10<input type=range min=2 max=40 value=10 id=drv></label><label>PIT CREW POINTS: 6<input type=range min=2 max=20 value=6 id=crew></label>
<button id=sub>Create room</button></div><button id=trig2>Create room</button>`;
(async () => {
  const b = await chromium.launch(); const p = await b.newPage();
  await p.setContent("<body></body>"); await p.evaluate(core);
  const parsed = await p.evaluate(() => RUN.parseKey("9|5|1|1|10|1|1|1|1|10|hard||6|4|1|1||||"));
  assert.deepStrictEqual(parsed.budgets, { car: 12, driver: 18, crew: 8 }); assert.strictEqual(parsed.comp, "HARD"); assert.strictEqual(parsed.fuel, null);
  assert.strictEqual(await p.evaluate(() => RUN.parseKey("(your usual setup)")), null);
  // room form
  await p.setContent("<body>" + dialog + "</body>"); await p.evaluate(core);
  assert.strictEqual(await p.evaluate(() => RUN.state()), "dialog");
  const why = await p.evaluate(async (pl) => RUN.fillDialog(pl, "Albert Park Circuit", 6), parsed);
  assert.strictEqual(why, "");
  const f = await p.evaluate(() => ({ car: car.value, drv: drv.value, crew: crew.value, laps: laps.value, track: track.value, pit: pit.checked }));
  assert.deepStrictEqual(f, { car: "12", drv: "18", crew: "8", laps: "6", track: "b", pit: true });
  assert.deepStrictEqual(await p.evaluate(() => window.__m), ["private", "sp"]);   // both mode tiles were clicked
  assert.strictEqual(await p.evaluate(() => seats.value), "1");   // seats default to one player
  assert.strictEqual(await p.evaluate(() => RUN.dialogSubmit().id), "sub");
  assert.ok((await p.evaluate(async (pl) => RUN.fillDialog(pl, "Nowhere", 6), parsed)).startsWith("track not in the list"));
  // lobby: starts with points already spent; must end exactly at the target, nothing left over
  await p.setContent("<body>" + lobby + "</body>"); await p.evaluate(core);
  assert.strictEqual(await p.evaluate(() => RUN.state()), "lobby");
  const err = await p.evaluate(async (pl) => RUN.applyLobby(pl, document, 0), parsed);
  assert.strictEqual(err, "");
  const S = await p.evaluate(() => window.__S);
  assert.deepStrictEqual([S.engine, S.handling, S.aero, S.reliability, S.pace, S.focus, S.control, S.racecraft, S.intellect, S.nerve, S["tyre gun"], S["fuel rig"], S.mechanics, S.calm], [9, 5, 1, 1, 10, 1, 1, 1, 1, 10, 6, 4, 1, 1]);
  assert.deepStrictEqual(await p.evaluate(() => window.__log), ["tyre HARD"]);
  // a key that does not add up to the room's budget is reported, not silently accepted
  const bad = Object.assign({}, parsed, { stats: { car: [9, 5, 1, 1], driver: [10, 1, 1, 1, 1, 9], crew: [6, 4, 1, 1] } });
  const err2 = await p.evaluate(async (pl) => RUN.applyLobby(pl, document, 0), bad);
  assert.ok(/points left/.test(err2), err2);
  // in-race tactics: the plan's own settings go out once at the start, scheduled changes at their lap
  const tm = await p.evaluate(() => {
    const ch = RUN.parseChanges("4:defend=on; 3:pace=push;2:strategy=safe;9:bogus=1;5:pace=balanced"), st = { started: false, done: [] };
    const plan = { aggression: "attack", pace: "conserve", defend: false };
    return { ch: ch.map(c => c.lap), a: RUN.tacticMessages(plan, ch, 1, st), b: RUN.tacticMessages(plan, ch, 1, st), c: RUN.tacticMessages(plan, ch, 3, st), d: RUN.tacticMessages(plan, ch, 6, st), e: RUN.tacticMessages(plan, ch, 9, st) };
  });
  assert.deepStrictEqual(tm.ch, [2, 3, 4, 5]);
  assert.deepStrictEqual(tm.a, [{ type: "input", aggression: "attack" }, { type: "input", pace: "conserve" }, { type: "input", defend: false }]);
  assert.deepStrictEqual(tm.b, []);
  assert.deepStrictEqual(tm.c, [{ type: "input", aggression: "safe" }, { type: "input", pace: "push" }]);
  assert.deepStrictEqual(tm.d, [{ type: "input", defend: true }, { type: "input", pace: "neutral" }]);
  assert.deepStrictEqual(tm.e, []);
  const bk = await p.evaluate(() => {
    const now = Date.now(), r = { back: true, room: "ABC123", roomLaps: 6, t: now };
    const rm = "?room=ABC123", rs = (o) => ({ ...r, ...o });
    return { room: RUN.roomOf("?room=Q9N2HG&x=1"), none: RUN.roomOf("?foo=1"), off: RUN.backStep({ back: false }, "lobby", rm, "", now),
      reuse: RUN.backStep(r, "lobby", rm, "", now), otherRoom: RUN.backStep(r, "lobby", "?room=ZZZ999", "", now),
      early: RUN.backStep(r, "other", rm, "", now), click: RUN.backStep(rs({ t: now - 3000 }), "other", rm, "", now),
      justClicked: RUN.backStep(rs({ t: now - 10000, tc: now - 1000 }), "other", rm, "", now), clickAgain: RUN.backStep(rs({ t: now - 10000, tc: now - 4000 }), "other", rm, "", now),
      rankedScreen: RUN.backStep(r, "live", "", "", now), goneText: RUN.backStep(r, "other", rm, "That room no longer exists, check the code", now),
      finishedText: RUN.backStep(r, "other", "", "The race just finished", now), late: RUN.backStep(rs({ t: now - 61000 }), "other", rm, "", now),
      pt: RUN.lobbyPoint(1071, 1904), ptSmall: RUN.lobbyPoint(500, 900),
      same: RUN.sameRoom(r, 6), diff: RUN.sameRoom(r, 8), unknown: RUN.sameRoom({ room: "A1B2C3" }, 6) };
  });
  assert.deepStrictEqual(bk, { room: "Q9N2HG", none: "", off: "none", reuse: "reuse", otherRoom: "wait", early: "wait", click: "click", justClicked: "wait", clickAgain: "click", rankedScreen: "gone", goneText: "gone", finishedText: "gone", late: "gone",
    pt: { x: 308.5, y: 1796.5 }, ptSmall: { x: 139, y: 792.5 }, same: true, diff: false, unknown: false });
  console.log("runner DOM test ok"); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
