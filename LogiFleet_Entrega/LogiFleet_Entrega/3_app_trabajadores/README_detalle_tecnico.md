# LogiFleet · App de trabajadores (conductores)

App web sencilla, pensada para usarse desde el teléfono, para que los conductores de la PYME
vean su ruta del día, registren entregas o rechazos y carguen combustible.
Usa la **misma base de datos y el mismo formato** que la app de administración
(NiceGUI + PyMySQL, una página por archivo en `python/`).

## Qué puede hacer el trabajador

| Página | Archivo | Qué hace |
|---|---|---|
| `/login` | `login.py` | Ingreso con correo y clave (solo usuarios activos con rol Conductor). |
| `/` | `Inicio.py` | Resumen de su ruta: vehículo, estado y contadores de paradas. |
| `/mi_ruta` | `Mi_ruta.py` | Iniciar ruta, ver paradas en orden, marcar **Entregado** / **Rechazar** (con motivo) y **Finalizar ruta** (con km final). |
| `/mapa` | `Mapa.py` | Recorrido de la ruta sobre un mapa de Google (Routes API): base → paradas, distancia y tiempo por tramo, paradas coloreadas por resultado y enlace para navegar con Google Maps. |
| `/combustible` | `Combustible.py` | Registrar una carga (litros, precio, odómetro) y ver las últimas cargas. |
| `/salir` | `login.py` | Cierra la sesión. |

Cada acción actualiza las tablas que ya usa el panel de administración (`ruta`, `parada_ruta`,
`orden_despacho`, `historial_estado_orden`, `vehiculo`, `conductor`, `carga_combustible`), por lo
que el administrador ve los cambios al instante. **No se modifica el esquema.**

## Estructura

```
LogiFleet-trabajadores/
├── database/                  scripts SQL (los mismos de la app principal)
├── python/
│   ├── login.py               punto de entrada: login, logout y ui.run
│   ├── db.py                  acceso a MySQL: consultas y acciones (con transacciones)
│   ├── db_demo.py             lo mismo con datos de ejemplo en memoria (modo demo)
│   ├── demo.py                inicia la app en modo demo (sin MySQL)
│   ├── componentes.py         encabezado, control de sesión y avisos compartidos
│   ├── Inicio.py              página /
│   ├── Mi_ruta.py             página /mi_ruta
│   ├── Mapa.py                página /mapa (dibuja el mapa de Google)
│   ├── google_routes.py       llamada a Google Routes API (sin interfaz)
│   └── Combustible.py         página /combustible
├── requirements.txt
└── README.md
```

## Probar rápido sin MySQL (modo demo)

Para ver la app sin instalar ni configurar la base de datos:

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
cd python
python demo.py
```

Abre http://localhost:8081 e ingresa con `jorge.contreras@losaromos.example.com` (ruta en curso) o
`marcela.vidal@losaromos.example.com` (ruta planificada). Clave: `logifleet123`.
Los datos son de ejemplo y viven en memoria: se reinician al detener la app. Esto se logra con
`db_demo.py`, que reemplaza a `db.py` sin tocar las páginas. El mapa necesita las claves de Google (ver más abajo).

## Cómo ejecutar (con MySQL)

1. Crear la base de datos y cargar los scripts (si ya la tienes de la app de administración, se reutiliza):

   ```sql
   CREATE DATABASE logifleet_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   USE logifleet_db;
   SOURCE database/logifleet_estructura_mysql.sql;
   SOURCE database/logifleet_datos_mysql.sql;
   ```

   > Si cargas los scripts por consola, usa `--default-character-set=utf8mb4` para que las tildes se lean bien.

2. Instalar dependencias:

   ```
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   ```

3. Configurar la conexión con variables de entorno (igual que la app principal):
   `LOGIFLEET_DB_HOST`, `LOGIFLEET_DB_PORT`, `LOGIFLEET_DB_USER`, `LOGIFLEET_DB_PASSWORD`, `LOGIFLEET_DB_NAME`.
   Opcionales: `LOGIFLEET_PORT` (por defecto 8081) y `LOGIFLEET_STORAGE_SECRET` (firma de la sesión; cámbiala).

4. Iniciar desde la carpeta `python`:

   ```
   cd python
   python login.py
   ```

   Queda en http://localhost:8081 (la app de administración sigue en el 8080). Desde el teléfono,
   en la misma red WiFi, usa `http://IP-DEL-PC:8081`.

## Mapa con Google Routes API

La página `/mapa` usa **dos APIs de Google**, cada una con su propia clave:

| Variable de entorno | API de Google | Dónde se usa | Restricción recomendada |
|---|---|---|---|
| `LOGIFLEET_GOOGLE_ROUTES_KEY` | Routes API | Servidor (`google_routes.py`): calcula recorrido, distancia y tiempo | Por dirección IP del servidor |
| `LOGIFLEET_GOOGLE_MAPS_KEY` | Maps JavaScript API | Navegador (`Mapa.py`): dibuja el mapa | Por referente HTTP (la URL de la app) |

Pasos en Google Cloud Console: crear un proyecto, activar la facturación (Google la exige aunque
exista cuota gratuita), habilitar *Routes API* y *Maps JavaScript API*, y crear las dos claves.
Sin las claves la app funciona igual: `/mapa` muestra el aviso y la lista de paradas con su enlace de navegación.

Cómo funciona: el punto de salida es la dirección de la empresa (`empresa.direccion_emp`) y las paradas
siguen el orden de `parada_ruta`. Las direcciones se envían como texto y Google las geocodifica, por lo que
**no hace falta agregar latitud/longitud a la base de datos**.

Control de costos: consulta sin tráfico en vivo, sin optimizar el orden y solo con los campos necesarios
(nivel más económico de Routes API); se calcula una vez al abrir `/mapa`. Revisa los precios y la cuota
gratuita vigentes en la consola de Google y define un presupuesto con alertas.

Límites: máximo 26 paradas por ruta (base + 25 intermedias). Para optimizar el orden de visita habría que
activar `optimizeWaypointOrder`, que sube el nivel de facturación; queda como mejora futura.

## Claves de los trabajadores

El script de datos deja `password_hash = 'HASH_DE_PRUEBA_REEMPLAZAR'` en todos los usuarios.

- **Para probar:** mientras el hash sea ese valor, entra con la clave de demostración `logifleet123`
  (se cambia con `LOGIFLEET_CLAVE_DEMO`; déjala vacía para desactivar este acceso).
  Correos de conductores de ejemplo: `jorge.contreras@losaromos.example.com` (ruta en curso),
  `marcela.vidal@losaromos.example.com` (ruta planificada), `cristian.araya@losaromos.example.com`.
- **Para usar claves reales:** guarda el hash SHA-256 desde MySQL:

  ```sql
  UPDATE usuario SET password_hash = SHA2('clave_del_trabajador', 256) WHERE id_usuario = 3;
  ```

> Limitación del MVP: SHA-256 sin sal es suficiente para una demo académica, pero en producción
> conviene usar bcrypt o argon2.
