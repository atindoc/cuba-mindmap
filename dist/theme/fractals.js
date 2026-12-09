/* One continuous mathematical figure in world space, refined in screen pixels. */
globalThis.cubaFractals = (() => {
  const ns = 'http://www.w3.org/2000/svg';
  const altitude = Math.sqrt(3) / 2;
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('width', '100%');
  svg.setAttribute('height', '100%');
  const path = document.createElementNS(ns, 'path');
  svg.append(path);
  let lastView;

  function draw(layer, theme, view, { width, height }) {
    if (svg.parentNode !== layer) {
      layer.replaceChildren(svg);
      lastView = null;
    }
    const key = [theme, view.x, view.y, view.scale, width, height].join('/');
    if (lastView === key || !width || !height) return;
    lastView = key;
    const triangle = theme === 'sierpinski';
    const period = triangle ? 8 : 9;
    // A periodic address anchors the origin on the fractal. Enlarging the root
    // by one period makes the old root an exact descendant of the new one.
    const reach = Math.max(Math.abs(view.x), Math.abs(width - view.x),
      Math.abs(view.y), Math.abs(height - view.y), 1);
    const base = 720 * view.scale;
    const size = base * period ** Math.ceil(Math.log(16 * reach / base) / Math.log(period));
    const parts = [];
    const point = (x, y) => x.toFixed(2) + ' ' + y.toFixed(2);
    if (triangle) {
      // Child sequence left, right, top gives barycentric weights 4:2:1.
      function gasket(left, bottom, side) {
        const top = bottom - altitude * side;
        if (left > width || left + side < 0 || bottom < 0 || top > height) return;
        if (side <= 5) {
          parts.push('M', point(left, bottom), 'L', point(left + side, bottom),
            ' ', point(left + side / 2, top), 'Z');
          return;
        }
        const half = side / 2;
        gasket(left, bottom, half);
        gasket(left + half, bottom, half);
        gasket(left + half / 2, bottom - altitude * half, half);
      }
      gasket(view.x - size * 2.5 / 7, view.y + size * altitude / 7, size);
    } else {
      // The first and last thirds map back to the original orientation.
      // Alternating them fixes the point one quarter of the way along the base.
      function coast(ax, ay, bx, by, length) {
        const dx = (bx - ax) / 3, dy = (by - ay) / 3;
        const peakX = (ax + bx) / 2 + altitude * dy;
        const peakY = (ay + by) / 2 - altitude * dx;
        // All descendants lie in the triangle formed by endpoints and peak.
        if (Math.min(ax, bx, peakX) > width + 1 || Math.max(ax, bx, peakX) < -1 ||
            Math.min(ay, by, peakY) > height + 1 || Math.max(ay, by, peakY) < -1) return;
        if (length <= 2) {
          parts.push('M', point(ax, ay), 'L', point(bx, by));
          return;
        }
        const third = length / 3;
        coast(ax, ay, ax + dx, ay + dy, third);
        coast(ax + dx, ay + dy, peakX, peakY, third);
        coast(peakX, peakY, bx - dx, by - dy, third);
        coast(bx - dx, by - dy, bx, by, third);
      }
      coast(view.x - size / 4, view.y, view.x + size * .75, view.y, size);
    }
    path.setAttribute('fill', triangle ? '#82a89a' : 'none');
    path.setAttribute('stroke', triangle ? 'none' : '#7998ad');
    path.setAttribute('stroke-linecap', 'round');
    path.setAttribute('stroke-width', '1.5');
    path.setAttribute('d', parts.join(''));
  }

  return { draw };
})();
