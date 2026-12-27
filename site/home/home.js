// The one thing on this page that changes: who is out there right now.
const now = document.getElementById("now");
try {
  const { players, most, locked } = await (await fetch("/status.json")).json();
  const free = "Free, with nothing to install. ";
  if (locked) now.textContent = free + "This server asks for a password.";
  else if (players >= most) now.textContent = `All ${most} places are taken right now. Try again in a while.`;
  else now.textContent = free + (players > 1 ? `${players} people are playing now.` : players ? "One person is playing now." : "Nobody is out there right now, so the land is yours.");
} catch { /* then it says what it said */ }
