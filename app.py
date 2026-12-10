"""Interfaz web y API REST de Mesa Ágil."""

import os
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from flask import Flask, abort, current_app, jsonify, render_template, request, url_for
from werkzeug.exceptions import HTTPException

from dominio import (
    TRANSICIONES,
    Estado,
    MotivoRequerido,
    Prioridad,
    TransicionInvalida,
    validar_cambio_estado,
)

ENTERO_SQLITE_MAX = 2**63 - 1


@contextmanager
def conexion():
    with closing(sqlite3.connect(current_app.config["DATABASE"], timeout=5)) as db, db:
        db.row_factory = sqlite3.Row
        yield db


def buscar(db, solicitud_id):
    if 0 < solicitud_id <= ENTERO_SQLITE_MAX:
        fila = db.execute(
            "SELECT * FROM solicitudes WHERE id = ?", (solicitud_id,)
        ).fetchone()
        if fila is not None:
            return dict(fila)
    abort(404, "Solicitud no encontrada.")


def recibir_json(campos):
    if not request.is_json:
        abort(415, "Envía el cuerpo con Content-Type: application/json.")
    datos = request.get_json(silent=True)
    if not isinstance(datos, dict):
        abort(422, "El cuerpo debe ser un objeto JSON válido.")
    extras = sorted(datos.keys() - campos)
    if extras:
        abort(422, f"Campos no reconocidos: {', '.join(extras)}.")
    return datos


def validar_texto(valor, campo, maximo, opcional=False):
    if opcional and valor is None:
        return None
    if not isinstance(valor, str):
        abort(422, f"El campo {campo} debe ser texto.")
    texto = valor.strip()
    if len(texto) > maximo or (not opcional and not texto):
        minimo = 0 if opcional else 1
        abort(422, f"El campo {campo} debe tener entre {minimo} y {maximo} caracteres.")
    try:
        texto.encode("utf-8")
    except UnicodeEncodeError:
        abort(422, f"El campo {campo} contiene caracteres Unicode inválidos.")
    return texto


def validar_opcion(valor, campo, opciones):
    try:
        return opciones(valor)
    except ValueError:
        valores = ", ".join(opcion.value for opcion in opciones)
        abort(422, f"El campo {campo} debe ser uno de los siguientes: {valores}.")


def entero_consulta(campo, predeterminado, minimo, maximo):
    try:
        valor = int(request.args.get(campo, predeterminado))
    except ValueError:
        abort(422, f"El parámetro {campo} debe ser un número entero.")
    if not minimo <= valor <= maximo:
        abort(422, f"El parámetro {campo} está fuera del intervalo permitido.")
    return valor


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        DATABASE=os.environ.get("MESAAGIL_DB", "mesaagil.sqlite3"),
        MAX_CONTENT_LENGTH=32 * 1024,
    )
    if config is not None:
        app.config.update(config)

    with app.app_context(), conexion() as db:
        db.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))

    @app.errorhandler(HTTPException)
    def error_http(error):
        if request.path == "/solicitudes" or request.path.startswith("/solicitudes/"):
            respuesta = error.get_response()
            respuesta.set_data(app.json.dumps({"detail": error.description}))
            respuesta.mimetype = "application/json"
            return respuesta
        return error

    @app.get("/")
    def inicio():
        return render_template("index.html", transiciones={
            actual.value: sorted(destino.value for destino in destinos)
            for actual, destinos in TRANSICIONES.items()
        })

    @app.post("/solicitudes")
    def crear_solicitud():
        datos = recibir_json({"titulo", "descripcion", "prioridad"})
        titulo = validar_texto(datos.get("titulo"), "titulo", 120)
        descripcion = validar_texto(datos.get("descripcion"), "descripcion", 2000)
        prioridad = validar_opcion(
            datos.get("prioridad", Prioridad.MEDIA), "prioridad", Prioridad
        )
        with conexion() as db:
            cursor = db.execute(
                """INSERT INTO solicitudes (titulo, descripcion, prioridad, estado)
                   VALUES (?, ?, ?, ?)""",
                (titulo, descripcion, prioridad.value, Estado.ABIERTA.value),
            )
            solicitud = buscar(db, cursor.lastrowid)
        ubicacion = url_for("consultar_solicitud", solicitud_id=solicitud["id"])
        return jsonify(solicitud), 201, {"Location": ubicacion}

    @app.get("/solicitudes")
    def listar_solicitudes():
        estado = request.args.get("estado")
        prioridad = request.args.get("prioridad")
        if estado is not None:
            estado = validar_opcion(estado, "estado", Estado).value
        if prioridad is not None:
            prioridad = validar_opcion(prioridad, "prioridad", Prioridad).value
        limite = entero_consulta("limite", 20, 1, 100)
        desplazamiento = entero_consulta("desplazamiento", 0, 0, ENTERO_SQLITE_MAX)
        with conexion() as db:
            filas = db.execute(
                """SELECT * FROM solicitudes
                   WHERE (? IS NULL OR estado = ?)
                     AND (? IS NULL OR prioridad = ?)
                   ORDER BY id LIMIT ? OFFSET ?""",
                (estado, estado, prioridad, prioridad, limite, desplazamiento),
            ).fetchall()
        return jsonify([dict(fila) for fila in filas])

    @app.get("/solicitudes/<int:solicitud_id>")
    def consultar_solicitud(solicitud_id):
        with conexion() as db:
            return jsonify(buscar(db, solicitud_id))

    @app.patch("/solicitudes/<int:solicitud_id>/prioridad")
    def cambiar_prioridad(solicitud_id):
        datos = recibir_json({"prioridad"})
        prioridad = validar_opcion(datos.get("prioridad"), "prioridad", Prioridad)
        if solicitud_id > ENTERO_SQLITE_MAX:
            abort(404, "Solicitud no encontrada.")
        with conexion() as db:
            db.execute(
                "UPDATE solicitudes SET prioridad = ? WHERE id = ?",
                (prioridad.value, solicitud_id),
            )
            return jsonify(buscar(db, solicitud_id))

    @app.patch("/solicitudes/<int:solicitud_id>/estado")
    def cambiar_estado(solicitud_id):
        datos = recibir_json({"estado", "motivo"})
        destino = validar_opcion(datos.get("estado"), "estado", Estado)
        motivo = validar_texto(datos.get("motivo"), "motivo", 500, opcional=True)
        with conexion() as db:
            # Bloquea escrituras concurrentes desde la lectura del estado actual.
            db.execute("BEGIN IMMEDIATE")
            solicitud = buscar(db, solicitud_id)
            actual = Estado(solicitud["estado"])
            try:
                motivo = validar_cambio_estado(actual, destino, motivo)
            except MotivoRequerido as error:
                abort(422, str(error))
            except TransicionInvalida as error:
                abort(409, str(error))

            if destino == actual:
                return jsonify(solicitud)
            db.execute(
                """UPDATE solicitudes
                   SET estado = ?, ultimo_motivo_reapertura =
                       COALESCE(?, ultimo_motivo_reapertura)
                   WHERE id = ?""",
                (destino.value, motivo, solicitud_id),
            )
            return jsonify(buscar(db, solicitud_id))

    return app
