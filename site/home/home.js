// What changes on this page: who is out there right now, and what everybody has done so far.
const now = document.getElementById("now");
try {
  const { players, most, locked, world } = await (await fetch("/status.json")).json();
  const free = "Free, with nothing to install. ";
  if (locked) now.textContent = free + "This server asks for a password.";
  else if (players >= most) now.textContent = `All ${most} places are taken right now. Try again in a while.`;
  else now.textContent = free + (players > 1 ? `${players} people are playing now.` : players ? "One person is playing now." : "Nobody is out there right now, so the land is yours.");
  const many = (number, one, more) => number > 0 ? [`${number.toLocaleString("en")} ${number === 1 ? one : more}`] : [];
  const done = world ? [...many(world.km_on_foot, "kilometre walked", "kilometres walked"), ...many(world.built, "piece built", "pieces built"),
    ...many(world.felled, "creature felled", "creatures felled"), ...many(world.knocked_out, "knock-out", "knock-outs")] : [];
  if (done.length) document.getElementById("so-far").textContent = `So far: ${done.join(", ")}.`;
} catch { /* then it says what it said */ }
