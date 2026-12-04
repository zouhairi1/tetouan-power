// Etoile a huit branches des zelliges : deux carres superposes
export function pointsEtoile(x, y, r) {
  return Array.from({ length: 16 }, (_, i) => {
    const a = (i * Math.PI) / 8, d = i % 2 ? r * 0.765 : r;
    return `${(x + d * Math.sin(a)).toFixed(1)},${(y - d * Math.cos(a)).toFixed(1)}`;
  }).join(' ');
}
