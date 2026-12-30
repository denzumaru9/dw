// Orb neuron 3D untuk halaman /chat (canvas 2D, tanpa library).
// Disisipkan inline ke halaman agar tetap lolos CSP nonce.
export const ORB_SCRIPT = String.raw`
/*
 * Orb neuron 3D (canvas 2D, tanpa library).
 *
 *   const orb = createNeuronOrb(canvas);
 *   orb.setState("idle" | "listening" | "thinking" | "speaking" | "error");
 *   orb.setLevel(0..1);   // opsional: volume suara asli
 */
(function () {
  "use strict";

  const STATES = {
    idle:      { spin: 0.14, radius: 1.0,  wobble: 0.03,  firing: 8,   glow: 0.85, ripple: 0,   fold: 0 },
    listening: { spin: 0.2,  radius: 1.07, wobble: 0.06,  firing: 18,  glow: 1.0,  ripple: 1,   fold: 0 },
    thinking:  { spin: 0.85, radius: 0.9,  wobble: 0.045, firing: 110, glow: 1.05, ripple: 0,   fold: 1 },
    speaking:  { spin: 0.3,  radius: 1.03, wobble: 0.075, firing: 48,  glow: 1.2,  ripple: 0.5, fold: 0 },
    error:     { spin: 0.04, radius: 0.94, wobble: 0.015, firing: 3,   glow: 0.65, ripple: 0,   fold: 0 },
  };
  const RED = [255, 23, 68];
  const AMBER = [255, 150, 30];

  const rgba = (c, a) => "rgba(" + c[0] + "," + c[1] + "," + c[2] + "," + a + ")";

  function sprite(color, hot) {
    const c = document.createElement("canvas");
    c.width = c.height = 64;
    const g = c.getContext("2d");
    const grd = g.createRadialGradient(32, 32, 0, 32, 32, 32);
    grd.addColorStop(0, hot);
    grd.addColorStop(0.16, rgba(color, 0.95));
    grd.addColorStop(0.45, rgba(color, 0.2));
    grd.addColorStop(1, rgba(color, 0));
    g.fillStyle = grd;
    g.fillRect(0, 0, 64, 64);
    return c;
  }

  function buildNetwork(count) {
    const nodes = [];
    const golden = Math.PI * (3 - Math.sqrt(5));
    for (let i = 0; i < count; i++) {
      const y = 1 - (i / (count - 1)) * 2;
      const ring = Math.sqrt(1 - y * y);
      const theta = golden * i;
      const inner = i % 4 === 0;
      const d = inner ? 0.3 + Math.random() * 0.45 : 0.93 + Math.random() * 0.14;
      nodes.push({
        x: Math.cos(theta) * ring * d,
        y: y * d,
        z: Math.sin(theta) * ring * d,
        phase: Math.random() * Math.PI * 2,
        size: Math.random() < 0.07 ? 2.1 : 0.7 + Math.random() * 0.7,
        sx: 0, sy: 0, depth: 0,
      });
    }

    const edges = [];
    const links = nodes.map(() => []);
    const seen = new Set();
    const connect = (i, j) => {
      const key = i < j ? i * count + j : j * count + i;
      if (i === j || seen.has(key)) return;
      seen.add(key);
      links[i].push(edges.length);
      links[j].push(edges.length);
      edges.push([i, j]);
    };
    nodes.forEach((a, i) => {
      nodes
        .map((b, j) => [j, (a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2])
        .filter(([j]) => j !== i)
        .sort((p, q) => p[1] - q[1])
        .slice(0, 3)
        .forEach(([j]) => connect(i, j));
    });
    // Serat panjang dari inti ke permukaan
    for (let k = 0; k < count / 9; k++) {
      connect((Math.floor(Math.random() * (count / 4)) * 4) % count, Math.floor(Math.random() * count));
    }
    return { nodes, edges, links };
  }

  window.createNeuronOrb = function (canvas) {
    const ctx = canvas.getContext("2d");
    const small = Math.min(window.innerWidth, window.innerHeight) < 600;
    const { nodes, edges, links } = buildNetwork(small ? 260 : 440);
    const dust = Array.from({ length: small ? 450 : 1000 }, () => ({
      r: 1.02 + Math.random() ** 2 * 0.48,
      theta: Math.random() * Math.PI * 2,
      phi: Math.acos(2 * Math.random() - 1),
      speed: 0.3 + Math.random() * 0.9,
      size: Math.random() < 0.08 ? 2 : 1,
    }));
    const sprites = {
      red: sprite(RED, "rgba(255,190,200,1)"),
      hot: sprite(RED, "rgba(255,255,255,1)"),
      amber: sprite(AMBER, "rgba(255,230,190,1)"),
    };
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    let state = "idle";
    const cur = { ...STATES.idle };
    let t = 0;
    let yaw = 0;
    let level = 0;
    let external = 0;
    let spawn = 0;
    let dpr = 1;
    let last = performance.now();
    const signals = [];

    function resize() {
      const rect = canvas.getBoundingClientRect();
      dpr = Math.min(2, window.devicePixelRatio || 1);
      canvas.width = Math.max(1, Math.round(rect.width * dpr));
      canvas.height = Math.max(1, Math.round(rect.height * dpr));
    }
    if (window.ResizeObserver) new ResizeObserver(resize).observe(canvas);
    else window.addEventListener("resize", resize);
    resize();

    function update(dt) {
      t += dt;
      const target = STATES[state];
      const k = 1 - Math.exp(-dt * 3.2);
      for (const key in target) cur[key] += (target[key] - cur[key]) * k;
      yaw += cur.spin * dt * (reduced ? 0.3 : 1);

      let synth = 0;
      if (state === "speaking") {
        synth = Math.abs(Math.sin(t * 7.3)) * 0.55 * (0.6 + 0.4 * Math.sin(t * 2.1)) + Math.abs(Math.sin(t * 19)) * 0.2;
      } else if (state === "listening") {
        synth = 0.16 + 0.18 * Math.abs(Math.sin(t * 3.1));
      }
      external *= Math.exp(-dt * 4);
      level += (Math.max(synth, external) - level) * Math.min(1, dt * 14);

      // Sinyal yang merambat antar neuron
      spawn += cur.firing * dt;
      while (spawn >= 1) {
        spawn -= 1;
        if (signals.length < 170) {
          signals.push({ e: Math.floor(Math.random() * edges.length), rev: Math.random() < 0.5, p: 0, v: 1.6 + Math.random() * 2.6 });
        }
      }
      for (let i = signals.length - 1; i >= 0; i--) {
        const s = signals[i];
        s.p += s.v * dt;
        if (s.p < 1) continue;
        const end = edges[s.e][s.rev ? 0 : 1];
        if (Math.random() < 0.55) {
          const next = links[end][Math.floor(Math.random() * links[end].length)];
          s.e = next;
          s.rev = edges[next][1] === end;
          s.p = 0;
        } else {
          signals.splice(i, 1);
        }
      }
    }

    function draw() {
      const w = canvas.width;
      const h = canvas.height;
      const color = state === "error" ? AMBER : RED;
      const cx = w / 2;
      const cy = h / 2;
      const R = Math.min(w, h) * 0.31 * cur.radius * (1 + level * 0.05);
      const unit = R / 200;

      ctx.globalCompositeOperation = "source-over";
      ctx.globalAlpha = 1;
      ctx.clearRect(0, 0, w, h);
      ctx.globalCompositeOperation = "lighter";

      const core = ctx.createRadialGradient(cx, cy, 0, cx, cy, R * 1.45);
      core.addColorStop(0, rgba(color, Math.min(0.6, 0.3 * cur.glow + level * 0.28)));
      core.addColorStop(0.4, rgba(color, 0.11 * cur.glow));
      core.addColorStop(1, rgba(color, 0));
      ctx.fillStyle = core;
      ctx.fillRect(0, 0, w, h);

      const pitch = Math.sin(t * 0.13) * 0.35 + 0.15;
      const cp = Math.cos(pitch);
      const sp = Math.sin(pitch);
      const project = (x, y, z) => {
        const y2 = y * cp - z * sp;
        const z2 = y * sp + z * cp;
        const persp = 3.2 / (3.2 - z2);
        return [cx + x * R * persp, cy + y2 * R * persp, Math.max(0, Math.min(1, (z2 + 1.2) / 2.4))];
      };

      for (const n of nodes) {
        const d =
          1 +
          cur.wobble * Math.sin(t * 1.7 + n.phase) +
          level * 0.16 * Math.sin(n.phase * 3 + t * 6) +
          cur.fold * 0.16 * Math.sin(3.2 * n.x + t * 2.2) * Math.sin(3.2 * n.y - t * 1.6);
        const twist = yaw + cur.fold * 0.8 * Math.sin(n.y * 2.6 + t * 1.5);
        const c = Math.cos(twist);
        const s = Math.sin(twist);
        [n.sx, n.sy, n.depth] = project((n.x * c - n.z * s) * d, n.y * d, (n.x * s + n.z * c) * d);
      }

      // Serat (sinapsis), dikelompokkan menurut kedalaman
      for (let band = 0; band < 4; band++) {
        ctx.beginPath();
        for (const [i, j] of edges) {
          const a = nodes[i];
          const b = nodes[j];
          if (Math.min(3, Math.floor((a.depth + b.depth) * 2)) !== band) continue;
          ctx.moveTo(a.sx, a.sy);
          ctx.lineTo(b.sx, b.sy);
        }
        ctx.strokeStyle = rgba(color, Math.min(1, (0.08 + band * 0.11) * cur.glow));
        ctx.lineWidth = (0.6 + band * 0.22) * dpr;
        ctx.stroke();
      }

      // Neuron
      const dotSprite = state === "error" ? sprites.amber : sprites.red;
      for (const n of nodes) {
        const size = n.size * (6 + n.depth * 11) * unit * (1 + level * 0.3);
        ctx.globalAlpha = Math.min(1, (0.2 + 0.8 * n.depth) * cur.glow);
        ctx.drawImage(dotSprite, n.sx - size / 2, n.sy - size / 2, size, size);
      }

      // Sinyal
      ctx.globalAlpha = 1;
      ctx.beginPath();
      for (const s of signals) {
        const [i, j] = edges[s.e];
        const a = nodes[s.rev ? j : i];
        const b = nodes[s.rev ? i : j];
        const tail = Math.max(0, s.p - 0.45);
        ctx.moveTo(a.sx + (b.sx - a.sx) * tail, a.sy + (b.sy - a.sy) * tail);
        ctx.lineTo(a.sx + (b.sx - a.sx) * s.p, a.sy + (b.sy - a.sy) * s.p);
      }
      ctx.strokeStyle = state === "error" ? "rgba(255,210,150,0.8)" : "rgba(255,150,165,0.85)";
      ctx.lineWidth = 1.5 * dpr;
      ctx.stroke();
      for (const s of signals) {
        const [i, j] = edges[s.e];
        const a = nodes[s.rev ? j : i];
        const b = nodes[s.rev ? i : j];
        const size = 17 * unit;
        ctx.drawImage(sprites.hot, a.sx + (b.sx - a.sx) * s.p - size / 2, a.sy + (b.sy - a.sy) * s.p - size / 2, size, size);
      }

      // Debu partikel di sekeliling orb
      ctx.fillStyle = rgba(color, 1);
      for (const p of dust) {
        const theta = p.theta + yaw * p.speed + t * 0.03;
        const ring = Math.sin(p.phi) * p.r;
        const [x, y, depth] = project(Math.cos(theta) * ring, Math.cos(p.phi) * p.r, Math.sin(theta) * ring);
        ctx.globalAlpha = 0.15 + depth * 0.6;
        ctx.fillRect(x, y, p.size * dpr, p.size * dpr);
      }

      // Gelombang saat mendengar / menjawab
      ctx.globalAlpha = 1;
      if (cur.ripple > 0.05 && !reduced) {
        for (let i = 0; i < 3; i++) {
          const p = (t * 0.55 + i / 3) % 1;
          ctx.beginPath();
          ctx.arc(cx, cy, R * (1.05 + p * 0.5), 0, Math.PI * 2);
          ctx.strokeStyle = rgba(color, (1 - p) * 0.4 * cur.ripple);
          ctx.lineWidth = 1.4 * dpr;
          ctx.stroke();
        }
      }
    }

    function frame(now) {
      const dt = Math.min(0.05, Math.max(0, (now - last) / 1000));
      last = now;
      update(dt);
      draw();
      requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);

    return {
      setState(next) {
        state = STATES[next] ? next : "idle";
      },
      setLevel(value) {
        external = Math.max(0, Math.min(1, Number(value) || 0));
      },
    };
  };
})();
`;
