/* The wall of reservoirs: every tile is a small tank, filled to its predicted level. */
class Wall {
  constructor(root) {
    this.root = root;
    this.box = root.querySelector(".wall");
    this.search = root.querySelector("input");
    this.order = root.querySelector("select");
    this.level = "all";
    this.search.oninput = this.order.onchange = () => this.draw();
    addLean(root.querySelector(".board"));
  }

  setData({ reservoirs }) {
    this.reservoirs = reservoirs;
    const count = (id) => reservoirs.filter((r) => id === "all" || r.level === id).length;
    this.root.querySelector(".chips").replaceChildren(...["all", ...Object.keys(LEVELS)].map((id) => {
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.level = id;
      if (id !== "all") {
        const dot = document.createElement("i");
        dot.className = "dot";
        dot.style.background = LEVELS[id].color;
        button.append(dot);
      }
      button.append(`${id === "all" ? "All" : LEVELS[id].name} ${count(id)}`);
      button.onclick = () => { this.level = id; this.draw(); };
      return button;
    }));
    this.draw();
  }

  draw() {
    this.root.querySelectorAll(".chips button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.level === this.level)));
    const words = this.search.value.trim().toLowerCase();
    const orders = {
      low: (a, b) => a.next - b.next, high: (a, b) => b.next - a.next,
      fall: (a, b) => (a.next - a.now) - (b.next - b.now), name: (a, b) => a.name.localeCompare(b.name),
    };
    const shown = this.reservoirs
      .filter((r) => (this.level === "all" || r.level === this.level) && `${r.name} ${r.area}`.toLowerCase().includes(words))
      .sort(orders[this.order.value]);
    this.box.replaceChildren(...shown.map((r) => this.tile(r)));
    this.root.querySelector(".none").hidden = shown.length > 0;
  }

  tile(r) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "tile tank lean";
    button.innerHTML = `<div class="head"><strong></strong><span></span></div>
      <div class="glass"><div class="water"></div><div class="value"><small>%</small></div>
      <span class="level"><i class="dot"></i></span></div>`;
    const change = Math.round(r.next) - Math.round(r.now);
    button.querySelector(".water").classList.add(r.level);
    button.querySelector(".water").style.height = `${Math.min(100, r.next) * 0.92}%`;
    button.querySelector("strong").textContent = r.name;
    button.querySelector(".head span").textContent = r.old ? `Old reading, ${r.date}` : r.area;
    button.querySelector(".value").prepend(String(Math.round(r.next)));
    button.querySelector(".value").classList.toggle("up", r.next < 58);
    button.querySelector(".dot").style.background = LEVELS[r.level].color;
    button.querySelector(".level").append(`${LEVELS[r.level].name}, ${change > 0 ? "+" : ""}${change}`);
    button.title = `Now ${Math.round(r.now)}%, in 28 days ${Math.round(r.next)}%. Click to open the forecast.`;
    button.onclick = () => this.send("picked", r.name);
    return button;
  }
}

export default function ({ data, parentElement, setTriggerValue }) {
  parentElement.wall ??= new Wall(parentElement);
  parentElement.wall.send = setTriggerValue;
  parentElement.wall.setData(data);
}
