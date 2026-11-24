"""Lectura de cotizaciones desde fotos o PDF. Nunca se llama a la API real: se usan el ExtractorFalso y un
cliente de Anthropic falso."""

from __future__ import annotations

import io
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import anthropic
import httpx2
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from app.core.errores import DatosInvalidos
from app.main import create_app
from app.modules.lecturas.archivos import contar_paginas_pdf, detectar_tipo, validar_archivo
from app.modules.lecturas.extractores import (
    BETA_FALLBACK,
    PROMPT_SISTEMA,
    ErrorLectura,
    Extraccion,
    ExtractorClaude,
    ExtractorFalso,
    UsoApi,
    crear_extractor,
)
from app.modules.lecturas.models import Lectura
from app.modules.lecturas.reglas import completar_item
from app.modules.lecturas.schemas import ItemLeido, LecturaExtraida
from app.modules.usuarios.models import Rol
from app.shared.dinero import pesos_desde_texto
from tests.conftest import crear_empresa, crear_settings, crear_usuario, entrar

ESPEJO = "Espejo biselado 4 mm con marco en aluminio"  # segundo ítem de ExtractorFalso


def foto(formato: str = "JPEG", marca: bytes = b"") -> bytes:
    salida = io.BytesIO()
    Image.new("RGB", (64, 48), "white").save(salida, format=formato)
    return salida.getvalue() + marca


def pdf(paginas: int) -> bytes:
    cuerpo = b"".join(b"%d 0 obj << /Type /Page /Parent 1 0 R >> endobj\n" % (i + 2) for i in range(paginas))
    return (
        b"%PDF-1.4\n1 0 obj << /Type /Pages /Count "
        + str(paginas).encode()
        + b" >> endobj\n"
        + cuerpo
        + b"%%EOF"
    )


def subir(c: TestClient, datos: bytes, nombre: str = "foto.jpg", tipo: str = "image/jpeg") -> Any:
    return c.post("/api/lecturas", files={"archivo": (nombre, datos, tipo)})


# ------------------------------------------------------------------ valores colombianos
@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("$1.700.000", 1_700_000),
        ("1.700.000", 1_700_000),
        ("$ 23.443.000", 23_443_000),
        ("2.650.000,00", 2_650_000),
        ("1,700,000", 1_700_000),
        ("650 mil", 650_000),
        ("7 millones", 7_000_000),
        ("7,9 millones", 7_900_000),
        ("1.5 millones", 1_500_000),
        ("un millón", None),
        ("$1.500", 1_500),
        ("ilegible", None),
        ("", None),
        (700_000, 700_000),
        (-1, None),
        (None, None),
    ],
)
def test_pesos_desde_texto(texto: str | int | None, esperado: int | None) -> None:
    assert pesos_desde_texto(texto) == esperado


def test_esquema_normaliza_valores_en_texto() -> None:
    datos = LecturaExtraida.model_validate(
        {
            "cliente": "",
            "empresa": "",
            "fecha": "",
            "emisor": "",
            "moneda": "COP",
            "advertencias": [],
            "items": [
                {
                    "detalle": "x",
                    "medidas": "",
                    "cantidad": "1",
                    "valor": "$1.700.000",
                    "confianza": "alta",
                    "nota": "",
                }
            ],
            "totales": [{"etiqueta": "TOTAL", "valor": "7 millones"}],
        }
    )
    assert datos.items[0].valor == 1_700_000
    assert datos.totales[0].valor == 7_000_000


# ------------------------------------------------------------------ esquema 0.4.0 y reglas de la aplicación
LECTURA_VIEJA = {  # formato guardado en producción antes de la 0.4.0
    "cliente": "Cliente viejo",
    "empresa": "",
    "fecha": "12 nov 2026",
    "emisor": "",
    "moneda": "COP",
    "items": [
        {
            "detalle": "Ventana",
            "medidas": "1x1",
            "cantidad": "1",
            "valor": 100,
            "confianza": "alta",
            "nota": "",
        }
    ],
    "totales": [{"etiqueta": "TOTAL", "valor": 100}],
    "advertencias": ["Validez: 8 días hábiles"],
}


def test_lecturas_viejas_siguen_siendo_validas() -> None:
    datos = LecturaExtraida.model_validate(LECTURA_VIEJA)
    assert datos.tipo_documento == "otro"
    assert datos.fecha_iso is None
    assert datos.condiciones == []
    assert datos.iva is None
    assert datos.items[0].valor_unitario is None


def test_lectura_vieja_guardada_se_ve_por_la_api(app: FastAPI, cliente: TestClient) -> None:
    lectura = subir(cliente, foto()).json()
    with app.state.bd.sesion(escritura=True) as db:
        fila = db.get(Lectura, lectura["id"])
        assert fila is not None
        fila.resultado = LECTURA_VIEJA
        db.commit()
    datos = cliente.get(f"/api/lecturas/{lectura['id']}").json()["resultado"]
    assert datos["cliente"] == "Cliente viejo"
    assert datos["subtotal"] is None
    assert datos["condiciones"] == []


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("2026-11-12", "2026-11-12"),
        (" 2026-11-12 ", "2026-11-12"),
        ("12/11/26", None),  # el modelo debe mandarla normalizada; si no, se descarta
        ("2026-13-40", None),
        (None, None),
        (20261112, None),
    ],
)
def test_fecha_iso(texto: Any, esperado: str | None) -> None:
    assert LecturaExtraida.model_validate({**LECTURA_VIEJA, "fecha_iso": texto}).fecha_iso == esperado


def _item(**cambios: Any) -> ItemLeido:
    base: dict[str, Any] = {
        "detalle": "Vidrio",
        "medidas": "",
        "cantidad": "2 und",
        "cantidad_numero": 2,
        "valor_unitario": 150_000,
        "valor": None,
        "confianza": "alta",
        "nota": "",
    }
    return ItemLeido.model_validate({**base, **cambios})


def test_calcula_valor_de_la_linea() -> None:
    completo = completar_item(_item())
    assert completo.valor == 300_000
    assert completo.nota == "Valor calculado: $150.000 × 2."
    assert completar_item(_item(cantidad_numero=2.5)).valor == 375_000


@pytest.mark.parametrize(
    "cambios", [{"valor_unitario": None}, {"cantidad_numero": None}, {"cantidad_numero": 0}]
)
def test_no_calcula_sin_datos(cambios: dict[str, Any]) -> None:
    item = _item(**cambios)
    assert completar_item(item) == item


def test_total_de_linea_distinto_se_conserva_con_nota() -> None:
    distinto = completar_item(_item(valor=290_000, nota="tachón"))
    assert distinto.valor == 290_000
    assert distinto.confianza == "media"
    assert distinto.nota.startswith("tachón El unitario × cantidad da $300.000")
    assert completar_item(_item(valor=290_000, confianza="baja")).confianza == "baja"
    igual = _item(valor=300_001)  # redondeo de 1 peso: no es diferencia
    assert completar_item(igual) == igual


def test_no_calcula_si_se_pasa_del_maximo() -> None:
    assert completar_item(_item(valor_unitario=999_999_999_999)).valor is None


# ------------------------------------------------------------------ validación local del archivo
def test_detectar_tipo_por_firma() -> None:
    assert detectar_tipo(foto("JPEG")) == "image/jpeg"
    assert detectar_tipo(foto("PNG")) == "image/png"
    assert detectar_tipo(foto("WEBP")) == "image/webp"
    assert detectar_tipo(pdf(2)) == "application/pdf"
    assert detectar_tipo(foto("GIF")) is None
    assert detectar_tipo(b"<html>") is None
    assert contar_paginas_pdf(pdf(3)) == 3


@pytest.mark.parametrize(
    ("datos", "mensaje"),
    [(b"", "vacío"), (b"x" * 2000, "supera"), (b"GIF89a....", "Formato"), (pdf(11), "más de 10 páginas")],
)
def test_validar_archivo_rechaza(datos: bytes, mensaje: str) -> None:
    with pytest.raises(DatosInvalidos, match=mensaje):
        validar_archivo(datos, maximo_bytes=1500 if len(datos) == 2000 else 10**7, maximo_paginas=10)


# ------------------------------------------------------------------ ExtractorClaude con un cliente falso
RESPUESTA_OK = {
    "cliente": "Marta Ríos",
    "empresa": "Diseños",
    "fecha": "12 nov",
    "emisor": "",
    "moneda": "COP",
    "items": [
        {
            "detalle": "Ventana ref 744",
            "medidas": "267x 48.6 alto 139",
            "cantidad": "1",
            "valor": 1700000,
            "confianza": "alta",
            "nota": "",
        }
    ],
    "totales": [{"etiqueta": "TOTAL", "valor": 7000000}],
    "advertencias": [],
}


class ClienteFalso:
    def __init__(
        self, *, stop_reason: str = "end_turn", texto: str | None = None, error: Exception | None = None
    ) -> None:
        self.llamadas: list[tuple[str, dict[str, Any]]] = []
        self._stop, self._texto, self._error = stop_reason, texto, error
        self.messages = SimpleNamespace(create=lambda **kw: self._responder("messages", kw))
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: self._responder("beta", kw)))

    def _responder(self, via: str, kw: dict[str, Any]) -> Any:
        self.llamadas.append((via, kw))
        if self._error:
            raise self._error
        texto = self._texto if self._texto is not None else json.dumps(RESPUESTA_OK)
        return SimpleNamespace(
            stop_reason=self._stop,
            content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=texto)],
            usage=SimpleNamespace(input_tokens=2100, output_tokens=850),
            model=kw["model"],
            _request_id="req_prueba_123",
        )


def extractor(cliente: ClienteFalso, modelo: str = "claude-haiku-5-5") -> ExtractorClaude:
    return ExtractorClaude(cliente, modelo=modelo, effort="low", max_tokens=16000)


def test_claude_lectura_correcta_y_peticion() -> None:
    cliente = ClienteFalso()
    resultado = extractor(cliente).extraer(foto("JPEG"), "image/jpeg")
    assert resultado.datos.items[0].medidas == "267x 48.6 alto 139"
    assert resultado.uso == UsoApi("claude-haiku-5-5", 2100, 850, "req_prueba_123")
    via, kw = cliente.llamadas[0]
    assert via == "messages"  # Haiku: endpoint normal, sin fallback
    assert "betas" not in kw
    assert "fallbacks" not in kw
    assert "thinking" not in kw
    assert kw["model"] == "claude-haiku-5-5"
    assert kw["output_config"]["effort"] == "low"
    assert kw["output_config"]["format"]["type"] == "json_schema"
    assert kw["output_config"]["format"]["schema"]["additionalProperties"] is False
    assert kw["system"] == PROMPT_SISTEMA
    bloques = kw["messages"][0]["content"]
    assert [b["type"] for b in bloques] == ["image", "text"]  # la imagen ANTES de la instrucción
    assert bloques[0]["source"]["media_type"] == "image/jpeg"


def test_claude_pdf_va_como_documento() -> None:
    cliente = ClienteFalso()
    extractor(cliente).extraer(pdf(2), "application/pdf")
    bloque = cliente.llamadas[0][1]["messages"][0]["content"][0]
    assert bloque["type"] == "document"
    assert bloque["source"]["media_type"] == "application/pdf"


def test_prompt_de_sistema_fijo() -> None:
    """Es una constante sin datos variables (fechas del día, empresa...): se puede guardar en caché."""
    assert "{" not in PROMPT_SISTEMA
    for tema in (
        "escritas a mano",
        "filas partidas",
        "millones",
        "NUNCA invente",
        "firmas",
        "ref 744",
        "c/u",
        "Tachones",
        "2 und",
        "12/11/26",
        "NUNCA\n    en `advertencias`",
        "tipo_documento",
    ):
        assert tema in PROMPT_SISTEMA, tema


def test_esquema_exige_todos_los_campos() -> None:
    esquema = extractor(ClienteFalso())._esquema
    assert set(esquema["required"]) == set(LecturaExtraida.model_fields)
    item = esquema["$defs"]["ItemLeido"]
    assert "valor_unitario" in item["required"]
    assert "fecha_iso" in esquema["properties"]


def test_fallback_solo_en_modelos_que_lo_admiten() -> None:
    cliente = ClienteFalso()
    extractor(cliente, "claude-sonnet-5-5").extraer(foto(), "image/jpeg")
    via, kw = cliente.llamadas[0]
    assert via == "beta"
    assert kw["betas"] == [BETA_FALLBACK]
    assert kw["fallbacks"] == "default"


@pytest.mark.parametrize(
    ("cliente", "codigo", "con_uso"),
    [
        (ClienteFalso(stop_reason="refusal", texto=""), "lectura_rechazada", True),
        (ClienteFalso(stop_reason="max_tokens", texto='{"cliente": "corta'), "lectura_incompleta", True),
        (ClienteFalso(texto="esto no es json"), "lectura_ilegible", True),
        (
            ClienteFalso(
                error=anthropic.RateLimitError(
                    "lento",
                    response=httpx2.Response(
                        429, request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
                    ),
                    body=None,
                )
            ),
            "lectura_ocupada",
            False,
        ),
        (
            ClienteFalso(
                error=anthropic.InternalServerError(
                    "caído",
                    response=httpx2.Response(
                        500, request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
                    ),
                    body=None,
                )
            ),
            "lectura_error_api",
            False,
        ),
        (
            ClienteFalso(
                error=anthropic.BadRequestError(
                    "malo",
                    response=httpx2.Response(
                        400, request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
                    ),
                    body=None,
                )
            ),
            "lectura_invalida",
            False,
        ),
        (
            ClienteFalso(
                error=anthropic.BadRequestError(
                    "You have reached your specified API usage limits. You will regain access on 2026-12-01.",
                    response=httpx2.Response(
                        400, request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
                    ),
                    body=None,
                )
            ),
            "lectura_limite_cuenta",
            False,
        ),
        (
            ClienteFalso(
                error=anthropic.APIConnectionError(
                    request=httpx2.Request("POST", "https://api.anthropic.com")
                )
            ),
            "lectura_sin_conexion",
            False,
        ),
    ],
)
def test_claude_errores_tipados(cliente: ClienteFalso, codigo: str, con_uso: bool) -> None:
    with pytest.raises(ErrorLectura) as info:
        extractor(cliente).extraer(foto(), "image/jpeg")
    assert info.value.codigo == codigo
    assert (info.value.uso is not None) == con_uso
    assert info.value.mensaje  # en español, para la persona


def test_extractor_falso_es_determinista() -> None:
    a = ExtractorFalso().extraer(b"abc", "image/png")
    b = ExtractorFalso().extraer(b"abc", "image/png")
    assert a == b
    assert a.datos.tipo_documento == "factura"
    assert a.datos.iva is not None
    assert a.datos.iva.porcentaje == 19


def test_crear_extractor_segun_configuracion(tmp_path: Path) -> None:
    assert crear_extractor(crear_settings(tmp_path, lectura_extractor="auto")) is None
    assert isinstance(crear_extractor(crear_settings(tmp_path)), ExtractorFalso)
    con_clave = crear_extractor(
        crear_settings(tmp_path, lectura_extractor="auto", anthropic_api_key="sk-ant-prueba")
    )
    assert isinstance(con_clave, ExtractorClaude)
    assert con_clave.modelo == "claude-haiku-5-5"


# ------------------------------------------------------------------ flujo por la API
def test_flujo_completo_y_catalogo(cliente: TestClient) -> None:
    cfg = cliente.get("/api/lecturas/config").json()
    assert cfg == {
        "habilitada": True,
        "motivo": None,
        "max_lado": 1568,
        "max_bytes": 8 * 1024 * 1024,
        "limite_mensual": 10,
        "usadas_mes": 0,
        "restantes": 10,
    }
    cliente.post("/api/catalogo", json={"texto": ESPEJO})  # ya estaba en el catálogo
    r = subir(cliente, foto())
    assert r.status_code == 202
    assert r.json()["estado"] == "procesando"
    assert r.json()["restantes"] == 9
    lectura = cliente.get(f"/api/lecturas/{r.json()['id']}").json()
    assert lectura["estado"] == "lista"
    items = lectura["resultado"]["items"]
    assert items[0]["medidas"] == "1.20x1.50=2"
    assert items[0]["catalogo"] is None
    assert items[0]["valor"] == 1_700_000  # 2 × 850.000: lo calcula la aplicación
    assert "Valor calculado" in items[0]["nota"]
    assert items[1]["confianza"] == "media"
    assert items[1]["catalogo"]["texto"] == ESPEJO
    assert lectura["resultado"]["tipo_documento"] == "factura"
    assert lectura["resultado"]["iva"] == {"valor": 380_000, "porcentaje": 19.0}
    assert lectura["resultado"]["condiciones"] == ["Factura válida por 8 días hábiles", "50% de anticipo"]

    agregar = {
        "items": [
            {"detalle": items[0]["detalle"], "precio_base": 1_700_000},
            {"detalle": items[1]["detalle"], "precio_base": 650_000},
        ]
    }
    res = cliente.post(f"/api/lecturas/{lectura['id']}/catalogo", json=agregar).json()
    assert [x["resultado"] for x in res] == ["creado", "ya_existe"]
    nuevo = cliente.get("/api/catalogo", params={"q": "corrediza 5020"}).json()["items"]
    leido = next(p for p in nuevo if p["origen"] == "lectura")
    assert leido["precio_base"] == 1_700_000
    assert leido["lectura_id"] == lectura["id"]
    existente = cliente.get("/api/catalogo", params={"q": "espejo biselado"}).json()["items"][0]
    assert existente["precio_base"] is None  # sin confirmar, no se cambia
    agregar["items"][1]["actualizar_precio"] = True
    res = cliente.post(f"/api/lecturas/{lectura['id']}/catalogo", json=agregar).json()
    assert res[1]["resultado"] == "precio_actualizado"
    assert (
        cliente.get("/api/catalogo", params={"q": "espejo biselado"}).json()["items"][0]["precio_base"]
        == 650_000
    )
    # la lectura ahora marca los dos como existentes
    items = cliente.get(f"/api/lecturas/{lectura['id']}").json()["resultado"]["items"]
    assert all(i["catalogo"] is not None for i in items[:2])


def test_no_reactiva_eliminados_sin_preguntar(cliente: TestClient) -> None:
    espejo = cliente.post("/api/catalogo", json={"texto": ESPEJO}).json()
    cliente.delete(f"/api/catalogo/{espejo['id']}")
    lectura = subir(cliente, foto()).json()
    item = {"detalle": ESPEJO, "precio_base": 1}
    res = cliente.post(f"/api/lecturas/{lectura['id']}/catalogo", json={"items": [item]}).json()
    assert res[0]["resultado"] == "ignorado"
    assert cliente.get("/api/catalogo", params={"q": "espejo biselado"}).json()["total"] == 0
    detalle = cliente.get(f"/api/lecturas/{lectura['id']}").json()["resultado"]["items"][1]["catalogo"]
    assert detalle["ignorado"] is True  # la interfaz pregunta antes de reactivar
    res = cliente.post(
        f"/api/lecturas/{lectura['id']}/catalogo", json={"items": [{**item, "reactivar": True}]}
    ).json()
    assert res[0]["resultado"] == "reactivado"
    assert (
        cliente.get("/api/catalogo", params={"q": "espejo biselado"}).json()["items"][0]["precio_base"] == 1
    )


def test_validacion_de_tipo_y_tamano(app: FastAPI, cliente: TestClient) -> None:
    r = subir(cliente, foto("GIF"), "foto.gif", "image/gif")
    assert r.status_code == 422
    assert "Formato no permitido" in r.json()["error"]["mensaje"]
    r = subir(cliente, b"%PDF-1.4" + b"x" * (9 * 1024 * 1024), "grande.pdf", "application/pdf")
    assert r.status_code == 413
    assert cliente.get("/api/lecturas/config").json()["usadas_mes"] == 0  # no cuentan


def test_limite_mensual(app: FastAPI, cliente: TestClient) -> None:
    sup_empresa = crear_empresa(app, "Plataforma", "plataforma")
    crear_usuario(app, "root", empresa_id=sup_empresa, rol=Rol.SUPERADMIN)
    sup = entrar(app, "root")
    r = sup.put(
        "/api/admin/empresas/1",
        json={
            "nombre": "Aluvidrios del Eje",
            "slug": "aluvidrios",
            "activa": True,
            "lecturas_limite_mensual": 2,
        },
    )
    assert r.json()["lecturas_limite_mensual"] == 2
    assert subir(cliente, foto()).status_code == 202
    # una lectura que falla después de llamar a la API también cuenta
    app.state.extractor = _ExtractorQueFalla()
    falla = subir(cliente, foto()).json()
    assert cliente.get(f"/api/lecturas/{falla['id']}").json()["error_codigo"] == "lectura_rechazada"
    r = subir(cliente, foto())
    assert r.status_code == 429
    assert r.json()["error"]["codigo"] == "limite_lecturas"
    assert "2 lecturas de este mes" in r.json()["error"]["mensaje"]
    assert cliente.get("/api/lecturas/config").json()["restantes"] == 0
    # editar otros datos de la empresa no borra el límite
    sup.put(
        "/api/admin/empresas/1", json={"nombre": "Aluvidrios del Eje", "slug": "aluvidrios", "activa": True}
    )
    assert cliente.get("/api/lecturas/config").json()["limite_mensual"] == 2


class _ExtractorQueFalla:
    modelo = "claude-haiku-5-5"

    def extraer(self, archivo: bytes, mime: str) -> Extraccion:
        raise ErrorLectura(
            "No se pudo leer esta imagen.",
            codigo="lectura_rechazada",
            uso=UsoApi(self.modelo, 1500, 20, "req_x"),
        )


def test_deshabilitada_sin_clave(tmp_path: Path) -> None:
    app = create_app(crear_settings(tmp_path, lectura_extractor="auto"))
    with TestClient(app):
        crear_usuario(app, "admin1")
        c = entrar(app, "admin1")
        cfg = c.get("/api/lecturas/config").json()
        assert cfg["habilitada"] is False
        assert cfg["motivo"] == "La lectura de fotos no está configurada."
        r = subir(c, foto())
        assert r.status_code == 503
        assert r.json()["error"]["codigo"] == "lectura_no_configurada"


def test_la_imagen_no_se_guarda(app: FastAPI, cliente: TestClient, settings: Any) -> None:
    marca = b"MARCA-UNICA-DE-LA-FOTO-9f3c2a"
    lectura = subir(cliente, foto("JPEG", marca)).json()
    assert cliente.get(f"/api/lecturas/{lectura['id']}").json()["estado"] == "lista"
    assert not any(c.name in ("archivo", "contenido", "bytes", "imagen") for c in Lectura.__table__.columns)
    ruta = Path(settings.database_url.removeprefix("sqlite:///"))
    for archivo in ruta.parent.glob(ruta.name + "*"):  # base, -wal y -shm
        assert marca not in archivo.read_bytes()


def test_vendedor_puede_leer_y_uso_registrado(app: FastAPI, cliente: TestClient) -> None:
    crear_usuario(app, "vende", rol=Rol.VENDEDOR)
    v = entrar(app, "vende")
    lectura = subir(v, foto()).json()
    datos = cliente.get(f"/api/lecturas/{lectura['id']}").json()  # el admin de la misma empresa la ve
    assert datos["modelo"] == "falso"
    assert datos["tokens_entrada"] == 0


def test_lectura_interrumpida(app: FastAPI, cliente: TestClient) -> None:
    from datetime import timedelta

    from app.shared.fechas import ahora_utc

    lectura = subir(cliente, foto()).json()
    with app.state.bd.sesion(escritura=True) as db:
        fila = db.get(Lectura, lectura["id"])
        assert fila is not None
        fila.estado = "procesando"
        fila.creada_en = ahora_utc() - timedelta(minutes=11)
        db.commit()
    datos = cliente.get(f"/api/lecturas/{lectura['id']}").json()
    assert datos["estado"] == "error"
    assert datos["error_codigo"] == "lectura_interrumpida"
    assert (
        cliente.post(
            f"/api/lecturas/{lectura['id']}/catalogo", json={"items": [{"detalle": "abc"}]}
        ).status_code
        == 409
    )


class _ExtractorSinSaldo:
    modelo = "claude-haiku-5-5"

    def extraer(self, archivo: bytes, mime: str) -> Extraccion:
        raise ErrorLectura("La lectura de fotos está en pausa.", codigo="lectura_limite_cuenta")


def test_limite_de_la_cuenta_no_descuenta_lecturas(app: FastAPI, cliente: TestClient) -> None:
    app.state.extractor = _ExtractorSinSaldo()
    r = subir(cliente, foto()).json()
    lectura = cliente.get(f"/api/lecturas/{r['id']}").json()
    assert lectura["estado"] == "error"
    assert lectura["error_codigo"] == "lectura_limite_cuenta"
    assert "pausa" in lectura["error"]
    assert cliente.get("/api/lecturas/config").json()["restantes"] == 10


# ------------------------------------------------------------------ rastro de origen (0.4.0)
def test_cotizacion_desde_lectura_queda_vinculada(cliente: TestClient) -> None:
    lectura = subir(cliente, foto()).json()
    antes = cliente.get("/api/catalogo", params={"limit": 200}).json()["total"]
    items = cliente.get(f"/api/lecturas/{lectura['id']}").json()["resultado"]["items"]
    assert (
        cliente.get("/api/catalogo", params={"limit": 200}).json()["total"] == antes
    )  # leer no toca el catálogo
    datos = {
        "cliente": "X",
        "items": [{"detalle": i["detalle"], "valor_unitario": i["valor"]} for i in items],
        "lectura_id": lectura["id"],
    }
    cot = cliente.post("/api/cotizaciones", json=datos)
    assert cot.status_code == 201
    assert cot.json()["lectura_id"] == lectura["id"]
    assert cliente.get(f"/api/lecturas/{lectura['id']}").json()["cotizacion_id"] == cot.json()["id"]
    assert (
        cliente.get("/api/catalogo", params={"limit": 200}).json()["total"] > antes
    )  # al guardar sí aprende
    # editar sin mandar lectura_id no borra el origen, y no se puede cambiar por otra
    otra = subir(cliente, foto()).json()
    editada = cliente.put(
        f"/api/cotizaciones/{cot.json()['id']}", json={"cliente": "Y", "version": 1, "lectura_id": otra["id"]}
    )
    assert editada.json()["lectura_id"] == lectura["id"]
    assert cliente.get(f"/api/lecturas/{otra['id']}").json()["cotizacion_id"] is None
    # una segunda cotización desde la misma lectura no cambia el vínculo de la lectura
    segunda = cliente.post("/api/cotizaciones", json=datos).json()
    assert segunda["lectura_id"] == lectura["id"]
    assert cliente.get(f"/api/lecturas/{lectura['id']}").json()["cotizacion_id"] == cot.json()["id"]
    assert cliente.get("/api/export.json").json()["cotizaciones"][0]["lectura_id"] == lectura["id"]


def test_no_se_vincula_una_lectura_de_otra_empresa(cliente: TestClient, otra_empresa: TestClient) -> None:
    lectura = subir(cliente, foto()).json()
    for id_lectura in (lectura["id"], 99999):
        r = otra_empresa.post(
            "/api/cotizaciones", json={"cliente": "Robo", "items": [], "lectura_id": id_lectura}
        )
        assert r.status_code == 404
        assert r.json()["error"]["mensaje"] == "La lectura de origen no existe."
    assert otra_empresa.get("/api/cotizaciones").json()["total"] == 0
    propia = otra_empresa.post("/api/cotizaciones", json={"cliente": "Propia", "items": []}).json()
    assert propia["numero"] == 1  # el intento fallido no gastó el consecutivo
    r = otra_empresa.put(
        f"/api/cotizaciones/{propia['id']}",
        json={"cliente": "Robo", "version": 1, "lectura_id": lectura["id"]},
    )
    assert r.status_code == 404
    assert otra_empresa.get(f"/api/cotizaciones/{propia['id']}").json()["cliente"] == "Propia"
    assert cliente.get(f"/api/lecturas/{lectura['id']}").json()["cotizacion_id"] is None


def test_catalogo_desde_lectura_nunca_guarda_medidas(cliente: TestClient) -> None:
    lid = subir(cliente, foto()).json()["id"]
    items = [
        {"detalle": "Ventana fija ref 744\n1.20x1.50=2\nCantidad: 2 ventanas", "precio_base": 850_000},
        {"detalle": "1.20x1.50=2", "precio_base": 5},
    ]
    r = cliente.post(f"/api/lecturas/{lid}/catalogo", json={"items": items})
    assert r.status_code == 200, r.text
    assert [x["resultado"] for x in r.json()] == ["creado", "sin_texto"]
    p = cliente.get("/api/catalogo", params={"q": "ventana fija ref 744"}).json()["items"]
    assert [(x["texto"], x["precio_base"]) for x in p] == [("Ventana fija ref 744", 850_000)]
