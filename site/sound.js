// What the game sounds like. Python makes the sounds and says which one, how loud in each ear and how fast. The browser puts them together, on a thread of its own.
const RATE = 44100, MOST = 24;  // as in world_base/view/sound.py: so many at once, and then the oldest gives way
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

function into(source, left, right) {
  const both = ear.createChannelMerger(2);
  const gains = [left, right].map((loud, side) => {
    const gain = ear.createGain();
    gain.gain.value = loud;
    source.connect(gain).connect(both, 0, side);
    return gain;
  });
  both.connect(out);
  return { source, gains, both };
}

const stop = (voice) => { try { voice.source.stop(); } catch { /* it never began */ } voice.both.disconnect(); };

export const sound = {
  learn: (name, wave) => { waves.set(name, wave); },
  play: (name, left, right, pace) => {
    if (ear?.state !== "running" || !waves.has(name)) return;  // what cannot be heard now is not heard later either
    const source = ear.createBufferSource();
    source.buffer = buffer(name);
    source.playbackRate.value = pace;
    const voice = into(source, left, right);
    voices.push(voice);
    source.onended = () => { voices = voices.filter((each) => each !== voice); voice.both.disconnect(); };
    if (voices.length > MOST) stop(voices.shift());
    source.start();
  },
  hum: (name, loud) => {
    if (!ear || !waves.has(name)) return;
    let voice = hums.get(name);
    if (!voice) {
      if (!loud) return;
      const source = ear.createBufferSource();
      source.buffer = buffer(name);
      source.loop = true;
      voice = into(source, 0, 0);
      source.start();
      hums.set(name, voice);
    }
    for (const { gain } of voice.gains) gain.setTargetAtTime(loud, ear.currentTime, 0.5);
  },
  hush: () => { voices.forEach(stop); hums.forEach(stop); voices = []; hums.clear(); },
  get heard() { return { ear, out, voices, hums, waves }; },  // for whoever wants to look at it from the console
};

document.addEventListener("visibilitychange", () => { if (ear) (document.hidden ? ear.suspend() : ear.resume()).catch(() => {}); });
for (const what of ["mousedown", "keydown"]) addEventListener(what, () => { if (ear && ear.state !== "running") wake(); }, true);
