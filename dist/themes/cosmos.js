/* One sky seen through a moving viewport. The diffuse light is sampled once,
   and the stars are drawn separately at the display's native resolution. */
globalThis.cubaCosmos = (() => {
  const sky = document.createElement('canvas');
  sky.style.cssText = 'display:block;width:100%;height:100%';
  let dust, stars, lastView;
  function makeSky() {
    let seed = 73811;
    function random() {
      seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
      return seed / 4294967296;
    }
    const field = Float32Array.from({ length: 256 * 256 }, random);
    function noise(x, y) {
      const i = Math.floor(x), j = Math.floor(y);
      let u = x - i, v = y - j;
      u *= u * (3 - 2 * u);
      v *= v * (3 - 2 * v);
      const a = (j & 255) << 8, b = ((j + 1) & 255) << 8;
      const left = i & 255, right = (i + 1) & 255;
      return (field[a + left] * (1 - u) + field[a + right] * u) * (1 - v) +
        (field[b + left] * (1 - u) + field[b + right] * u) * v;
    }
    dust = document.createElement('canvas');
    dust.width = 1500;
    dust.height = 900;
    const ctx = dust.getContext('2d');
    const pixels = ctx.createImageData(dust.width, dust.height);
    for (let y = 0; y < dust.height; y++) {
      for (let x = 0; x < dust.width; x++) {
        const u = x / dust.width, v = y / dust.height;
        const grain = noise(u * 18, v * 15) * .46 + noise(u * 49, v * 36) * .27 +
          noise(u * 126, v * 84) * .17 + noise(u * 302, v * 203) * .1;
        const across = v - .83 + u * .65 + .04 * Math.sin(6 * u);
        const band = across + (grain - .5) * .19;
        const halo = Math.exp(-band * band / .038);
        const core = Math.exp(-band * band / .004 - (u - .66) ** 2 / .059);
        const lane = across - .018 * Math.sin(u * 23) + (grain - .52) * .13;
        const transmission = 1 - .88 * Math.exp(-lane * lane / .00032);
        const mist = (halo * .42 + core * .95) * grain ** 1.5 * transmission;
        const index = (y * dust.width + x) * 4;
        pixels.data[index] = 5 + mist * (118 + 136 * core);
        pixels.data[index + 1] = 9 + mist * (141 + 57 * core);
        pixels.data[index + 2] = 20 + mist * (208 - 54 * core);
        pixels.data[index + 3] = 255;
      }
    }
    ctx.putImageData(pixels, 0, 0);
    stars = [];
    for (let i = 0; i < 11500; i++) {
      const u = random();
      const v = i < 4600 ? random() : .83 - u * .65 - .04 * Math.sin(6 * u) +
        (random() + random() + random() - 1.5) * .18;
      const magnitude = random() ** 7;
      stars.push({ u, v, magnitude, warm: random() < .24 });
    }
  }
  function draw(layer, view, viewport) {
    if (!viewport.width || !viewport.height) return;
    if (sky.parentNode !== layer) layer.replaceChildren(sky);
    const { width, height, ratio = 1 } = viewport;
    const key = [width, height, ratio, view.x, view.y, view.scale].join('/');
    if (lastView === key) return;
    lastView = key;
    if (!dust) makeSky();
    const w = Math.round(width * ratio), h = Math.round(height * ratio);
    if (sky.width !== w || sky.height !== h) { sky.width = w; sky.height = h; }
    const ctx = sky.getContext('2d');
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    // Distant scenery moves slowly. The overscan covers even the furthest pan.
    const zoom = 1.17 + .055 * Math.tanh(Math.log(view.scale));
    const scale = Math.max(width / dust.width, height / dust.height) * zoom;
    const sw = dust.width * scale, sh = dust.height * scale;
    const x = (width - sw) * (.5 - .45 * Math.tanh((view.x - width / 2) / (width * 2)));
    const y = (height - sh) * (.5 - .45 * Math.tanh((view.y - height / 2) / (height * 2)));
    ctx.drawImage(dust, x, y, sw, sh);
    for (const star of stars) {
      const sx = x + star.u * sw, sy = y + star.v * sh;
      if (sx < -4 || sy < -4 || sx > width + 4 || sy > height + 4) continue;
      const r = (.28 + star.magnitude * .85) * Math.sqrt(scale);
      ctx.globalAlpha = .22 + .7 * star.magnitude;
      ctx.fillStyle = star.warm ? '#ffdfb6' : '#d2e3ff';
      ctx.fillRect(sx - r / 2, sy - r / 2, r, r);
      if (star.magnitude > .976) {
        ctx.globalAlpha = .17;
        ctx.fillRect(sx - 2.8 * r, sy - .3 * r, r * 5.6, .6 * r);
        ctx.fillRect(sx - .3 * r, sy - 2.8 * r, .6 * r, r * 5.6);
      }
    }
    ctx.globalAlpha = 1;
  }
  return { draw };
})();
