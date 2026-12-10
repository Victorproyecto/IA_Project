// Mapa de celdas (componente de Streamlit, st.components.v2) dibujado con MapLibre GL JS.
//
// Python envía la cuadrícula como un byte por celda (nivel de riesgo y si se inundó en la DANA) y el
// navegador construye los polígonos: los cuadrados son exactos a cualquier zoom y el clic se resuelve aquí mismo,
// sin volver a enviar el mapa. Datos que recibe (data):
//   grid: {origin: [x0, y0], cell_m, rows, cols, utm_zone, codes (base64)}
//         codes[row * cols + col] = nivel (0 = sin celda, 1 Bajo, 2 Medio, 3 Alto) + 4 * gravedad (0 no inundada,
//         1 Leve, 2 Moderada, 3 Grave). row 0 es la fila sur. zone_id = row * cols + col + 1 (como en grid.py)
//   colors, opacity: color y opacidad de cada nivel; flood_color, flood_opacity: los de lo inundado en la DANA (sin
//         la gravedad de la cuadrícula: la mayor parte no tiene la altura del agua medida)
//   streams: GeoJSON (líneas, WGS84) del cauce principal de cada cuenca, en el sentido del agua (o null): id y
//         principal (se ve siempre; el de una cuenca pequeña, solo si es la de la celda seleccionada)
//   dark: tema oscuro (el mapa de fondo se oscurece y el límite se dibuja claro)
//   selected: zone_id de la celda seleccionada (o null)
//   basins: GeoJSON (polígonos, WGS84) de las cuencas que drenan al área (o null): id, cauce, principal
//   selected_basin: id de la cuenca de la celda seleccionada (o null): su cauce se resalta y, si la celda está dentro
//         de ella (in_basin: su agua baja a ese cauce), se colorea. En el llano o junto al mar es la del cauce más
//         cercano, que no contiene la celda: solo se resalta el cauce
//   show_basins: muestra la capa de cuencas (al pedir "ver la cuenca" desde la ficha)
//   view: {id, center: [lat, lon], zoom, bounds}: el mapa solo se mueve cuando cambia view.id (búsqueda o "ver la
//         cuenca"), no al pulsar; con bounds ([oeste, sur, este, norte]) encuadra ese recuadro
//   card: lo que dice la tarjeta flotante de la celda seleccionada (o null): {place, where, level, color, summary,
//         facts: [{icon ("flood", "dry" o "water"), label, text}]}, en lenguaje llano. Su botón "Ficha técnica"
//         devuelve el evento "details"
//   min_height: alto mínimo del mapa en píxeles (ocupa lo que queda de ventana debajo de él)
// Devuelve a Python el evento "cell" con el zone_id pulsado (0 si se pulsa fuera de las celdas).

const MAPLIBRE_URL = "https://cdn.jsdelivr.net/npm/maplibre-gl@4.7.1/dist/maplibre-gl";
const LEVELS = ["Bajo", "Medio", "Alto"];
// En tema oscuro se invierte el brillo del mapa de OpenStreetMap y se gira el tono 180° para que el agua siga siendo
// azul y la vegetación verde: un mapa de fondo oscuro sin depender de otro proveedor de teselas
const DARK_RASTER = { "raster-brightness-min": 1, "raster-brightness-max": 0, "raster-hue-rotate": 180,
  "raster-saturation": -0.3, "raster-contrast": -0.1 };

function baseStyle(dark) {
  return {
    version: 8,
    sources: {
      osm: {
        type: "raster",
        tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
        tileSize: 256,
        maxzoom: 19,
        attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      },
    },
    layers: [{ id: "osm", type: "raster", source: "osm", paint: dark ? DARK_RASTER : {} }],
  };
}
// Cada casilla del control de capas muestra u oculta una o varias capas del mapa
const LAYERS = [
  { ids: ["cells"], label: "Riesgo de inundación estimado", visible: true },
  { ids: ["observed"], label: "Lo que se inundó en la DANA de 2024", visible: false },
  { ids: ["streams", "streams-casing", "stream-arrows", "basin-selected", "basin-selected-line"],
    label: "Cuencas: de dónde viene el agua", visible: false },
];
// Cauces: azul de agua, con un borde del color del fondo para que se lean sobre las celdas
const STREAM = { light: { color: "#08519C", casing: "#FFFFFF" }, dark: { color: "#9ECAE1", casing: "#1A1C24" } };
// Relleno de la cuenca de la celda seleccionada: un tinte, para que se sigan leyendo los pueblos de debajo
const BASIN_FILL_OPACITY = 0.15;

// --- Carga de MapLibre (una sola vez por página) ---------------------------------------------------------------

let maplibrePromise;

function loadMapLibre() {
  if (window.maplibregl) return Promise.resolve(window.maplibregl);
  maplibrePromise ??= new Promise((resolve, reject) => {
    const css = document.createElement("link");
    css.rel = "stylesheet";
    css.href = `${MAPLIBRE_URL}.css`;
    document.head.appendChild(css);
    const script = document.createElement("script");
    script.src = `${MAPLIBRE_URL}.js`;
    script.onload = () => resolve(window.maplibregl);
    script.onerror = () => reject(new Error("No se ha podido cargar MapLibre (¿sin conexión?)"));
    document.head.appendChild(script);
  });
  return maplibrePromise;
}

// --- UTM (ETRS89, elipsoide GRS80) <-> longitud y latitud --------------------------------------------------------
// Fórmulas de Snyder (USGS, Map Projections: A Working Manual, 1987): error de milímetros dentro del huso.

const A = 6378137;
const F = 1 / 298.257222101;
const E2 = F * (2 - F);
const EP2 = E2 / (1 - E2);
const K0 = 0.9996;
const FALSE_EASTING = 500000;
const RAD = Math.PI / 180;

function centralMeridian(zone) {
  return (zone * 6 - 183) * RAD;
}

function utmToLonLat(x, y, zone) {
  const e1 = (1 - Math.sqrt(1 - E2)) / (1 + Math.sqrt(1 - E2));
  const mu = y / K0 / (A * (1 - E2 / 4 - (3 * E2 ** 2) / 64 - (5 * E2 ** 3) / 256));
  const phi1 = mu + (1.5 * e1 - (27 / 32) * e1 ** 3) * Math.sin(2 * mu)
    + ((21 / 16) * e1 ** 2 - (55 / 32) * e1 ** 4) * Math.sin(4 * mu)
    + ((151 / 96) * e1 ** 3) * Math.sin(6 * mu) + ((1097 / 512) * e1 ** 4) * Math.sin(8 * mu);
  const sin = Math.sin(phi1);
  const cos = Math.cos(phi1);
  const tan = Math.tan(phi1);
  const n1 = A / Math.sqrt(1 - E2 * sin ** 2);
  const t1 = tan ** 2;
  const c1 = EP2 * cos ** 2;
  const r1 = (A * (1 - E2)) / (1 - E2 * sin ** 2) ** 1.5;
  const d = (x - FALSE_EASTING) / (n1 * K0);
  const lat = phi1 - ((n1 * tan) / r1) * (d ** 2 / 2 - ((5 + 3 * t1 + 10 * c1 - 4 * c1 ** 2 - 9 * EP2) * d ** 4) / 24
    + ((61 + 90 * t1 + 298 * c1 + 45 * t1 ** 2 - 252 * EP2 - 3 * c1 ** 2) * d ** 6) / 720);
  const lon = centralMeridian(zone) + (d - ((1 + 2 * t1 + c1) * d ** 3) / 6
    + ((5 - 2 * c1 + 28 * t1 - 3 * c1 ** 2 + 8 * EP2 + 24 * t1 ** 2) * d ** 5) / 120) / cos;
  return [lon / RAD, lat / RAD];
}

function lonLatToUtm(lonDeg, latDeg, zone) {
  const phi = latDeg * RAD;
  const sin = Math.sin(phi);
  const cos = Math.cos(phi);
  const tan = Math.tan(phi);
  const n = A / Math.sqrt(1 - E2 * sin ** 2);
  const t = tan ** 2;
  const c = EP2 * cos ** 2;
  const a = cos * (lonDeg * RAD - centralMeridian(zone));
  const m = A * ((1 - E2 / 4 - (3 * E2 ** 2) / 64 - (5 * E2 ** 3) / 256) * phi
    - ((3 * E2) / 8 + (3 * E2 ** 2) / 32 + (45 * E2 ** 3) / 1024) * Math.sin(2 * phi)
    + ((15 * E2 ** 2) / 256 + (45 * E2 ** 3) / 1024) * Math.sin(4 * phi) - ((35 * E2 ** 3) / 3072) * Math.sin(6 * phi));
  const x = FALSE_EASTING + K0 * n * (a + ((1 - t + c) * a ** 3) / 6 + ((5 - 18 * t + t ** 2 + 72 * c - 58 * EP2) * a ** 5) / 120);
  const y = K0 * (m + n * tan * (a ** 2 / 2 + ((5 - t + 9 * c + 4 * c ** 2) * a ** 4) / 24
    + ((61 - 58 * t + t ** 2 + 600 * c - 330 * EP2) * a ** 6) / 720));
  return [x, y];
}

// --- Geometría de la cuadrícula ----------------------------------------------------------------------------------

function decodeGrid(grid) {
  const binary = atob(grid.codes);
  const codes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) codes[i] = binary.charCodeAt(i);
  // Esquinas de todas las celdas en longitud y latitud: (rows + 1) x (cols + 1) puntos, compartidos entre vecinas
  const corners = new Float64Array((grid.rows + 1) * (grid.cols + 1) * 2);
  const [x0, y0] = grid.origin;
  for (let r = 0; r <= grid.rows; r++) {
    for (let c = 0; c <= grid.cols; c++) {
      const [lon, lat] = utmToLonLat(x0 + c * grid.cell_m, y0 + r * grid.cell_m, grid.utm_zone);
      const i = (r * (grid.cols + 1) + c) * 2;
      corners[i] = lon;
      corners[i + 1] = lat;
    }
  }
  const corner = (r, c) => {
    const i = (r * (grid.cols + 1) + c) * 2;
    return [corners[i], corners[i + 1]];
  };
  return { ...grid, codes, corner };
}

// Celdas por nivel, un cuadrado por celda. Las vecinas comparten exactamente sus esquinas para que la GPU no deje
// huecos de un píxel entre ellas
function cellFeatures(g) {
  const polygons = LEVELS.map(() => []);
  for (let r = 0; r < g.rows; r++) {
    for (let c = 0; c < g.cols; c++) {
      const level = g.codes[r * g.cols + c] & 3;
      if (level > 0) {
        polygons[level - 1].push([[g.corner(r, c), g.corner(r, c + 1), g.corner(r + 1, c + 1), g.corner(r + 1, c),
          g.corner(r, c)]]);
      }
    }
  }
  return {
    type: "FeatureCollection",
    features: polygons.map((coordinates, i) => ({
      type: "Feature", properties: { level: LEVELS[i] }, geometry: { type: "MultiPolygon", coordinates },
    })),
  };
}

// Celdas inundadas en la DANA (cualquier gravedad), un cuadrado por celda
function observedCellFeatures(g) {
  const coordinates = [];
  for (let r = 0; r < g.rows; r++) {
    for (let c = 0; c < g.cols; c++) {
      if (g.codes[r * g.cols + c] >> 2) {
        coordinates.push([[g.corner(r, c), g.corner(r, c + 1), g.corner(r + 1, c + 1), g.corner(r + 1, c),
          g.corner(r, c)]]);
      }
    }
  }
  return {
    type: "FeatureCollection",
    features: [{ type: "Feature", properties: {}, geometry: { type: "MultiPolygon", coordinates } }],
  };
}

function selectedFeature(g, zoneId) {
  if (!zoneId) return { type: "FeatureCollection", features: [] };
  const r = Math.floor((zoneId - 1) / g.cols);
  const c = (zoneId - 1) % g.cols;
  const ring = [g.corner(r, c), g.corner(r, c + 1), g.corner(r + 1, c + 1), g.corner(r + 1, c), g.corner(r, c)];
  return { type: "FeatureCollection", features: [{ type: "Feature", properties: {}, geometry: { type: "Polygon", coordinates: [ring] } }] };
}

function zoneAt(g, lngLat) {
  const [x, y] = lonLatToUtm(lngLat.lng, lngLat.lat, g.utm_zone);
  const c = Math.floor((x - g.origin[0]) / g.cell_m);
  const r = Math.floor((y - g.origin[1]) / g.cell_m);
  if (r < 0 || c < 0 || r >= g.rows || c >= g.cols || (g.codes[r * g.cols + c] & 3) === 0) return 0;
  return r * g.cols + c + 1;
}

// --- Mapa ------------------------------------------------------------------------------------------------------

function matchExpression(property, values, fallback) {
  return ["match", ["get", property], ...Object.entries(values).flat(), fallback];
}

const EMPTY = { type: "FeatureCollection", features: [] };
// Pantalla ancha (ordenador, tableta en horizontal): capas abiertas y tarjeta de la zona arriba a la izquierda. En el
// móvil, las capas empiezan plegadas y la tarjeta va abajo, para no tapar la zona pulsada. La leyenda, siempre arriba
const WIDE_SCREEN = "(min-width: 700px)";
// Alto del mapa: lo que queda de ventana desde su borde superior, menos este margen, para que en el ordenador la página
// no tenga que desplazarse. Nunca menos que data.min_height y, en el móvil, que esta parte de la pantalla
const BOTTOM_GAP_PX = 16;
const NARROW_MIN_SCREEN_SHARE = 0.6;

function basinFilter(id) {
  return ["==", ["get", "id"], id ?? -1];
}

// Los iconos se dibujan al doble de resolución, para que se vean nítidos en pantallas de alta densidad
const ICON_PIXEL_RATIO = 2;

// Flecha (punta hacia la derecha: MapLibre la gira para que apunte en el sentido de la línea), del color del cauce y
// con un borde del color del fondo, más ancha que la línea para que se distinga de ella
function arrowIcon(color, casing) {
  const size = 16 * ICON_PIXEL_RATIO;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  const ctx = canvas.getContext("2d");
  ctx.beginPath();
  ctx.moveTo(size * 0.18, size * 0.16);
  ctx.lineTo(size * 0.86, size * 0.5);
  ctx.lineTo(size * 0.18, size * 0.84);
  ctx.lineTo(size * 0.36, size * 0.5);
  ctx.closePath();
  ctx.lineJoin = "round";
  ctx.lineWidth = 1.5 * ICON_PIXEL_RATIO;
  ctx.strokeStyle = casing;
  ctx.stroke();
  ctx.fillStyle = color;
  ctx.fill();
  return ctx.getImageData(0, 0, size, size);
}

function addLayers(map, g, data) {
  map.addSource("cells", { type: "geojson", data: cellFeatures(g) });
  map.addSource("basins", { type: "geojson", data: data.basins ?? EMPTY });
  map.addSource("streams", { type: "geojson", data: data.streams ?? EMPTY });
  map.addSource("observed", { type: "geojson", data: observedCellFeatures(g) });
  map.addSource("selected", { type: "geojson", data: selectedFeature(g, data.selected) });
  map.addLayer({
    id: "cells", type: "fill", source: "cells",
    paint: { "fill-color": matchExpression("level", data.colors, "#000000"),
      "fill-opacity": matchExpression("level", data.opacity, 0), "fill-antialias": false },
  });
  const theme = data.dark ? "dark" : "light";
  // Lo inundado, celda a celda, encima del riesgo: translúcido, para que se intuya el color de debajo
  map.addLayer({
    id: "observed", type: "fill", source: "observed", layout: { visibility: "none" },
    paint: { "fill-color": data.flood_color, "fill-opacity": data.flood_opacity, "fill-antialias": false },
  });
  // Cuencas: solo la de la celda seleccionada, en azul suave y por debajo de las celdas (dentro del área manda el
  // riesgo; la cuenca se ve sobre todo aguas arriba, fuera de ella), con un contorno fino
  map.addLayer({
    id: "basin-selected", type: "fill", source: "basins", filter: basinFilter(data.selected_basin),
    layout: { visibility: "none" }, paint: { "fill-color": STREAM[theme].color, "fill-opacity": BASIN_FILL_OPACITY },
  }, "cells");
  map.addLayer({
    id: "basin-selected-line", type: "line", source: "basins", filter: basinFilter(data.selected_basin),
    layout: { visibility: "none" }, paint: { "line-color": STREAM[theme].color, "line-width": 1.5, "line-opacity": 0.7 },
  });
  // Cauce principal de cada cuenca, con flechas en el sentido en que baja el agua; con una celda seleccionada, el de su
  // cuenca se resalta y los demás se apagan (streamStyle)
  map.addImage("stream-arrow", arrowIcon(STREAM[theme].color, STREAM[theme].casing),
    { pixelRatio: ICON_PIXEL_RATIO });
  map.addLayer({
    id: "streams-casing", type: "line", source: "streams", layout: { visibility: "none", "line-cap": "round" },
    paint: { "line-color": STREAM[theme].casing, "line-width": 5, "line-opacity": 0.8 },
  });
  map.addLayer({
    id: "streams", type: "line", source: "streams", layout: { visibility: "none", "line-cap": "round" },
    paint: { "line-color": STREAM[theme].color, "line-width": 2.5 },
  });
  map.addLayer({
    id: "stream-arrows", type: "symbol", source: "streams",
    layout: { visibility: "none", "symbol-placement": "line", "symbol-spacing": 120, "icon-image": "stream-arrow",
      "icon-rotation-alignment": "map", "icon-allow-overlap": true, "icon-ignore-placement": true },
  });
  map.addLayer({ id: "selected", type: "line", source: "selected",
    paint: { "line-color": data.dark ? "#FFFFFF" : "#000000", "line-width": 3 } });
  highlightBasin(map, data.selected_basin, data.in_basin);
}

// Cuenca de la celda seleccionada: se colorea y su cauce queda más grueso (aunque sea de una cuenca pequeña); los
// demás cauces, más finos y apagados. Sin celda seleccionada, los cauces de las cuencas principales, todos igual
function highlightBasin(map, id, inBasin) {
  for (const layer of ["basin-selected", "basin-selected-line"]) map.setFilter(layer, basinFilter(inBasin ? id : null));
  const shown = ["any", ["==", ["get", "principal"], true], basinFilter(id)];
  for (const layer of ["streams-casing", "streams", "stream-arrows"]) map.setFilter(layer, shown);
  const pick = (selected, others, all) => (id == null ? all : ["case", ["==", ["get", "id"], id], selected, others]);
  map.setPaintProperty("streams", "line-width", pick(4, 1.5, 2.5));
  map.setPaintProperty("streams", "line-opacity", pick(1, 0.45, 1));
  map.setPaintProperty("streams-casing", "line-width", pick(7, 3.5, 5));
  map.setPaintProperty("streams-casing", "line-opacity", pick(0.8, 0.3, 0.8));
  map.setPaintProperty("stream-arrows", "icon-opacity", pick(1, 0.45, 1));
}

function setLayerVisible(map, layer, visible) {
  for (const id of layer.ids) if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", visible ? "visible" : "none");
  // La leyenda solo explica lo que se ve
  const legendPart = map.getContainer().querySelector(`[data-legend="${layer.ids[0]}"]`);
  if (legendPart) legendPart.hidden = !visible;
  // Sin ninguna capa con leyenda a la vista, la caja de la leyenda tampoco se ve (si no, queda un recuadro vacío)
  const legend = map.getContainer().querySelector(".dana-legend");
  if (legend) legend.hidden = ![...legend.children].some((part) => !part.hidden);
}

function layerControl(map, inputs, state) {
  // Plegable, como en un visor cartográfico: abierto al entrar en pantalla ancha, plegado en el móvil
  const box = document.createElement("details");
  box.className = "maplibregl-ctrl maplibregl-ctrl-group dana-layers";
  box.open = window.matchMedia(WIDE_SCREEN).matches;
  state.layersBox = box;
  const title = document.createElement("summary");
  title.textContent = "Capas";
  box.appendChild(title);
  for (const layer of LAYERS) {
    const label = document.createElement("label");
    const input = document.createElement("input");
    input.type = "checkbox";
    input.checked = layer.visible;
    input.onchange = () => setLayerVisible(map, layer, input.checked);
    inputs[layer.ids[0]] = input;
    label.append(input, ` ${layer.label}`);
    box.appendChild(label);
  }
  return { onAdd: () => box, onRemove: () => box.remove() };
}

function swatch(color, label, opacity = 1) {
  const row = document.createElement("div");
  row.className = "dana-legend-row";
  const box = document.createElement("span");
  box.className = "dana-swatch";
  box.style.background = color;
  box.style.opacity = opacity;
  row.append(box, label);
  return row;
}

function legendControl(data) {
  // Leyenda flotante, sin cifras: qué significa cada color de las capas que se ven
  const box = document.createElement("div");
  box.className = "maplibregl-ctrl dana-legend";
  const risk = document.createElement("div");
  risk.dataset.legend = "cells";
  const riskTitle = document.createElement("strong");
  riskTitle.textContent = "Riesgo estimado";
  risk.appendChild(riskTitle);
  // Con la opacidad del mapa: el color de la leyenda es el que se ve sobre el mapa de fondo
  for (const level of [...LEVELS].reverse()) risk.appendChild(swatch(data.colors[level], level, data.opacity[level]));
  // Lo que no tiene color no es riesgo bajo: no se evalúa (era lo único que solo decía "Cómo leer el mapa")
  const none = swatch("transparent", "Sin color: no se evalúa");
  none.querySelector(".dana-swatch").classList.add("dana-swatch-none");
  none.title = "El mar, los arrozales y el agua permanente (la Albufera, los cauces): el satélite no distingue esa agua "
    + "de la inundación";
  risk.appendChild(none);
  // Cuencas: solo se explican cuando se ven. Lo inundado no lleva leyenda: el nombre de la capa ya lo dice
  const basins = document.createElement("div");
  basins.dataset.legend = "streams";
  basins.hidden = true;
  const basinsTitle = document.createElement("strong");
  basinsTitle.textContent = "Cuencas";
  const lineRow = (className, label) => {
    const row = document.createElement("div");
    row.className = "dana-legend-row";
    const stroke = document.createElement("span");
    stroke.className = className;
    row.append(stroke, label);
    return row;
  };
  basins.append(basinsTitle);
  if (data.streams) basins.append(lineRow("dana-line dana-line-stream", "Cauce: por dónde baja el agua"));
  basins.append(lineRow("dana-swatch dana-swatch-basin", "Cuenca de la celda elegida"));
  box.append(risk, basins);
  return { onAdd: () => box, onRemove: () => box.remove() };
}

function infoCard(state) {
  // Tarjeta flotante de la celda pulsada: lo esencial en lenguaje llano (los números, en la ficha técnica)
  const box = document.createElement("div");
  box.className = "maplibregl-ctrl dana-card";
  box.hidden = true;
  state.cardEl = box;
  return { onAdd: () => box, onRemove: () => box.remove() };
}

// Iconos de los datos de la tarjeta (SVG, iguales en todos los sistemas): olas (se inundó), visto bueno (no se
// inundó) y gota (cauce al que va a parar su agua)
const CARD_ICONS = {
  flood: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 9c2.5 0 2.5-2 5-2s2.5 2 5 2 2.5-2 5-2 2.5 2 5 2' +
    'M2 15c2.5 0 2.5-2 5-2s2.5 2 5 2 2.5-2 5-2 2.5 2 5 2M2 21c2.5 0 2.5-2 5-2s2.5 2 5 2 2.5-2 5-2 2.5 2 5 2"/></svg>',
  dry: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 12.5l5 5L20 6.5"/></svg>',
  water: '<svg viewBox="0 0 24 24" aria-hidden="true"><path class="dana-fill" d="M12 2.5S5 10.2 5 15a7 7 0 0 0 14 0' +
    'c0-4.8-7-12.5-7-12.5z"/></svg>',
};

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function renderCard(state, card) {
  const box = state.cardEl;
  if (!box) return;
  box.replaceChildren();
  box.hidden = false;
  box.classList.toggle("dana-hint", !card);
  box.style.removeProperty("--risk");
  // Sin celda elegida, la tarjeta solo dice qué hacer
  if (!card) {
    box.textContent = "Pulsa en el mapa o busca tu calle para ver el riesgo de esa zona";
    return;
  }
  // El color del nivel marca la tarjeta (franja a la izquierda, etiqueta y medidor)
  box.style.setProperty("--risk", card.color);
  const close = element("button", "dana-card-close", "×");
  close.type = "button";
  close.title = "Cerrar";
  close.setAttribute("aria-label", "Cerrar");
  close.onclick = () => { box.hidden = true; };
  const where = element("div", "dana-card-where", card.where);
  where.hidden = !card.where;

  // Nivel: etiqueta con su color
  const risk = element("div", "dana-card-risk");
  risk.appendChild(element("span", "dana-card-badge", `Riesgo ${card.level.toLowerCase()}`));

  const facts = element("ul", "dana-card-facts");
  for (const fact of card.facts) {
    const item = element("li", `dana-fact dana-fact-${fact.icon}`);
    const icon = element("span", "dana-fact-icon");
    icon.innerHTML = CARD_ICONS[fact.icon];
    const text = element("span");
    text.append(element("span", "dana-fact-label", fact.label), element("span", "dana-fact-text", fact.text));
    item.append(icon, text);
    facts.appendChild(item);
  }

  // La ficha técnica (las cifras) se abre en una ventana: el mapa no se mueve
  const more = element("button", "dana-card-more", "Ficha técnica");
  more.type = "button";
  more.onclick = () => state.trigger?.("details", Date.now());

  box.append(close, element("div", "dana-card-place", card.place), where, risk,
    element("p", "dana-card-summary", card.summary), facts, more);
}

function fitHeight(root, minHeight) {
  // Posición del mapa respecto al principio de la página, aunque se haya desplazado: la de la ventana más lo desplazado
  const scroller = root.closest("[data-testid='stMain']") ?? document.scrollingElement;
  const top = root.getBoundingClientRect().top + (scroller?.scrollTop ?? 0);
  const wide = window.matchMedia(WIDE_SCREEN).matches;
  const floor = wide ? minHeight : Math.max(minHeight, Math.round(NARROW_MIN_SCREEN_SHARE * window.innerHeight));
  root.style.height = `${Math.max(floor, Math.round(window.innerHeight - top - BOTTOM_GAP_PX))}px`;
}

function placeControls(state) {
  // Ordenador: capas abiertas y tarjeta arriba a la izquierda; móvil: capas plegadas y tarjeta abajo
  const wide = window.matchMedia(WIDE_SCREEN).matches;
  if (!state.map || !state.cardControl || state.wide === wide) return;
  state.wide = wide;
  if (state.layersBox) state.layersBox.open = wide;
  state.map.removeControl(state.cardControl);
  state.map.addControl(state.cardControl, wide ? "top-left" : "bottom-left");
}

function moveTo(map, view) {
  if (view.bounds) {
    map.fitBounds([[view.bounds[0], view.bounds[1]], [view.bounds[2], view.bounds[3]]], { padding: 30 });
  } else {
    map.flyTo({ center: [view.center[1], view.center[0]], zoom: view.zoom });
  }
}

function showBasins(state) {
  const layer = LAYERS.find((l) => l.ids[0] === "streams");
  setLayerVisible(state.map, layer, true);
  if (state.inputs?.streams) state.inputs.streams.checked = true;
}

export default async function ({ data, parentElement, setTriggerValue }) {
  let root = parentElement.querySelector(".dana-map");
  if (!root) {
    root = document.createElement("div");
    root.className = "dana-map";
    parentElement.appendChild(root);
  }
  // En otra pestaña el mapa no se ve (ancho 0): se mide al volver a la suya
  if (root.clientWidth) fitHeight(root, data.min_height);
  root.classList.toggle("dana-dark", Boolean(data.dark));
  const state = (root.__dana ??= {});
  state.trigger = setTriggerValue;
  // Streamlit solo guarda la última función de limpieza devuelta: siempre la misma, que quita el mapa actual
  state.cleanup ??= () => {
    state.map?.remove();
    state.map = undefined;
  };
  // MapLibre mide el recuadro una sola vez: si luego cambia de tamaño (columnas que se recolocan, ventana, panel de
  // desarrollo...), el dibujo se quedaría con el tamaño viejo y la escala y el crédito, descolocados
  // Al volver a la pestaña del mapa, este recupera su tamaño y, si se pidió una vista mientras estaba oculto (un
  // municipio pulsado en la pestaña Por municipio), se mueve a ella: encuadrar un mapa oculto no funciona
  state.resizer ??= new ResizeObserver(() => {
    const visible = root.clientWidth > 0;
    if (visible && !state.visible) fitHeight(root, state.minHeight);
    state.visible = visible;
    if (!visible || !state.map) return;
    state.map.resize();
    if (state.pendingView) {
      moveTo(state.map, state.pendingView);
      state.pendingView = undefined;
    }
  });
  state.resizer.observe(root);
  // Al cambiar el tamaño de la ventana (o girar el teléfono), el mapa vuelve a ocupar lo que queda de ventana y, si
  // cambia de ancho a estrecho o al revés, recoloca la tarjeta y las capas
  state.minHeight = data.min_height;
  if (!state.onResize) {
    state.onResize = () => {
      fitHeight(root, state.minHeight);
      placeControls(state);
    };
    window.addEventListener("resize", state.onResize);
  }

  // Misma cuadrícula y mismo tema: solo se actualizan la celda y la cuenca seleccionadas y, si hay una búsqueda nueva
  // o se pide ver una cuenca, la vista
  if (state.map && state.gridCodes === data.grid.codes && state.dark === data.dark) {
    state.data = data;
    state.map.getSource("selected")?.setData(selectedFeature(state.grid, data.selected));
    renderCard(state, data.card);
    if (state.map.getLayer("basin-selected")) highlightBasin(state.map, data.selected_basin, data.in_basin);
    if (data.view.id !== state.viewId) {
      state.viewId = data.view.id;
      if (data.show_basins) showBasins(state);
      if (root.clientWidth) moveTo(state.map, data.view);
      else state.pendingView = data.view;
    }
    return state.cleanup;
  }

  const maplibregl = await loadMapLibre();
  state.cleanup();
  root.removeAttribute("data-map-ready");
  const grid = decodeGrid(data.grid);
  Object.assign(state, { grid, data, gridCodes: data.grid.codes, dark: data.dark, viewId: data.view.id });
  // Vista al crear el mapa: el recuadro pedido (toda el área al entrar, o una cuenca) o, si no hay, centro y zoom
  const bounds = data.view.bounds;
  const view = bounds
    ? { bounds: [[bounds[0], bounds[1]], [bounds[2], bounds[3]]], fitBoundsOptions: { padding: 20 } }
    : { center: [data.view.center[1], data.view.center[0]], zoom: data.view.zoom };
  const map = new maplibregl.Map({
    container: root,
    style: baseStyle(data.dark),
    ...view,
    attributionControl: { compact: false },
    // Con el cursor encima del mapa, la rueda del ratón hace zoom directamente (sin Ctrl). Al bajar por la página con
    // la rueda, conviene apartar el cursor del mapa
    scrollZoom: true,
  });
  state.map = map;
  map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-left");
  map.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-left");
  state.inputs = {};
  map.addControl(layerControl(map, state.inputs, state), "top-right");
  map.addControl(legendControl(data), "top-right");
  state.wide = window.matchMedia(WIDE_SCREEN).matches;
  state.cardControl = infoCard(state);
  map.addControl(state.cardControl, state.wide ? "top-left" : "bottom-left");
  renderCard(state, data.card);
  // Las celdas se añaden en cuanto está el estilo, sin esperar a las teselas del mapa de fondo (vienen de
  // OpenStreetMap). data-map-ready marca que ya se ven las celdas
  // Al terminar de cargar, se vuelve a medir: la cabecera de la página puede no estar del todo dibujada al crear el mapa
  map.once("load", () => fitHeight(root, state.minHeight));
  map.once("style.load", () => {
    addLayers(map, grid, state.data);
    if (state.data.show_basins) showBasins(state);
    const onData = (event) => {
      if (event.sourceId !== "cells" || !map.isSourceLoaded("cells")) return;
      map.off("sourcedata", onData);
      map.once("render", () => root.setAttribute("data-map-ready", "1"));
    };
    map.on("sourcedata", onData);
  });
  map.on("click", (event) => {
    const zone = zoneAt(grid, event.lngLat);
    map.getSource("selected")?.setData(selectedFeature(grid, zone));
    setTriggerValue("cell", zone);
  });
  map.getCanvas().style.cursor = "pointer";
  return state.cleanup;
}
