# Mesa Ágil · Versión 1

**Reto de Testing automatizado y DevOps**

Mesa Ágil es una pyme colombiana ficticia que gestiona solicitudes de soporte. Esta versión integra una interfaz HTML, un servidor Flask y una base de datos SQLite. Desde el navegador se pueden registrar solicitudes, filtrarlas por estado o prioridad y actualizar sus datos.

## Ejecutar en macOS o Linux

Requisito: Python 3.10 o posterior. Descomprime el ZIP, entra en la carpeta `MesaAgil_v1` y ejecuta:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m flask --app app run
```

En Windows PowerShell, crea el entorno con `py -m venv .venv` y actívalo con `.venv\Scripts\Activate.ps1`. Después ejecuta los mismos comandos de instalación y arranque.

Abre [http://127.0.0.1:5000](http://127.0.0.1:5000). Para detener el servidor, presiona **Ctrl+C**. La aplicación está pensada para demostraciones locales con datos ficticios.

Flask crea `mesaagil.sqlite3` en el directorio de ejecución. Las solicitudes se conservan entre reinicios. Para usar una base nueva, indica otro archivo mediante la variable de entorno `MESAAGIL_DB`. La misma variable permite abrir una copia de la base SQLite de la fase anterior, cuyo esquema es compatible.

```bash
MESAAGIL_DB=clase.sqlite3 python -m flask --app app run
```

## Demostración en clase

1. Registra **Error al iniciar sesión** con una descripción. La solicitud empieza en estado **Abierta**.
2. Abre **Gestionar solicitud**, asigna prioridad **Alta** y guarda. Filtra la bandeja por prioridad para localizarla.
3. Cambia el estado a **En progreso** y después a **Cerrada**.
4. Intenta reabrirla escribiendo solo espacios en el motivo. La interfaz muestra el mensaje del servidor y conserva el estado **Cerrada**.
5. Escribe un motivo válido, guarda y recarga la página. Comprueba que la solicitud volvió al estado **Abierta** y conserva el último motivo de reapertura.

| Estado actual | Cambios permitidos |
| --- | --- |
| Abierta | En progreso o Cerrada |
| En progreso | Cerrada |
| Cerrada | Abierta, con motivo obligatorio |

Solicitar el mismo estado por la API devuelve el registro actual sin modificarlo. El motivo queda guardado como parte de la solicitud y se conserva cuando esta vuelve a cerrarse.

## Arquitectura

`templates/index.html` define la interfaz. `static/app.js` envía y recibe JSON usando `fetch`. `app.py` valida las entradas, atiende las rutas REST y ejecuta las operaciones sobre SQLite. `dominio.py` concentra las reglas de transición, y `schema.sql` define la tabla.

El navegador y herramientas como Postman pueden utilizar las mismas operaciones:

| Método y ruta | Operación y datos de entrada |
| --- | --- |
| `POST /solicitudes` | Registra una solicitud con `titulo`, `descripcion` y `prioridad` opcional. Devuelve 201. |
| `GET /solicitudes` | Lista por identificador ascendente. Admite filtros `estado`, `prioridad` y paginación con `limite` y `desplazamiento`. |
| `GET /solicitudes/{id}` | Consulta una solicitud. |
| `PATCH /solicitudes/{id}/prioridad` | Recibe `prioridad` con valor `baja`, `media` o `alta`. |
| `PATCH /solicitudes/{id}/estado` | Recibe `estado` con valor `abierta`, `en_progreso` o `cerrada`. Para reabrir, incluye `motivo`. |

La API devuelve 404 si el identificador no existe, 409 ante una transición inválida y 422 si los datos JSON incumplen una validación. Las escrituras requieren `Content-Type: application/json`.

```bash
curl -i http://127.0.0.1:5000/solicitudes \
  -H 'Content-Type: application/json' \
  --data '{"titulo":"Error de acceso","descripcion":"El portal devuelve un error."}'
```

## Pruebas automatizadas

| Nivel | Archivo | Qué comprueba |
| --- | --- | --- |
| Unitarias | `tests/test_dominio.py` | Motivo obligatorio, normalización y transición prohibida. |
| Integración | `tests/test_api.py` | Rutas Flask con SQLite real, registro, filtros, paginación, prioridad, transiciones, validación, persistencia y compatibilidad con la base anterior. |
| Extremo a extremo | `e2e/test_web.py` | Flujo desde Chromium con el servidor Flask en ejecución, incluidas la reapertura y la navegación por la bandeja. |

Ejecuta las pruebas unitarias y de integración con cobertura:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q --cov=app --cov=dominio --cov-report=term-missing
```

Ejecuta las pruebas de navegador con Playwright:

```bash
python -m pip install playwright
python -m playwright install chromium
python -m pytest -q e2e
```

Si ya tienes un Chromium compatible, puedes indicar el ejecutable con `CHROMIUM_BIN`. Las pruebas usan bases temporales. Las de navegador también inician y detienen su propio servidor en un puerto libre. El porcentaje informado por `pytest-cov` corresponde a las líneas del backend Python.
