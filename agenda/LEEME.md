# Agenda semanal de catalizadores (indicador 15)

Cada día a las 06:20 (hora de Madrid), el servidor smpro-datos-1 (`servidor/ejecutar.sh agenda`, ver `DESPLIEGUE.md`) junta cinco calendarios públicos y publica en `$ESPEC_DATOS_DIR/agenda/` (https://datos.elespeculador.com/agenda/):

- `fragmento-wp.html`: lo que marca la semana (citas destacadas), el día a día de lunes a viernes (sábado y domingo solo si tienen cita), la semana que viene y el método, entre `<!-- agenda:inicio HUELLA -->` y `<!-- agenda:fin -->`;
- `boletin.html`: bloque corto para el boletín del lunes (Brevo): las citas destacadas de la semana, con hora, y un enlace a la agenda completa. Si la semana no tiene destacadas, las cinco primeras citas;
- `index.html`: página propia de la salida;
- `datos/eventos.json` (versionado, `version` 1.0.1, con el estado de cada fuente) y `datos/eventos.csv`: las citas de la semana en curso y de la siguiente;
- `datos/fuentes/<fuente>.json`: la última lectura buena de cada fuente (estado del colector, con citas de hasta ocho semanas).

Pregunta del lector: ¿qué citas públicas tiene esta semana el mercado español, qué día y a qué hora?

Fuentes y licencias (todas gratuitas; las fechas se reproducen sin modificar):
- **Tesoro Público**: calendario de subastas de Letras y de Bonos y Obligaciones, tomado de `letras/datos/proximas_subastas.csv` y `bonos/datos/proximas_subastas.csv` si están al lado de la salida (o en la carpeta de `--tesoro`). Condiciones del Tesoro verificadas el 17/11/2026 (reproducción fiel citando la fuente; si entra en algo de pago, avisar de que es gratis en tesoro.es). Las citas enlazan a las páginas de Letras y de Bonos de El Especulador.
- **INE**: fechas de publicación de once operaciones (API Tempus3, `PUBLICACIONFECHA_PUBLICACION/{id}`): IPC (8), avance del PIB (25), Contabilidad Nacional Trimestral (14), EPA (15), producción industrial (10), comercio al por menor (5), actividad del sector servicios (4), precios industriales (11), hipotecas (3), precios de la vivienda (21) y cuentas no financieras de los sectores institucionales (26). La hora la da el propio INE (época UTC en milisegundos) y se convierte a Madrid. CC BY 4.0 verificada el 02/11/2026; cita «Elaboración propia con datos extraídos del sitio web del INE: www.ine.es». Las filas cuyo periodo es más de un año anterior a la fecha (republicaciones) se ignoran con aviso.
- **BCE**: calendario de reuniones del Consejo de Gobierno (HTML, `<dt>dd/mm/aaaa</dt><dd>texto</dd>`); solo el día de la decisión de política monetaria (el «Day 2» o la reunión con rueda de prensa); las reuniones no monetarias y el Consejo General no entran. Política de reutilización del BCE verificada el 02/11/2026.
- **Reserva Federal**: calendario del FOMC (HTML, bloques «AAAA FOMC Meetings» con `fomc-meeting__month` y `fomc-meeting__date`); el día de la decisión es el último de la reunión; el asterisco marca las reuniones con proyecciones económicas; las votaciones por notación no entran. Aviso del Board (federalreserve.gov/disclaimer.htm, leído el 18/11/2026): «Unless otherwise indicated, information on Board's website is in the public domain and may be copied and distributed without permission. Please cite to the Board as the source of the information»; se cita.
- **Eurostat**: calendario de difusión en iCalendar (`https://ec.europa.eu/eurostat/o/calendars/eventsIcal?theme=`, la misma dirección que ofrece el botón «Want to subscribe?» del calendario); solo los euroindicadores que siguen los mercados: inflación de la zona euro (estimación preliminar y definitiva), PIB y empleo (preliminar y definitivo), paro, producción industrial y comercio al por menor. Reutilización libre, también comercial, citando la fuente (verificada el 17/11/2026).

Horas: las del INE son las de su calendario. Las del BCE (14:15, decisión; la rueda de prensa empieza a las 14:45), Eurostat (11:00) y la Fed (14:00 de Washington, convertida a Madrid con la hora de verano de cada país) no vienen en los calendarios y se publican marcadas como «hora habitual», comprobadas el 18/11/2026 en la nota de prensa del BCE del 27/06/2022, el protocolo de imparcialidad de Eurostat y la cabecera «For release at 2:00 p.m.» de los comunicados del FOMC. El Tesoro no lleva hora.

Citas destacadas (peso 1, entran en «lo que marca la semana» y en el boletín): IPC, avance del PIB, Contabilidad Nacional Trimestral, EPA, las decisiones del BCE y de la Fed, y las estimaciones preliminares de inflación y de PIB de la zona euro. El resto lleva peso 2 y solo sale en el día a día.

Método: la semana va de lunes a domingo; la agenda cubre la semana en curso y la siguiente. Las citas se unen, se quitan duplicados (misma fecha, fuente y título) y se ordenan por fecha, hora (las que no tienen hora, al final) y peso. La huella es el resumen SHA-256 de las citas y del lunes de la semana: solo cambia si cambian las citas o al empezar una semana, así el fragmento no se reescribe cada día. Sin predicción ni recomendación: «históricamente concentran la atención», nunca «moverá el mercado».

Reglas: si una fuente no responde o cambia de forma, se usa su última lectura buena si tiene 35 días o menos y se avisa (`::warning::`); si no la hay, la agenda sale sin esa fuente y lo dice en el estado de fuentes. Si ninguna de las cuatro fuentes externas responde ni tiene lectura guardada, el script se para sin publicar y `servidor/ejecutar.sh` abre la incidencia `agenda-fallido`. Si faltan las salidas de letras/ o bonos/, la agenda sale sin subastas y avisa.

Comprobaciones sin red: `python agenda/pruebas_agenda.py` (76 comprobaciones con respuestas simuladas en el formato real de cada fuente: lectura y paradas de cada lector, cambio de hora de verano, reuniones del FOMC que cruzan de mes, líneas plegadas y escapes del iCalendar, ventana de lunes a domingo, unión y orden, huella, memoria de fuentes caídas, escritura sin reescritura, boletín, CSV y JSON).

Prueba local con respuestas ya descargadas: `--local carpeta` con `ine_<id>.json` (uno por publicación), `bce.html`, `fed.html` y `eurostat.ics`. `--fecha AAAA-MM-DD` fija el día; `--tesoro carpeta` apunta a la carpeta que contiene `letras/` y `bonos/` (por defecto, la carpeta madre de `--salida`). El flujo de GitHub `agenda-validacion` no tiene horario ni escribe en el repositorio: se lanza a mano para validar una rama con datos reales y deja la salida como artefacto.

Entrega a Tecnología: fragmento `https://datos.elespeculador.com/agenda/fragmento-wp.html` (marcas `agenda:inicio`/`agenda:fin`), boletín `https://datos.elespeculador.com/agenda/boletin.html`, JSON `https://datos.elespeculador.com/agenda/datos/eventos.json`; pasada diaria a las 06:20 de Madrid; hay dato nuevo cuando cambia la huella de la primera línea (normalmente, el lunes). Página de WordPress en borrador: /agenda-semanal/. El boletín del lunes toma `boletin.html` tal cual.

Validado con datos reales el 18/11/2026 (flujo `agenda-validacion`, ejecución 44365956036): INE 15 fechas en ocho semanas (IPC avance de noviembre el 27/11 a las 09:00), BCE decisión del 17/12, FOMC del 9/12 con proyecciones, Eurostat 10 euroindicadores, Tesoro 6 subastas; todas las fuentes leídas.

1.0.1 (25/11/2026): el enlace al calendario del INE pasa a https://www.ine.es/dynt3/Calendario/es/calenHTML.htm; el anterior (`dyngs/INEbase/es/calendario.htm`) da 404. La huella incluye la versión, así que la página se reescribe en la primera pasada tras la fusión.

## Calendario de mercado por zona (15b, contrato 1.0 con Tecnología, 29/11/2026)

`agenda/zonas.py` lo llama `agenda.py` al final de cada pasada, después de escribir la agenda. No descarga nada por su cuenta: usa las citas que la agenda ya ha leído (con su memoria por fuente), desde el día de la pasada hasta ocho semanas. Escribe en `$ESPEC_DATOS_DIR/agenda/zonas/` (https://datos.elespeculador.com/agenda/zonas/):

- `es.json`: INE y Tesoro Público; `eu.json`: Eurostat y BCE. Fase 1. Las de `us` y `jp` llegarán con sus propias fuentes (EE. UU.: Reserva Federal, BLS, BEA y Census, en lugar de FRED, cuyo uso comercial necesita permiso; Japón: Ministerio de Hacienda, Oficina de Estadística y Oficina del Gabinete, PDL 1.0; el Banco de Japón, solo con su permiso por escrito).
- `esquema-1.json`: el esquema JSON (draft 2020-12) del contrato.

Contrato (lo lee el fragmento «ESPEC: calendario por zona» de Tecnología, que intercepta `[espec_calendario_mercado]` y pinta con el marcado `.emc-*`):
- `generado` (ISO 8601 con desfase, hora de Madrid) se reescribe en **cada** pasada buena, aunque no cambie ninguna cita: Tecnología oculta el bloque si pasa de 48 horas. Es lo contrario que la agenda, que no reescribe si la huella no cambia.
- `huella`: 12 primeros caracteres del SHA-256 de `citas` y de la parte fija de `fuentes` (`id`, `nombre`, `url`, `licencia`), en JSON canónico. Solo cambia si cambian los datos.
- Cada cita: `id`, `fecha`, `hora` (o `null`), `hora_tipo` (`oficial`, `habitual` o `sin_hora`), `mercado`, `pais`, `evento`, `categoria`, `impacto` (`alto`, `medio` o `bajo`), `nota`, `original` y `fuente` (`id`, `nombre`, `url`). La fuente es siempre el calendario oficial del organismo; ninguna cita sale sin ella.
- Ventana: 21 días desde el día de la pasada; con menos de 8 citas se alarga de semana en semana hasta 42 días, para que el bloque tenga la altura del resto de la página; con más de 15 se quitan primero las de impacto bajo y después las medias más lejanas.
- Categoría, impacto y nota son selección propia (`REGLAS` en `zonas.py`); describen qué se publica, nunca qué hará el mercado. Una cita sin regla sale como «Otros», impacto bajo, con aviso.
- Si el calendario por zona falla, la agenda ya está escrita; el colector termina con error (`::error::`) para que `servidor/ejecutar.sh` abra la incidencia. La agenda conserva su versión 1.0.1: su página (9394) no se reescribe por este cambio.

Comprobaciones sin red: `python agenda/pruebas_zonas.py` (34 comprobaciones: fuentes por zona, IPC, subasta sin hora, BCE con hora habitual, ventana alargada y tope, huella estable con `generado` que avanza, validación, escritura atómica, esquema y pasada completa de `agenda.py`). El flujo `agenda-validacion` las ejecuta y lista las citas de cada zona con datos reales.
