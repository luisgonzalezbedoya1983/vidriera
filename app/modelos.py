"""Registro de todos los modelos (para que Alembic vea la metadata completa).

Al crear un módulo nuevo con tablas, importe aquí su `models`.
"""

from app.modules.catalogo import models as catalogo  # noqa: F401
from app.modules.configuracion import models as configuracion  # noqa: F401
from app.modules.cotizaciones import models as cotizaciones  # noqa: F401
from app.modules.empresas import models as empresas  # noqa: F401
from app.modules.lecturas import models as lecturas  # noqa: F401
from app.modules.usuarios import models as usuarios  # noqa: F401
from app.shared import secuencias  # noqa: F401
from app.shared.modelos import Base

metadata = Base.metadata
