"use strict";

const mesa = document.querySelector("#mesa");
const endpoint = mesa.dataset.endpoint;
const transiciones = JSON.parse(mesa.dataset.transiciones);
const etiquetas = {
  abierta: "Abierta", en_progreso: "En progreso", cerrada: "Cerrada",
  baja: "Baja", media: "Media", alta: "Alta",
};

const crear = document.querySelector("#crear");
const registro = document.querySelector("#registro");
const filtros = document.querySelector("#filtros");
const lista = document.querySelector("#solicitudes");
const plantilla = document.querySelector("#solicitud");
const bandejaStatus = document.querySelector("#bandeja-status");
const paginacion = document.querySelector("#paginacion");
const anterior = document.querySelector("#anterior");
const siguiente = document.querySelector("#siguiente");
const pagina = document.querySelector("#pagina");
const tamanoPagina = 10;
let desplazamiento = 0;
let cargaActual = 0;

function informar(elemento, mensaje, error = false) {
  elemento.textContent = mensaje;
  elemento.classList.toggle("error", error);
}

async function llamarApi(url, method = "GET", datos) {
  const opciones = { method };
  if (datos !== undefined) {
    opciones.headers = { "Content-Type": "application/json" };
    opciones.body = JSON.stringify(datos);
  }
  let respuesta;
  try {
    respuesta = await fetch(url, opciones);
  } catch {
    throw new Error("No se pudo conectar con el servidor.");
  }
  const cuerpo = await respuesta.json().catch(() => null);
  if (!respuesta.ok || cuerpo === null) {
    throw new Error(cuerpo?.detail ?? "No se pudo completar la operación.");
  }
  return cuerpo;
}

function crearTarjeta(solicitud) {
  const tarjeta = plantilla.content.firstElementChild.cloneNode(true);
  tarjeta.querySelector(".ticket-id").textContent = `#${solicitud.id}`;
  tarjeta.querySelector(".ticket-titulo").textContent = solicitud.titulo;
  tarjeta.querySelector(".ticket-descripcion").textContent = solicitud.descripcion;
  for (const campo of ["estado", "prioridad"]) {
    const distintivo = tarjeta.querySelector(`.ticket-${campo}`);
    distintivo.dataset.value = solicitud[campo];
    distintivo.textContent = etiquetas[solicitud[campo]];
  }
  if (solicitud.ultimo_motivo_reapertura) {
    const motivo = tarjeta.querySelector(".ticket-motivo");
    motivo.textContent = `Último motivo de reapertura: ${solicitud.ultimo_motivo_reapertura}`;
    motivo.hidden = false;
  }

  const prioridad = tarjeta.querySelector(".edit-priority");
  prioridad.elements.prioridad.value = solicitud.prioridad;
  const estado = tarjeta.querySelector(".edit-state");
  for (const destino of transiciones[solicitud.estado]) {
    estado.elements.estado.add(new Option(etiquetas[destino], destino));
  }
  if (solicitud.estado === "cerrada") {
    estado.querySelector(".motivo-campo").hidden = false;
    estado.elements.motivo.required = true;
  } else {
    estado.elements.motivo.disabled = true;
  }

  const detalle = tarjeta.querySelector("details");
  const feedback = tarjeta.querySelector(".ticket-feedback");
  for (const [campo, formulario] of [["prioridad", prioridad], ["estado", estado]]) {
    formulario.addEventListener("submit", async (evento) => {
      evento.preventDefault();
      const datos = Object.fromEntries(new FormData(formulario));
      const botones = tarjeta.querySelectorAll("button");
      botones.forEach((boton) => { boton.disabled = true; });
      informar(feedback, "Guardando…");
      try {
        const actualizada = await llamarApi(`${endpoint}/${solicitud.id}/${campo}`, "PATCH", datos);
        if (!tarjeta.isConnected) return;
        const coincide = [...new FormData(filtros)].every(
          ([filtro, valor]) => !valor || valor === actualizada[filtro],
        );
        const mensaje = `Solicitud #${solicitud.id} actualizada.`;
        if (coincide) {
          const nueva = crearTarjeta(actualizada);
          nueva.querySelector("details").open = detalle.open;
          tarjeta.replaceWith(nueva);
          nueva.querySelector("summary").focus();
          informar(nueva.querySelector(".ticket-feedback"), mensaje);
        } else {
          await cargar(mensaje);
          filtros.elements[campo].focus();
        }
      } catch (error) {
        informar(feedback, error.message, true);
      } finally {
        botones.forEach((boton) => { boton.disabled = false; });
      }
    });
  }
  return tarjeta;
}

async function cargar(mensaje = "") {
  const carga = ++cargaActual;
  const parametros = new URLSearchParams();
  for (const [campo, valor] of new FormData(filtros)) {
    if (valor) parametros.set(campo, valor);
  }
  parametros.set("limite", tamanoPagina + 1);
  parametros.set("desplazamiento", desplazamiento);
  lista.setAttribute("aria-busy", "true");
  lista.inert = true;
  anterior.disabled = true;
  siguiente.disabled = true;
  informar(bandejaStatus, "Cargando solicitudes…");
  try {
    const resultados = await llamarApi(`${endpoint}?${parametros}`);
    if (carga !== cargaActual) return;
    if (!resultados.length && desplazamiento > 0) {
      desplazamiento -= tamanoPagina;
      return cargar(mensaje);
    }
    lista.replaceChildren(...resultados.slice(0, tamanoPagina).map(crearTarjeta));
    paginacion.hidden = desplazamiento === 0 && resultados.length <= tamanoPagina;
    anterior.disabled = desplazamiento === 0;
    siguiente.disabled = resultados.length <= tamanoPagina;
    pagina.textContent = `Página ${desplazamiento / tamanoPagina + 1}`;
    const vacio = resultados.length ? "" : "No hay solicitudes con estos filtros.";
    informar(bandejaStatus, [mensaje, vacio].filter(Boolean).join(" "));
  } catch (error) {
    if (carga !== cargaActual) return;
    lista.replaceChildren();
    paginacion.hidden = true;
    informar(bandejaStatus, error.message, true);
  } finally {
    if (carga === cargaActual) {
      lista.setAttribute("aria-busy", "false");
      lista.inert = false;
    }
  }
}

crear.addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const boton = crear.querySelector("button");
  boton.disabled = true;
  informar(registro, "Registrando…");
  try {
    const datos = Object.fromEntries(new FormData(crear));
    const nueva = await llamarApi(endpoint, "POST", datos);
    crear.reset();
    informar(registro, `Solicitud #${nueva.id} registrada.`);
    await cargar();
  } catch (error) {
    informar(registro, error.message, true);
  } finally {
    boton.disabled = false;
  }
});

filtros.addEventListener("submit", (evento) => evento.preventDefault());
filtros.addEventListener("change", () => {
  desplazamiento = 0;
  cargar();
});
anterior.addEventListener("click", () => {
  desplazamiento -= tamanoPagina;
  cargar();
});
siguiente.addEventListener("click", () => {
  desplazamiento += tamanoPagina;
  cargar();
});
cargar();
