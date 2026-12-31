/* Small tools shared by the forecast tiles and the reservoir wall */
const LEVELS = {
  low: { name: "Low", color: "#dc3c3d" },
  medium: { name: "Medium", color: "#fbb315" },
  good: { name: "Good", color: "#0aac23" },
};
const CALM = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/* A tile with the class "lean" turns a little towards the mouse, like a card in the hand */
function addLean(root) {
  if (CALM) return;
  let last = null;
  const flat = () => last?.classList.remove("on");
  root.addEventListener("pointermove", (event) => {
    const tile = event.pointerType === "mouse" ? event.target.closest(".lean") : null;
    if (tile !== last) flat();
    last = tile;
    if (!tile) return;
    tile.classList.add("on");
    const area = tile.getBoundingClientRect();
    tile.style.setProperty("--ry", `${((event.clientX - area.left) / area.width - 0.5) * 9}deg`);
    tile.style.setProperty("--rx", `${(0.5 - (event.clientY - area.top) / area.height) * 9}deg`);
  });
  root.addEventListener("pointerleave", () => { flat(); last = null; });
}
