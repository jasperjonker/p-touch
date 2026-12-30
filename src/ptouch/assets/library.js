// Render visible designs on demand. Thumbnails live only in this session and never
// travel with portable projects, data-free templates or the on-disk library.
const thumbnails = new WeakMap();
const visibleCovers = new Map();
let renderingCover = null;
const coverObserver = new IntersectionObserver(
  (entries) => {
    for (const entry of entries) {
      if (entry.isIntersecting) visibleCovers.set(entry.target, entry.target.design);
      else visibleCovers.delete(entry.target);
    }
    renderCover();
  },
  { root: $("saved") },
);

function renderCover() {
  if (!$("designs").open) return;
  for (const [cover, design] of visibleCovers) {
    if (!cover.isConnected) {
      visibleCovers.delete(cover);
      continue;
    }
    const tape = design.tapeWidth || width;
    const cached = thumbnails.get(design);
    if (cached?.width === tape) {
      if (cached.png) {
        const img = document.createElement("img");
        img.alt = "";
        img.src = "data:image/png;base64," + cached.png;
        cover.replaceChildren(img);
      }
      visibleCovers.delete(cover);
      coverObserver.unobserve(cover);
    } else if (!renderingCover) {
      renderingCover = { design, width: tape };
      post("thumbnail", { doc: design, width: tape, page: design.page || 0 });
    }
  }
}
function showThumbnail(png) {
  if (!renderingCover) return;
  thumbnails.set(renderingCover.design, { width: renderingCover.width, png });
  renderingCover = null;
  renderCover();
}
function clearCovers() {
  coverObserver.disconnect();
  visibleCovers.clear();
}
function renderSaved() {
  clearCovers();
  const root = $("saved");
  root.replaceChildren();
  const search = $("findDesign").value.trim().toLowerCase();
  const filter = $("designKind").value;
  $("libraryFilters").hidden = !saved.length;
  saved.forEach((design, n) => {
    const kind = design.isTemplate
      ? "template"
      : design.batch || design.items.some((i) => i.numbering)
        ? "batch"
        : "label";
    if (filter && kind !== filter) return;
    const name = design.name || "Untitled design";
    if (
      search &&
      ![
        name,
        design.batch?.source,
        ...design.items.map((i) => (!i.field && !i.linked ? i.value : "")),
      ].some((v) => v?.toLowerCase().includes(search))
    )
      return;
    const row = document.createElement("div");
    row.className = "row";
    const open = document.createElement("button");
    open.className = "open";
    const cover = document.createElement("span");
    cover.className = "cover";
    cover.innerHTML = icon({ label: "tag", template: "file", batch: "batch" }[kind]);
    if (!design.fields?.length) {
      cover.design = design;
      coverObserver.observe(cover);
    }
    const text = document.createElement("span");
    const title = document.createElement("strong");
    title.textContent = name;
    const note = document.createElement("small");
    const meta = [{ label: "Label", template: "Template", batch: "Batch" }[kind]];
    if (design.tapeWidth) meta.push(mm(design.tapeWidth));
    if (design.fields?.length)
      meta.push(design.fields.length + (design.fields.length === 1 ? " field" : " fields"));
    if (kind === "batch") {
      const count = labelCount({ doc: design, copies: design.copies || 1 });
      if (Number.isInteger(count) && count > 0)
        meta.push(count + (count === 1 ? " label" : " labels"));
      else meta.push("Review quantities");
    }
    if (design.review && !design.review.accepted) meta.push("Review import");
    note.textContent = meta.join(" · ");
    text.append(title, note);
    open.append(cover, text);
    open.title = name;
    open.onclick = () => {
      snapshot();
      $("designs").close();
      restore(design);
      if (doc.review && !doc.review.accepted) openReview();
    };
    const del = document.createElement("button");
    del.innerHTML = icon("trash");
    del.title = "Delete design";
    del.setAttribute("aria-label", "Delete " + name);
    del.onclick = () => {
      if (del.textContent !== "Delete?") {
        del.textContent = "Delete?";
        return;
      }
      saved.splice(n, 1);
      persist();
      renderSaved();
    };
    row.append(open, del);
    root.append(row);
  });
  if (!root.childElementCount)
    root.textContent = saved.length
      ? "No designs match this search."
      : "Name your design and choose Save to add it here.";
}
function library() {
  $("findDesign").value = $("designKind").value = "";
  renderSaved();
  if (!$("designs").open) $("designs").showModal();
  if (saved.length) $("findDesign").focus();
}
function setupLibrary() {
  $("designs").onclose = clearCovers;
  $("designKind").onchange = $("findDesign").oninput = renderSaved;
  $("findDesign").onkeydown = (event) => {
    if (event.key !== "Enter" || event.isComposing) return;
    const choices = $("saved").querySelectorAll(".open");
    if (choices.length === 1) choices[0].click();
  };
  $("library").onclick = library;
  $("save").onclick = () => save();
  $("close").onclick = () => $("designs").close();
  $("new").onclick = () => {
    preset("blank");
    $("designs").close();
  };
}
function save(template = false) {
  if (!doc.name.trim()) {
    $("name").focus();
    message("Give the design a name first.");
    return;
  }
  doc.name = doc.name.trim();
  const design = template ? portableTemplate() : copy(capture());
  const existing = saved.findIndex((d) => d.name === doc.name && !!d.isTemplate === template);
  if (existing >= 0) saved[existing] = design;
  else saved.unshift(design);
  persist(true);
}
