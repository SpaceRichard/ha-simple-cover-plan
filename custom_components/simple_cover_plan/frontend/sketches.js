// Measurement sketches for the help tab. Numbers refer to the legend below each drawing.
const SUN = "var(--warning-color, #f9a825)";
const BLIND = "var(--primary-color, #03a9f4)";

const mark = (n, x, y) =>
  `<circle cx="${x}" cy="${y}" r="10" fill="${BLIND}"/><text x="${x}" y="${y + 4}" text-anchor="middle" font-size="12" font-weight="700" fill="#fff">${n}</text>`;

// Dimension line with end ticks, horizontal or vertical.
const dim = (x1, y1, x2, y2) => {
  const [tx, ty] = x1 === x2 ? [5, 0] : [0, 5];
  return `<path d="M${x1} ${y1}L${x2} ${y2}M${x1 - tx} ${y1 - ty}L${x1 + tx} ${y1 + ty}M${x2 - tx} ${y2 - ty}L${x2 + tx} ${y2 + ty}" stroke="currentColor" stroke-width="1.2" fill="none"/>`;
};

const sun = (x, y) => `<circle cx="${x}" cy="${y}" r="12" fill="${SUN}"/>`;

const frame = (label, body) =>
  `<svg class="sketch" viewBox="0 0 380 280" role="img" aria-label="${label}">${body}</svg>`;

export function windowSketch(label) {
  return frame(label, `
    <path d="M20 240H350" stroke="currentColor" stroke-width="3"/>
    <path d="M270 30V60M270 170V240" stroke="currentColor" stroke-width="8"/>
    <path d="M270 60V170" stroke="currentColor" stroke-width="2" opacity=".35"/>
    <path d="M270 60V120" stroke="${BLIND}" stroke-width="9"/>
    ${sun(345, 64)}
    <path d="M336 70L270 120L112 240" stroke="${SUN}" stroke-width="2" stroke-dasharray="6 4" fill="none"/>
    ${dim(295, 170, 295, 240)}${mark(1, 295, 205)}
    ${dim(325, 60, 325, 240)}${mark(2, 325, 130)}
    ${dim(112, 258, 270, 258)}${mark(3, 191, 258)}`);
}

export function skylightSketch(label) {
  return frame(label, `
    <path d="M20 240H350" stroke="currentColor" stroke-width="3"/>
    <path d="M288 192V240" stroke="currentColor" stroke-width="8"/>
    <path d="M288 192L250 160M158 83L110 43" stroke="currentColor" stroke-width="8" fill="none"/>
    <path d="M250 160L158 83" stroke="currentColor" stroke-width="2" opacity=".35"/>
    <path d="M204 121L158 83" stroke="${BLIND}" stroke-width="9"/>
    ${sun(262, 40)}
    <path d="M255 50L204 121L118 240" stroke="${SUN}" stroke-width="2" stroke-dasharray="6 4" fill="none"/>
    ${dim(325, 160, 325, 240)}<path d="M252 160H325" stroke="currentColor" stroke-dasharray="3 3"/>${mark(1, 325, 200)}
    <path d="M261 148L169 71" stroke="currentColor" stroke-width="1.2"/><path d="M257 153L265 143M165 76L173 66" stroke="currentColor"/>${mark(2, 222, 115)}
    <path d="M288 192H228" stroke="currentColor" stroke-dasharray="3 3"/>
    <path d="M250 192A38 38 0 0 1 259 168" stroke="currentColor" stroke-width="1.5" fill="none"/>${mark(3, 232, 179)}
    ${dim(118, 258, 250, 258)}<path d="M250 160V258" stroke="currentColor" stroke-dasharray="3 3"/>${mark(4, 184, 258)}`);
}
