// What the game sounds like. Python makes the sounds and says which one, how loud in each speaker, how fast, how dull and how late. The browser puts them together, on a thread of its own.
const RATE = 44100, MOST = 24;  // as in world_base/view/sound.py: so many at once, and then the oldest gives way
const BOOM = 3, BOOMS = 120;  // the deep speaker, and what it gets: so many waves a second at most. BOOMS is as in sound.py
const LEAN = 4;  // how far beyond full scale it can go before it is cut: a curve only takes what is between -1 and 1
const waves = new Map(), hums = new Map();
let ear = null, out = null, voices = [];

// A browser is silent until somebody has clicked. So this is called by a click, and again by the next one if the first was not enough.
export function wake() {
  try {
    if (!ear) {
      const Ear = globalThis.AudioContext ?? globalThis.webkitAudioContext;
      if (!Ear) return;
      ear = new Ear({ sampleRate: RATE, latencyHint: "interactive" });
      const less = ear.createGain(), curve = ear.createWaveShaper();
      less.gain.value = 1 / LEAN;
      curve.curve = Float32Array.from({ length: 4097 }, (_, i) => 0.97 * Math.tanh((i / 2048 - 1) * LEAN));  // never clips, only leans
      // 5.1 is the most whose order every browser agrees on: left, right, middle, deep, and both sides
      if (ear.destination.maxChannelCount >= 6) ear.destination.channelCount = 6;
      less.connect(curve).connect(ear.destination);
      out = less;
    }
    if (ear.state !== "running" && !document.hidden) ear.resume().catch(() => {});
  } catch (why) {  // no card, or not allowed: the game goes on without
    console.warn(`[lore] No sound: ${why}`);
    ear = out = null;
  }
}

function buffer(name) {
  const wave = waves.get(name);
  if (!wave || wave instanceof AudioBuffer) return wave;
  const made = ear.createBuffer(1, wave.length, RATE);
  made.copyToChannel(wave, 0);
  waves.set(name, made);
  return made;
}

function below(from, most) {
  const sieve = ear.createBiquadFilter();
  sieve.type = "lowpass";
  sieve.frequency.value = most;
  sieve.Q.value = -3;  // no louder just before it ends
  return from.connect(sieve);
}

// `each` has a loudness for every speaker: 2, or 6.
function into(source, each, most = 0, boom = 0) {
  const all = ear.createChannelMerger(each.length), from = most ? below(source, most) : source;
  const add = (what, loud, side) => {
    const gain = ear.createGain();
    gain.gain.value = loud;
    what.connect(gain).connect(all, 0, side);
    return gain;
  };
  const gains = each.map((loud, side) => add(from, loud, side));
  if (boom && each.length > BOOM) add(below(from, BOOMS), boom, BOOM);
  all.connect(out);
  return { source, gains, all };
}

const stop = (voice) => { try { voice.source.stop(); } catch { /* it never began */ } voice.all.disconnect(); };

export const sound = {
  learn: (name, wave) => { waves.set(name, wave); },
  ways: () => (ear && ear.destination.channelCount >= 6 ? 6 : 2),
  play: (name, each, pace, most, wait, boom) => {
    if (ear?.state !== "running" || !waves.has(name)) return;  // what cannot be heard now is not heard later either
    const source = ear.createBufferSource();
    source.buffer = buffer(name);
    source.playbackRate.value = pace;
    const voice = into(source, Array.from(each), most, boom);
    voices.push(voice);
    source.onended = () => { voices = voices.filter((each) => each !== voice); voice.all.disconnect(); };
    if (voices.length > MOST) stop(voices.shift());
    source.start(ear.currentTime + wait);
  },
  hum: (name, loud, ways) => {
    if (!ear || !waves.has(name)) return;
    let sides = hums.get(name);
    if (sides && sides.ways !== ways) { sides.forEach(stop); hums.delete(name); sides = null; }
    if (!sides) {
      if (!loud) return;
      // All round, every side has another stretch of it. Or it would seem to fall in the middle of our head.
      const ring = ways > 2 ? [0, 1, 2, 4, 5].map((side) => [side]) : [[0, 1]];
      sides = ring.map((these, n) => {
        const source = ear.createBufferSource();
        source.buffer = buffer(name);
        source.loop = true;
        const voice = into(source, Array(ways).fill(0));
        voice.gains = voice.gains.filter((_, side) => these.includes(side));
        source.start(0, source.buffer.duration * n / ring.length);
        return voice;
      });
      sides.ways = ways;
      hums.set(name, sides);
    }
    const each = ways > 2 ? loud * Math.sqrt(2 / sides.length) : loud;
    for (const { gains } of sides) for (const { gain } of gains) gain.setTargetAtTime(each, ear.currentTime, 0.5);
  },
  hush: () => { voices.forEach(stop); hums.forEach((sides) => sides.forEach(stop)); voices = []; hums.clear(); },
  get heard() { return { ear, out, voices, hums, waves }; },  // for whoever wants to look at it from the console
};

document.addEventListener("visibilitychange", () => { if (ear) (document.hidden ? ear.suspend() : ear.resume()).catch(() => {}); });
for (const what of ["mousedown", "keydown"]) addEventListener(what, () => { if (ear && ear.state !== "running") wake(); }, true);
