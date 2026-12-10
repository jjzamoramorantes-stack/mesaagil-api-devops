import sqlite3

import pytest

from app import create_app


@pytest.fixture
def app(tmp_path):
    return create_app({"TESTING": True, "DATABASE": tmp_path / "pruebas.sqlite3"})


@pytest.fixture
def cliente(app):
    return app.test_client()


def registrar(cliente, prioridad="media", titulo="Error de acceso"):
    respuesta = cliente.post("/solicitudes", json={
        "titulo": titulo, "descripcion": "El formulario devuelve un error.",
        "prioridad": prioridad,
    })
    assert respuesta.status_code == 201
    return respuesta.headers["Location"]


def test_registro_normaliza_textos_y_aplica_valores_predeterminados(cliente):
    respuesta = cliente.post("/solicitudes", json={
        "titulo": "  Error de acceso  ", "descripcion": "\n Contraseña rechazada. ",
    })
    assert respuesta.status_code == 201
    assert respuesta.json == {
        "id": 1, "titulo": "Error de acceso", "descripcion": "Contraseña rechazada.",
        "estado": "abierta", "prioridad": "media", "ultimo_motivo_reapertura": None,
    }
    assert cliente.get(respuesta.headers["Location"]).json == respuesta.json


@pytest.mark.parametrize("datos", [
    [],
    {"titulo": " ", "descripcion": "Detalle"},
    {"titulo": "A" * 121, "descripcion": "Detalle"},
    {"titulo": "\ud800", "descripcion": "Detalle"},
    {"titulo": "Acceso", "descripcion": "A" * 2001},
    {"titulo": "Acceso", "descripcion": None},
    {"titulo": "Acceso", "descripcion": "Detalle", "prioridad": "urgente"},
    {"titulo": "Acceso", "descripcion": "Detalle", "estado": "cerrada"},
])
def test_rechaza_registros_invalidos_sin_insertar(cliente, datos):
    respuesta = cliente.post("/solicitudes", json=datos)
    assert respuesta.status_code == 422
    assert isinstance(respuesta.json["detail"], str)
    assert cliente.get("/solicitudes").json == []


def test_formato_del_cuerpo(cliente):
    assert cliente.post("/solicitudes", data="texto").status_code == 415
    respuesta = cliente.post("/solicitudes", data="{", content_type="application/json")
    assert respuesta.status_code == 422


def test_cambia_prioridad_y_conserva_estado(cliente):
    url = registrar(cliente)
    respuesta = cliente.patch(f"{url}/prioridad", json={"prioridad": "alta"})
    assert respuesta.status_code == 200
    assert respuesta.json["prioridad"] == "alta"
    assert respuesta.json["estado"] == "abierta"
    assert cliente.patch(f"{url}/prioridad", json={"prioridad": "urgente"}).status_code == 422
    assert cliente.get(url).json["prioridad"] == "alta"


def test_listado_combina_filtros_y_pagina(cliente):
    primera = registrar(cliente, "alta", "Primera")
    segunda = registrar(cliente, "alta", "Segunda")
    registrar(cliente, "baja", "Tercera")
    cliente.patch(f"{primera}/estado", json={"estado": "cerrada"})
    respuesta = cliente.get("/solicitudes?prioridad=alta&estado=abierta")
    assert [fila["titulo"] for fila in respuesta.json] == ["Segunda"]
    respuesta = cliente.get("/solicitudes?limite=1&desplazamiento=1")
    assert respuesta.json == [cliente.get(segunda).json]


@pytest.mark.parametrize("consulta", [
    "estado=terminada", "prioridad=urgente", "limite=0", "limite=101",
    "limite=uno", "desplazamiento=-1", "desplazamiento=9223372036854775808",
])
def test_rechaza_filtros_o_paginacion_invalidos(cliente, consulta):
    assert cliente.get(f"/solicitudes?{consulta}").status_code == 422


def test_transiciones_y_persistencia_del_ultimo_motivo(cliente):
    url = registrar(cliente)
    cambios = f"{url}/estado"
    assert cliente.patch(cambios, json={"estado": "en_progreso"}).json["estado"] == "en_progreso"
    assert cliente.patch(cambios, json={"estado": "cerrada"}).json["estado"] == "cerrada"
    respuesta = cliente.patch(cambios, json={"estado": "abierta", "motivo": "  Error recurrente "})
    assert respuesta.status_code == 200
    assert respuesta.json["ultimo_motivo_reapertura"] == "Error recurrente"
    repetida = cliente.patch(cambios, json={"estado": "abierta", "motivo": "Otro texto"})
    assert repetida.json == respuesta.json
    assert cliente.patch(cambios, json={"estado": "cerrada"}).json["estado"] == "cerrada"
    assert cliente.get(url).json["ultimo_motivo_reapertura"] == "Error recurrente"


@pytest.mark.parametrize("datos", [
    {"estado": "abierta"},
    {"estado": "abierta", "motivo": None},
    {"estado": "abierta", "motivo": ""},
    {"estado": "abierta", "motivo": " \t "},
    {"estado": "abierta", "motivo": "A" * 501},
    {"estado": "abierta", "motivo": 7},
])
def test_reapertura_invalida_conserva_el_estado_cerrado(cliente, datos):
    url = registrar(cliente)
    cliente.patch(f"{url}/estado", json={"estado": "cerrada"})
    respuesta = cliente.patch(f"{url}/estado", json=datos)
    assert respuesta.status_code == 422
    assert cliente.get(url).json["estado"] == "cerrada"
    assert cliente.get(url).json["ultimo_motivo_reapertura"] is None


def test_transicion_invalida_devuelve_conflicto(cliente):
    url = registrar(cliente)
    cliente.patch(f"{url}/estado", json={"estado": "cerrada"})
    respuesta = cliente.patch(f"{url}/estado", json={"estado": "en_progreso"})
    assert respuesta.status_code == 409
    assert cliente.get(url).json["estado"] == "cerrada"


def test_rutas_con_identificador_inexistente(cliente):
    assert cliente.get("/solicitudes/999").status_code == 404
    assert cliente.get("/solicitudes/9223372036854775808").status_code == 404
    assert cliente.patch("/solicitudes/999/prioridad", json={"prioridad": "alta"}).status_code == 404
    assert cliente.patch(
        "/solicitudes/9223372036854775808/prioridad", json={"prioridad": "alta"}
    ).status_code == 404
    assert cliente.patch("/solicitudes/999/estado", json={"estado": "cerrada"}).status_code == 404


def test_conserva_datos_al_recrear_la_aplicacion(app, cliente):
    url = registrar(cliente, "alta")
    cliente.patch(f"{url}/estado", json={"estado": "cerrada"})
    reiniciada = create_app({"TESTING": True, "DATABASE": app.config["DATABASE"]})
    assert reiniciada.test_client().get(url).json == cliente.get(url).json


def test_lee_base_existente_de_la_fase_anterior(tmp_path):
    ruta = tmp_path / "anterior.sqlite3"
    db = sqlite3.connect(ruta)
    try:
        db.execute("""CREATE TABLE solicitudes (
            id INTEGER PRIMARY KEY, titulo TEXT NOT NULL, descripcion TEXT NOT NULL,
            prioridad TEXT NOT NULL, estado TEXT NOT NULL, ultimo_motivo_reapertura TEXT
        )""")
        db.execute("INSERT INTO solicitudes VALUES (7, 'Acceso', 'Detalle', 'alta', 'cerrada', NULL)")
        db.commit()
    finally:
        db.close()
    cliente = create_app({"TESTING": True, "DATABASE": ruta}).test_client()
    assert cliente.get("/solicitudes/7").json["estado"] == "cerrada"
    respuesta = cliente.patch("/solicitudes/7/estado", json={"estado": "abierta", "motivo": "Seguimiento"})
    assert respuesta.status_code == 200
    assert respuesta.json["ultimo_motivo_reapertura"] == "Seguimiento"


def test_pagina_inicial_y_recursos_estaticos(cliente):
    respuesta = cliente.get("/")
    assert respuesta.status_code == 200
    assert b'data-endpoint="/solicitudes"' in respuesta.data
    assert b"Registrar solicitud" in respuesta.data
    assert cliente.get("/static/app.js").status_code == 200
    assert cliente.get("/static/styles.css").status_code == 200
    assert cliente.get("/ruta-inexistente").mimetype == "text/html"
