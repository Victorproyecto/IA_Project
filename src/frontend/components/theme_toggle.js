// Botón de tema claro / oscuro (componente de Streamlit, st.components.v2).
//
// Streamlit no permite cambiar el tema desde Python: lo elige el usuario en el menú de ajustes, que lo guarda en el
// navegador (localStorage, clave "stActiveTheme-<ruta>-v2", valor "Light", "Dark" o "System"). Este botón escribe esa
// misma clave y recarga la página. Si una versión futura de Streamlit cambia la clave, el botón deja de tener efecto y
// el tema se sigue pudiendo cambiar desde el menú de ajustes.
//
// La primera vez (sin tema elegido), Streamlit seguiría el del sistema: se guarda el claro, que es el de la aplicación
// por defecto, y si se estaba viendo oscuro se recarga una sola vez.

const THEME_KEY = `stActiveTheme-${window.location.pathname}-v2`;
// Iconos (SVG, iguales en todos los sistemas): la luna lleva al tema oscuro y el sol, al claro
const MOON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z"/></svg>';
const SUN = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4.5"/><path d="M12 1.5v3M12 19.5v3' +
  'M1.5 12h3M19.5 12h3M4.6 4.6l2.1 2.1M17.3 17.3l2.1 2.1M4.6 19.4l2.1-2.1M17.3 6.7l2.1-2.1"/></svg>';

// Tema que se ve ahora: se deduce del fondo de la aplicación (claro u oscuro), como hace Streamlit
function isDark() {
  const app = document.querySelector(".stApp") ?? document.body;
  const [r, g, b] = getComputedStyle(app).backgroundColor.match(/\d+/g).map(Number);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b < 128;
}

export default function ({ parentElement }) {
  if (window.localStorage.getItem(THEME_KEY) === null) {
    window.localStorage.setItem(THEME_KEY, JSON.stringify("Light"));
    if (isDark()) {
      window.location.reload();
      return;
    }
  }
  let button = parentElement.querySelector(".dana-theme");
  if (!button) {
    button = document.createElement("button");
    button.type = "button";
    button.className = "dana-theme";
    button.onclick = () => {
      window.localStorage.setItem(THEME_KEY, JSON.stringify(isDark() ? "Light" : "Dark"));
      window.location.reload();
    };
    parentElement.appendChild(button);
  }
  const dark = isDark();
  button.innerHTML = dark ? SUN : MOON;
  button.title = dark ? "Cambiar a tema claro" : "Cambiar a tema oscuro";
  button.setAttribute("aria-label", button.title);
}
