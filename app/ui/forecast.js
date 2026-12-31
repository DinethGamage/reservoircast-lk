/*
  The forecast tiles, and a small 3D reservoir that is cut open so you can see the water.
  It uses the three.js library that the map already loaded.

  Scene units: the reservoir is DEEP units high when it is 100% full.
*/
const DEEP = 3, EDGE = 3, TOP = DEEP + 0.25;

class Wewa {
  constructor(THREE, root) {
    this.T = THREE;
    this.box = root.querySelector(".wewa");
    this.canvas = this.box.querySelector("canvas");
    this.marks = this.box.querySelector(".marks");
    this.marks.replaceChildren();
    this.renderer = new THREE.WebGLRenderer({ canvas: this.canvas, antialias: true, alpha: true });
    this.speed = new SpeedGuard(this.renderer, () => this.resize(), 0.75);
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFShadowMap;
    this.renderer.shadowMap.autoUpdate = false;       // shadows are calculated again only when something big moves
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(30, 1, 0.1, 100);
    this.level = 0;
    this.turn = 0;
    this.turnGoal = 0;
    this.labels = [];

    this.scene.add(new THREE.HemisphereLight("#e2f4ff", "#2b4a45", 1.9));
    const sun = new THREE.DirectionalLight("#fff0d2", 2.7);
    sun.position.set(6, 10, 7);
    sun.castShadow = true;
    sun.shadow.mapSize.set(1024, 1024);
    Object.assign(sun.shadow.camera, { left: -7, right: 7, top: 7, bottom: -7, near: 1, far: 30 });
    this.scene.add(sun);
    this.model = new THREE.Group();
    this.scene.add(this.model);
    this.addGround();
    this.addWater();
    this.addLines();
    this.addRain();

    // The model turns a little when the mouse moves over it
    this.box.addEventListener("pointermove", (event) => {
      const area = this.box.getBoundingClientRect();
      this.turnGoal = ((event.clientX - area.left) / area.width - 0.5) * 0.7;
    });
    this.box.addEventListener("pointerleave", () => { this.turnGoal = 0; });

    this.visible = true;
    this.watcher = new IntersectionObserver(([entry]) => { this.visible = entry.isIntersecting; });
    this.watcher.observe(this.box);
    this.sizer = new ResizeObserver(() => this.resize());
    this.sizer.observe(this.box);
    this.resize();
    this.lastTime = performance.now();
    this.renderer.setAnimationLoop((time) => this.draw(time));
  }

  mesh(shape, color, x = 0, y = 0, z = 0, parent = this.model) {
    const thing = new this.T.Mesh(shape, new this.T.MeshStandardMaterial({ color, roughness: 0.95, flatShading: true }));
    thing.position.set(x, y, z);
    thing.castShadow = thing.receiveShadow = true;
    parent.add(thing);
    return thing;
  }

  /* ---------- The earth wall (bund), stones, trees and the sluice tower ---------- */

  addGround() {
    const T = this.T, size = EDGE + 3.9, middle = (EDGE - 3.9) / 2;
    this.mesh(new T.BoxGeometry(size, 0.7, size), "#6d4630", middle, -0.35, middle);

    // One wall shape, used on the left side and on the back side
    const wall = new T.Shape();
    [[-3.9, 0], [-1.6, 0], [-2.7, TOP], [-3.9, TOP]].forEach(([x, y], i) => (i ? wall.lineTo(x, y) : wall.moveTo(x, y)));
    const shape = new T.ExtrudeGeometry(wall, { depth: size, bevelEnabled: false });
    this.mesh(shape, "#94603f", 0, 0, -3.9);
    const back = this.mesh(shape, "#94603f", EDGE, 0, 0);
    back.rotation.y = -Math.PI / 2;
    this.mesh(new T.BoxGeometry(1.32, 0.16, size), "#6d9a4a", -3.26, TOP + 0.06, middle);
    this.mesh(new T.BoxGeometry(size, 0.17, 1.32), "#6d9a4a", middle, TOP + 0.06, -3.26);

    // Stones on the slope protect the bund from waves
    const stones = new T.InstancedMesh(new T.IcosahedronGeometry(0.2, 0),
      new T.MeshStandardMaterial({ color: "#a9a398", roughness: 1, flatShading: true }), 190);
    const place = new T.Object3D();
    let seed = 7;
    const random = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };   // the same stones every time
    for (let i = 0; i < 190; i++) {
      const y = 0.9 + random() * 2.1, along = -2.2 + random() * 5.1, slope = -1.6 - (1.1 * y) / TOP + 0.02;
      place.position.set(i % 2 ? slope : along, y, i % 2 ? along : slope);
      place.rotation.set(random() * 6, random() * 6, random() * 6);
      place.scale.setScalar(0.55 + random() * 0.75);
      place.updateMatrix();
      stones.setMatrixAt(i, place.matrix);
    }
    stones.castShadow = stones.receiveShadow = true;
    this.model.add(stones);

    // Trees along the top of the bund
    [[-3.3, 1.9, 1], [-3.35, -0.2, 0.8], [-3.2, -3.2, 1.25], [-1.3, -3.35, 0.85], [0.9, -3.25, 1.1], [2.4, -3.4, 0.75]].forEach(([x, z, big]) => {
      const tree = new T.Group();
      tree.position.set(x, TOP + 0.1, z);
      tree.scale.setScalar(big);
      this.mesh(new T.CylinderGeometry(0.07, 0.11, 0.7, 6), "#5b402c", 0, 0.35, 0, tree);
      this.mesh(new T.IcosahedronGeometry(0.52, 1), "#3f7a43", 0, 1, 0, tree).scale.y = 0.85;
      this.mesh(new T.IcosahedronGeometry(0.36, 1), "#548f4a", 0.28, 0.82, 0.2, tree);
      this.model.add(tree);
    });

    // The sluice tower, where water leaves for the rice fields
    this.mesh(new T.BoxGeometry(0.8, TOP + 0.35, 0.8), "#c9c0ae", -1.75, (TOP + 0.35) / 2, 0.9);
    this.mesh(new T.BoxGeometry(1, 0.14, 1), "#e2dac8", -1.75, TOP + 0.4, 0.9);
    this.mesh(new T.BoxGeometry(1, 0.12, 0.42), "#c9c0ae", -2.5, TOP + 0.15, 0.9);
  }

  /* ---------- Water ---------- */

  addWater() {
    const T = this.T, parts = 30;
    const make = (color, opacity) => new T.MeshStandardMaterial({ color, transparent: true, opacity, roughness: 0.18,
      metalness: 0.1, side: T.DoubleSide });
    this.water = new T.Group();
    this.model.add(this.water);

    const top = new T.PlaneGeometry(EDGE * 2 - 0.04, EDGE * 2 - 0.04, parts, parts);
    top.rotateX(-Math.PI / 2);
    this.surface = new T.Mesh(top, make("#49c0e2", 0.84));
    this.surface.receiveShadow = true;
    this.water.add(this.surface);

    // Two open sides, light at the top and dark at the bottom
    this.sides = [0, 1].map((side) => {
      const points = [], colors = [], corners = [], light = new T.Color("#5fcbe8"), dark = new T.Color("#0c4b66");
      for (let i = 0; i <= parts; i++) {
        const along = -EDGE + 0.02 + (i / parts) * (EDGE * 2 - 0.04), out = EDGE - 0.02;
        [0, 1].forEach((up) => {
          points.push(...(side ? [out, up, along] : [along, up, out]));
          colors.push(...(up ? light : dark).toArray());
        });
        if (i) corners.push(i * 2 - 2, i * 2, i * 2 - 1, i * 2 - 1, i * 2, i * 2 + 1);
      }
      const shape = new T.BufferGeometry();
      shape.setAttribute("position", new T.BufferAttribute(new Float32Array(points), 3));
      shape.setAttribute("color", new T.BufferAttribute(new Float32Array(colors), 3));
      shape.setIndex(corners);
      const sheet = new T.Mesh(shape, new T.MeshBasicMaterial({ vertexColors: true, transparent: true, opacity: 0.8, side: T.DoubleSide }));
      this.water.add(sheet);
      return sheet;
    });

    // Lotus leaves and flowers float on the water
    this.lotus = [[1.7, 1.9, 1], [2.3, 1.2, 0.7], [0.9, 2.4, 0.75], [0.6, -0.9, 0.85]].map(([x, z, big], i) => {
      const plant = new T.Group();
      plant.position.set(x, 0, z);
      plant.scale.setScalar(big);
      this.mesh(new T.CylinderGeometry(0.4, 0.36, 0.05, 11), "#4f9a52", 0, 0.03, 0, plant);
      if (i !== 1) for (let p = 0; p < 7; p++) {
        const petal = this.mesh(new T.ConeGeometry(0.09, 0.36, 5), "#ee86b0", Math.cos(p * 0.9) * 0.12, 0.2, Math.sin(p * 0.9) * 0.12, plant);
        petal.rotation.set(Math.sin(p * 0.9) * 0.6, 0, -Math.cos(p * 0.9) * 0.6);
      }
      this.model.add(plant);
      return plant;
    });
  }

  waveAt(x, z, time) {
    if (CALM) return 0;
    return 0.045 * Math.sin(x * 1.7 + time * 1.5) + 0.035 * Math.sin(z * 2.3 - time * 1.2) + 0.02 * Math.sin((x + z) * 3.1 + time * 2.1);
  }

  moveWater(time) {
    const y = Math.max(0.03, Math.min(1, this.level / 100) * DEEP);
    const top = this.surface.geometry.attributes.position;
    for (let i = 0; i < top.count; i++) top.setY(i, Math.max(0.02, y + this.waveAt(top.getX(i), top.getZ(i), time)));
    top.needsUpdate = true;
    this.surface.geometry.computeVertexNormals();
    this.sides.forEach((side) => {
      const points = side.geometry.attributes.position;
      for (let i = 1; i < points.count; i += 2) points.setY(i, Math.max(0.02, y + this.waveAt(points.getX(i), points.getZ(i), time)));
      points.needsUpdate = true;
    });
    this.lotus.forEach((plant) => { plant.position.y = y + this.waveAt(plant.position.x, plant.position.z, time); });
    this.nowLabel.spot.set(-1.3, y, EDGE);
  }

  /* ---------- Lines for 30%, 60%, full, and the prediction ---------- */

  corner(percent) {
    // A path around the two open sides at this height
    const y = (Math.min(100, percent) / 100) * DEEP, slope = -1.6 - (1.1 * y) / TOP, out = EDGE + 0.02;
    return [[slope, y, out], [out, y, out], [out, y, slope]];
  }

  addLabel(className, text = "") {
    const node = document.createElement("span");
    node.className = `mark ${className}`;
    node.textContent = text;
    this.marks.append(node);
    const label = { node, spot: new this.T.Vector3() };
    this.labels.push(label);
    return label;
  }

  addLines() {
    const T = this.T;
    [[30, "30%"], [60, "60%"], [100, "Full"]].forEach(([percent, text]) => {
      const path = this.corner(percent).map((p) => new T.Vector3(...p));
      this.model.add(new T.Line(new T.BufferGeometry().setFromPoints(path),
        new T.LineBasicMaterial({ color: "#ffffff", transparent: true, opacity: percent === 100 ? 0.95 : 0.5 })));
      this.addLabel("side", text).spot.copy(path[2]).add(new T.Vector3(0.1, 0, -0.2));
    });
    this.nowLabel = this.addLabel("level");
    this.nextLabel = this.addLabel("next");

    const pink = new T.MeshBasicMaterial({ color: "#f07fae" });
    this.nextBars = [0, 1].map(() => new T.Mesh(new T.BoxGeometry(1, 0.075, 0.075), pink));
    const band = new T.MeshBasicMaterial({ color: "#f07fae", transparent: true, opacity: 0.3, side: T.DoubleSide, depthWrite: false });
    this.bands = [0, 1].map(() => new T.Mesh(new T.PlaneGeometry(1, 1), band));
    [this.nextBars[1], this.bands[1]].forEach((thing) => { thing.rotation.y = Math.PI / 2; });
    this.model.add(...this.nextBars, ...this.bands);
  }

  placeBar(thing, side, y, high) {
    const start = -1.6 - (1.1 * y) / TOP, long = EDGE - start, out = EDGE + 0.04;
    thing.scale.set(long, high, 1);
    thing.position.set(side ? out : start + long / 2, y, side ? start + long / 2 : out);
  }

  /* ---------- Rain: more drops when the last 30 days were wetter ---------- */

  addRain() {
    const T = this.T;
    this.drops = Array.from({ length: 260 }, () => [Math.random() * 6 - 3, Math.random() * 4.8, Math.random() * 6 - 3]);
    const shape = new T.BufferGeometry();
    shape.setAttribute("position", new T.BufferAttribute(new Float32Array(260 * 6), 3));
    this.rain = new T.LineSegments(shape, new T.LineBasicMaterial({ color: "#d9f1fb", transparent: true, opacity: 0.55 }));
    this.rain.frustumCulled = false;
    this.model.add(this.rain);
  }

  moveRain(passed) {
    const points = this.rain.geometry.attributes.position, floor = Math.min(1, this.level / 100) * DEEP;
    this.drops.forEach((drop, i) => {
      drop[1] -= passed * 7;
      if (drop[1] < floor) drop[1] = 3.6 + Math.random() * 1.2;
      points.setXYZ(i * 2, ...drop);
      points.setXYZ(i * 2 + 1, drop[0], drop[1] + 0.22, drop[2]);
    });
    points.needsUpdate = true;
  }

  /* ---------- Data and drawing ---------- */

  setData(data) {
    this.data = data;
    const y = (Math.min(100, data.predicted) / 100) * DEEP;
    const low = (Math.min(100, data.low) / 100) * DEEP, high = (Math.min(100, data.high) / 100) * DEEP;
    this.nextBars.forEach((bar, side) => this.placeBar(bar, side, y, 1));
    this.bands.forEach((band, side) => this.placeBar(band, side, (low + high) / 2, Math.max(0.01, high - low)));
    this.nextLabel.node.textContent = `Prediction ${Math.round(data.predicted)}%`;
    this.nextLabel.spot.set(EDGE, y, EDGE);
    this.rain.geometry.setDrawRange(0, CALM ? 0 : 2 * Math.min(260, Math.round(data.rain * 0.32)));
    this.showFuture(false);
  }

  showFuture(on) {
    this.future = on;
    this.nowLabel.node.textContent = on ? this.data.future_day : `${this.data.is_newest ? "Now" : "That day"} ${Math.round(this.data.now)}%`;
  }

  resize() {
    const { clientWidth: width, clientHeight: height } = this.box;
    if (!width || !height) return;
    this.renderer.setSize(width, height, false);
    this.renderer.shadowMap.needsUpdate = true;
    this.nextTime = 0;
    this.camera.aspect = width / height;
    // Go further away in a narrow tile, so the whole model fits
    const far = Math.max(1.12, 1.24 / this.camera.aspect);
    this.camera.position.set(10.2 * far, 8.6 * far, 13 * far);
    this.camera.lookAt(-0.35, 1.65, -0.35);
    this.camera.updateProjectionMatrix();
  }

  draw(time) {
    this.speed.frame(time, this.drew);
    this.drew = false;
    if (!this.visible || !this.data) { this.lastTime = time; return; }
    if (time < this.nextTime) return;
    this.nextTime = time + (this.speed.slow ? 60 : 30);   // calm water needs only 30 pictures in a second
    this.drew = true;
    const passed = Math.min(0.5, (time - this.lastTime) / 1000);
    this.lastTime = time;
    const goal = this.future ? this.data.predicted : this.data.now;
    this.level += (goal - this.level) * (CALM ? 1 : 1 - Math.exp(-passed * 2.6));
    this.turn += (this.turnGoal - this.turn) * (CALM ? 1 : 1 - Math.exp(-passed * 5));
    this.model.rotation.y = this.turn;
    if (Math.abs(goal - this.level) > 0.2 || Math.abs(this.turnGoal - this.turn) > 0.004) this.renderer.shadowMap.needsUpdate = true;
    this.moveWater(time / 1000);
    if (!CALM) this.moveRain(passed);
    this.renderer.render(this.scene, this.camera);

    const { clientWidth: width, clientHeight: height } = this.box;
    this.labels.forEach(({ node, spot }) => {
      const p = this.model.localToWorld(spot.clone()).project(this.camera);
      const shift = node === this.nextLabel.node ? "translate(-50%, 45%)" : node === this.nowLabel.node ? "translate(-50%, -150%)" : "translate(6px, -50%)";
      node.style.transform = `translate(${((p.x + 1) / 2) * width}px, ${((1 - p.y) / 2) * height}px) ${shift}`;
    });
  }

  remove() {
    this.renderer.setAnimationLoop(null);
    this.watcher.disconnect();
    this.sizer.disconnect();
    this.renderer.dispose();
  }
}

/* ---------- The number tiles ---------- */

function countTo(node, goal) {
  // Numbers run quickly to their new value
  const from = Number(node.textContent) || 0, start = performance.now();
  clearInterval(node.timer);
  if (CALM || from === goal) { node.textContent = goal; return; }
  node.timer = setInterval(() => {
    const t = Math.min(1, (performance.now() - start) / 600);
    node.textContent = Math.round(from + (goal - from) * (1 - (1 - t) ** 3));
    if (t === 1) clearInterval(node.timer);
  }, 30);
}

function fillTiles(root, d) {
  const put = (where, text) => { root.querySelector(where).textContent = text; };
  const now = Math.round(d.now), next = Math.round(d.predicted), change = next - now, level = LEVELS[d.level];
  put(".wewa h3", d.name);
  put(".wewa .head p", `${d.area} area, ${Math.round(d.rain)} mm of rain in 30 days`);
  put(".future .name", `Prediction for ${d.future_day}`);
  countTo(root.querySelector(".future .count"), next);
  put(".future .foot", change === 0 ? "About the same as today" : `${Math.abs(change)} points ${change > 0 ? "higher" : "lower"} than ${d.is_newest ? "now" : "that day"}`);
  put(".today .name", `Storage on ${d.day}`);
  countTo(root.querySelector(".today .count"), now);
  put(".today .foot", d.changed ? `What-if test. The real value is ${Math.round(d.real_now)}%.` : "Real reading");
  root.querySelector(".levelbox .dot").style.background = level.color;
  put(".levelbox .word span", level.name);
  put(".levelbox .foot", d.advice);

  const at = (percent) => `${(percent / 130) * 100}%`;
  put(".usual strong", `${Math.round(d.low)}% to ${Math.round(d.high)}%`);
  Object.assign(root.querySelector(".range .span").style, { left: at(d.low), width: at(d.high - d.low) });
  root.querySelector(".range .pin").style.left = at(d.predicted);
  put(".usual .foot", `8 of 10 test predictions made in ${d.month} were this close.`);

  root.querySelector(".truth").hidden = d.truth === null;
  if (d.truth !== null) {
    put(".truth .big", `${Math.round(d.truth)}%`);
    put(".truth p", `This is what really happened on ${d.future_day}. The prediction was ${Math.abs(d.truth - d.predicted).toFixed(0)} points away.`);
  }
}

function start(root) {
  [0, 30, 60, 100].forEach((percent) => {
    const tick = document.createElement("span");
    tick.className = "tick";
    tick.style.left = `${(percent / 130) * 100}%`;
    tick.textContent = percent;
    root.querySelector(".range").append(tick);
  });
  addLean(root.querySelector(".board"));
  const button = root.querySelector(".play");
  const show = (on) => {
    root.wewa?.showFuture(on);
    button.setAttribute("aria-pressed", String(on));
    button.textContent = on ? "Go back" : "Go 28 days ahead";
  };
  button.onclick = () => show(button.getAttribute("aria-pressed") !== "true");
  root.reset = () => show(false);
}

function build(root) {
  // The map loads three.js. Wait for it, then build the 3D reservoir.
  const wait = setInterval(() => {
    if (!globalThis.reservoirThree) return;
    clearInterval(wait);
    try {
      root.wewa = new Wewa(globalThis.reservoirThree, root);
      root.wewa.setData(root.last);
    } catch (error) {
      console.error(error);                           // no 3D here: the number tiles still work
      root.querySelector(".play").hidden = true;
    }
  }, 50);
}

export default function ({ data, parentElement: root }) {
  clearTimeout(root.closing);
  root.last = data;
  if (!root.reset) start(root);
  if (!root.building) { root.building = true; build(root); }
  fillTiles(root, data);
  root.wewa?.setData(data);
  root.reset();
  return () => {
    root.closing = setTimeout(() => { root.wewa?.remove(); root.wewa = null; root.building = false; }, 500);
  };
}
