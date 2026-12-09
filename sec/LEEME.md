# Registro oficial de la SEC (colector `sec`)

**Pregunta que responde**: ¿qué ha comunicado oficialmente esta empresa de EE. UU. en los últimos doce meses? Es el bloque «Registro oficial» de las fichas de valores, el mismo que las del IBEX 35 sacan de la CNMV, para las 31 fichas de EE. UU. del encargo de las fichas v2 (07/12/2026). Las 18 del DAX no tienen equivalente: la SEC solo cubre emisores registrados en EE. UU.

**Decisión de Federico**: sí al colector, 09/12/2026, 19:54.

## Fuente y licencia

- SEC, EDGAR, `https://data.sec.gov/submissions/CIK##########.json`. Información pública del Gobierno de EE. UU.; verificada el 21/11/2026 (catálogo, apartado 8).
- Normas de acceso justo: como mucho 10 peticiones por segundo y un User-Agent con correo de contacto. El colector hace una petición cada 0,2 s y toma el correo de `ESPEC_CONTACTO` (entorno del servidor, nunca el código).
- Cita: «Fuente: SEC (Comisión de Bolsa y Valores de EE. UU.), EDGAR». Sin sello ni apariencia de respaldo de la SEC. La selección de formularios y la traducción de sus tipos son nuestras y se dice.

## Qué entra y qué no

Lista cerrada (`FORMULARIOS` en `sec.py`):

| Formulario | Título en la ficha | Grupo |
|---|---|---|
| 10-K, 10-K/A | Informe anual, ejercicio cerrado el dd/mm/aaaa | resultados |
| 10-Q, 10-Q/A | Informe trimestral, trimestre cerrado el dd/mm/aaaa | resultados |
| 8-K, 8-K/A, 8-K12B | Hecho relevante: y sus apartados traducidos | según el apartado |
| DEF 14A | Convocatoria de la junta de accionistas | junta |
| SC TO-I, SC TO-I/A | Oferta de la sociedad sobre sus propios valores | capital |
| SC TO-T, SC TO-T/A | Documentación de una oferta pública de adquisición | operaciones |
| NT 10-K, NT 10-Q | Aviso de retraso del informe anual o trimestral | resultados |

- **Nunca**, aunque se añadan a la lista por error (`PROHIBIDOS`): 3, 4, 5 y 144 (operaciones de consejeros y directivos, con sus nombres) y 13D y 13G (participaciones, que pueden ser de personas físicas). Regla de Datos y de Legal: sin nombres de personas físicas.
- **Fuera a propósito**: 25-NSE (lo presenta la bolsa; en los cinco de 2026 comprobados el 09/12, de Apple, Procter & Gamble, Walmart, Visa y Eli Lilly, daba de baja una emisión de bonos con vencimiento en 2026, no las acciones; una exclusión real de las acciones llega también como 8-K, apartado 3.01), folletos 424B y FWP (JPMorgan presenta más de 20.000 al año), S-8, 11-K, SD, ARS y DEFA14A.
- **Apartados de un 8-K**: traducidos de las instrucciones del formulario (1.01 a 9.01). El 9.01 («estados financieros y anexos») solo sale si es el único. Si hay varios, el grupo es el primero de: resultados, operaciones, capital, deuda, dirección, junta, otros.
- **Títulos**: los escribe el colector con el tipo de formulario, sus apartados y su periodo. No se copia texto libre de la SEC.
- **Ventana**: 365 días hasta hoy, con el día del borde incluido. Si la lista reciente de la SEC no llega tan atrás, se piden solo las páginas antiguas que tocan.

## Empresas

`sec/empresas.csv`: ticker, CIK, nombre y `cik_anteriores` («CIK:AAAA-MM-DD»: hasta esa fecha, sin incluirla, el registro sale de esa CIK). Las 31 CIK se han comprobado contra `https://www.sec.gov/files/company_tickers.json` el 09/12/2026.

Exxon Mobil: desde el 01/07/2026 cotiza la sociedad holding ExxonMobil Holdings Corp (CIK 2115436, formulario 8-K12B de ese día). La sociedad anterior (Exxon Mobil Corp, CIK 34088) siguió presentando algún informe: el 10-Q del 03/08/2026 lo presentaron las dos. De la anterior solo se toma lo anterior al 01/07/2026.

Para añadir una empresa: su fila con la CIK comprobada en la SEC y una pasada a mano.

## Salida (contrato 1.0 con Tecnología)

En `--salida` (servidor: `$ESPEC_DATOS_DIR/sec/`, público en `https://datos.elespeculador.com/sec/`):

- `empresas/<CIK>.json`: `contrato`, `version`, `cik`, `ticker`, `nombre`, `actualizado` (Madrid, AAAA-MM-DDTHH:MM; solo cambia si cambian los datos), `estado` (`al_dia` o `anterior`), `ventana_desde`, `huella`, `registro_oficial` y `fuente` y `licencia`. Cada entrada de `registro_oficial`: `fecha` (de presentación), `formulario`, `titulo`, `grupo`, `items`, `accesion`, `cik` y `enlace` (documento principal en sec.gov). De la más reciente a la más antigua.
- `empresas/<CIK>.html`: el mismo registro en una lista, entre `<!-- sec-ficha:inicio HUELLA -->` y `<!-- sec-ficha:fin -->`, con la fuente debajo.
- `indice.json`: una fila por empresa con su huella, el recuento, la última fecha y las rutas.
- `datos/ultima.json`: estado de la pasada, huella global y fallos.
- `index.html`: página propia con el resumen.

La huella de cada empresa solo cambia si cambia su registro (un formulario 4 nuevo no la cambia).

## Fallos

- Una empresa sin respuesta (red, SEC): conserva su último dato bueno con `estado: "anterior"`; la pasada termina con código 1 (incidencia `sec-fallido`, que se cierra sola con la pasada buena siguiente).
- La SEC cambia la forma de sus datos, o no responde ninguna: código 2 y no se escribe nada.

## Pruebas

`python3 sec/pruebas_sec.py` (60 comprobaciones, sin red): datos simulados con valores conocidos (ventana y borde, lista cerrada, prohibidos, apartados y grupos, CIK anterior, duplicados, páginas antiguas, enlaces, huella, último dato bueno y códigos) y datos reales de la SEC del 09/12/2026 recortados en `pruebas_sec/` (Apple, Exxon con sus dos CIK, JPMorgan, Eli Lilly y Nvidia). Control con pandas: el recuento por formulario coincide con un filtro hecho con pandas sobre el mismo JSON. Seis mutaciones del código hacen fallar alguna comprobación.

Prueba real (09/12/2026, desde el entorno de Datos): 31 empresas, 0 fallos, 16 s; mismo recuento que con los ficheros bajados una hora antes.
