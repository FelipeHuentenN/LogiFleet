# LogiFleet · Guía de instalación y uso

Plataforma de gestión logística para PYMES con flota propia. Este paquete reúne **dos aplicaciones que comparten una misma base de datos MySQL**:

| Aplicación | Quién la usa | Dónde se usa | Dirección |
|---|---|---|---|
| **Panel de administración** | Administrador / despachador | Computador | `http://localhost:8080` |
| **App de trabajadores** | Conductores | Celular (también funciona en computador) | `http://IP-DEL-PC:8081` |

Ambas están hechas en Python con NiceGUI y se conectan a la base `logifleet_db` en MySQL.

---

## 1. Cómo funciona

```
 CELULAR del conductor              NAVEGADOR del administrador
 (app de trabajadores)              (panel de administración)
          │                                    │
          │ WiFi                               │
          │ http://IP-DEL-PC:8081              │ http://localhost:8080
          ▼                                    ▼
 ┌──────────────────────────────────────────────────────┐
 │  COMPUTADOR (servidor)                               │
 │  ┌────────────────────┐    ┌───────────────────────┐ │
 │  │ App trabajadores   │    │ Panel administración  │ │
 │  │       :8081        │    │         :8080         │ │
 │  └─────────┬──────────┘    └───────────┬───────────┘ │
 │            └──────────────┬────────────┘             │
 │                           ▼                          │
 │            MySQL · base logifleet_db                 │
 └──────────────────────────────────────────────────────┘
```

- Las dos apps **no se comunican entre sí**: ambas leen y escriben en la misma base de datos.
- Cuando un conductor inicia una ruta, registra una entrega o carga combustible, el cambio queda guardado en MySQL y el administrador lo ve **al recargar la página (F5)**. El panel no se actualiza solo.
- El computador debe estar **encendido**, con MySQL y las dos apps en ejecución, y el celular conectado a la **misma red** que el computador.

### Qué hace cada aplicación

**App de trabajadores** (`3_app_trabajadores`) · diseñada como app móvil, con barra de navegación inferior y modo oscuro

- Ingreso con correo y clave (solo conductores activos). Bloqueo tras 5 claves incorrectas y cierre de sesión tras 30 minutos sin uso.
- *Inicio:* avance de la ruta en un anillo, **próxima parada** con botones *Navegar* (Google Maps) y *Llamar*, estado de mantención del vehículo y desempeño del conductor (rutas, entregas, efectividad, km). Se actualiza sola si el despachador asigna una ruta.
- *Mi ruta:* **chequeo del vehículo antes de salir**, paradas en orden con la siguiente destacada, *Entregado* o *No entregado* con **motivos de un toque**, y *Finalizar ruta* mostrando los km recorridos.
- *Mapa:* recorrido en **OpenStreetMap (gratis, sin claves)**; si se configuran las claves de Google, usa Google Routes. Botón para navegar todas las paradas pendientes en Google Maps.
- *Combustible:* registrar cargas con **rendimiento km/L calculado en vivo**, resumen de cargas y gasto.

**Panel de administración** | Administrador / despachador | Computador | `http://localhost:8080` |
| **App de trabajadores** | Conductores | Celular (también funciona en computador) | `http://IP-DEL-PC:8081` |

Ambas están hechas en Python con NiceGUI y se conectan a la base `logifleet_db` en MySQL.

---

## 1. Cómo funciona

```
 CELULAR del conductor              NAVEGADOR del administrador
 (app de trabajadores)              (panel de administración)
          │                                    │
          │ WiFi                               │
          │ http://IP-DEL-PC:8081              │ http://localhost:8080
          ▼                                    ▼
 ┌──────────────────────────────────────────────────────┐
 │  COMPUTADOR (servidor)                               │
 │  ┌────────────────────┐    ┌───────────────────────┐ │
 │  │ App trabajadores   │    │ Panel administración  │ │
 │  │       :8081        │    │         :8080         │ │
 │  └─────────┬──────────┘    └───────────┬───────────┘ │
 │            └──────────────┬────────────┘             │
 │                           ▼                          │
 │            MySQL · base logifleet_db                 │
 └──────────────────────────────────────────────────────┘
```

- Las dos apps **no se comunican entre sí**: ambas leen y escriben en la misma base de datos.
- Cuando un conductor inicia una ruta, registra una entrega o carga combustible, el cambio queda guardado en MySQL y el administrador lo ve **al recargar la página (F5)**. El panel no se actualiza solo.
- El computador debe estar **encendido**, con MySQL y las dos apps en ejecución, y el celular conectado a la **misma red** que el computador.

### Qué hace cada aplicación

**App de trabajadores** (`3_app_trabajadores`)

- Ingreso con correo y clave (solo conductores activos).
- *Inicio:* resumen de la ruta (vehículo, estado, paradas entregadas/pendientes/rechazadas).
- *Mi ruta:* iniciar la ruta, ver las paradas en orden, marcar **Entregado** o **Rechazar** (con motivo) y **Finalizar ruta** (con kilometraje final).
- *Mapa:* recorrido de la ruta con Google Routes API (requiere claves, ver sección 7).
- *Combustible:* registrar cargas (litros, precio, odómetro) y ver las últimas.

**Panel de administración** (`2_app_administracion`)

Se entra con usuario y clave (clave de prueba `logifleet123`):

| Cuenta | Rol | Ve |
|---|---|---|
| `valentina.soto@losaromos.example.com` | Administrador | Todo |
| `rodrigo.pizarro@losaromos.example.com` | Despachador | Inicio, Órdenes, Planificar rutas, Clientes y Alertas |

La sesión se cierra sola tras 30 minutos sin uso, y 5 claves incorrectas bloquean ese correo por 5 minutos.

| Página | Qué hace |
|---|---|
| *Inicio* | Indicadores (incluye % de entregas a tiempo), seguimiento de cada ruta, **mapa en vivo con OpenStreetMap**, alertas y gráficos. **Se actualiza solo cada 20 segundos.** Botón *Generar reporte* (PDF) y *Google Maps* por ruta. |
| *Órdenes* | Registrar órdenes, buscar y filtrar, vista **Tabla** o **Tablero Kanban** por etapa, e historial de estados de cada orden. |
| *Planificar rutas* | Elegir órdenes pendientes (ya ordenadas por zona y prioridad), un vehículo y un conductor disponibles, y crear la ruta. Controla la capacidad en kg, estima los km (Haversine) y muestra la vista previa en el mapa. |
| *Vehículos* | Ficha con nivel de mantención (correcto / advertencia / peligro), documentos, rendimiento km/L, costos e historial. Registrar vehículos nuevos, editar la ficha (el odómetro no puede retroceder), registrar mantenciones y enviar a taller. |
| *Trabajadores* | Avance de la ruta de cada conductor, paquetes entregados y no entregados con su motivo, licencia y efectividad. |
| *Clientes* | Registrar clientes (con validación de RUT) y su dirección; editar o desactivar. |
| *Alertas* | Mantenciones por km o fecha, documentos del vehículo y licencias, calculadas en vivo. |
| *Reportes* | Indicadores por período, costos por vehículo, motivos de rechazo y descarga en PDF. |

En *Trabajadores* se registran conductores nuevos con su clave para la app del celular.

**Avisos en tiempo real:** en cualquier página del panel, cuando un conductor inicia su ruta, entrega o rechaza, aparece un aviso con sonido.

Arriba a la derecha están el **modo oscuro** y el botón para **cerrar sesión**.

---

## 2. Contenido del paquete

```
LogiFleet_Entrega/
├── README.md                       esta guía
├── requirements.txt                librerías de Python (comunes a las dos apps)
├── 1_instalar.bat                  paso 1: instala las librerías
├── 2_cargar_base_de_datos.bat      paso 2: crea y carga la base de datos
├── 3_iniciar_todo.bat              paso 3: inicia las dos apps
├── 4_ejecutar_pruebas.bat          pruebas automatizadas (PyTest)
├── 3a_iniciar_administracion.bat   inicia solo el panel
├── 3b_iniciar_trabajadores.bat     inicia solo la app de trabajadores
├── 1_base_de_datos/                scripts SQL (estructura y datos de prueba)
├── 2_app_administracion/python/    código del panel de administración
├── 3_app_trabajadores/python/      código de la app de trabajadores
└── tests/                          pruebas automatizadas
```

---

## 3. Requisitos (se instalan una sola vez)

1. **Python 3.10 o superior** (en la instalación, marcar *Add python.exe to PATH*).
2. **MySQL Community Server 8.0** (o superior). En la instalación elegir *Server only* y anotar la clave del usuario `root`. No se necesita MySQL Workbench.

---

## 4. Instalación (una sola vez)

1. Descomprimir el paquete en una carpeta, por ejemplo `Descargas`.
2. Doble clic en **`1_instalar.bat`**. Crea el entorno virtual e instala las librerías. (.\1_instalar.bat en el terminal)
3. Doble clic en **`2_cargar_base_de_datos.bat`**. Pide la clave de `root`, crea la base `logifleet_db` y carga los datos de prueba. Al final debe mostrar **26** paradas.

> Este paso borra y recrea la base. También sirve para **reiniciar la demostración** a su estado original.

---

## 5. Uso

### Iniciar
Doble clic en **`3_iniciar_todo.bat`**. Pide la clave de MySQL y abre dos ventanas (una por aplicación). Se abren además dos pestañas del navegador. ( .\3_iniciar_todo.bat en el terminal)
 
- Panel de administración: `http://localhost:8080` (en el computador).
- App de trabajadores: `http://localhost:8081` (en el computador) o `http://IP-DEL-PC:8081` (en el celular).

Para detener las apps se cierran sus ventanas.

### Abrir la app de trabajadores en el celular

1. Conectar el celular a la **misma red WiFi** que el computador.
2. En el computador, el archivo `3_iniciar_todo.bat` muestra las direcciones IPv4. Usar la del adaptador **Ethernet** o **Wi-Fi** (no la de `vEthernet (WSL…)`). También se obtiene con `ipconfig` en PowerShell.
3. En el celular abrir `http://ESA-IP:8081` (con `http://`, no `https://`).

### Usuarios de prueba (clave para todos: `logifleet123`)
### Trabajadores: marcela.vidal@losaromos.example.com, jorge.contreras@losaromos.example.com o cristian.araya@losaromos.example.com
### Administradores: valentina.soto@losaromos.example.com, daniela.fuentes@rinconada.example.com
| Correo | Situación inicial |
|---|---|
| `marcela.vidal@losaromos.example.com` | Ruta planificada, lista para iniciar |
| `jorge.contreras@losaromos.example.com` | Ruta en curso, con 1 entrega hecha y 2 pendientes |

La clave `logifleet123` funciona mientras el usuario tenga el valor de prueba en `password_hash`. Para definir claves reales, ejecutar en MySQL:

```sql
UPDATE usuario SET password_hash = SHA2('clave_del_trabajador', 256) WHERE id_usuario = 3;
```

---

## 6. Demostración de punta a punta

**A. El despachador crea y planifica (computador, panel):**
0. Entrar al panel con `valentina.soto@losaromos.example.com` / `logifleet123`.
1. *Órdenes* → **Nueva orden**: cliente Camila Rojas, dirección Calle Larga 645 (Quilicura), prioridad Alta, un producto. Se crea en estado *Preparando*.
2. *Planificar rutas*: fecha de mañana, marcar la orden nueva, vehículo **RSVT-46**, conductora **Marcela Vidal** → **Crear ruta**.
   - Prueben elegir más carga que la capacidad, o ver por qué TFGH-22 (revisión técnica vencida) y Cristián Araya (licencia vencida) no aparecen como disponibles.

**B. La conductora ejecuta (celular):**
3. Ingresar como **Marcela Vidal** → *Mi ruta* → **Iniciar ruta** (primero se ejecuta su ruta 9, que es la más antigua).
4. En el panel (*Inicio*), sin recargar, en menos de 20 segundos Marcela y PBXD-81 aparecen **En ruta** y la barra de avance se mueve con cada entrega.
5. Marcar las paradas (Entregado / Rechazar con motivo) y **Finalizar ruta** con `91400` km.
6. Ahora el celular muestra la ruta nueva creada en el paso 2.

**C. Mantención y reportes:**
7. *Vehículos* → GYZC-59 (en peligro) → **Registrar mantención** de cambio de aceite: la alerta desaparece y el vehículo vuelve a *Disponible*.
8. *Reportes* → **Mes anterior** → **Descargar PDF**.

Para dejar los datos como al inicio, ejecutar de nuevo `2_cargar_base_de_datos.bat`.

## 7. Mapa con Google Routes API (opcional)

La página *Mapa* calcula el recorrido con **Google Routes API** y lo dibuja con **Maps JavaScript API**. Sin claves, la app funciona igual: muestra un aviso y la lista de paradas con un enlace para navegar con Google Maps.

| Variable de entorno | API | Restricción recomendada |
|---|---|---|
| `LOGIFLEET_GOOGLE_ROUTES_KEY` | Routes API (servidor) | Por dirección IP |
| `LOGIFLEET_GOOGLE_MAPS_KEY` | Maps JavaScript API (navegador) | Por referente HTTP |

Requiere un proyecto en Google Cloud con facturación activa y ambas APIs habilitadas. La consulta se hace sin tráfico en vivo y una sola vez al abrir el mapa, para reducir el costo. **Nunca se deben subir las claves al repositorio ni a Drive.**

---

## 8. Modo demostración sin MySQL (solo app de trabajadores)

Permite ver la app de trabajadores con datos de ejemplo en memoria, sin base de datos (no se conecta con el panel):

```
cd 3_app_trabajadores\python
..\..\venv\Scripts\python.exe demo.py
```

---

## 9. Solución de problemas

| Síntoma | Causa probable y solución |
|---|---|
| `1_instalar.bat` dice que Python no existe | Reinstalar Python marcando *Add to PATH* y volver a abrir. |
| `2_cargar_base_de_datos.bat` no encuentra `mysql.exe` | MySQL no está instalado o está en otra ruta. Ver la carga manual más abajo. |
| «Can't connect to MySQL» al iniciar | El servicio MySQL está detenido (buscar *Servicios → MySQL80 → Iniciar*) o la clave es incorrecta. |
| El celular no abre la página | 1) Usar la IP del adaptador Ethernet/Wi-Fi del PC. 2) Misma red que el computador (las redes de invitados o de institutos suelen bloquear la conexión entre dispositivos; usar el hotspot del celular). 3) Permitir el puerto en el firewall (abajo). 4) Usar `http://` y terminar en `:8081`. |
| El panel no muestra los cambios | *Inicio* se actualiza solo cada 20 s; en las demás páginas, recargar con F5. |
| «No module named reportlab» | Volver a ejecutar `1_instalar.bat` (se agregó la librería del PDF). |
| Tildes mal escritas en la base | Cargar los scripts con `--default-character-set=utf8mb4`. |

**Permitir el puerto 8081 en el firewall** (PowerShell como administrador):

```
New-NetFirewallRule -DisplayName "LogiFleet trabajadores" -Direction Inbound -Protocol TCP -LocalPort 8081 -Action Allow -Profile Private
```

**Carga manual de la base de datos** (desde la carpeta `1_base_de_datos`):

```
& "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" -u root -p --default-character-set=utf8mb4
```
```sql
CREATE DATABASE logifleet_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE logifleet_db;
source logifleet_estructura_mysql.sql
source logifleet_datos_mysql.sql
```

**Conexión a MySQL.** Ambas apps leen estas variables de entorno (los `.bat` ya definen la clave): `LOGIFLEET_DB_HOST`, `LOGIFLEET_DB_PORT`, `LOGIFLEET_DB_USER`, `LOGIFLEET_DB_PASSWORD`, `LOGIFLEET_DB_NAME`.

---

## 10. Pruebas automatizadas

Doble clic en **`4_ejecutar_pruebas.bat`** (o `venv\Scripts\python.exe -m pytest tests -v`). Las pruebas **no necesitan MySQL**: cada una crea una base temporal en SQLite con la misma estructura y los mismos datos de prueba, y verifican:

- `test_reglas.py`: zonas, orden de entregas (RN-06), nivel de mantención (RN-07) y RUT.
- `test_panel.py`: casos CP-01 a CP-09 del informe y las reglas de planificación (capacidad, documentos, licencias, una ruta por día).
- `test_conductor.py`: reglas de la app del conductor y un flujo completo panel → celular.
- `test_mejoras.py`: login con roles, bloqueo y expiración, avisos en vivo, alta de vehículos y conductores, edición de clientes, odómetro sin retroceso (CP-07), mapa, Google Maps y KPIs.
- `test_paginas.py`: construye cada página del panel (y el login) y pulsa sus botones con una versión simulada de NiceGUI.

- `test_app_conductor.py`: funciones nuevas de la app de conductores y construcción de sus 5 páginas.

Deben salir **78 passed**.

## 11. Alcances y limitaciones (MVP académico)

- Los datos son de prueba. El acceso funciona solo en la red local del computador.
- Cada cambio queda firmado en el historial con el usuario que inició sesión en el panel.
- El mapa ubica cada entrega en el centro aproximado de su comuna (la base no guarda coordenadas) y necesita internet para cargar las calles de OpenStreetMap.
- El panel no pide la clave de MySQL dos veces: usa la misma variable `LOGIFLEET_DB_PASSWORD` que define `3_iniciar_todo.bat`.
- Las claves se guardan como SHA-256 sin sal, suficiente para una demostración. En producción se recomienda bcrypt o argon2 y HTTPS.
- El orden de las paradas lo define el despachador; la optimización automática del recorrido no está incluida.
