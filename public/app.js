"use strict";
const $ = (id) => document.getElementById(id);
const names = {
  certificates: "الشهادات", hackathons: "الهاكاثونز", competitions: "المسابقات",
  projects: "المشاريع", other: "ملفات تانية"
};
const toneNames = {
  balanced: "متوازنة وطبيعية", technical: "تقنية وهندسية",
  concise: "مختصرة ومباشرة", story: "قصصية وتجربة شخصية"
};
const lengthNames = {
  short: "قصير", medium: "متوسط", detailed: "مفصل"
};
const labels = { draft: "مسودة", approved: "معتمدة وجاهزة للنشر", published: "منشورة" };
const quickRevisions = [
  "اختصر المقدمة بس",
  "اجعل البوست أقصر وأكثر مباشرة",
  "ركّز على دوري الشخصي ومساهمتي",
  "أبرز الجانب التقني والهندسي",
  "بسّط الأسلوب وخليه طبيعي أكتر"
];
const httpsPattern = /https:\/\/[^\s<>"\]]+/gi;
const tagPattern = /(?<!\w)#[\w]+/g;
const COMPOSE_STORAGE_KEY = "linkedin_agent_compose_v1";

function fillGuides(select, value = "auto") {
  const guides = {auto: "اختيار تلقائي", ...names, other: "إنجاز عام"};
  for (const [key, label] of Object.entries(guides)) select.add(new Option(label, key));
  select.value = value;
}
function fillSelect(select, entries, value) {
  for (const [key, label] of Object.entries(entries)) select.add(new Option(label, key));
  if (value) select.value = value;
}
fillGuides($("writing-category"));
const imageFile = /\.(png|jpeg|jpg|webp|gif)$/i;
const selected = new Set();
let current = null;
let snapshot = null;
let prefsLoaded = false;
let profileLoaded = false;
let linkedinStatus = { connected: false };

function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text) element.textContent = text;
  if (className) element.className = className;
  return element;
}

function button(text, fn, className) {
  const element = node("button", text, className);
  element.type = "button";
  element.addEventListener("click", fn);
  return element;
}

function notice(message, error = false) {
  const output = $("activity");
  clearTimeout(notice.timer);
  if (message === "تم" || message.startsWith("تم حفظ النص")) notice.timer = setTimeout(() => { output.hidden = true; }, 1800);
  output.textContent = message;
  output.hidden = !message;
  output.classList.toggle("error", error);
}

async function api(path, data) {
  return demoApi(path, data);
}

const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function job(path, data) {
  const started = await api(path, data);
  if (!started.job) return;
  const since = Date.now();
  while (true) {
    const result = await api("job?id=" + started.job);
    if (path === "draft" || path === "revise") {
      const stage = result.stage || (result.state === "queued" ? "في انتظار دور المسودة" : "تجهيز مواد البوست");
      notice(stage + " · " + Math.floor((Date.now() - since) / 1000) + " ث");
    }
    if (result.state === "done") return result.result;
    if (result.state === "error") throw new Error(result.error);
    await pause(1000);
  }
}

async function task(control, message, action) {
  if (control) control.disabled = true;
  const started = Date.now();
  const isSlow = message.includes("التصنيف") || message.includes("قراءة");
  notice(message);
  const timer = isSlow ? setInterval(() => {
    const sec = Math.floor((Date.now() - started) / 1000);
    if (sec >= 2) notice(`${message} (${sec} ث)`);
  }, 1000) : null;
  try {
    await action();
    notice("تم");
  } catch (error) {
    notice(error.message, true);
  } finally {
    if (timer) clearInterval(timer);
    if (control) control.disabled = false;
  }
}

function view(name) {
  document.querySelector(".account").open = false;
  window.scrollTo(0,0);
  document.querySelectorAll(".view").forEach((section) => { section.hidden = section.id !== name; });
  document.querySelectorAll("nav [data-view]").forEach((item) => {
    if (item.dataset.view === name) item.setAttribute("aria-current", "page");
    else item.removeAttribute("aria-current");
  });
}

function dateLabel(value) {
  return new Intl.DateTimeFormat("ar-EG", {
    dateStyle: "medium", timeStyle: "short", timeZone: "Africa/Cairo"
  }).format(new Date(value));
}

function external(text, href, className) {
  const element = node("a", text, className);
  element.href = href;
  element.target = "_blank";
  element.rel = "noopener noreferrer";
  return element;
}

function fileName(path) {
  return path.split("/").at(-1);
}

function image(path, className) {
  const element = node("img", null, className);
  element.loading = "lazy";
  element.src = demoMedia(path);
  element.alt = fileName(path);
  return element;
}

function count(id, number) {
  $(id).hidden = !number;
  $(id).textContent = number;
}

function saveComposeDraft() {
  try {
    const payload = {
      author: $("author-name").value,
      writing_category: $("writing-category").value,
      notes: $("notes").value,
      reference: $("reference").value,
      links: $("post-links").value,
      project: $("project").value,
      tone: $("writing-tone").value, length: $("writing-length").value, tags: $("tag-limit").value,
      capture: $("capture").checked, files: [...selected],
      demo: $("demo").value
    };
    localStorage.setItem(COMPOSE_STORAGE_KEY, JSON.stringify(payload));
    $("save-state").querySelector("span").textContent = "تم الحفظ";
    return true;
  } catch {
    $("save-state").querySelector("span").textContent = "تعذّر الحفظ";
    return false;
  }
}

function restoreComposeDraft() {
  try {
    const raw = localStorage.getItem(COMPOSE_STORAGE_KEY);
    if (!raw) return;
    const saved = JSON.parse(raw);
    if (saved.writing_category) $("writing-category").value = saved.writing_category;
    if (saved.notes) $("notes").value = saved.notes;
    if (saved.reference) $("reference").value = saved.reference;
    if (saved.links) $("post-links").value = saved.links;
    if (saved.project) $("project").value = saved.project;
    if (saved.demo) $("demo").value = saved.demo;
    if (saved.author !== undefined) $("author-name").value = saved.author;
    if (saved.tone) $("writing-tone").value = saved.tone;
    if (saved.length) $("writing-length").value = saved.length;
    if (saved.tags != null) $("tag-limit").value = saved.tags;
    $("capture").checked = saved.capture === true;
    for (const path of saved.files || []) selected.add(path);
    updateDetectedLinks();
  } catch { /* ignore */ }
}

function clearComposeDraft() {
  try { localStorage.removeItem(COMPOSE_STORAGE_KEY); } catch { /* ignore */ }
}

function extractUrls(text) {
  const found = [];
  for (const raw of (text || "").match(httpsPattern) || []) {
    let cleaned = raw.replace(/[.,;:!،؛。]+$/, "");
    while (cleaned.endsWith(")") && cleaned.split(")").length > cleaned.split("(").length) {
      cleaned = cleaned.slice(0, -1);
    }
    if (cleaned && !found.includes(cleaned)) found.push(cleaned);
  }
  return found;
}

function updateDetectedLinks() {
  const box = $("detected-links");
  const currentLinks = new Set(extractUrls($("post-links").value));
  const candidateUrls = [
    ...extractUrls($("notes").value),
    ...extractUrls($("reference").value)
  ].filter((u) => !currentLinks.has(u));
  const unique = [...new Set(candidateUrls)];
  box.replaceChildren();
  box.hidden = unique.length === 0;
  if (!unique.length) return;
  box.append(node("span", "اختار الروابط اللي تحب تظهر مع البوست"));
  for (const url of unique) {
    const row = node("div", null, "link-choice");
    const label = node("bdi", url);
    label.dir = "ltr";
    const add = button("أضف", () => {
      $("post-links").value = [$("post-links").value.trim(), url].filter(Boolean).join("\n");
      saveComposeDraft();
      updateDetectedLinks();
    });
    add.setAttribute("aria-label", "أضف " + url);
    row.append(label, add);
    box.append(row);
  }
}

function updateSelectedCount() {
  updatePreview();
  const el = $("selected-count");
  el.textContent = selected.size ? `(${selected.size} مختار)` : "";
}

function applyPreferences(prefs) {
  if (prefsLoaded) return;
  prefs ||= {};
  prefsLoaded = true;
  if (prefs.author_name && !$("author-name").value) $("author-name").value = prefs.author_name;
  if (prefs.tone) $("writing-tone").value = prefs.tone;
  if (prefs.length) $("writing-length").value = prefs.length;
  if (typeof prefs.hashtag_limit === "number") $("tag-limit").value = prefs.hashtag_limit;
  restoreComposeDraft();
}

function renderProfileResult(result) {
  const panel = $("profile-result");
  panel.replaceChildren();
  for (const [key, title] of Object.entries({ headline: "Headline", about: "About", featured: "Featured" })) {
    if (!result[key]) continue;
    const section = node("div", null, "article");
    const heading = node("h3", title);
    heading.dir = "ltr";
    const value = node("pre", result[key]);
    value.dir = "ltr";
    const copy = button("انسخ", () => task(copy, "جاري النسخ…", () => navigator.clipboard.writeText(result[key])));
    section.append(heading, value, copy);
    panel.append(section);
  }
}

function renderReminder(state) {
  const rem = state.reminder || {};
  const approvedCount = state.drafts.filter((d) => d.status === "approved").length;
  const parts = ["مساحة العمل"];
  if (typeof rem.days_since_post === "number") parts.push(`آخر نشر من ${rem.days_since_post} يوم`);
  if (approvedCount) parts.push(`${approvedCount} مسودة معتمدة`);
  $("top-summary").textContent = parts.join(" · ");

  const banner = $("reminder-banner");
  banner.replaceChildren();
  banner.hidden = !rem.due;
  if (!rem.due) return;
  const text = typeof rem.days_since_post === "number"
    ? `تذكير: عدّى ${rem.days_since_post} يوم على آخر بوست منشور. شارك إنجاز جديد أو اعتمد مسودة.`
    : "تذكير: لسه ما تسجلش بوست منشور. جهّز أول بوست أو راجع مسوداتك.";
  banner.append(node("span", text));
  const actions = node("div", null, "actions");
  if (state.drafts.some((d) => d.status !== "published")) {
    actions.append(button("افتح المسودات", () => view("drafts")));
  }
  const snoozeBtn = button("أجّل التذكير 3 أيام", () => task(snoozeBtn, "جاري تأجيل التذكير…", async () => {
    await api("reminder/snooze", {});
    await refresh();
  }));
  actions.append(snoozeBtn);
  banner.append(actions);
}

function renderAssets(state) {
  const metaMap = state.asset_meta || {};
  const available = new Set(Object.values(state.categories).flat());
  for (const path of selected) if (!available.has(path)) selected.delete(path);
  $("inbox").replaceChildren();
  for (const path of state.inbox) $("inbox").append(node("div", path.endsWith("/") ? "📁 " + path.slice(0, -1).split("/").at(-1) : fileName(path), "row"));
  if (!state.inbox.length) $("inbox").append(node("p", "فولدر add فاضي.", "muted"));
  if (state.scan_error) $("inbox").append(node("p", state.scan_error, "review"));
  count("inbox-count", state.inbox.length);
  $("categories").replaceChildren();
  $("attachment-picker").replaceChildren();
  for (const [kind, files] of Object.entries(state.categories)) {
    const card = node("section", null, "card");
    card.append(node("h2", names[kind]));
    if (!files.length) card.append(node("p", "مفيش ملفات هنا لسه.", "muted"));
    for (const path of files) {
      const meta = metaMap[path] || {};
      const row = node("div", null, "row archive-row");
      const main = node("div", null, "archive-main");
      if (imageFile.test(path)) main.append(image(path, "thumbnail"));
      main.append(node("bdi", fileName(path)));
      if (meta.pii?.length) main.append(node("span", "خصوصية: " + meta.pii.join("، "), "badge warn"));
      row.append(main);
      if (meta.facts) {
        const snippet = meta.facts.length > 140 ? meta.facts.slice(0, 140) + "…" : meta.facts;
        row.append(node("div", snippet, "archive-facts"));
      }
      const previewBox = node("pre", "", "asset-preview");
      previewBox.hidden = true;
      previewBox.dir = "auto";

      const controls = node("div", null, "archive-actions");
      const choice = node("select");
      choice.setAttribute("aria-label", "تصنيف " + fileName(path));
      for (const [value, name] of Object.entries(names)) {
        const option = node("option", name);
        option.value = value;
        choice.append(option);
      }
      choice.value = kind;
      choice.addEventListener("change", () => task(choice, "جاري نقل الملف…", async () => {
        const moved = await job("category", { path, category: choice.value });
        if (selected.delete(path)) { selected.add(moved); saveComposeDraft(); }
        await refresh();
      }));
      const previewBtn = button("معاينة النص", async () => {
        if (!previewBox.hidden) {
          previewBox.hidden = true;
          previewBtn.textContent = "معاينة النص";
          return;
        }
        await task(previewBtn, "جاري استخراج النص…", async () => {
          const res = await api("asset/preview?path=" + encodeURIComponent(path));
          previewBox.textContent = res.content || res.facts || "لا يوجد نص قابل للقراءة في هذا الملف.";
          previewBox.hidden = false;
          previewBtn.textContent = "إخفاء النص";
        });
      });
      const rescanBtn = button("إعادة قراءة", () => task(rescanBtn, "جاري قراءة الملف…", async () => {
        await job("asset/rescan", { path });
        await refresh();
      }));
      const delBtn = button("حذف", () => {
        if (!window.confirm(`تحذف "${fileName(path)}" من الأرشيف؟`)) return;
        task(delBtn, "جاري حذف الملف…", async () => {
          selected.delete(path);
          await job("asset/delete", { path });
          await refresh();
        });
      }, "danger");
      controls.append(choice, previewBtn, rescanBtn, delBtn);
      row.append(controls, previewBox);
      card.append(row);

      const pickerRow = node("label", null, "picker-item");
      const check = node("input");
      check.type = "checkbox";
      check.checked = selected.has(path);
      check.addEventListener("change", () => {
        check.checked ? selected.add(path) : selected.delete(path);
        saveComposeDraft();
        updateSelectedCount();
      });
      pickerRow.append(check);
      if (imageFile.test(path)) pickerRow.append(image(path, "thumbnail"));
      const info = node("div", null, "picker-info");
      info.append(node("bdi", fileName(path)));
      const subParts = [names[kind], meta.pii?.length ? "⚠ خصوصية" : "", meta.facts ? meta.facts.slice(0, 65) : ""].filter(Boolean);
      info.append(node("small", subParts.join(" · ")));
      pickerRow.append(info);
      $("attachment-picker").append(pickerRow);
    }
    $("categories").append(card);
  }
  if (!$("attachment-picker").childElementCount) {
    $("attachment-picker").append(node("p", "بعد تصنيف الملفات هتظهر هنا.", "muted"));
  }
  updateSelectedCount();
}

function renderDrafts(state) {
  const list = $("draft-list");
  list.replaceChildren();
  const pending = state.drafts.filter((draft) => draft.status !== "published");
  count("draft-count", pending.length);
  for (const draft of pending) {
    const item = button("", () => { current = draft.id; renderDrafts(state); editor(draft); }, "draft-item");
    item.setAttribute("aria-pressed", current === draft.id);
    item.append(node("bdi", draft.title), node("small", labels[draft.status] + " · " + dateLabel(draft.updated_at)));
    list.append(item);
  }
  if (!pending.length) list.append(node("p", "مفيش مسودات لسه.", "muted"));
}

function editor(stored) {
  const draft = { ...stored, files: [...stored.files] };
  const panel = $("editor");
  panel.replaceChildren();
  const headRow = node("div", null, "file-head");
  const titleInput = node("input", null, "title-input");
  titleInput.type = "text";
  titleInput.dir = "auto";
  titleInput.maxLength = 150;
  titleInput.value = draft.title;
  titleInput.setAttribute("aria-label", "عنوان المسودة");
  const statusBadge = node("span", labels[draft.status] || draft.status, "badge" + (draft.status === "approved" ? " approved" : ""));
  headRow.append(titleInput, statusBadge);
  panel.append(headRow);
  if (draft.writing_category) {
    const meta = [
      "دليل الكتابة: " + (draft.writing_category === "other" ? "إنجاز عام" : names[draft.writing_category]),
      draft.tone ? "النبرة: " + (toneNames[draft.tone] || draft.tone) : "",
      draft.length ? "الطول: " + (lengthNames[draft.length] || draft.length) : ""
    ].filter(Boolean).join(" · ");
    panel.append(node("p", meta, "muted"));
  }
  if (draft.site_guides?.length) {
    const titles = { linkedin: "LinkedIn", github: "GitHub وملفات المشروع", deployment: "الديمو والاستضافة", credential: "منصات الشهادات", competition: "منصات المسابقات", external: "المصادر الخارجية" };
    panel.append(node("p", "أدلة المواقع المستخدمة · " + draft.site_guides.map(key => titles[key] || key).join("، "), "muted"));
  }
  if (draft.review) panel.append(node("p", draft.review, "review"));
  if (draft.facts?.length) {
    const evidence = node("details");
    evidence.append(node("summary", `المقتطفات اللي استخدمها الموديل (${draft.facts.length})`));
    const srcLabels = {notes: "كلامك", reference: "المرجع", revision: "طلب التعديل", README: "README"};
    for (const fact of draft.facts) {
      const source = srcLabels[fact.source] || fact.source.replace(/^file /, "مرفق ");
      const quote = node("p");
      quote.append(node("strong", source + " · "), node("bdi", fact.quote));
      evidence.append(quote);
    }
    panel.append(evidence);
  }
  const caption = node("textarea", draft.caption);
  caption.dir = "ltr";
  caption.rows = 10;
  caption.maxLength = 3000;
  caption.setAttribute("aria-label", "الكابشن الإنجليزي");
  panel.append(caption);

  const counterBar = node("div", null, "counter-bar");
  const totalCount = node("span");
  const tagCount = node("span");
  const hookCount = node("span");
  counterBar.append(totalCount, tagCount, hookCount);
  panel.append(counterBar);

  const available = draft.available_files || draft.files;
  let orderedFiles = [
    ...draft.files.filter((f) => available.includes(f)),
    ...available.filter((f) => !draft.files.includes(f))
  ];
  let checks = [];

  const previewDetails = node("details");
  previewDetails.open = true;
  previewDetails.append(node("summary", "معاينة تقريبية للبوست"));
  const previewCard = node("div", null, "li-preview");
  previewCard.dir = "ltr";
  const authorName = (linkedinStatus.connected && linkedinStatus.name) || $("author-name").value.trim() || draft.author || "LinkedIn Member";
  const initials = authorName.split(/\s+/).map((w) => w[0] || "").join("").slice(0, 2).toUpperCase() || "IN";
  const liHead = node("div", null, "li-head");
  liHead.append(node("div", initials, "li-avatar"));
  const liMeta = node("div");
  liMeta.append(node("strong", authorName), node("small", "Preview · Demo"));
  liHead.append(liMeta);
  const liBody = node("p", "", "li-body");
  let expanded = false;
  const expand = button("See more", () => {
    expanded = !expanded;
    updatePreview();
  }, "li-fold");
  const liGallery = node("div", null, "li-gallery");
  previewCard.append(liHead, liBody, expand, liGallery);
  previewDetails.append(previewCard);

  function updatePreview() {
    const text = caption.value;
    const len = text.length;
    const tags = text.match(tagPattern) || [];
    const limit = draft.hashtag_limit ?? 3;
    totalCount.textContent = `الحروف: ${len} / 3000`;
    totalCount.classList.toggle("warn", len > 2900);
    tagCount.textContent = `الهاشتاجات: ${tags.length} / ${limit}`;
    tagCount.classList.toggle("warn", tags.length > limit);
    const firstBreak = text.indexOf("\n");
    const foldLen = firstBreak === -1 ? len : firstBreak;
    hookCount.textContent = `الافتتاحية · ${foldLen} حرف`;
    expand.hidden = len <= 210;
    expand.textContent = expanded ? "See less" : "See more";
    expand.setAttribute("aria-expanded", String(expanded));
    const wordBreak = text.lastIndexOf(" ", 210);
    const cut = wordBreak > 150 ? wordBreak : 210;
    liBody.textContent = !expanded && len > 210 ? text.slice(0, cut) + "…" : text;
    liGallery.replaceChildren();
    const activeFiles = checks.filter(([, ch]) => ch.checked).map(([f]) => f);
    for (const file of activeFiles) {
      liGallery.append(image("archive/drafts/" + draft.id + "/media/" + file));
    }
    liGallery.hidden = activeFiles.length === 0;
  }

  const media = node("div", null, "media-grid");
  function renderMediaGrid() {
    media.replaceChildren();
    checks = [];
    orderedFiles.forEach((file, index) => {
      const item = node("div");
      const path = "archive/drafts/" + draft.id + "/media/" + file;
      const mediaURL = demoMedia(path);
      item.append(external("", mediaURL));
      item.firstChild.append(image(path));
      const label = node("label", null, "check");
      const check = node("input");
      check.type = "checkbox";
      check.checked = draft.files.includes(file);
      check.addEventListener("change", () => {
        if (check.checked && !draft.files.includes(file)) draft.files.push(file);
        else if (!check.checked) draft.files = draft.files.filter((f) => f !== file);
        dirty();
        updatePreview();
      });
      checks.push([file, check]);
      label.append(check, document.createTextNode(" إرفاق"));
      item.append(label);
      if (orderedFiles.length > 1) {
        const orderRow = node("div", null, "media-order");
        const up = button("▲", () => {
          if (index === 0) return;
          [orderedFiles[index - 1], orderedFiles[index]] = [orderedFiles[index], orderedFiles[index - 1]];
          draft.files = orderedFiles.filter((f) => checks.find(([cf, ch]) => cf === f && ch.checked));
          dirty();
          renderMediaGrid();
          updatePreview();
        });
        up.title = "قدّم الصورة";
        const down = button("▼", () => {
          if (index === orderedFiles.length - 1) return;
          [orderedFiles[index + 1], orderedFiles[index]] = [orderedFiles[index], orderedFiles[index + 1]];
          draft.files = orderedFiles.filter((f) => checks.find(([cf, ch]) => cf === f && ch.checked));
          dirty();
          renderMediaGrid();
          updatePreview();
        });
        down.title = "أخّر الصورة";
        orderRow.append(up, down);
        item.append(orderRow);
      }
      const download = node("a", "احفظ الصورة", "date");
      download.href = mediaURL;
      download.download = file;
      item.append(download);
      media.append(item);
    });
  }
  if (orderedFiles.length) {
    if (draft.recommended_files?.length > 1 && JSON.stringify(draft.recommended_files) !== JSON.stringify(orderedFiles)) {
      const suggestBtn = button("رتّب الصور تلقائيًا (الحدث ← العمل ← الشهادة)", () => {
        orderedFiles = [
          ...draft.recommended_files.filter((f) => available.includes(f)),
          ...available.filter((f) => !draft.recommended_files.includes(f))
        ];
        draft.files = orderedFiles.filter((f) => checks.find(([cf, ch]) => cf === f && ch.checked));
        dirty();
        renderMediaGrid();
        updatePreview();
      }, "chip");
      panel.append(suggestBtn);
    }
    renderMediaGrid();
    panel.append(media);
  }
  updatePreview();

  const payload = () => ({
    id: draft.id, version: draft.version, title: titleInput.value, caption: caption.value,
    files: checks.filter(([, check]) => check.checked).map(([file]) => file)
  });
  const publish = node("form", null, "editor-form");
  publish.hidden = draft.status !== "approved";
  const link = node("input");
  link.type = "url";
  link.required = true;
  link.dir = "ltr";
  link.setAttribute("aria-label", "رابط البوست المنشور");
  link.placeholder = "https://www.linkedin.com/posts/…";
  const publishedAt = node("input");
  publishedAt.type = "datetime-local";
  publishedAt.id = "published-at";
  const date = node("label", "تاريخ النشر بتوقيت القاهرة، لو مختلف عن دلوقتي");
  date.htmlFor = publishedAt.id;
  const record = node("button", "سجّل النشر");
  record.type = "submit";
  publish.append(node("p", "سجل رابطًا تجريبيًا في سجل العرض. لا يتم نشر أي محتوى.", "muted"),
                 link, date, publishedAt, record);
  const direct = button("انشر علنًا على LinkedIn", () => {
    if (!window.confirm("انشر الكابشن والمرفق المعتمدين علنًا على حساب LinkedIn؟")) return;
    task(direct, "جاري النشر على LinkedIn…", async () => {
      await job("linkedin/publish", { id: draft.id, version: draft.version, confirm_public: true });
      current = null;
      panel.replaceChildren(node("p", "اختار مسودة علشان تراجعها.", "muted"));
      await refresh();
      view("published");
    });
  }, "primary");
  direct.hidden = !linkedinStatus.connected || draft.files.length > 1;
  if (linkedinStatus.connected && draft.files.length > 1) {
    publish.prepend(node("p", "استخدم النشر اليدوي للمسودات اللي فيها أكتر من صورة.", "review"));
  }
  publish.prepend(direct);
  publish.addEventListener("submit", (event) => {
    event.preventDefault();
    task(record, "جاري أرشفة البوست…", async () => {
      await job("record", { id: draft.id, version: draft.version, url: link.value, published_at: publishedAt.value });
      current = null;
      panel.replaceChildren(node("p", "اختار مسودة علشان تراجعها.", "muted"));
      await refresh();
      view("published");
    });
  });
  const dirty = () => {
    publish.hidden = true;
    statusBadge.textContent = "تعديل غير محفوظ";
    statusBadge.classList.remove("approved");
  };
  titleInput.addEventListener("input", dirty);
  caption.addEventListener("input", () => { dirty(); updatePreview(); });
  const actions = node("div", null, "actions editor-actions");
  for (const [text, approve] of [["احفظ التعديل", false], ["اعتمد المسودة", true]]) {
    const control = button(text, () => task(control, "جاري الحفظ…", async () => {
      const result = await job("save", { ...payload(), approve });
      await refresh();
      editor(result);
      if (approve) $("editor").querySelector(".editor-form:not([hidden])")?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }), approve ? "primary" : "");
    actions.append(control);
  }
  const copy = button("انسخ الكابشن", () => task(copy, "جاري النسخ…", () => navigator.clipboard.writeText(caption.value)));
  const del = button("حذف المسودة", () => {
    if (!window.confirm("تحذف المسودة دي نهائيًا؟")) return;
    task(del, "جاري حذف المسودة…", async () => {
      await job("draft/delete", { id: draft.id, version: draft.version });
      current = null;
      panel.replaceChildren(node("p", "اختار مسودة علشان تراجعها.", "muted"));
      await refresh();
    });
  }, "danger");
  actions.append(copy, del);
  panel.append(actions, previewDetails);

  const changes = node("details");
  changes.append(node("summary", "اطلب تعديل من الموديل"));
  const guide = node("select");
  guide.id = "revision-guide";
  const guideLabel = node("label", "دليل كتابة التعديل");
  guideLabel.htmlFor = guide.id;
  fillGuides(guide, draft.writing_category || "auto");

  const revTone = node("select");
  revTone.id = "revision-tone";
  const revToneLabel = node("label", "النبرة");
  revToneLabel.htmlFor = revTone.id;
  fillSelect(revTone, toneNames, draft.tone || "balanced");

  const revLen = node("select");
  revLen.id = "revision-length";
  const revLenLabel = node("label", "الطول");
  revLenLabel.htmlFor = revLen.id;
  fillSelect(revLen, lengthNames, draft.length || "medium");

  const revTags = node("input");
  revTags.type = "number";
  revTags.min = 0;
  revTags.max = 12;
  revTags.value = draft.hashtag_limit ?? 3;
  revTags.id = "revision-tags";
  const revTagsLabel = node("label", "أقصى عدد هاشتاجات");
  revTagsLabel.htmlFor = revTags.id;

  const revision = node("input");
  revision.type = "text";
  revision.maxLength = 1500;
  revision.placeholder = "مثال: ركّز على دوري واختصر المقدمة";
  revision.setAttribute("aria-label", "التعديل المطلوب");
  const chips = node("div", null, "chips");
  for (const suggestion of quickRevisions) {
    chips.append(button(suggestion, () => { revision.value = suggestion; revision.focus(); }, "chip"));
  }
  const revise = button("جهّز التعديل", () => task(revise, "الموديل بيعدّل المسودة…", async () => {
    const result = await job("revise", {
      ...payload(), revision: revision.value, writing_category: guide.value,
      tone: revTone.value, length: revLen.value, hashtag_limit: Number(revTags.value)
    });
    await refresh();
    editor(result);
  }));
  changes.classList.add("editor-form");
  changes.append(guideLabel, guide, revToneLabel, revTone, revLenLabel, revLen, revTagsLabel, revTags, chips, revision, revise);
  panel.append(changes);

  if (draft.history?.length) {
    const hist = node("details");
    hist.append(node("summary", `سجل النسخ السابقة (${draft.history.length})`));
    for (let i = draft.history.length - 1; i >= 0; i--) {
      const entry = draft.history[i];
      const box = node("div", null, "history-item");
      box.append(node("small", `${dateLabel(entry.updated_at)} · ${entry.reason || "تعديل"}`, "muted"));
      const pre = node("pre", entry.caption);
      pre.dir = "ltr";
      const restoreBtn = button("استرجع النسخة دي", () => task(restoreBtn, "جاري استرجاع النسخة…", async () => {
        const restored = await job("draft/restore", { id: draft.id, version: draft.version, history_index: i });
        await refresh();
        editor(restored);
      }));
      box.append(pre, restoreBtn);
      hist.append(box);
    }
    panel.append(hist);
  }

  panel.append(publish);
}

function renderPosts(state) {
  const section = $("published-list");
  section.replaceChildren();
  for (const post of state.posts) {
    const article = node("article", null, "article");
    const title = node("h3", post.title);
    title.dir = "auto";
    article.append(title, node("time", dateLabel(post.published_at), "date"));
    const caption = node("pre", post.caption);
    caption.dir = "ltr";
    const media = node("div", null, "media-grid");
    post.files.forEach((file) => media.append(image(post.folder + "/media/" + file)));
    article.append(caption, media, external("شوف البوست", post.url, "link"));
    section.append(article);
  }
  if (!state.posts.length) section.append(node("p", "لسه مفيش بوستات اتسجل نشرها.", "muted"));
}

async function refresh() {
  const state = await api("state");
  applyPreferences(state.preferences);
  if (!profileLoaded && state.profile) {
    profileLoaded = true;
    if (state.profile.notes && !$("profile-notes").value) $("profile-notes").value = state.profile.notes;
    if (state.profile.headline || state.profile.about || state.profile.featured) renderProfileResult(state.profile);
  }
  if (!snapshot || JSON.stringify(state.reminder) !== JSON.stringify(snapshot.reminder) ||
      JSON.stringify(state.drafts) !== JSON.stringify(snapshot.drafts)) renderReminder(state);
  if (!snapshot || JSON.stringify([state.categories, state.asset_meta, state.inbox, state.scan_error]) !==
      JSON.stringify([snapshot.categories, snapshot.asset_meta, snapshot.inbox, snapshot.scan_error])) renderAssets(state);
  if (!snapshot || JSON.stringify(state.drafts) !== JSON.stringify(snapshot.drafts)) renderDrafts(state);
  if (!snapshot || JSON.stringify(state.posts) !== JSON.stringify(snapshot.posts)) renderPosts(state);
  snapshot = state;
  updatePreview();
}

async function checkStatus() {
  try {
    const { ready, model } = await api("status");
    $("model-name").textContent = model;
    $("model-state").textContent = ready ? "محاكاة الموديل جاهزة" : "في انتظار المحاكاة";
    $("model-dot").classList.toggle("ready", ready);
    await refresh();
  } catch {
    $("model-state").textContent = "الاتصال بالأداة اتقطع";
    $("model-dot").classList.remove("ready");
  }
}

function dataURL(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.split(",")[1]);
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

function upload(files) {
  task($("input-files"), "جاري إضافة الملفات للأرشيف…", async () => {
    if (files.length > 20 || files.some((file) => file.size > 22 * 1024 * 1024)) {
      throw new Error("الحد 20 ملف، و22 ميجابايت لكل ملف.");
    }
    for (const file of files) {
      await job("upload", { files: [{ name: file.name, data: await dataURL(file) }] });
    }
    await refresh();
    view("archive");
  });
}

document.querySelectorAll("[data-view]").forEach((item) => item.addEventListener("click", () => view(item.dataset.view)));
async function refreshLinkedIn() {
  linkedinStatus = await api("linkedin/status");
  $("linkedin-state").textContent = linkedinStatus.connected
    ? "متصل بحساب " + (linkedinStatus.name || "LinkedIn")
    : linkedinStatus.expired ? "صلاحية الربط خلصت. اربط الحساب من جديد." : "نسخة تجريبية · الربط الحقيقي داخل التطبيق المحلي فقط.";
  $("unlink-linkedin").hidden = !linkedinStatus.connected && !linkedinStatus.expired;
}
$("connect-form").addEventListener("submit", (event) => {
  event.preventDefault();
  task(event.submitter, "جاري فتح صفحة الموافقة…", async () => {
    const id = $("client-id").value.trim();
    const secret = $("client-secret").value.trim();
    $("client-secret").value = "";
    await api("linkedin/connect", { client_id: id, client_secret: secret });
    $("linkedin-state").textContent = "كمّل الموافقة في Brave. صفحة النتيجة هتفتح تلقائيًا.";
  });
});
$("copy-callback").addEventListener("click", () => {
  task($("copy-callback"), "جاري النسخ…", () => navigator.clipboard.writeText($("redirect-url").textContent));
});
$("unlink-linkedin").addEventListener("click", () => {
  task($("unlink-linkedin"), "جاري فصل الحساب…", async () => {
    await api("linkedin/disconnect", {});
    await refreshLinkedIn();
  });
});
document.querySelectorAll("[data-folder]").forEach((item) => item.addEventListener("click", () => {
  task(item, "جاري فتح الفولدر…", () => api("folder", { name: item.dataset.folder }));
}));
$("scan").addEventListener("click", () => task($("scan"), "جاري التصنيف…", async () => { await job("scan", {}); await refresh(); }));
$("pick-project").addEventListener("click", () => task($("pick-project"), "اختار فولدر المشروع من النافذة…", async () => {
  const result = await api("pick-project", {});
  if (result.path) { $("project").value = result.path; saveComposeDraft(); }
}));
$("save-prefs").addEventListener("click", () => task($("save-prefs"), "جاري حفظ التفضيلات…", async () => {
  await api("preferences", {
    author_name: $("author-name").value.trim(),
    tone: $("writing-tone").value,
    length: $("writing-length").value,
    hashtag_limit: Number($("tag-limit").value)
  });
}));
for (const id of ["author-name", "writing-category", "writing-tone", "writing-length", "tag-limit", "capture", "notes", "reference", "post-links", "project", "demo"]) {
  $(id).addEventListener("input", () => { saveComposeDraft(); updateDetectedLinks(); });
  $(id).addEventListener("change", saveComposeDraft);
}
$("input-files").addEventListener("change", (event) => {
  upload([...event.target.files]);
  event.target.value = "";
});
$("drop").addEventListener("dragover", (event) => { event.preventDefault(); $("drop").classList.add("drag"); });
$("drop").addEventListener("dragleave", () => $("drop").classList.remove("drag"));
$("drop").addEventListener("drop", (event) => {
  event.preventDefault();
  $("drop").classList.remove("drag");
  upload([...event.dataTransfer.files]);
});
$("compose-form").addEventListener("submit", (event) => {
  event.preventDefault();
  task(event.submitter, "الموديل بيجهّز المسودة…", async () => {
    if (selected.size > 12) throw new Error("اختار لحد 12 ملف للبوست.");
    const authorName = $("author-name").value.trim();
    const tone = $("writing-tone").value;
    const length = $("writing-length").value;
    const tagLimit = Number($("tag-limit").value);
    const formState = () => JSON.stringify([...event.target.elements].map(el => [el.value, el.checked]).concat([...selected]));
    const submitted = formState();
    const draft = await job("draft", {
      author_name: authorName,
      reference: $("reference").value, links: $("post-links").value, hashtag_limit: tagLimit,
      notes: $("notes").value, project: $("project").value.trim(), demo: $("demo").value.trim(),
      capture: $("capture").checked, files: [...selected], writing_category: $("writing-category").value,
      tone, length
    });
    if (formState() !== submitted) {
      await refresh();
      return;
    }
    selected.clear();
    clearComposeDraft();
    event.target.reset();
    $("author-name").value = authorName;
    $("writing-tone").value = tone;
    $("writing-length").value = length;
    $("tag-limit").value = tagLimit;
    updateDetectedLinks();
    current = draft.id;
    await refresh();
    renderAssets(snapshot);
    editor(draft);
    view("drafts");
  });
});
$("profile-form").addEventListener("submit", (event) => {
  event.preventDefault();
  task(event.submitter, "الموديل بيجهّز نصوص البروفايل…", async () => {
    const result = await job("profile", {
      notes: $("profile-notes").value,
      include_published: $("include-published").checked
    });
    profileLoaded = true;
    renderProfileResult(result);
  });
});
Promise.all([checkStatus(), refreshLinkedIn().catch((error) => { $("linkedin-state").textContent = error.message; })]).then(() => {
  const hash = new URLSearchParams(location.hash.slice(1));
  if (hash.has("connection")) view("connection");
  const identifier = hash.get("draft");
  const draft = snapshot?.drafts.find((entry) => entry.id === identifier && entry.status !== "published");
  if (draft) {
    current = draft.id;
    renderDrafts(snapshot);
    editor(draft);
    view("drafts");
  }
  if (hash.has("linkedin")) {
    const messages = {
      connected: "تم ربط LinkedIn.", denied: "الموافقة اتلغت من LinkedIn.",
      expired: "انتهت مهلة الربط. ابدأ من جديد.", scope: "راجع تفعيل Share on LinkedIn في Products.",
      invalid: "طلب الربط مش صالح. ابدأ من شاشة الربط.",
      failed: "LinkedIn ما كملش الربط. راجع البيانات وصلاحيات التطبيق."
    };
    const result = hash.get("linkedin");
    view("connection");
    notice(messages[result] || messages.failed, result !== "connected");
    history.replaceState(null, "", "/");
  }
});
setInterval(checkStatus, 5000);

// Reuse the showcase generator without creating a draft on each keystroke.
function updatePreview() {
  const notes = $("notes").value;
  const files = [...selected];
  const links = $("post-links").value;
  const sample = !notes.trim() && !files.length && !links.trim();
  const author = $("author-name").value.trim();
  $("byline").textContent = author && author !== "Demo author" ? author : "Zead Helal";
  $("byline").closest(".line").querySelector(".avatar").textContent = $("byline").textContent[0];
  $("note-count").textContent = notes.length + " / " + $("notes").maxLength;
  $("file-count").textContent = files.length ? "(" + files.length + ")" : "";
  $("sample-post").hidden = !sample;
  $("live-caption").textContent = sample ? "" : demoText({
    notes, links, files, length: $("writing-length").value, hashtag_limit: $("tag-limit").value
  });
  const media = $("media");
  const images = files.filter(path => imageFile.test(path));
  const key = JSON.stringify(images);
  if (media.dataset.images !== key) {
    media.replaceChildren(...images.map(path => image(path, "preview-image")));
    media.dataset.images = key;
  }
}
$("compose-form").addEventListener("input", updatePreview);
$("compose-form").addEventListener("invalid", event => {
  for (let el = event.target.parentElement; el; el = el.parentElement) {
    if (el.tagName === "DETAILS") el.open = true;
  }
}, true);
$("save-local").addEventListener("click", () => {
  if (saveComposeDraft()) notice("تم حفظ النص على هذا الجهاز. هتلاقيه هنا لما ترجع.");
  else notice("تعذّر الحفظ على الجهاز", true);
});
for (const control of document.querySelectorAll("[data-attach]")) {
  control.addEventListener("click", () => {
    $("attachments").open = !$("attachments").open;
    if ($("attachments").open) $("attachments").scrollIntoView({block:"center"});
  });
}
$("add-link").addEventListener("click", () => {
  $("advanced").open = true;
  $("post-links").closest("details").open = true;
  $("post-links").focus();
});
for (const control of document.querySelectorAll("[data-mark]")) {
  control.addEventListener("click", () => {
    const notes = $("notes");
    const mark = control.dataset.mark;
    const start = notes.selectionStart;
    const end = notes.selectionEnd;
    const suffix = mark === "• " ? "" : mark;
    if (notes.value.length + mark.length + suffix.length > notes.maxLength) return;
    notes.setRangeText(mark + notes.value.slice(start,end) + suffix, start, end);
    notes.focus();
    notes.setSelectionRange(start + mark.length, end + mark.length);
    notes.dispatchEvent(new Event("input", {bubbles:true}));
  });
}
for (const mode of ["mobile","desktop"]) {
  $(mode).addEventListener("click", () => {
    document.querySelector(".preview article").classList.toggle("phone", mode === "mobile");
    $("mobile").setAttribute("aria-pressed", String(mode === "mobile"));
    $("desktop").setAttribute("aria-pressed", String(mode === "desktop"));
  });
}
