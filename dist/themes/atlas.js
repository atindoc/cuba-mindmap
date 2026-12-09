/* Paintings and easels share the same coordinate system as the room. */
globalThis.cubaAtlas = (() => {
  const galleries = {
    monet: [
      { title: '莫奈 · 睡莲', src: 'https://upload.wikimedia.org/wikipedia/commons/1/14/Claude_Monet_-_Water_Lilies_-_Google_Art_Project.jpg' },
      { title: '莫奈 · 睡莲池', src: 'https://upload.wikimedia.org/wikipedia/commons/7/7e/Claude_Monet%2C_The_Water-Lily_Pond_%28National_Gallery%2C_London%29.jpg' },
      { title: '莫奈 · 喜鹊', src: 'https://upload.wikimedia.org/wikipedia/commons/7/78/Claude_Monet_-_The_Magpie_-_Google_Art_Project.jpg' },
      { title: '莫奈 · 圣拉扎尔车站', src: 'https://www.artic.edu/iiif/2/0f1cc0e0-e42e-be16-3f71-2022da38cb93/full/full/0/default.jpg' },
    ],
    vangogh: [
      { title: '梵高 · 罗讷河上的星夜', src: 'https://upload.wikimedia.org/wikipedia/commons/9/94/Starry_Night_Over_the_Rhone.jpg' },
      { title: '梵高 · 麦田与柏树', src: 'https://images.metmuseum.org/CRDImages/ep/original/DP-42549-001.jpg' },
    ],
  };
  let current = null;

  function createStudio(theme) {
    const room = document.createElement('div');
    room.className = 'artist-studio';
    for (const [index, asset] of galleries[theme].entries()) {
      const frame = document.createElement('figure');
      frame.className = 'studio-painting';
      const image = document.createElement('img');
      image.alt = asset.title;
      image.decoding = 'async';
      image.draggable = false;
      image.referrerPolicy = 'no-referrer';
      image.addEventListener('error', () => {
        const studies = theme === 'monet' ? ['lily-pond', 'evening-pond'] : ['star-hills', 'night-current'];
        image.src = './themes/artwork/' + studies[index % studies.length] + '.svg';
        image.alt = '画室习作';
        const caption = document.createElement('figcaption');
        caption.textContent = '画室习作 · 原作需联网';
        frame.append(caption);
      }, { once: true });
      image.src = asset.src;
      frame.append(image);
      room.append(frame);
    }
    return room;
  }

  function draw(layer, theme, view, viewport) {
    if (current !== theme) {
      layer.replaceChildren();
      current = theme;
      if (Object.hasOwn(galleries, theme)) layer.append(createStudio(theme));
    }
    if (theme === 'cosmos') {
      layer.hidden = false;
      layer.style.transform = '';
      globalThis.cubaCosmos.draw(layer, view, viewport);
      return;
    }
    if (theme === 'sierpinski' || theme === 'koch') {
      layer.hidden = false;
      layer.style.transform = '';
      globalThis.cubaFractals.draw(layer, theme, view, viewport);
      return;
    }
    layer.hidden = !Object.hasOwn(galleries, theme);

  }

  return { draw };
})();
