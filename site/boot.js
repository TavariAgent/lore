// The page around the game: it brings Python, hears the keys, and holds the line to the server. All that is the game itself is in lore.zip, the same files a desktop runs.
import { sound, wake as listen } from "./sound.js";

export const PYTHON = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
const $ = (id) => document.getElementById(id);
const canvas = $("world"), state = $("state"), over = $("over");
const events = [], heard = [], done = new Map();
let line = null, closed = false, wanted = false, playing = false, release = null;

// ---- other hands. Work waits here until somebody who has said that they are ready takes it. It stays written down until it is done, so whoever breaks, or never comes, loses nothing.
const TWO = 2, LONG = 30000, EARLY = 60000, AGAIN = 6;  // jobs under way with each, milliseconds until one counts as stuck, and until one should have said that it is ready, and how often a worker is begun anew
const waiting = [];
let workers = [], hire = null;

function hand(each) {
  while (each.ready && each.jobs.length < TWO && waiting.length) {
    const job = waiting.shift();
    job.since = performance.now();
    each.jobs.push(job);
    each.worker.postMessage({ job: job.job });
  }
}

function begin(each) {
  each.ready = false;
  each.since = performance.now();
  each.worker = new Worker("worker.js", { type: "module" });
  each.worker.onerror = (e) => fall(each, e.message ?? "it did not start");
  each.worker.onmessage = ({ data }) => {
    if (data.broken) { fall(each, data.broken); return; }
    if (data.ready) { each.ready = true; each.tries = 0; } else {
      const { who, number } = each.jobs.shift();
      if (!done.has(who)) done.set(who, []);
      done.get(who).push([number, data.out]);
    }
    hand(each);
  };
  hire(each.worker);
}

function fall(each, why) {
  console.warn(`[lore] A worker broke, and its work goes to others: ${why}`);
  each.worker.terminate();
  each.worker = null;
  waiting.unshift(...each.jobs.splice(0));
  each.ready = false;
  workers.forEach(hand);
  if (each.tries++ < AGAIN) setTimeout(() => begin(each), 500 * 2 ** each.tries);
}

setInterval(() => {
  for (const each of workers) if (each.jobs.length && performance.now() - each.jobs[0].since > LONG) fall(each, "it took too long");
    else if (each.worker && !each.ready && performance.now() - each.since > EARLY) fall(each, "it never said that it is ready");
}, 2000);

const lore = globalThis.lore = {
  canvas, sound, hands: 0, card: "",
  browser: ["Edg", "OPR", "Firefox", "Chrome", "Safari"].map((name) => navigator.userAgent.match(RegExp(`${name}/\\d+`))?.[0]).find(Boolean) ?? "a browser",
  copy,
  say: (text) => { state.textContent = text; },
  title: (text) => { document.title = text; },
  take: () => events.splice(0),
  hold: (yes) => { wanted = yes; if (yes && playing) grab(); if (!yes && document.pointerLockElement) document.exitPointerLock(); show(); },
  send: (data) => { if (line?.readyState !== 1 || line.bufferedAmount > 1 << 20) return line?.readyState > 1; line.send(data); return true; },
  hear: () => heard.length ? heard.shift() : closed ? new Uint8Array(0) : undefined,
  hang_up: () => line?.close(),
  give: (who, number, job) => { waiting.push({ who, number, job }); workers.forEach(hand); },
  waive: (number) => { const at = waiting.findIndex((job) => job.number === number); if (at >= 0) waiting.splice(at, 1); },  // nobody wants it any more. Whoever has begun it finishes it
  spare: (who) => { const at = workers.some((each) => each.ready) ? -1 : waiting.findIndex((job) => job.who === who); if (at < 0) return undefined; const { number, job } = waiting.splice(at, 1)[0]; return [number, job]; },  // nobody is there: then we do it
  done: (who) => { const all = done.get(who) ?? []; done.set(who, []); return all; },
};

// ---- the clipboard. It is asked for right after a click, and the oldest way is the one that works without https too. If it fails, there is a box to copy from.
const box = $("box"), words = $("words");
function copy(text) {
  words.value = text;
  box.style.display = "block";
  words.focus(); words.select();
  let good = false;
  try { good = document.execCommand("copy"); } catch { /* then by hand */ }
  if (good) shut();
  return good;
}
function shut() { box.style.display = "none"; words.value = ""; canvas.focus(); }
$("shut").addEventListener("click", shut);

const grab = () => canvas.requestPointerLock()?.catch?.(() => {});  // it says no unless somebody has just clicked
function show() { over.style.display = playing && wanted && document.pointerLockElement !== canvas ? "block" : "none"; }

// ---- keys and mouse
const mods = (e) => (e.shiftKey ? 1 : 0) | (e.ctrlKey ? 2 : 0) | (e.altKey ? 4 : 0);
addEventListener("keydown", (e) => {
  if (!playing) return;
  if (box.contains(e.target)) { if (e.code === "Escape") shut(); return; }  // it is for the box, and not for the game
  if (!(e.code === "F5" || e.code === "F11" || e.code === "F12" || e.metaKey)) e.preventDefault();
  events.push(["down", e.code, e.key, mods(e)]);
});
addEventListener("keyup", (e) => { if (playing) { e.preventDefault(); events.push(["up", e.code, "", mods(e)]); } });
addEventListener("blur", () => events.push(["away", 0, 0, 0]));
canvas.addEventListener("contextmenu", (e) => e.preventDefault());
canvas.addEventListener("mousedown", (e) => {
  e.preventDefault(); canvas.focus();
  if (wanted && document.pointerLockElement !== canvas) { grab(); return; }  // that click was only for this
  events.push(["press", e.button, 0, 0]);
});
addEventListener("mouseup", (e) => { if (playing) events.push(["let", e.button, 0, 0]); });
addEventListener("mousemove", (e) => {
  if (!playing) return;
  if (document.pointerLockElement === canvas) events.push(["by", e.movementX, e.movementY, 0]);
  else if (!wanted) events.push(["to", e.offsetX, e.offsetY, 0]);
});
canvas.addEventListener("wheel", (e) => { e.preventDefault(); events.push(["wheel", -Math.sign(e.deltaY), 0, 0]); }, { passive: false });
document.addEventListener("pointerlockchange", show);
addEventListener("beforeunload", (e) => { if (playing) e.preventDefault(); });
const fit = () => { const dots = Math.min(devicePixelRatio || 1, 1.5); canvas.width = Math.max(1, Math.round(innerWidth * dots)); canvas.height = Math.max(1, Math.round(innerHeight * dots)); };
addEventListener("resize", fit);

// ---- the line
function dial() {
  heard.length = 0; closed = false;
  line = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/play`);
  line.binaryType = "arraybuffer";
  line.onmessage = (e) => heard.push(new Uint8Array(e.data));
  line.onclose = line.onerror = () => { closed = true; };
}

// ---- another release. The server may come back as one, and then this page and the game in it are of no more use. While it is away nobody answers, and that means no.
async function moved() {
  try {
    const now = (await (await fetch("status.json", { cache: "no-store", signal: AbortSignal.timeout(5000) })).json()).release;
    return Boolean(release && now && now !== release);
  } catch { return false; }
}

async function renew() {
  playing = wanted = false;  // or the page would ask whether one really wants to leave
  over.textContent = "There is a new release. Loading it ..."; over.style.display = "block";
  lore.say("There is a new release. Loading it ...");
  await Promise.race([new Promise((go) => lore.py ? lore.py.FS.syncfs(false, go) : go()), new Promise((go) => setTimeout(go, 3000))]);  // the key of one's name is in there
  location.reload();
}

// ---- what draws. Some browsers do it all on the processor, without a word, or on the lesser of two cards. Then the game crawls, and nobody knows why.
const SOFT = /swiftshader|llvmpipe|softpipe|software|basic render/i;
const CARD = /^(?:ANGLE \([^,]*, )?(?:ANGLE Metal Renderer: )?(.+?)(?: \(| Direct3D|\/|,|\)?$)/;  // its name, without all that stands around it
function warn(card) {
  const slow = SOFT.test(card), name = card.match(CARD)?.[1];
  $("card").classList.toggle("slow", slow);
  $("card").textContent = slow ? "This browser does not use your graphics card. It draws on the processor, and the game will be very slow. Turn on hardware or graphics acceleration in the browser's settings, and start the browser again. If it is on already, look at the driver of the card."
    : name ? `This browser draws on: ${name}. If your computer has a better card, the browser is not using it.` : "";
}

// ---- a large shader, compiled on the side. The game asks for the very same one later, and has it at once
lore.aside = false;
function aside(gl, vertex, fragment) {
  const how = gl.getExtension("KHR_parallel_shader_compile");
  if (!how) { lore.aside = true; return; }  // then the game compiles it itself, and stands still for as long as it takes
  const program = gl.createProgram();
  for (const [kind, text] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]]) {
    const shader = gl.createShader(kind);
    gl.shaderSource(shader, text); gl.compileShader(shader); gl.attachShader(program, shader);
  }
  gl.linkProgram(program);
  const look = () => {
    if (!gl.isContextLost() && !gl.getProgramParameter(program, how.COMPLETION_STATUS_KHR)) { setTimeout(look, 50); return; }
    lore.aside = true; lore.kept = program;  // or some browsers would forget what came of it
  };
  look();
}

// ---- Python
async function wake() {
  const status = await (await fetch("status.json")).json().catch(() => null);
  release = status?.release ?? null;
  if (status) {
    $("server").textContent = `${status.name || "This server"}. ${status.players} of ${status.most} are playing. ${status.survival ? "Survival" : "Tutorial"}, ${status.pvp ? "and players can hurt each other" : "and nobody can hurt you but the land"}.`;
    if (status.about) $("about").textContent = status.about;
    $("lock").hidden = !status.locked;
  }
  const gl = canvas.getContext("webgl2", { antialias: false, depth: false, stencil: false, alpha: false, powerPreference: "high-performance" });
  if (!gl) throw new Error("This browser cannot draw it: it has no WebGL 2, or that is switched off.");
  lore.card = String(gl.getParameter(gl.getExtension("WEBGL_debug_renderer_info")?.UNMASKED_RENDERER_WEBGL ?? gl.RENDERER) ?? "");  // it is shown here and in the table on the Settings page, and goes nowhere else
  warn(lore.card);
  const { loadPyodide } = await import(PYTHON + "pyodide.mjs");
  lore.say("Loading Python ...");
  const game = fetch("lore.zip").then((r) => r.arrayBuffer()), draws = fetch("vendor/moderngl.whl").then((r) => r.arrayBuffer());
  const py = await loadPyodide({ indexURL: PYTHON });
  await py.loadPackage(["numpy", "pillow", "cryptography", "sqlite3"].filter((name) => name !== "sqlite3" || py.lockfile?.packages?.sqlite3), { messageCallback: () => {} });
  const zip = new Uint8Array(await game);
  py.unpackArchive(new Uint8Array(await draws), "zip", { extractDir: "/lore" });
  py.unpackArchive(zip, "zip", { extractDir: "/lore" });
  py.FS.mkdirTree("/lore/world_saves");
  py.FS.mount(py.FS.filesystems.IDBFS, {}, "/lore/world_saves");
  await new Promise((go) => py.FS.syncfs(true, go));
  lore.py = py;
  lore.keep = () => py.FS.syncfs(false, () => {});
  const many = Math.max(1, Math.min(3, (navigator.hardwareConcurrency || 2) - 1));
  hire = (worker) => worker.postMessage({ python: PYTHON, zip });
  workers = Array.from({ length: many }, () => ({ worker: null, ready: false, jobs: [], tries: 0 }));
  lore.workers = workers;  // for whoever wants to look at them from the console
  workers.forEach(begin);
  lore.hands = many;
  lore.say("Reading the rules ...");
  await new Promise((go) => setTimeout(go));
  py.runPython(`
import sys
sys.path.insert(0, "/lore")
from world_base.browser.wide import widen
widen()
import js, moderngl, pyodide_js
`);
  const symbols = globalThis.eval(py.runPython("moderngl._extern_gl"))(py._module, gl);
  py._module.mergeLibSymbols(symbols);
  aside(gl, ...py.pyimport("world_base.view.bedrock").ahead().toJs());
  return py.pyimport("world_base.browser.play");
}

let game = null;
wake().then((ready) => { game = ready; lore.game = ready; lore.say("Ready."); $("play").disabled = false; })
  .catch((why) => { console.error(why); lore.say(`It does not start here: ${String(why.message ?? why).split("\n").filter(Boolean).pop()}`); });

try { $("name").value = localStorage.getItem("lore name") ?? ""; } catch { /* then not */ }
$("form").addEventListener("submit", (e) => {
  e.preventDefault();
  if (!game || playing) return;
  const name = $("name").value.trim();
  try { localStorage.setItem("lore name", name); } catch { /* then not */ }
  listen();  // now, while it counts as a click
  events.length = 0; playing = true; $("play").disabled = true;
  dial(); fit();
  game.begin(name, $("password").value, Number($("start").value));
  let tries = 0, shown = false, kept = performance.now();
  const MOST = 16;  // tries, which is about two minutes: as long as a server may take to come back as another release
  const back = () => setTimeout(async () => {  // a little later each time
    if (await moved()) { renew(); return; }
    events.length = 0; dial(); game.begin(name, $("password").value, Number($("start").value)); requestAnimationFrame(turn);
  }, Math.min(800 * 1.6 ** tries++, 10000));
  const turn = () => {
    const why = game.step();
    if (/^The server is (gone|closing)$/.test(why ?? "") && shown && tries < MOST) {  // it may only have been the line, or it comes back at once
      over.textContent = "Finding the server again ..."; over.style.display = "block"; wanted = false;
      back();
      return;
    }
    if (why !== undefined && why !== null && !(tries && tries < MOST && /^(The server does not answer|.*is already playing)$/.test(why))) {
      playing = wanted = false; lore.hold(false); line?.close(); lore.keep();
      canvas.style.display = "none"; $("door").style.display = ""; $("play").disabled = false; document.title = "lore";
      lore.say(why);
      moved().then((yes) => { if (yes) renew(); });  // that may be all that was wrong
      return;
    }
    if (why !== undefined && why !== null) { back(); return; }
    if (tries && wanted) { tries = 0; over.textContent = "Click to look around"; show(); }
    if (!shown && wanted) { shown = true; canvas.style.display = "block"; $("door").style.display = "none"; canvas.focus(); grab(); show(); lore.keep(); }
    if (performance.now() - kept > 15000) { kept = performance.now(); lore.keep(); }
    requestAnimationFrame(turn);
  };
  requestAnimationFrame(turn);
});
