(function () {
  const canvas = document.getElementById("lcd");
  const ctx = canvas.getContext("2d");
  const logEl = document.getElementById("event-log");
  const titleEl = document.getElementById("play-title");
  const descEl = document.getElementById("play-desc");
  const kvGrid = document.getElementById("kv-grid");
  const keyGuide = document.getElementById("key-guide");
  const chip = document.getElementById("manifest-chip");
  const valOut = document.getElementById("validation-output");

  const SPEEDS = [1, 2, 4];
  const THEMES = [
    { name: "绿底液晶", bg: "#b3d17d", fg: "#183416", dim: "#4c6a38" },
    { name: "深空灰", bg: "#171a1f", fg: "#f1f3f5", dim: "#868e96" },
    { name: "琥珀色", bg: "#2b1605", fg: "#ffb84d", dim: "#a06a22" },
  ];

  const state = {
    running: false,
    speedIdx: 0,
    themeIdx: 0,
    volume: 6,
    elapsedMs: 0,
    lastTs: performance.now(),
    title: "像素时钟",
  };

  function log(msg) {
    logEl.textContent = msg;
  }

  function renderLcd() {
    const theme = THEMES[state.themeIdx];
    const totalSec = Math.floor(state.elapsedMs / 1000);
    const mm = String(Math.floor(totalSec / 60) % 100).padStart(2, "0");
    const ss = String(totalSec % 60).padStart(2, "0");

    ctx.fillStyle = theme.bg;
    ctx.fillRect(0, 0, 320, 240);

    ctx.strokeStyle = theme.fg;
    ctx.lineWidth = 3;
    ctx.strokeRect(14, 14, 292, 212);

    ctx.fillStyle = theme.fg;
    ctx.font = 'bold 16px -apple-system, "PingFang SC", sans-serif';
    ctx.fillText(state.title, 28, 44);

    ctx.textAlign = "right";
    ctx.fillText(state.running ? "运行中" : "已暂停", 292, 44);
    ctx.textAlign = "left";

    ctx.font = 'bold 68px ui-monospace, SFMono-Regular, Menlo, monospace';
    ctx.textAlign = "center";
    ctx.fillText(`${mm}:${ss}`, 160, 142);
    ctx.textAlign = "left";

    ctx.fillStyle = theme.dim;
    ctx.font = '12px -apple-system, "PingFang SC", sans-serif';
    ctx.textAlign = "center";
    ctx.fillText(`倍速 ${SPEEDS[state.speedIdx]}x · 主题 ${theme.name} · 音量 ${state.volume}/10`, 160, 182);
    ctx.fillStyle = theme.fg;
    ctx.font = '12px -apple-system, "PingFang SC", sans-serif';
    ctx.fillText("A 开始/暂停 · B 重置 · 方向键 调倍速/配色", 160, 208);
    ctx.textAlign = "left";
  }

  function handleKey(key) {
    if (key === "A") {
      state.running = !state.running;
      log(`按键 A：${state.running ? "开始计时" : "已暂停"}`);
    } else if (key === "B") {
      state.running = false;
      state.elapsedMs = 0;
      log("按键 B：已清零重置");
    } else if (key === "UP") {
      state.speedIdx = Math.min(2, state.speedIdx + 1);
      log(`按键 UP：倍速切至 ${SPEEDS[state.speedIdx]}x`);
    } else if (key === "DOWN") {
      state.speedIdx = Math.max(0, state.speedIdx - 1);
      log(`按键 DOWN：倍速切至 ${SPEEDS[state.speedIdx]}x`);
    } else if (key === "RIGHT") {
      state.themeIdx = (state.themeIdx + 1) % THEMES.length;
      log(`按键 RIGHT：配色切至「${THEMES[state.themeIdx].name}」`);
    } else if (key === "LEFT") {
      state.themeIdx = (state.themeIdx + THEMES.length - 1) % THEMES.length;
      log(`按键 LEFT：配色切至「${THEMES[state.themeIdx].name}」`);
    } else if (key === "VOL_UP") {
      state.volume = Math.min(10, state.volume + 1);
      log(`侧键 1（系统音量）：${state.volume}/10`);
    } else if (key === "VOL_DOWN") {
      state.volume = Math.max(0, state.volume - 1);
      log(`侧键 2（系统音量）：${state.volume}/10`);
    } else if (key === "POWER") {
      log("电源键（GPIO45）：系统保留键，玩法严禁绑定");
    } else if (key === "F1" || key === "F2") {
      log(`辅助键 ${key}：同时长按 F1+F2 1.5s 返回 Launcher`);
    }
    renderLcd();
  }

  function loop(ts) {
    const dt = ts - state.lastTs;
    state.lastTs = ts;
    if (state.running && dt > 0) {
      state.elapsedMs += dt * SPEEDS[state.speedIdx];
    }
    renderLcd();
    requestAnimationFrame(loop);
  }

  document.querySelectorAll("[data-key]").forEach((btn) => {
    btn.addEventListener("click", () => handleKey(btn.dataset.key));
  });

  const KEY_MAP = {
    ArrowUp: "UP", w: "UP", W: "UP",
    ArrowDown: "DOWN", s: "DOWN", S: "DOWN",
    ArrowLeft: "LEFT", a: "LEFT", A: "LEFT",
    ArrowRight: "RIGHT", d: "RIGHT", D: "RIGHT",
    " ": "A", x: "A", X: "A", k: "A", K: "A",
    z: "B", Z: "B", j: "B", J: "B",
    q: "F1", Q: "F1", e: "F2", E: "F2",
    "-": "VOL_DOWN", "=": "VOL_UP",
  };

  window.addEventListener("keydown", (ev) => {
    const mapped = KEY_MAP[ev.key];
    if (!mapped) return;
    ev.preventDefault();
    handleKey(mapped);
  });

  async function loadManifest() {
    try {
      const res = await fetch("/api/manifest", { cache: "no-store" });
      const payload = await res.json();
      const m = payload.manifest || {};
      if (m.title) {
        state.title = m.title;
        titleEl.textContent = m.title;
      }
      descEl.textContent = m.description || "未提供玩法简介";

      const kvItems = [
        ["玩法 ID", m.id || "-"],
        ["版本", m.version || "-"],
        ["兼容机型", Array.isArray(m.board_compat) ? m.board_compat.join(", ") : "-"],
        ["最低 Launcher", m.min_launcher_ver || "-"],
      ];
      kvGrid.replaceChildren();
      kvItems.forEach(([k, v]) => {
        const item = document.createElement("div");
        item.className = "kv-item";
        const label = document.createElement("span");
        label.className = "kv-label";
        label.textContent = k;
        const val = document.createElement("span");
        val.className = "kv-val";
        val.textContent = String(v);
        item.append(label, val);
        kvGrid.appendChild(item);
      });

      const keysObj = m.keys && typeof m.keys === "object" ? m.keys : {};
      keyGuide.replaceChildren();
      Object.entries(keysObj).forEach(([k, v]) => {
        const li = document.createElement("li");
        const strong = document.createElement("strong");
        strong.textContent = String(k);
        li.append(strong, document.createTextNode(`：${String(v)}`));
        keyGuide.appendChild(li);
      });

      if (payload.ok) {
        const hasFw = Boolean(payload.summary && payload.summary.has_firmware_block);
        chip.textContent = hasFw ? "契约通过" : "元信息通过";
        chip.className = "status-chip";
        valOut.className = "val-ok";
        valOut.textContent = hasFw
          ? `校验通过：${m.id} v${m.version} · 已校验 ESP32-S3（0x0009）与 content_format=2。`
          : `元信息校验通过：${m.id} v${m.version}（content_format=2；未附带固件，ESP32-S3 芯片校验将在打包时执行）。`;
      } else {
        chip.textContent = "校验失败";
        chip.className = "status-chip fail";
        valOut.className = "val-fail";
        valOut.textContent = (payload.errors || ["未知错误"]).join("；");
      }
    } catch (_) {
      chip.textContent = "离线静态模式";
      chip.className = "status-chip fail";
      valOut.className = "val-fail";
      valOut.textContent = "未连接本地预览服务，请运行 python3 simulator/serve.py。";
    }
  }

  loadManifest();
  requestAnimationFrame(loop);
})();
