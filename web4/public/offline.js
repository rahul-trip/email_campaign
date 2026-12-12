// The installed app's offline page (offline.html): Try again, and reload once Outbound answers again.
const line = document.getElementById("status");
let opening = false;
const reopen = () => {
  if (opening) return;
  opening = true;
  line.textContent = "Back online. Opening Outbound…";
  setTimeout(() => location.reload(), 600);
};
document.getElementById("again").addEventListener("click", () => location.reload());
addEventListener("online", reopen);
addEventListener("offline", () => {
  opening = false;
  line.textContent = "Waiting for a connection…";
});
// The page also shows while Outbound itself cannot be reached (the device is online): ask now and then.
setInterval(() => {
  if (!navigator.onLine || opening) return;
  fetch("/api/health", { cache: "no-store" }).then((r) => r.ok && reopen(), () => undefined);
}, 15000);
