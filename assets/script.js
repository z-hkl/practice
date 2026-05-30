const by = (x) => document.getElementById(x);
const workspace = by("workspace");
const loadPanel = by("load-panel");
const bar = by("bar");
const size = by("size");
const count = by("count");
const step = by("step");
const state = by("state");
const urls = by("urls");
const rows = by("rows");
const one = by("one");
let pickedUrl = "";
let allUrls = [];
let allLogs = [];

const fields = ["key", "start", "stop", "ip", "grp"];

const qs = () => {
  const q = new URLSearchParams();
  fields.forEach((k) => {
    const v = by(k).value.trim();
    if (v) q.set(k, v);
  });
  return q.toString();
};

function setLoading(on) {
  workspace.classList.toggle("is-loading", on);
  loadPanel.classList.toggle("active", on);
}

function setProgress(pct, stepText, bytes, rowsCount) {
  bar.style.width = pct + "%";
  step.textContent = stepText;
  size.textContent = formatSize(bytes);
  count.textContent = rowsCount + " записей";
}

function formatSize(n) {
  if (n < 1024) return n + " B";
  if (n < 1024 * 1024) return (n / 1024).toFixed(1) + " KB";
  return (n / (1024 * 1024)).toFixed(1) + " MB";
}

function showError(text) {
  setLoading(false);
  state.textContent = text;
  state.classList.add("bad");
  step.textContent = "ошибка";
}

function clearError() {
  state.classList.remove("bad");
}

async function grab(url) {
  const res = await fetch(url, { credentials: "same-origin" });
  if (res.status === 401) {
    window.location.href = "/login";
    throw new Error("Требуется авторизация");
  }
  const text = await res.text();
  let payload;
  try {
    payload = JSON.parse(text);
  } catch {
    throw new Error("Сервер вернул некорректный JSON");
  }
  if (!res.ok) {
    throw new Error(payload?.error?.message || res.statusText || "Ошибка запроса");
  }
  if (payload?.ok === false) {
    throw new Error(payload.error?.message || "Ошибка API");
  }
  return { payload, bytes: text.length };
}

function drawUrls() {
  urls.innerHTML = "";
  allUrls.forEach((x) => {
    const li = document.createElement("li");
    li.textContent = `${x.url} (${x.hits})`;
    li.className = x.url === pickedUrl ? "picked" : "";
    li.onclick = () => {
      pickedUrl = x.url;
      by("url").value = x.url;
      one.textContent = JSON.stringify(x, null, 2);
      applyView();
    };
    urls.appendChild(li);
  });
}

function visibleLogs() {
  if (!pickedUrl) return allLogs;
  return allLogs.filter((x) => x.url === pickedUrl);
}

function drawRows(list) {
  rows.innerHTML = "";
  list.forEach((x, i) => {
    const li = document.createElement("li");
    li.textContent = `${i + 1}. ${x.url || x.ip || x.day || "запись"}`;
    li.onclick = () => {
      one.textContent = JSON.stringify(x, null, 2);
      rows.querySelectorAll("li").forEach((n) => n.classList.remove("picked"));
      li.classList.add("picked");
    };
    rows.appendChild(li);
  });
  if (!list.length && !pickedUrl) {
    one.textContent = "Нет данных";
  }
}

function applyView() {
  drawUrls();
  drawRows(visibleLogs());
  count.textContent = visibleLogs().length + " записей";
}

async function loadData() {
  clearError();
  setLoading(true);
  state.textContent = "Загрузка данных";
  setProgress(8, "шаг 1 из 2 — список URL", 0, 0);
  pickedUrl = "";
  by("url").value = "";
  const query = qs();
  let totalBytes = 0;

  const u = await grab("/api/urls?" + query);
  allUrls = u.payload.data || [];
  totalBytes += u.bytes;
  setProgress(55, "шаг 2 из 2 — записи логов", totalBytes, 0);

  const d = await grab("/api/logs?" + query);
  allLogs = d.payload.data || [];
  totalBytes += d.bytes;

  applyView();
  if (allLogs.length) {
    one.textContent = "Выберите запись или URL";
  }
  setProgress(100, "готово", totalBytes, allLogs.length);
  state.textContent = "Данные загружены";
  setLoading(false);
}

by("flt").onsubmit = async (e) => {
  e.preventDefault();
  try {
    await loadData();
  } catch (err) {
    showError(err.message || "Ошибка загрузки");
    bar.style.width = "0%";
  }
};

by("clear-url").onclick = (e) => {
  e.preventDefault();
  pickedUrl = "";
  by("url").value = "";
  applyView();
  if (allLogs.length) {
    one.textContent = "Выберите запись или URL";
  }
};

loadData().catch((err) => showError(err.message || "Ошибка загрузки"));
