// Sun card: compass with the path of today and a chart of the sun height. Pure functions, SVG strings.

export const COLORS = ["#378ADD", "#EF9F27", "#1D9E75", "#D4537E", "#7F77DD", "#D85A30"];

const point = (azimuth, radius) => {
  const angle = (azimuth * Math.PI) / 180;
  return `${(150 + radius * Math.sin(angle)).toFixed(1)} ${(150 - radius * Math.cos(angle)).toFixed(1)}`;
};

// The height of the sun is the distance from the rim: on the rim at the horizon, centre at 90°.
const radius = (elevation) => (110 * (90 - Math.max(0, elevation))) / 90;

// overlays: [{color, bearing, range}]
export function compass({ path, overlays, now, labels, title }) {
  const sectors = overlays
    .map((o) => `<path d="M150 150L${point(o.bearing - o.range, 110)}A110 110 0 0 1 ${point(o.bearing + o.range, 110)}Z" fill="${o.color}" fill-opacity=".2"/>`)
    .join("");
  const arrows = overlays.map((o) => `<path d="M150 150L${point(o.bearing, 108)}" stroke="${o.color}" stroke-width="3"/>`).join("");
  const rings = [110, 73, 37].map((r) => `<circle cx="150" cy="150" r="${r}"/>`).join("");
  const day = path.filter(([, , elevation]) => elevation >= 0).map(([, azimuth, elevation]) => point(azimuth, radius(elevation)));
  const track = day.length > 1 ? `<path d="M${day.join("L")}" fill="none" stroke="#BA7517" stroke-width="1.5" stroke-dasharray="4 4"/>` : "";
  const sun = now && now.elevation >= 0 ? `<circle class="sun-now" cx="${point(now.azimuth, radius(now.elevation)).replace(" ", '" cy="')}" r="9" fill="#FFB21A"/>` : "";
  const texts = [[150, 30], [276, 155], [150, 284], [24, 155]].map(([x, y], i) => `<text x="${x}" y="${y}">${labels[i]}</text>`).join("");
  return `<svg class="compass" viewBox="0 0 300 300" role="img"><title>${title}</title>${sectors}
    <g fill="none" stroke="currentColor" stroke-opacity=".18">${rings}</g>${arrows}${track}${sun}
    <g fill="currentColor" font-size="14" text-anchor="middle">${texts}</g></svg>`;
}

const x = (minute) => (10 + (minute / 1440) * 300).toFixed(1);

// rows: [{color, windows: [[from, to]]}], minutes of the day
export function dayChart({ path, rows, minute, title }) {
  const top = Math.max(10, ...path.map((p) => p[2]));
  const horizon = 70;
  const curve = path.filter(([, , e]) => e >= 0).map(([m, , e]) => `${x(m)} ${(horizon - (e / top) * 56).toFixed(1)}`);
  const bars = rows
    .map((row, i) => row.windows.map(([from, to]) => `<rect x="${x(from)}" y="${78 + i * 13}" width="${Math.max(2, x(to) - x(from)).toFixed(1)}" height="10" rx="2" fill="${row.color}" fill-opacity=".8"/>`).join(""))
    .join("");
  const end = 78 + rows.length * 13;
  const hours = [0, 6, 12, 18, 24].map((h) => `<text x="${x(h * 60)}" y="${end + 14}">${h}</text>`).join("");
  return `<svg class="daychart" viewBox="0 0 320 ${end + 20}" role="img"><title>${title}</title>${bars}
    <path d="M10 ${horizon}H310" stroke="currentColor" stroke-opacity=".3"/>
    ${curve.length > 1 ? `<path d="M${curve.join("L")}" fill="none" stroke="#BA7517" stroke-width="2"/>` : ""}
    <path d="M${x(minute)} 8V${end}" stroke="#FFB21A" stroke-width="1.5"/>
    <g fill="currentColor" font-size="11" text-anchor="middle">${hours}</g></svg>`;
}
