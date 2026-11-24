"""Pruebas unitarias de utilidades y reglas de negocio (sin HTTP)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pytest

from app.core.limitador import LimitadorIntentos
from app.core.passwords import Contrasenas, password_temporal
from app.core.seguridad import DatosSesion, GestorSesiones
from app.modules.catalogo.service import clave_de
from app.modules.configuracion.schemas import ConfiguracionNegocio, TextosPdf
from app.modules.configuracion.service import _solo_campos_conocidos
from app.modules.cotizaciones.calculos import suma_items, total_mostrado, total_principal
from app.modules.cotizaciones.documento import resolver_textos
from app.modules.exportacion.service import celda_segura
from app.shared.dinero import formatear_pesos, leer_pesos, sumar
from app.shared.fechas import fecha_corta, sumar_dias_habiles
from app.shared.texto import escapar_like, normalizar, quitar_tildes, terminos_busqueda


@dataclass
class V:
    subtotal: int | None


@dataclass
class F:
    valor: int
    antes_del_total: bool = False


@pytest.mark.parametrize(
    ("valor", "texto"),
    [(0, "$0"), (999, "$999"), (1000, "$1.000"), (23_443_000, "$23.443.000"), (-5000, "-$5.000")],
)
def test_formatear_pesos(valor: int, texto: str) -> None:
    assert formatear_pesos(valor) == texto


def test_formatear_pesos_rechaza_float() -> None:
    with pytest.raises(TypeError):
        formatear_pesos(1.5)  # type: ignore[arg-type]


def test_leer_y_sumar_pesos() -> None:
    assert leer_pesos("$ 23.443.000") == 23_443_000
    assert leer_pesos("abc") is None
    assert sumar([1, None, 2]) == 3


def test_normalizar() -> None:
    assert normalizar("  Arq. Diego   HERNÁNDEZ ") == "arq. diego hernandez"
    assert normalizar("Ventanería ÑANDÚ\tcon\nalfajías") == "ventaneria nandu con alfajias"
    assert quitar_tildes("acción") == "accion"
    assert terminos_busqueda("  Diego   Hernández ") == ["diego", "hernandez"]
    assert terminos_busqueda(None) == []
    assert escapar_like("50%_x") == "50\\%\\_x"


def test_clave_catalogo() -> None:
    assert clave_de("Ventana  NEGRA") == clave_de("ventana negra")
    assert clave_de("ab") is None


def test_fechas() -> None:
    assert fecha_corta(date(2026, 11, 14)) == "14 Nov 2026"
    assert fecha_corta(None) == ""
    assert sumar_dias_habiles(date(2026, 11, 14), 15) == date(2026, 12, 4)  # sábado + 15 hábiles
    assert sumar_dias_habiles(date(2026, 11, 13), 1) == date(2026, 11, 16)  # viernes -> lunes


def test_totales() -> None:
    items = [V(100), V(None), V(50)]
    assert suma_items(items) == 150
    assert total_principal(None, items) == 150
    assert total_principal(0, items) == 0
    assert total_mostrado(150, True, [F(7)]) == 150
    assert total_mostrado(150, False, [F(3, True), F(7), F(8)]) == 7
    assert total_mostrado(150, False, [F(3, True)]) == 150
    assert total_mostrado(150, False, []) == 150


def test_resolver_textos_solo_sobrescribe_claves_validas() -> None:
    cfg = ConfiguracionNegocio()
    textos = resolver_textos(cfg, {"senor": "SEÑORES:", "inventado": "x"})
    assert textos["senor"] == "SEÑORES:"
    assert textos["cc_nit"] == "C.C./NIT:"
    assert "inventado" not in textos
    assert set(textos) == set(TextosPdf.model_fields)


def test_configuracion_tolera_campos_viejos() -> None:
    datos = {"ciudad": "Cali", "viejo": 1, "textos": {"senor": "SR.", "quitado": "x"}}
    cfg = ConfiguracionNegocio.model_validate(_solo_campos_conocidos(datos, ConfiguracionNegocio))
    assert cfg.ciudad == "Cali"
    assert cfg.textos.senor == "SR."


def test_contrasenas_argon2() -> None:
    c = Contrasenas(1, 64, 1)
    h = c.hash("una clave larga")
    assert h.startswith("$argon2id$")
    assert c.verificar(h, "una clave larga")
    assert not c.verificar(h, "otra")
    assert not c.verificar(None, "una clave larga")  # usuario inexistente: hash ficticio
    assert not c.verificar("no-es-un-hash", "x")
    assert Contrasenas(2, 64, 1).necesita_rehash(h)
    temporal = password_temporal()
    assert len(temporal) == 19
    assert temporal.count("-") == 3
    assert password_temporal() != temporal


def test_sesiones_firmadas() -> None:
    g = GestorSesiones("s" * 40, 60)
    token = g.crear(7, 3)
    assert g.leer(token) == DatosSesion(7, 3)
    assert g.leer(token + "x") is None
    assert g.leer(None) is None
    assert g.leer("x" * 600) is None
    assert GestorSesiones("t" * 40, 60).leer(token) is None  # otra llave


def test_limitador() -> None:
    ahora = [0.0]
    lim = LimitadorIntentos(2, 60, reloj=lambda: ahora[0])
    assert lim.registrar("a") == 0
    assert lim.registrar("a") == 0
    assert lim.registrar("a") == 60
    assert lim.registrar("b") == 0
    ahora[0] = 61
    assert lim.registrar("a") == 0


def test_celda_segura() -> None:
    assert celda_segura("=1+1") == "'=1+1"
    assert celda_segura("+57 320") == "'+57 320"
    assert celda_segura("Normal") == "Normal"
    assert celda_segura(5) == 5
