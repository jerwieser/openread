/* The books on a track stand on a line that winds back and forth. Three to a row on a wide
   page, a straight line down the left on a narrow one. The turns are drawn from the measured width. */
const SIDE = 20;
const TURN = 36;
const STROKE = 6;
const LINE = "#212529";
const GAP = 36;
const COLS = 3;

function place(index, colWidth, rowHeight, lineY) {
  const row = Math.floor(index / COLS);
  const column = index % COLS;
  const slot = row % 2 === 0 ? column : COLS - 1 - column;
  return { row, x: SIDE + (slot + 0.5) * colWidth, y: row * rowHeight + lineY };
}

function draw(root) {
  const width = root.getBoundingClientRect().width;
  const items = [...root.querySelectorAll(".track-stop")];
  root.querySelector(".track-path-line")?.remove();
  items.forEach((item) => {
    item.style.cssText = "";
    const cover = item.querySelector(".track-stop-cover");
    const stand = item.querySelector(".track-stop-stand");
    if (cover) cover.style.width = "";
    if (stand) stand.style.height = "";
  });
  root.style.height = "";
  root.classList.remove("is-wound");
  if (!items.length || width < 720) {
    root.classList.add("is-straight");
    return;
  }
  root.classList.remove("is-straight");

  const notes = root.classList.contains("has-notes");
  const skip = root.classList.contains("has-skip");
  const colWidth = (width - 2 * SIDE) / COLS;
  const cover = Math.floor(colWidth - GAP);
  const lineY = Math.round(cover * 1.5) + 20;
  const rowHeight = lineY + (notes ? 210 : 130) + (skip ? 30 : 0);
  const rows = Math.ceil(items.length / COLS);
  const left = STROKE;
  const right = width - STROKE;
  let path = `M${left + TURN} ${lineY}`;
  for (let row = 0; row < rows - 1; row += 1) {
    const y = row * rowHeight + lineY;
    const next = y + rowHeight;
    if (row % 2 === 0) {
      path += `H${right - TURN}A${TURN} ${TURN} 0 0 1 ${right} ${y + TURN}V${next - TURN}A${TURN} ${TURN} 0 0 1 ${right - TURN} ${next}`;
    } else {
      path += `H${left + TURN}A${TURN} ${TURN} 0 0 0 ${left} ${y + TURN}V${next - TURN}A${TURN} ${TURN} 0 0 0 ${left + TURN} ${next}`;
    }
  }
  const last = place(items.length - 1, colWidth, rowHeight, lineY);
  const end = last.row % 2 === 0 ? last.x + colWidth / 2 : last.x - colWidth / 2;
  path += `H${end}`;
  const flag = last.row % 2 === 0 ? 24 : -24;

  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "track-path-line");
  svg.setAttribute("width", String(width));
  svg.setAttribute("height", String(rows * rowHeight));
  svg.setAttribute("aria-hidden", "true");
  svg.innerHTML = `<path d="${path}" fill="none" stroke="${LINE}" stroke-width="${STROKE}" stroke-linecap="round" stroke-linejoin="round"></path><circle cx="${left + TURN}" cy="${lineY}" r="9" fill="${LINE}"></circle><line x1="${end}" y1="${last.y}" x2="${end}" y2="${last.y - 44}" stroke="${LINE}" stroke-width="3" stroke-linecap="round"></line><path d="M${end} ${last.y - 44}l${flag} 8l${-flag} 8Z" fill="${LINE}"></path>`;
  root.prepend(svg);
  root.style.height = `${rows * rowHeight}px`;
  root.classList.add("is-wound");

  items.forEach((item, index) => {
    const spot = place(index, colWidth, rowHeight, lineY);
    item.style.left = `${spot.x - colWidth / 2}px`;
    item.style.width = `${colWidth}px`;
    item.style.top = `${spot.y - lineY}px`;
    const coverLink = item.querySelector(".track-stop-cover");
    const stand = item.querySelector(".track-stop-stand");
    if (coverLink) coverLink.style.width = `${cover}px`;
    if (stand) stand.style.height = `${lineY - STROKE / 2}px`;
  });
}

function watch(root) {
  const paint = () => draw(root);
  paint();
  if ("ResizeObserver" in window) new ResizeObserver(paint).observe(root);
  else window.addEventListener("resize", paint);
}

document.querySelectorAll("#track-path").forEach(watch);
