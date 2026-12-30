// What changes on this page: which land the train is in, who is out there right now, and what everybody has done so far.

const LANDS = [...document.querySelectorAll("#lands img")], stops = document.getElementById("stops"), STAYS = 7000;
const still = matchMedia("(prefers-reduced-motion: reduce)");
let at = 0, runs = !still.matches, clock = 0, asked = 0;

const fetched = (land) => { if (!land.src) land.src = land.dataset.src; return land.decode(); };
async function go(to) {
  const mine = ++asked;
  clearTimeout(clock);
  try {
    await fetched(LANDS[to]);  // it is not shown before all of it is there
  } catch {
    if (mine === asked && runs) clock = setTimeout(() => go((to + 1) % LANDS.length), 1000);  // past a picture that does not come
    return;
  }
  if (mine !== asked) return;  // somebody has chosen another one since
  at = to;
  LANDS.forEach((land, n) => { land.classList.toggle("here", n === at); land.setAttribute("aria-hidden", n !== at); });
  buttons.forEach((button, n) => button.setAttribute("aria-pressed", n === at));
  next();
}
function next() {
  clearTimeout(clock);
  if (runs && !document.hidden) clock = setTimeout(() => go((at + 1) % LANDS.length), STAYS);
}
const button = (words, does) => {
  const made = document.createElement("button");
  made.type = "button"; made.textContent = words; made.addEventListener("click", does);
  stops.append(made);
  return made;
};
const buttons = LANDS.map((land, n) => button(land.dataset.land, () => { runs = false; tell(); go(n); }));  // whoever picks one wants to look at it
const halt = button("", () => { runs = !runs; tell(); next(); });
halt.id = "halt";
function tell() { halt.textContent = runs ? "Stop the train" : "Let it run"; }
document.addEventListener("visibilitychange", next);
still.addEventListener("change", () => { runs = !still.matches; tell(); next(); });
tell();
stops.hidden = false;
go(0);

const count = document.getElementById("count"), now = document.getElementById("now");
async function look() {
  if (document.hidden) return;
  try {
    const { players, most, locked, world } = await (await fetch("/status.json")).json();
    const number = document.createElement("b"), light = document.createElement("i");
    number.textContent = players.toLocaleString("en");
    count.replaceChildren(light, number, ` of ${most.toLocaleString("en")} players online`);
    count.classList.add("known");
    now.textContent = players >= most ? "Every place is taken right now. Try again in a while." : "Free, with nothing to install." + (locked ? " This server asks for a password." : "");
    const many = (number, one, more) => number > 0 ? [`${number.toLocaleString("en")} ${number === 1 ? one : more}`] : [];
    const done = world ? [...many(world.km_on_foot, "kilometre walked", "kilometres walked"), ...many(world.built, "piece built", "pieces built"),
      ...many(world.felled, "creature felled", "creatures felled"), ...many(world.knocked_out, "knock-out", "knock-outs")] : [];
    document.getElementById("so-far").textContent = done.length ? `So far: ${done.join(", ")}.` : "";
  } catch {
    count.classList.remove("known");  // better no number than an old one
  }
}
look();
setInterval(look, 30000);
document.addEventListener("visibilitychange", look);
