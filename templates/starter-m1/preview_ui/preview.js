(function () {
  const statusEl = document.getElementById("status");
  const titleEl = document.getElementById("title");
  const canvas = document.getElementById("screen");
  const ctx = canvas.getContext("2d");
  const dlg = document.getElementById("build-dlg");
  const cmdBox = document.getElementById("build-cmd-box");

  const KEY_MAP = {
    ArrowUp: "UP", w: "UP", W: "UP",
    ArrowDown: "DOWN", s: "DOWN", S: "DOWN",
    ArrowLeft: "LEFT", a: "LEFT", A: "LEFT",
    ArrowRight: "RIGHT", d: "RIGHT", D: "RIGHT",
    " ": "A", x: "A", X: "A", k: "A", K: "A",
    z: "B", Z: "B", j: "B", J: "B",
    q: "F1", Q: "F1",
    e: "F2", E: "F2",
  };

  function drawLines(lines, color) {
    ctx.fillStyle = "#101614";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = color || "#9be7b5";
    ctx.font = "16px monospace";
    lines.forEach((line, i) => ctx.fillText(String(line), 18, 44 + i * 28));
  }

  async function refreshFrame(pressedKey) {
    const query = pressedKey ? `?pressed=${encodeURIComponent(pressedKey)}` : "";
    try {
      const res = await fetch(`/frame${query}`, { cache: "no-store" });
      if (res.status === 504) {
        statusEl.textContent = "本玩法单帧超时（3s），请检查是否死循环";
        drawLines(["TIMEOUT 504", "Check loop"], "#ff8787");
        return;
      }
      const payload = await res.json();
      if (payload.ok && Array.isArray(payload.lines)) {
        drawLines(payload.lines);
      } else {
        statusEl.textContent = payload.error || "读取画面失败";
      }
    } catch (_) {
      statusEl.textContent = "预览连接已断开，请重启预览服务";
    }
  }

  async function loadMeta() {
    try {
      const res = await fetch("/meta", { cache: "no-store" });
      if (!res.ok) return;
      const meta = await res.json();
      const label = `${meta.play_name} · ${meta.sha8} · 本地源码试玩`;
      document.title = `${meta.play_name} · ${meta.sha8} · AICookie 预览`;
      titleEl.textContent = meta.play_name;
      statusEl.textContent = label;
      cmdBox.textContent = meta.build_cmd;
      await refreshFrame();
    } catch (_) {
      statusEl.textContent = "等待预览服务重连…";
    }
  }

  window.addEventListener("keydown", (ev) => {
    if (ev.isComposing || ev.metaKey || ev.ctrlKey || ev.altKey) return;
    if (dlg.open) return;
    const mapped = KEY_MAP[ev.key];
    if (!mapped) return;
    ev.preventDefault();
    refreshFrame(mapped);
  });

  document.getElementById("build-info-btn").addEventListener("click", () => dlg.showModal());
  document.getElementById("close-dlg").addEventListener("click", () => dlg.close());
  document.getElementById("refresh-btn").addEventListener("click", () => refreshFrame());

  loadMeta();
})();
