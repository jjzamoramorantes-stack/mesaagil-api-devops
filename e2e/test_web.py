"""Pruebas de extremo a extremo con Chromium y un servidor Flask real."""

import os
from threading import Thread

import pytest
from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

from app import create_app


@pytest.fixture
def servidor(tmp_path):
    app = create_app({"TESTING": True, "DATABASE": tmp_path / "navegador.sqlite3"})
    servidor = make_server("127.0.0.1", 0, app)
    hilo = Thread(target=servidor.serve_forever, daemon=True)
    hilo.start()
    try:
        yield f"http://127.0.0.1:{servidor.server_port}"
    finally:
        servidor.shutdown()
        hilo.join()
        servidor.server_close()


@pytest.fixture
def pagina():
    with sync_playwright() as playwright:
        navegador = playwright.chromium.launch(executable_path=os.environ.get("CHROMIUM_BIN"))
        try:
            yield navegador.new_page()
        finally:
            navegador.close()


def test_registra_prioriza_cierra_y_reabre_en_el_navegador(servidor, pagina):
    pagina.goto(servidor)
    expect(pagina.get_by_text("No hay solicitudes con estos filtros.")).to_be_visible()
    pagina.get_by_label("Título").fill("Falla de acceso")
    pagina.get_by_label("Descripción").fill("Error al abrir el portal.")
    pagina.get_by_role("button", name="Registrar solicitud").click()

    tarjeta = pagina.locator(".ticket").filter(has_text="Falla de acceso")
    expect(tarjeta.locator(".ticket-estado")).to_have_text("Abierta")
    tarjeta.get_by_text("Gestionar solicitud").click()
    tarjeta.get_by_label("Prioridad").select_option("alta")
    tarjeta.get_by_role("button", name="Guardar prioridad").click()
    expect(tarjeta.locator(".ticket-prioridad")).to_have_text("Alta")

    tarjeta.get_by_label("Nuevo estado").select_option("cerrada")
    tarjeta.get_by_role("button", name="Guardar estado").click()
    expect(tarjeta.locator(".ticket-estado")).to_have_text("Cerrada")

    motivo = tarjeta.get_by_label("Motivo de reapertura")
    motivo.fill("   ")
    tarjeta.get_by_role("button", name="Guardar estado").click()
    expect(tarjeta.get_by_text("Registre un motivo para reabrir la solicitud.")).to_be_visible()
    expect(tarjeta.locator(".ticket-estado")).to_have_text("Cerrada")

    motivo.fill("  El error volvió a ocurrir.  ")
    tarjeta.get_by_role("button", name="Guardar estado").click()
    expect(tarjeta.locator(".ticket-estado")).to_have_text("Abierta")
    expect(tarjeta.locator(".ticket-motivo")).to_have_text(
        "Último motivo de reapertura: El error volvió a ocurrir."
    )

    pagina.reload()
    expect(tarjeta.locator(".ticket-motivo")).to_contain_text("El error volvió a ocurrir.")
    pagina.locator("#filtros").get_by_label("Estado").select_option("cerrada")
    expect(pagina.get_by_text("No hay solicitudes con estos filtros.")).to_be_visible()
    pagina.locator("#filtros").get_by_label("Estado").select_option("abierta")
    expect(tarjeta).to_be_visible()


def test_pagina_y_combina_filtros_en_la_bandeja(servidor, pagina):
    for numero in range(1, 12):
        respuesta = pagina.request.post(f"{servidor}/solicitudes", data={
            "titulo": f"Caso {numero:02}",
            "descripcion": "Solicitud de soporte",
            "prioridad": "alta" if numero == 11 else "media",
        })
        assert respuesta.status == 201

    pagina.goto(servidor)
    expect(pagina.locator(".ticket")).to_have_count(10)
    pagina.get_by_role("button", name="Siguiente").click()
    expect(pagina.locator(".ticket")).to_have_count(1)
    expect(pagina.get_by_role("heading", name="Caso 11")).to_be_visible()
    pagina.get_by_role("button", name="Anterior").click()
    expect(pagina.get_by_role("heading", name="Caso 01")).to_be_visible()

    filtros = pagina.locator("#filtros")
    filtros.get_by_label("Prioridad").select_option("alta")
    filtros.get_by_label("Estado").select_option("abierta")
    expect(pagina.locator(".ticket")).to_have_count(1)
    expect(pagina.get_by_role("heading", name="Caso 11")).to_be_visible()
