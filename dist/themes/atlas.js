/* Artwork and telescope imagery are anchored in the same world space as the map. */
globalThis.cubaAtlas = (() => {
  const commons = filename => 'https://commons.wikimedia.org/wiki/Special:FilePath/' + encodeURIComponent(filename) + '?width=1280';
  const galleries = {
    ukiyo: [
      { title: '神奈川冲浪里', src: './themes/artwork/great-wave.webp' },
      { title: '凱風快晴', src: commons('Fine Wind, Clear Morning by Hokusai (Shimane Art Museum).jpg') },
      { title: '甲州石班澤', src: 'https://cameo.mfa.org/images/thumb/0/0a/SC130573-pt.jpg/1200px-SC130573-pt.jpg' },
      { title: '日本橋 白雨', src: 'https://images.metmuseum.org/CRDImages/as/web-large/DP123275.jpg' },
    ],
    monet: [
      { title: '睡莲', src: commons('Monet Water Lilies 1916.jpg') },
      { title: '日出·印象', src: commons('Claude Monet, Impression, soleil levant.jpg') },
      { title: '睡莲池', src: commons('Monet w1901b the water lily pond.jpg') },
    ],
    vangogh: [
      { title: '星月夜', src: commons('Van Gogh - Starry Night - Google Art Project.jpg') },
      { title: '麦田与柏树', src: commons('Wheat-Field-with-Cypresses-(1889)-Vincent-van-Gogh-Met.jpg') },
      { title: '阿尔勒的卧室', src: commons('Vincent van Gogh - The Bedroom - Google Art Project.jpg') },
      { title: '向日葵', src: commons('Sunflowers National Gallery.jpg') },
    ],
  };
  const moon = { kind: 'moon', title: 'LRO 月球影像拼图', src: 'https://svs.gsfc.nasa.gov/vis/a000000/a005000/a005001/moon_mosaic_print.jpg', x: .74, y: .42, width: .30 };
  const nebula = { kind: 'nebula', title: '韦布太空望远镜 · 创生之柱', src: 'https://cdn.esawebb.org/archives/images/screen/weic2216a.jpg', x: .16, y: .28, width: .72 };
  const blackHole = { kind: 'black-hole', title: '事件视界望远镜 · M87*', src: 'https://assets.science.nasa.gov/dynamicimage/assets/science/psd/solar/2023/09/h/hires.jpg?fit=clip&h=1024&w=1024', x: .76, y: .28, width: .28 };
  const giant = { kind: 'giant', title: 'NASA/JPL · KELT-9b 概念图', src: 'https://assets.science.nasa.gov/dynamicimage/assets/science/psd/photojournal/pia/pia21/pia21472/PIA21472.jpg?fit=clip&h=960&w=1280', x: .26, y: .62, width: .60 };
  const space = [[nebula, moon], [blackHole], [giant, moon], [nebula, blackHole], [moon], [giant]];
  const world = {
    cosmos: { width: 1720, height: 1150, entries: space },
    ukiyo: { width: 1320, height: 920, entries: galleries.ukiyo },
    monet: { width: 1360, height: 940, entries: galleries.monet },
    vangogh: { width: 1360, height: 940, entries: galleries.vangogh },
  };
  const tiles = new Map();
  let current = null;

  function imageFor(asset) {
    const image = document.createElement('img');
    image.src = asset.src;
    image.alt = asset.title;
    image.decoding = 'async';
    image.loading = 'lazy';
    image.draggable = false;
    image.referrerPolicy = 'no-referrer';
    image.addEventListener('error', () => image.parentNode?.remove());
    return image;
  }

  function createTile(scene, column, row, spaceTile) {
    const entries = scene.entries;
    const index = ((column + row * (spaceTile ? 5 : 2)) % entries.length + entries.length) % entries.length;
    const tile = document.createElement('div');
    tile.className = spaceTile ? 'atlas-tile space-tile' : 'atlas-tile gallery-tile';
    Object.assign(tile.style, {
      left: (column - .5) * scene.width + 'px', top: (row - .5) * scene.height + 'px',
      width: scene.width + 'px', height: scene.height + 'px',
    });
    if (spaceTile) {
      const colors = ['#95b4df55', '#c0d6fb85', '#e6f3fdc4', '#e4c3a292'];
      let random = (Math.imul(column, 183756721) ^ Math.imul(row, 896112359) ^ 847231) >>> 0;
      const next = () => {
        random = (Math.imul(random, 1664525) + 1013904223) >>> 0;
        return random / 4294967296;
      };
      for (const [group, color] of colors.entries()) {
        const stars = document.createElement('i');
        stars.className = 'atlas-stars';
        stars.style.boxShadow = Array.from({ length: 62 - group * 13 }, () =>
          Math.round(next() * scene.width) + 'px ' + Math.round(next() * scene.height) + 'px ' +
          (group < 2 ? 0 : 1) + 'px ' + (group > 2 ? '.5' : '0') + 'px ' + color
        ).join(',');
        tile.append(stars);
      }
    }
    for (const asset of spaceTile ? entries[index] : [entries[index]]) {
      const frame = document.createElement('figure');
      frame.className = asset.kind ? 'celestial ' + asset.kind : 'gallery-artwork';
      if (asset.kind) Object.assign(frame.style, { left: asset.x * 100 + '%', top: asset.y * 100 + '%', width: asset.width * 100 + '%' });
      const image = imageFor(asset);
      frame.append(image);
      if (!spaceTile) {
        const caption = document.createElement('figcaption');
        caption.textContent = asset.title;
        frame.append(caption);
      }
      tile.append(frame);
    }
    return tile;
  }

  function draw(layer, theme, view, viewport) {
    const scene = world[theme];
    if (current !== theme) {
      layer.replaceChildren();
      tiles.clear();
      current = theme;
    }
    layer.hidden = !scene;
    if (!scene) return;
    layer.style.transform = 'translate(' + view.x + 'px,' + view.y + 'px) scale(' + view.scale + ')';
    const near = new Set();
    const cx = Math.round((viewport.width / 2 - view.x) / view.scale / scene.width);
    const cy = Math.round((viewport.height / 2 - view.y) / view.scale / scene.height);
    const halfWidth = Math.min(3, Math.max(1, Math.ceil(viewport.width / (view.scale * scene.width * 2) + .25)));
    const halfHeight = Math.min(2, Math.max(1, Math.ceil(viewport.height / (view.scale * scene.height * 2) + .25)));
    for (let row = cy - halfHeight; row <= cy + halfHeight; row++) {
      for (let column = cx - halfWidth; column <= cx + halfWidth; column++) {
        const key = column + '/' + row;
        near.add(key);
        if (tiles.has(key)) continue;
        const tile = createTile(scene, column, row, theme === 'cosmos');
        tiles.set(key, tile);
        layer.append(tile);
      }
    }
    for (const [key, tile] of tiles) if (!near.has(key)) {
      tile.remove();
      tiles.delete(key);
    }
  }

  return { draw };
})();
