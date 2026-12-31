/*
  The 3D map of Sri Lanka.
  map_3d.py puts two things in front of this file:
    THREE    the three.js library
    TERRAIN  the shape of the island (made by src/build_map.py)

  Map units: 10 units = 1 degree. x = east, y = up, z = south.
*/
globalThis.reservoirThree = THREE;                   // the forecast tiles use the same library
const UNITS = 10, MID_LON = 80.78, MID_LAT = 7.85;
const TANK_HEIGHT = 2.1;
const DEEP_SEA = -0.31;                               // deeper than this, the sea is not drawn
const LEVELS = [
  { id: "low", name: "Low", color: "#dc3c3d" },
  { id: "medium", name: "Medium", color: "#fbb315" },
  { id: "good", name: "Good", color: "#0aac23" },
];
const PLACES = [["Colombo", 79.861, 6.927], ["Kandy", 80.636, 7.291], ["Jaffna", 80.007, 9.661],
  ["Trincomalee", 81.234, 8.587], ["Anuradhapura", 80.403, 8.335], ["Galle", 80.217, 6.032]];

const toX = (lon) => (lon - MID_LON) * UNITS * Math.cos((MID_LAT * Math.PI) / 180);
const toZ = (lat) => (MID_LAT - lat) * UNITS;

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;   // textContent: never run text as HTML
  return node;
}

function readHeights() {
  const bytes = Uint8Array.from(atob(TERRAIN.heights), (c) => c.charCodeAt(0));
  const numbers = new Uint16Array(bytes.buffer);
  const range = TERRAIN.high - TERRAIN.low;
  return Float32Array.from(numbers, (n) => TERRAIN.low + (n / 65535) * range);
}

class ReservoirMap {
  constructor(root) {
    this.box = root.querySelector(".map");
    this.canvas = root.querySelector("canvas");
    this.card = root.querySelector(".card");
    this.names = root.querySelector(".names");
    this.levelBox = root.querySelector(".levels");
    this.timeBox = root.querySelector(".time");
    this.slider = root.querySelector(".time input");
    this.playButton = root.querySelector(".play");
    this.playing = null;
    this.calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    this.tanks = [];
    this.labels = [];
    this.mode = "next";
    this.hiddenLevels = new Set();
    this.hovered = null;
    this.selected = null;
    this.flight = null;

    this.renderer = new THREE.WebGLRenderer({ canvas: this.canvas, antialias: true, alpha: true });
    this.speed = new SpeedGuard(this.renderer, () => this.resize(), 0.5);
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(38, 1, 0.1, 400);
    this.controls = new THREE.OrbitControls(this.camera, this.canvas);
    Object.assign(this.controls, { enableDamping: true, dampingFactor: 0.08, minDistance: 5, maxDistance: 85,
      maxPolarAngle: 1.35, enableZoom: false, autoRotateSpeed: 0.7 });
    this.canvas.style.touchAction = "pan-y";          // phones can still scroll the page

    this.scene.add(new THREE.HemisphereLight("#dff3ff", "#1c3a34", 1.7));
    const sun = new THREE.DirectionalLight("#fff1d6", 2.6);
    sun.position.set(-18, 22, -14);
    this.scene.add(sun);

    this.heights = readHeights();
    this.addIsland();
    this.addRing();
    PLACES.forEach(([name, lon, lat]) => this.addLabel(name, lon, lat));
    this.pickedLabel = this.addLabel("", MID_LON, MID_LAT, "picked");
    this.makeLevelButtons();
    this.addEvents(root);
    this.goHome(true);

    this.lastTime = performance.now();
    this.visible = true;
    this.watcher = new IntersectionObserver(([entry]) => { this.visible = entry.isIntersecting; });
    this.watcher.observe(this.box);
    this.sizer = new ResizeObserver(() => this.resize());
    this.sizer.observe(this.box);
    this.sizer.observe(this.timeBox);
    this.resize();
    this.renderer.setAnimationLoop((time) => this.draw(time));
  }

  /* The map draws only while something moves. Call this after every change. */
  wake(seconds = 0.6) {
    this.awakeUntil = Math.max(this.awakeUntil ?? 0, performance.now() + seconds * 1000);
  }

  /* ---------- The island and the sea ---------- */

  heightAt(lon, lat) {
    const column = Math.round((lon - TERRAIN.west) / TERRAIN.step);
    const row = Math.round((TERRAIN.north - lat) / TERRAIN.step);
    return this.heights[row * TERRAIN.columns + column] ?? 0;
  }

  addIsland() {
    const { columns, rows, west, north, step } = TERRAIN;
    const points = new Float32Array(columns * rows * 3), colors = new Float32Array(columns * rows * 4);
    const land = [[0, "#8fae62"], [0.25, "#4f8a4b"], [0.7, "#3f7446"], [1.4, "#7c7a50"], [2.7, "#d9cfae"]];
    const sea = [[-0.3, "#0e5570"], [-0.23, "#1b7f95"], [-0.15, "#45b5bd"], [0, "#a5e6da"]];
    const stops = (list) => list.map(([at, color]) => [at, new THREE.Color(color)]);
    const landStops = stops(land), seaStops = stops(sea), mixed = new THREE.Color();
    const paint = (list, value) => {
      let i = 0;
      while (i < list.length - 2 && value > list[i + 1][0]) i++;
      const [a, colorA] = list[i], [b, colorB] = list[i + 1];
      return mixed.copy(colorA).lerp(colorB, Math.min(1, Math.max(0, (value - a) / (b - a))));
    };
    for (let i = 0; i < columns * rows; i++) {
      const y = this.heights[i];
      points.set([toX(west + (i % columns) * step), y, toZ(north - Math.floor(i / columns) * step)], i * 3);
      const color = y > 0 ? paint(landStops, y) : paint(seaStops, y);
      const solid = y > 0 ? 1 : Math.min(1, Math.max(0, (y - DEEP_SEA) / 0.17)) ** 1.5;   // deep sea fades away
      colors.set([color.r, color.g, color.b, solid], i * 4);
    }
    const corners = [];
    for (let r = 0; r < rows - 1; r++) for (let c = 0; c < columns - 1; c++) {
      const i = r * columns + c;
      if (Math.max(this.heights[i], this.heights[i + 1], this.heights[i + columns], this.heights[i + columns + 1]) < DEEP_SEA) continue;
      corners.push(i, i + columns, i + 1, i + 1, i + columns, i + columns + 1);
    }
    const shape = new THREE.BufferGeometry();
    shape.setAttribute("position", new THREE.BufferAttribute(points, 3));
    shape.setAttribute("color", new THREE.BufferAttribute(colors, 4));
    shape.setIndex(corners);
    shape.computeVertexNormals();
    this.scene.add(new THREE.Mesh(shape,
      new THREE.MeshStandardMaterial({ vertexColors: true, transparent: true, roughness: 1 })));
  }

  addRing() {
    this.ring = new THREE.Mesh(new THREE.RingGeometry(1.25, 1.6, 48),
      new THREE.MeshBasicMaterial({ color: "#ffffff", transparent: true, side: THREE.DoubleSide, depthTest: false }));
    this.ring.rotation.x = -Math.PI / 2;
    this.ring.visible = false;
    this.scene.add(this.ring);
  }

  addLabel(text, lon, lat, className = "") {
    const label = { node: element("span", className, text), spot: new THREE.Vector3() };
    label.spot.set(toX(lon), this.heightAt(lon, lat) + 0.25, toZ(lat));
    this.names.append(label.node);
    this.labels.push(label);
    return label;
  }

  /* ---------- The reservoirs ---------- */

  levelOf(percent) {
    if (percent < this.limits.low) return LEVELS[0];
    return percent < this.limits.good ? LEVELS[1] : LEVELS[2];
  }

  setData({ reservoirs, limits, selected, history }) {
    this.limits = limits;
    this.setHistory(history);
    reservoirs.forEach((info) => {
      const old = this.tanks.find((tank) => tank.info.name === info.name);
      if (old) old.info = info;                      // keep the tank, the water will move to the new level
      else this.tanks.push(this.makeTank(info));
    });
    this.showLevels();
    this.wake();
    if (this.hovered) this.fillCard(this.hovered.info);
    const tank = this.tanks.find((t) => t.info.name === selected) ?? null;
    if (tank !== this.selected) {
      const first = this.selected === null;
      this.selected = tank;
      this.wake(4);                                   // the ring moves for 4 seconds, then it rests
      if (tank && !first) this.flyTo(tank);
    }
    this.pickedLabel.node.textContent = tank ? tank.info.name : "";
  }

  makeTank(info) {
    // Bigger reservoirs get wider tanks. The square root keeps the giants from hiding the others.
    const radius = Math.min(0.85, 0.34 + Math.sqrt(info.capacity) / 1100);
    const group = new THREE.Group();
    const glass = new THREE.Mesh(new THREE.CylinderGeometry(radius, radius, TANK_HEIGHT, 28, 1, true),
      new THREE.MeshStandardMaterial({ color: "#e4f6ff", transparent: true, opacity: 0.26, roughness: 0.1,
        side: THREE.DoubleSide, depthWrite: false }));
    glass.position.y = TANK_HEIGHT / 2;
    const water = new THREE.Mesh(new THREE.CylinderGeometry(radius * 0.9, radius * 0.9, 1, 28),
      new THREE.MeshStandardMaterial({ roughness: 0.3, emissiveIntensity: 0.35 }));
    const rim = new THREE.Mesh(new THREE.RingGeometry(radius * 0.9, radius * 1.04, 28),
      new THREE.MeshBasicMaterial({ color: "#f2fbff", transparent: true, opacity: 0.85, side: THREE.DoubleSide }));
    rim.rotation.x = -Math.PI / 2;
    rim.position.y = TANK_HEIGHT;
    const target = new THREE.Mesh(new THREE.CylinderGeometry(radius * 1.35, radius * 1.35, TANK_HEIGHT * 1.15, 10),
      new THREE.MeshBasicMaterial({ visible: false }));   // invisible, but easier to point at
    target.position.y = TANK_HEIGHT / 2;
    group.add(water, glass, rim, target);
    group.position.set(toX(info.lon), Math.max(0, this.heightAt(info.lon, info.lat)), toZ(info.lat));
    this.scene.add(group);
    const tank = { info, group, glass, water, target, radius, fill: 0.01 };
    target.userData.tank = tank;
    return tank;
  }

  percent(tank) {
    if (this.mode === "past") return this.history.levels[tank.info.name]?.[this.week] ?? null;   // null = no reading
    return this.mode === "now" ? tank.info.now : tank.info.next;
  }

  makeLevelButtons() {
    this.levelButtons = LEVELS.map((level) => {
      const button = element("button"), dot = element("span", "dot"), text = element("span");
      button.type = "button";
      button.title = "Click to show or hide";
      dot.style.background = level.color;
      button.append(dot, text);
      button.onclick = () => {
        if (!this.hiddenLevels.delete(level.id)) this.hiddenLevels.add(level.id);
        this.showLevels();
      };
      this.levelBox.append(button);
      return { level, button, text };
    });
  }

  showLevels() {
    // Paint the water and count each level
    this.wake();
    const counts = { low: 0, medium: 0, good: 0 };
    this.tanks.forEach((tank) => {
      const percent = this.percent(tank);
      const level = percent === null ? null : this.levelOf(percent);
      if (level) counts[level.id] += 1;
      tank.water.visible = level !== null;            // no reading: an empty glass
      if (level) {
        tank.water.material.color.set(level.color);
        tank.water.material.emissive.set(level.color);
      }
      tank.group.visible = !level || !this.hiddenLevels.has(level.id);
    });
    this.levelButtons.forEach(({ level, button, text }) => {
      text.textContent = `${level.name} ${counts[level.id]}`;
      button.setAttribute("aria-pressed", String(!this.hiddenLevels.has(level.id)));
    });
  }

  /* ---------- Time machine: one step is one week of real readings ---------- */

  setHistory(history) {
    if (this.history) return;
    this.history = history;
    const last = history.weeks.length - 1;
    this.slider.max = last;
    this.week = Math.max(0, history.weeks.indexOf(history.start));

    // Small bars: average storage of all reservoirs in each week
    const picture = this.timeBox.querySelector("svg"), space = "http://www.w3.org/2000/svg";
    picture.setAttribute("viewBox", `0 0 ${last + 1} 100`);
    history.average.forEach((value, i) => {
      if (value === null) return;
      const bar = document.createElementNS(space, "rect");
      Object.entries({ x: i, y: 100 - value, width: 1.02, height: value, fill: "#4fa3c7" })
        .forEach(([name, number]) => bar.setAttribute(name, number));
      picture.append(bar);
    });

    history.stories.forEach((story) => {
      const button = element("button", "", story.name);
      button.type = "button";
      button.title = story.about;
      button.onclick = () => {
        const middle = history.weeks.indexOf(story.week);
        this.goHome();
        this.showWeek(Math.max(0, middle - story.before));
        this.play(true, Math.min(last, middle + story.after), 2.5);
      };
      this.timeBox.querySelector(".stories").append(button);
    });
  }

  showWeek(week) {
    this.week = week;
    this.slider.value = week;
    const day = new Date(`${this.history.weeks[week]}T00:00:00`), average = this.history.average[week];
    const month = day.getMonth() + 1, season = month >= 4 && month <= 9 ? "Yala season" : "Maha season";
    const text = day.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
    this.timeBox.querySelector(".when strong").textContent =
      day.toLocaleDateString("en-GB", { month: "long", year: "numeric" });
    this.timeBox.querySelector(".when span").textContent =
      average === null ? "No readings in the data for this time" : `Week of ${text}, ${season}, average ${average}% full`;
    this.slider.setAttribute("aria-valuetext", text);
    this.showLevels();
    if (this.hovered) this.fillCard(this.hovered.info);
  }

  play(on, stopAt = this.history.weeks.length - 1, speed = 8) {
    if (on && this.week >= stopAt) this.showWeek(0);  // at the end: start again
    this.playing = on ? { stopAt, speed, clock: 0 } : null;
    this.playButton.textContent = on ? "\u23F8" : "\u25B6";
    this.playButton.setAttribute("aria-label", on ? "Pause" : "Play");
  }

  stepTime(passed) {
    const p = this.playing;
    p.clock += passed * p.speed;                      // speed = weeks in one second
    const steps = Math.floor(p.clock);
    if (!steps) return;
    p.clock -= steps;
    let week = Math.min(p.stopAt, this.week + steps);
    while (week < p.stopAt && this.history.average[week] === null) week++;   // jump over the gap in 2021
    this.showWeek(week);
    if (week >= p.stopAt) this.play(false);
  }

  /* ---------- Mouse, touch and buttons ---------- */

  addEvents(root) {
    const ray = new THREE.Raycaster(), mouse = new THREE.Vector2();
    const find = (event) => {
      const area = this.canvas.getBoundingClientRect();
      mouse.set(((event.clientX - area.left) / area.width) * 2 - 1, 1 - ((event.clientY - area.top) / area.height) * 2);
      ray.setFromCamera(mouse, this.camera);
      const shown = this.tanks.filter((t) => t.group.visible).map((t) => t.target);
      return ray.intersectObjects(shown)[0]?.object.userData.tank ?? null;
    };
    let start = null;
    this.canvas.addEventListener("pointermove", (event) => {
      if (event.buttons) return this.hover(null);     // turning the map, not pointing
      this.hover(find(event));
    });
    this.canvas.addEventListener("pointerdown", (event) => {
      start = [event.clientX, event.clientY];
      this.controls.enableZoom = true;                // the wheel zooms only after a click on the map
      this.flight = null;
      this.spin(false);
    });
    this.canvas.addEventListener("pointerup", (event) => {
      if (!start || Math.hypot(event.clientX - start[0], event.clientY - start[1]) > 6) return;
      const tank = find(event);
      this.hover(tank);
      if (tank) this.pick(tank);
    });
    this.box.addEventListener("pointerleave", () => { this.hover(null); this.controls.enableZoom = false; });

    root.querySelectorAll("[data-mode]").forEach((button) => {
      button.onclick = () => {
        this.mode = button.dataset.mode;
        root.querySelectorAll("[data-mode]").forEach((b) => b.setAttribute("aria-pressed", String(b === button)));
        const past = this.mode === "past";
        this.timeBox.hidden = !past;
        this.box.classList.toggle("past", past);
        this.resize();
        if (past) this.showWeek(this.week);
        else this.play(false);
        this.showLevels();
        if (this.hovered) this.fillCard(this.hovered.info);
      };
    });
    this.playButton.onclick = () => this.play(!this.playing);
    this.slider.oninput = () => { this.play(false); this.showWeek(Number(this.slider.value)); };
    this.spinButton = root.querySelector('[data-do="spin"]');
    const actions = { in: () => this.zoom(0.7), out: () => this.zoom(1.4), home: () => this.goHome(),
      spin: () => this.spin(!this.controls.autoRotate) };
    root.querySelectorAll("[data-do]").forEach((button) => { button.onclick = actions[button.dataset.do]; });
  }

  hover(tank) {
    if (tank === this.hovered) return;
    this.wake();
    this.hovered = tank;
    this.canvas.classList.toggle("over", Boolean(tank));
    this.card.hidden = !tank;
    if (tank) this.fillCard(tank.info);
  }

  fillCard(info) {
    const row = (name, value) => {
      const line = element("div", "row"), bar = element("div", "bar"), fill = element("i");
      fill.style.width = `${Math.min(100, value)}%`;
      fill.style.background = this.levelOf(value).color;
      bar.append(fill);
      line.append(element("span", "", name), bar, element("b", "", `${Math.round(value)}%`));
      return line;
    };
    if (this.mode === "past") {
      const value = this.history.levels[info.name]?.[this.week] ?? null;
      return this.card.replaceChildren(
        element("h4", "", info.name),
        element("p", "area", `${info.area} area`),
        value === null ? element("p", "small", "No reading in this week") : row("That week", value),
        row("Now", info.now),
        element("p", "small", "Real readings, not predictions"));
    }
    const level = this.levelOf(info.next), result = element("div", "result"), dot = element("span", "dot");
    dot.style.background = level.color;
    result.append(dot, element("span", "", `Expected: ${level.name}`));
    this.card.replaceChildren(
      element("h4", "", info.name),
      element("p", "area", info.note || `${info.area} area, reading of ${info.date}`),
      row("Today", info.now), row("In 28 days", info.next), result,
      element("p", "small", `Usual range ${Math.round(info.from)}% to ${Math.round(info.to)}%`));
  }

  pick(tank) {
    if (tank === this.selected) return this.flyTo(tank);
    this.selected = tank;
    this.wake(4);
    this.pickedLabel.node.textContent = tank.info.name;
    this.flyTo(tank);
    this.send("picked", tank.info.name);              // tells Python which reservoir was clicked
  }

  /* ---------- Camera ---------- */

  fly(target, position, jump = false) {
    this.wake();
    if (jump || this.calm) {
      this.controls.target.copy(target);
      this.camera.position.copy(position);
      this.flight = null;
      return;
    }
    this.flight = { t: 0, fromTarget: this.controls.target.clone(), fromPosition: this.camera.position.clone(),
      target, position };
  }

  flyTo(tank) {
    this.spin(false);
    const target = tank.group.position.clone();
    const direction = this.camera.position.clone().sub(this.controls.target);
    direction.y = 0;                                  // come down and look from the side, to see the water level
    direction.setLength(13).y = 7;
    this.fly(target, target.clone().add(direction));
  }

  goHome(jump = false) {
    const phone = this.box.clientWidth < 640, far = phone ? 1.35 : 1;
    this.fly(new THREE.Vector3(0, 0, phone ? -0.8 : 1.6), new THREE.Vector3(0, 41 * far, 34 * far), jump);
  }

  zoom(factor) {
    const arm = this.camera.position.clone().sub(this.controls.target);
    arm.setLength(Math.min(85, Math.max(5, arm.length() * factor)));
    this.fly(this.controls.target.clone(), this.controls.target.clone().add(arm));
  }

  spin(on) {
    this.controls.autoRotate = on;
    this.spinButton.setAttribute("aria-pressed", String(on));
  }

  /* ---------- Drawing, many times every second ---------- */

  resize() {
    // The timeline needs its own space, so the island is drawn above it
    const width = this.box.clientWidth, height = this.box.clientHeight - this.timeBox.offsetHeight;
    if (!width || height <= 0) return;
    this.viewHeight = height;
    this.canvas.style.height = `${height}px`;
    this.renderer.setSize(width, height, false);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.wake();
  }

  toScreen(spot) {
    const p = spot.clone().project(this.camera);
    return [((p.x + 1) / 2) * this.box.clientWidth, ((1 - p.y) / 2) * this.viewHeight, p.z < 1];
  }

  draw(time) {
    const passed = Math.min(0.5, (time - this.lastTime) / 1000);
    this.lastTime = time;
    this.speed.frame(time, this.drew);
    this.drew = false;
    if (!this.visible) return;                        // save battery when the map is off screen

    if (this.flight) {
      const f = this.flight;
      f.t = Math.min(1, f.t + passed / 1.1);
      const ease = 1 - (1 - f.t) ** 3;
      this.controls.target.lerpVectors(f.fromTarget, f.target, ease);
      this.camera.position.lerpVectors(f.fromPosition, f.position, ease);
      if (f.t === 1) this.flight = null;
    }
    if (this.controls.update() || this.flight || this.playing) this.wake();
    if (this.playing) this.stepTime(passed);
    if (performance.now() > this.awakeUntil) {        // nothing moves: keep the last picture
      if (this.speed.sharpen(true)) this.renderer.render(this.scene, this.camera);
      return;
    }
    this.speed.sharpen(false);
    this.drew = true;

    const speed = this.calm ? 1 : 1 - Math.exp(-passed * 4);
    this.tanks.forEach((tank) => {
      const goal = Math.max(0.02, Math.min(1, this.percent(tank) / 100));
      tank.fill += (goal - tank.fill) * speed;
      if (Math.abs(goal - tank.fill) > 0.002) this.wake();
      const height = TANK_HEIGHT * 0.97 * tank.fill;
      tank.water.scale.y = height;
      tank.water.position.y = height / 2 + 0.02;
      // Tanks get smaller when you come closer, so neighbours separate
      const distance = this.camera.position.distanceTo(tank.group.position);
      const size = Math.min(1, Math.max(0.2, 0.18 + distance / 70)) * (tank === this.hovered ? 1.25 : 1);
      tank.group.scale.setScalar(size);
      tank.glass.material.opacity = tank === this.hovered || tank === this.selected ? 0.5 : 0.26;
    });

    this.ring.visible = Boolean(this.selected?.group.visible);
    if (this.ring.visible) {
      const pulse = this.calm ? 0 : (Math.sin(time / 350) + 1) / 2;
      this.ring.position.copy(this.selected.group.position);
      this.ring.position.y += 0.06;
      this.ring.scale.setScalar(this.selected.group.scale.x * this.selected.radius * (1.1 + pulse * 0.35));
      this.ring.material.opacity = 0.9 - pulse * 0.5;
      this.pickedLabel.spot.copy(this.selected.group.position);
      this.pickedLabel.spot.y += TANK_HEIGHT * this.selected.group.scale.x * 1.25;
    }

    this.renderer.render(this.scene, this.camera);

    this.labels.forEach(({ node, spot }) => {
      const [x, y, inFront] = this.toScreen(spot);
      node.hidden = !inFront || (node === this.pickedLabel.node && !this.ring.visible);
      node.style.transform = `translate(${x}px, ${y}px) translate(-50%, -100%)`;
    });
    if (this.hovered) {
      const top = this.hovered.group.position.clone();
      top.y += TANK_HEIGHT * this.hovered.group.scale.x;
      const [x, y] = this.toScreen(top), { offsetWidth: w, offsetHeight: h } = this.card;
      const left = x + 22 + w > this.box.clientWidth ? x - w - 22 : x + 22;
      const down = Math.min(this.viewHeight - h - 10, Math.max(10, y - h / 2));
      this.card.style.transform = `translate(${Math.max(8, left)}px, ${down}px)`;
    }
  }

  remove() {
    this.renderer.setAnimationLoop(null);
    this.watcher.disconnect();
    this.sizer.disconnect();
    this.controls.dispose();
    this.renderer.dispose();
  }
}

/* Streamlit calls this when the map opens, and again after every change in the app. */
export default function (component) {
  const { data, parentElement, setTriggerValue } = component;
  clearTimeout(parentElement.closing);
  if (!parentElement.map) {
    try {
      parentElement.map = new ReservoirMap(parentElement);
    } catch (error) {
      console.error(error);
      parentElement.querySelector(".problem").hidden = false;
      return;
    }
  }
  parentElement.map.send = setTriggerValue;
  parentElement.map.setData(data);
  return () => {
    // Wait a moment: after a normal update the same map is used again
    parentElement.closing = setTimeout(() => { parentElement.map?.remove(); parentElement.map = null; }, 500);
  };
}
