// Jobbench widget for Scriptable. Paste into a new script called Jobbench.
// SPDX-License-Identifier: GPL-3.0-or-later
const BASE = "__BASE__";

const bg = Color.dynamic(new Color("#f5f5f7"), new Color("#151518"));
const ink = Color.dynamic(new Color("#1d1d1f"), new Color("#f2f2f4"));
const mute = Color.dynamic(new Color("#6e6e73"), new Color("#a0a0a8"));
const bad = Color.dynamic(new Color("#c4321f"), new Color("#ff7b6b"));

const pounds = p => "£" + Math.round(p / 100).toLocaleString("en-GB");

function when(due) {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const day = new Date(due + "T00:00:00");
  const n = Math.round((day - today) / 86400000);
  if (n < 0) return { text: n === -1 ? "Yesterday" : Math.abs(n) + "d late", late: true };
  if (n === 0) return { text: "Today", late: false };
  if (n === 1) return { text: "Tomorrow", late: false };
  if (n < 7) return { text: day.toLocaleDateString("en-GB", { weekday: "short" }), late: false };
  return { text: day.toLocaleDateString("en-GB", { day: "numeric", month: "short" }), late: false };
}

async function load() {
  try {
    const r = new Request(BASE + "/api/widget");
    r.timeoutInterval = 10;
    return await r.loadJSON();
  } catch (e) {
    return null;
  }
}

function line(parent, s, size, color, bold) {
  const t = parent.addText(s);
  t.font = bold ? Font.semiboldSystemFont(size) : Font.systemFont(size);
  if (color) t.textColor = color;
  t.lineLimit = 1;
  return t;
}

function timer(parent, since, size, color) {
  const d = parent.addDate(new Date(since * 1000));
  d.applyTimerStyle();
  d.font = Font.semiboldMonospacedSystemFont(size);
  if (color) d.textColor = color;
  return d;
}

function lockScreen(w, data, family) {
  const first = data.next[0];
  if (family === "accessoryInline") {
    w.addText(data.running ? "Timer running" : first ? first.title + " " + when(first.due).text : "No jobs due");
  } else if (family === "accessoryCircular") {
    const t = w.addText(String(data.open));
    t.font = Font.boldSystemFont(24);
    w.addText("jobs").font = Font.systemFont(10);
  } else {
    if (data.running) {
      line(w, "⏱ " + data.running.title, 13, null, true);
      timer(w, data.running.since, 13);
    }
    for (const j of data.next.slice(0, data.running ? 1 : 3)) {
      line(w, j.title + " · " + when(j.due).text, 12, null, false);
    }
    if (!data.running && !data.next.length) line(w, "No jobs due", 13, null, true);
  }
}

function home(w, data, family) {
  w.setPadding(14, 14, 14, 14);
  const late = data.dues.filter(d => when(d).late).length;
  const head = w.addStack();
  head.centerAlignContent();
  line(head, "Jobbench", 12, mute, true);
  head.addSpacer();
  if (late) line(head, late + " overdue", 12, bad, true);
  w.addSpacer(6);

  if (data.running) {
    const row = w.addStack();
    row.centerAlignContent();
    line(row, "⏱ " + data.running.title, 14, bad, true);
    row.addSpacer();
    timer(row, data.running.since, 14, bad);
    w.addSpacer(6);
  }

  const room = { small: data.running ? 1 : 2, medium: data.running ? 2 : 3, large: 7 }[family] || 3;
  if (!data.next.length) line(w, "Nothing due", 13, mute, false);
  for (const j of data.next.slice(0, room)) {
    const row = w.addStack();
    row.centerAlignContent();
    line(row, j.title, 13, ink, true);
    row.addSpacer();
    const k = when(j.due);
    line(row, k.text, 12, k.late ? bad : mute, k.late);
    const sub = [j.kind === "client" ? j.client : j.kind === "favour" ? "Favour" : "Personal", j.device].filter(Boolean).join(" · ");
    if (family !== "small" && sub) line(w, sub, 11, mute, false);
    w.addSpacer(4);
  }

  w.addSpacer();
  const foot = [];
  if (data.owed_pence) foot.push("Owed " + pounds(data.owed_pence));
  if (family !== "small") {
    foot.push(data.open + " open");
    if (data.to_buy) foot.push(data.to_buy + " to buy");
    if (data.ordered) foot.push(data.ordered + " on the way");
  }
  if (foot.length) line(w, foot.join(" · "), 11, mute, false);
}

const family = config.widgetFamily || "medium";
const data = await load();
const w = new ListWidget();
w.backgroundColor = bg;
w.url = BASE;
w.refreshAfterDate = new Date(Date.now() + 15 * 60 * 1000);

if (!data) {
  line(w, "Can't reach Jobbench", 14, bad, true);
  line(w, "Is Tailscale switched on?", 12, mute, false);
} else if (family.startsWith("accessory")) {
  lockScreen(w, data, family);
} else {
  home(w, data, family);
}

if (config.runsInWidget) {
  Script.setWidget(w);
} else {
  await ({ small: () => w.presentSmall(), large: () => w.presentLarge() }[family] || (() => w.presentMedium()))();
}
Script.complete();
