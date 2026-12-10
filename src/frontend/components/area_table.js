// Tabla del riesgo por municipio (componente de Streamlit, st.components.v2): la tabla llega hecha desde Python
// (data.html, con sus estilos en styles.css) y aquí solo se hace pulsable. Al pulsar una fila, o al pulsar Intro o la
// barra espaciadora con ella marcada, se envía su nombre (evento "pick") para verla en el mapa.

export default function ({ data, parentElement, setTriggerValue }) {
  let box = parentElement.querySelector(".inundai-areas-box");
  if (!box) {
    box = document.createElement("div");
    box.className = "inundai-areas-box";
    parentElement.appendChild(box);
  }
  // Solo se vuelve a pintar si cambia la tabla (otro orden o tema): así no se pierde el desplazamiento
  if (box.dataset.html !== data.html) {
    box.innerHTML = data.html;
    box.dataset.html = data.html;
  }
  box.onclick = (event) => {
    const row = event.target.closest("tr[data-zona]");
    if (row) setTriggerValue("pick", row.dataset.zona);
  };
  box.onkeydown = (event) => {
    const row = event.target.closest("tr[data-zona]");
    if (row && (event.key === "Enter" || event.key === " ")) {
      event.preventDefault();
      setTriggerValue("pick", row.dataset.zona);
    }
  };
}
