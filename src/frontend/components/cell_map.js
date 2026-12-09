// Mapa de celdas (componente de Streamlit, st.components.v2) dibujado con MapLibre GL JS.
//
// Python envía la cuadrícula como un byte por celda (nivel de riesgo y gravedad observada en la DANA) y el
// navegador construye los polígonos: los cuadrados son exactos a cualquier zoom y el clic se resuelve aquí mismo,
// sin volver a enviar el mapa. Datos que recibe (data):
//   grid: {origin: [x0, y0], cell_m, rows, cols, utm_zone, codes (base64)}
//         codes[row * cols + col] = nivel (0 = sin celda, 1 Bajo, 2 Medio, 3 Alto) + 4 * gravedad (0 no inundada,
//         1 Leve, 2 Moderada, 3 Grave). row 0 es la fila sur. zone_id = row * cols + col + 1 (como en grid.py)
//   colors, opacity: color y opacidad de cada nivel; observed_colors, observed_opacity: los de cada gravedad
//   area: GeoJSON (líneas, WGS84) con el límite del área piloto, una línea por comarca
//   dark: tema oscuro (el mapa de fondo se oscurece y el límite se dibuja claro)
//   selected: zone_id de la celda seleccionada (o null)
//   basins: GeoJSON (polígonos, WGS84) de las cuencas que drenan al área (o null): id, cauce, principal (se dibuja)
//   selected_basin: id de la cuenca de la celda seleccionada (o null), que se resalta
//   show_basins: muestra la capa de cuencas (al pedir "ver la cuenca" desde la ficha)
//   view: {id, center: [lat, lon], zoom, bounds}: el mapa solo se mueve cuando cambia view.id (búsqueda o "ver la
//         cuenca"), no al pulsar; con bounds ([oeste, sur, este, norte]) encuadra ese recuadro
//   card: lo que dice la tarjeta flotante de la celda seleccionada (o null): {place, where, level, color, summary,
//         observed, water}, en lenguaje llano
//   height: alto del mapa en píxeles
// Devuelve a Python el evento "cell" con el zone_id pulsado (0 si se pulsa fuera de las celdas).

const MAPLIBRE_URL = "https://cdn.jsdelivr.net/npm/maplibre-gl@4.7.1/dist/maplibre-gl";
const LEVELS = ["Bajo", "Medio", "Alto"];
const SEVERITIES = ["Leve", "Moderada", "Grave"];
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
  { ids: ["basins", "basin-selected"], label: "Cuencas: de dónde viene el agua", visible: false },
  { ids: ["area"], label: "Límite del área estudiada", visible: false },
];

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

// Celdas inundadas en la DANA por gravedad, un cuadrado por celda
function observedCellFeatures(g) {
  const polygons = SEVERITIES.map(() => []);
  for (let r = 0; r < g.rows; r++) {
    for (let c = 0; c < g.cols; c++) {
      const severity = g.codes[r * g.cols + c] >> 2;
      if (severity > 0) {
        polygons[severity - 1].push([[g.corner(r, c), g.corner(r, c + 1), g.corner(r + 1, c + 1), g.corner(r + 1, c),
          g.corner(r, c)]]);
      }
    }
  }
  return {
    type: "FeatureCollection",
    features: polygons.map((coordinates, i) => ({
      type: "Feature", properties: { severity: SEVERITIES[i] }, geometry: { type: "MultiPolygon", coordinates },
    })),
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

function basinFilter(id) {
  return ["==", ["get", "id"], id ?? -1];
}

function addLayers(map, g, data) {
  map.addSource("cells", { type: "geojson", data: cellFeatures(g) });
  map.addSource("basins", { type: "geojson", data: data.basins ?? EMPTY });
  map.addSource("area", { type: "geojson", data: data.area ?? { type: "FeatureCollection", features: [] } });
  map.addSource("observed", { type: "geojson", data: observedCellFeatures(g) });
  map.addSource("selected", { type: "geojson", data: selectedFeature(g, data.selected) });
  map.addLayer({
    id: "cells", type: "fill", source: "cells",
    paint: { "fill-color": matchExpression("level", data.colors, "#000000"),
      "fill-opacity": matchExpression("level", data.opacity, 0), "fill-antialias": false },
  });
  map.addLayer({
    id: "area", type: "line", source: "area", layout: { visibility: "none" },
    paint: { "line-color": data.dark ? "#E0E0E0" : "#333333", "line-width": 1, "line-opacity": 0.8 },
  });
  // Lo inundado, celda a celda con el color de su gravedad, encima de la susceptibilidad
  map.addLayer({
    id: "observed", type: "fill", source: "observed", layout: { visibility: "none" },
    paint: { "fill-color": matchExpression("severity", data.observed_colors, "#000000"),
      "fill-opacity": matchExpression("severity", data.observed_opacity, 0), "fill-antialias": false },
  });
  // Cuencas: solo el contorno (no compiten con los colores de las celdas); la de la celda seleccionada, más gruesa
  const basinColor = data.dark ? "#E0E0E0" : "#2B2B2B";
  map.addLayer({
    id: "basins", type: "line", source: "basins", filter: ["==", ["get", "principal"], true],
    layout: { visibility: "none" },
    paint: { "line-color": basinColor, "line-width": 1.2, "line-dasharray": [3, 2], "line-opacity": 0.8 },
  });
  map.addLayer({
    id: "basin-selected", type: "line", source: "basins", filter: basinFilter(data.selected_basin),
    layout: { visibility: "none" }, paint: { "line-color": basinColor, "line-width": 3 },
  });
  map.addLayer({ id: "selected", type: "line", source: "selected",
    paint: { "line-color": data.dark ? "#FFFFFF" : "#000000", "line-width": 3 } });
}

function setLayerVisible(map, layer, visible) {
  for (const id of layer.ids) if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", visible ? "visible" : "none");
  // La leyenda solo explica lo que se ve
  const legendPart = map.getContainer().querySelector(`[data-legend="${layer.ids[0]}"]`);
  if (legendPart) legendPart.hidden = !visible;
}

function layerControl(map, inputs) {
  // Plegable, como en un visor cartográfico: abierto al entrar, se cierra pulsando el título
  const box = document.createElement("details");
  box.className = "maplibregl-ctrl maplibregl-ctrl-group dana-layers";
  box.open = true;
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
  for (const level of [...LEVELS].reverse()) risk.appendChild(swatch(data.colors[level], level));
  const observed = document.createElement("div");
  observed.dataset.legend = "observed";
  observed.hidden = true;
  const observedTitle = document.createElement("strong");
  observedTitle.textContent = "Inundado en la DANA";
  observed.appendChild(observedTitle);
  for (const severity of [...SEVERITIES].reverse()) observed.appendChild(swatch(data.observed_colors[severity], severity));
  box.append(risk, observed);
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

function renderCard(state, card) {
  const box = state.cardEl;
  if (!box) return;
  box.replaceChildren();
  box.hidden = false;
  box.classList.toggle("dana-hint", !card);
  // Sin celda elegida, la tarjeta solo dice qué hacer
  if (!card) {
    box.textContent = "Pulsa en el mapa o busca tu calle para ver el riesgo de esa zona";
    return;
  }
  const close = document.createElement("button");
  close.className = "dana-card-close";
  close.type = "button";
  close.title = "Cerrar";
  close.textContent = "×";
  close.onclick = () => { box.hidden = true; };
  const place = document.createElement("div");
  place.className = "dana-card-place";
  place.textContent = card.place;
  const where = document.createElement("div");
  where.className = "dana-card-where";
  where.textContent = card.where;
  where.hidden = !card.where;
  const badge = document.createElement("div");
  badge.className = "dana-card-badge";
  badge.style.background = card.color;
  badge.textContent = `Riesgo ${card.level.toUpperCase()}`;
  box.append(close, place, where, badge);
  for (const text of [card.summary, card.observed, card.water]) {
    if (!text) continue;
    const line = document.createElement("p");
    line.textContent = text;
    box.appendChild(line);
  }
  const more = document.createElement("div");
  more.className = "dana-card-more";
  more.textContent = "Más datos en la ficha técnica, debajo del mapa";
  box.appendChild(more);
}

function moveTo(map, view) {
  if (view.bounds) {
    map.fitBounds([[view.bounds[0], view.bounds[1]], [view.bounds[2], view.bounds[3]]], { padding: 30 });
  } else {
    map.flyTo({ center: [view.center[1], view.center[0]], zoom: view.zoom });
  }
}

function showBasins(state) {
  const layer = LAYERS.find((l) => l.ids[0] === "basins");
  setLayerVisible(state.map, layer, true);
  if (state.inputs?.basins) state.inputs.basins.checked = true;
}

export default async function ({ data, parentElement, setTriggerValue }) {
  let root = parentElement.querySelector(".dana-map");
  if (!root) {
    root = document.createElement("div");
    root.className = "dana-map";
    parentElement.appendChild(root);
  }
  root.style.height = `${data.height}px`;
  root.classList.toggle("dana-dark", Boolean(data.dark));
  const state = (root.__dana ??= {});
  // Streamlit solo guarda la última función de limpieza devuelta: siempre la misma, que quita el mapa actual
  state.cleanup ??= () => {
    state.map?.remove();
    state.map = undefined;
  };
  // MapLibre mide el recuadro una sola vez: si luego cambia de tamaño (columnas que se recolocan, ventana, panel de
  // desarrollo...), el dibujo se quedaría con el tamaño viejo y la escala y el crédito, descolocados
  state.resizer ??= new ResizeObserver(() => state.map?.resize());
  state.resizer.observe(root);

  // Misma cuadrícula y mismo tema: solo se actualizan la celda y la cuenca seleccionadas y, si hay una búsqueda nueva
  // o se pide ver una cuenca, la vista
  if (state.map && state.gridCodes === data.grid.codes && state.dark === data.dark) {
    state.data = data;
    state.map.getSource("selected")?.setData(selectedFeature(state.grid, data.selected));
    renderCard(state, data.card);
    if (state.map.getLayer("basin-selected")) state.map.setFilter("basin-selected", basinFilter(data.selected_basin));
    if (data.view.id !== state.viewId) {
      state.viewId = data.view.id;
      if (data.show_basins) showBasins(state);
      moveTo(state.map, data.view);
    }
    return state.cleanup;
  }

  const maplibregl = await loadMapLibre();
  state.cleanup();
  root.removeAttribute("data-map-ready");
  const grid = decodeGrid(data.grid);
  Object.assign(state, { grid, data, gridCodes: data.grid.codes, dark: data.dark, viewId: data.view.id });
  const map = new maplibregl.Map({
    container: root,
    style: baseStyle(data.dark),
    center: [data.view.center[1], data.view.center[0]],
    zoom: data.view.zoom,
    attributionControl: { compact: false },
    // Con el cursor encima del mapa, la rueda del ratón hace zoom directamente (sin Ctrl). Al bajar por la página con
    // la rueda, conviene apartar el cursor del mapa
    scrollZoom: true,
  });
  state.map = map;
  map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-left");
  map.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-left");
  state.inputs = {};
  map.addControl(layerControl(map, state.inputs), "top-right");
  map.addControl(legendControl(data), "bottom-right");
  map.addControl(infoCard(state), "top-left");
  renderCard(state, data.card);
  // Las celdas se añaden en cuanto está el estilo, sin esperar a las teselas del mapa de fondo (vienen de
  // OpenStreetMap). data-map-ready marca que ya se ven las celdas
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
