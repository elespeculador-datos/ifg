# Recompras del IBEX 35 (indicador 17)

Pregunta del lector: ¿qué empresas del IBEX 35 están recomprando acciones propias esta semana, cuántas, a qué precio medio y cuánto llevan ejecutado de su programa?

Estado: en producción desde noviembre de 2026; versión 1.1.1 (29/12/2026, ver al final). La fase 0 (viabilidad, 18-19/11/2026) está documentada más abajo.

## Fuente y licencia

Los informes que las empresas con programa de recompra envían a la CNMV como «Otra Información Relevante» en cumplimiento del art. 5 del Reglamento (UE) 596/2014 y del art. 2 del Reglamento Delegado (UE) 2016/1052: una tabla por día y centro de negociación con el número de acciones y el precio medio ponderado, más el acumulado del programa en el texto cuando la empresa lo declara. El colector `cnmv` ya los identifica (caja `recompras` de `cnmv/datos/ibex35.csv`; 40 comunicados de 12 empresas en el listado del 18/11/2026); cada página `Resultado-OIR.aspx?nreg=N` enlaza su PDF (`webservices/verdocumento/ver?t={guid}`).

Licencia: nota legal de la CNMV, verificada el 02/11/2026 (reproducción fiel citando la fuente; si entra en un producto de pago, decir que el dato es gratuito en cnmv.es). Personas físicas: no se guarda quién firma el informe; solo cifras. Sin predicción ni recomendación: «históricamente, los programas de recompra reducen el número de acciones en circulación», nunca «sostendrá la cotización».

## Qué hace `recompras.py`

1. Lee el listado (`--cnmv`, por defecto `<datos>/cnmv/datos/ibex35.csv`, donde `--datos` es la carpeta madre de `--salida`; admite URL) y se queda con la caja `recompras`.
2. Para cada comunicado que no haya leído (memoria en `datos/informes.csv`), abre su página en la CNMV, descarga hasta tres documentos `verdocumento`, pasa cada PDF por `pdftotext -layout` y se queda con el primero que tenga filas. Hasta 40 comunicados por pasada (`--max`), con un segundo de pausa entre peticiones; un error de red se reintenta en las pasadas siguientes hasta tres veces.
3. `filas.py` lee la tabla diaria (fecha, centro, acciones, precio; ver fase 0) y `resumen_programa()` extrae del texto el porcentaje ejecutado del importe máximo, el importe acumulado en euros, las acciones acumuladas, el porcentaje del capital y si el programa ha terminado (patrones vistos en Sabadell, BBVA, CaixaBank, Cellnex y Ferrovial; lo que no consta queda vacío).
4. Cada informe queda en `datos/informes.csv` con su estado: `leido` (con filas), `sin_filas` (tabla como imagen: solo el acumulado del texto; caso BBVA), `sin_texto` (sin documento) o `error`. La suma de acciones se contrasta con el total que declara el documento (`coincide`); si no coincide, la fila sale «a verificar» y el flujo avisa (`::warning::`). Las filas diarias van a `datos/operaciones.csv`.
5. Cálculo (`datos/ultima.json`): **semana** = último informe de cada empresa comunicado en los últimos siete días (acciones, precio medio ponderado, importe estimado = acciones × precio medio, periodo, programa ejecutado); **en curso** = último informe de cada empresa en 45 días, con los programas terminados aparte; **serie semanal** del IBEX (`datos/semanal.csv`, semanas ISO por su lunes: empresas, acciones, importe estimado de las filas en euros), con percentil débil de la última semana cerrada cuando haya 52 (hasta entonces el fragmento lo dice). Una semana se da por cerrada doce días después de su lunes (desde la 1.1.1; ver al final). Si una empresa compra en varias monedas (IAG: libras en Londres y euros en Madrid), el importe estimado solo suma las filas en euros y la tabla lo marca «(solo euros)».
6. Salida: `fragmento-wp.html` entre `<!-- recompras:inicio HUELLA -->` y `<!-- recompras:fin -->` (frase de la semana, tabla de comunicados de siete días, programas en curso, ritmo semanal, cómo se lee, JSON-LD Dataset), `index.html` y `datos/ultima.json`. La huella (SHA-256, 12 caracteres) no depende de la fecha de la pasada ni de los bordes de la ventana: solo cambia con comunicados u operaciones nuevos, así la página no se reescribe cada día. El estado (`informes.csv`, `operaciones.csv`, `semanal.csv`) se guarda en cada pasada.

Reglas: sin listado o sin comunicados de recompra en él, `DatosRaros` y el script se para sin escribir (`servidor/ejecutar.sh` abre la incidencia `recompras-fallido`); si ningún comunicado se ha podido leer nunca, también. Un comunicado sin documento o con tabla ilegible no para nada: sale con su estado.

## Pruebas y validación

`python recompras/pruebas_recompras.py`: 185 comprobaciones sin red. Fase 0: el lector de filas con textos en la maquetación real de Repsol, IAG, CaixaBank, Ferrovial y ACS, control de la media ponderada frente a `numpy.average`. Fase 1: acumulado del programa con los textos reales de Sabadell, BBVA, CaixaBank y Cellnex; documentos de la página del comunicado; registro de cada informe (documento elegido, importe estimado, coincidencia, estados); pendientes y reintentos; serie semanal (control frente a `pandas`, periodos W-SUN); cálculo, huella estable y fragmento; pasada completa sin red con `--local` y escritura solo con cambios.

Pasada local sin red: `python recompras/recompras.py --salida /tmp/recompras --local CARPETA --fecha AAAA-MM-DD`, con `ibex35.csv` y un `<nreg>.txt` (salida de `pdftotext -layout`) por comunicado en CARPETA. Con los ocho textos de la sonda del 18/11: 7 leídos, 1 sin filas (BBVA), 5 de 5 coinciden con el total declarado, semana de 13.809.506 acciones y 198,7 M€ estimados; la segunda pasada no reescribe nada.

El flujo `recompras-validacion` (solo a mano, sin horario ni escritura en el repositorio) hace una pasada completa con el listado real servido por `datos.elespeculador.com` y los PDF reales de la CNMV, y deja el fragmento en el registro y la salida como artefacto. **Pasada real del 19/11/2026 (ejecución 44473143317)**: 40 comunicados de 12 empresas (19/10-18/11); 33 leídos con tabla, 7 sin tabla (los tres de BBVA, con la tabla como imagen; la ampliación de plazo de CaixaBank, la reducción de capital de Repsol y las dos extensiones de Fluidra, que no son informes semanales); 26 de los 27 totales declarados coinciden con la suma de filas; el único que no (IAG, 19/10: 6.672.812 leídas frente a 6.476.752 declaradas) sale marcado «a verificar» con aviso. Semana del 12 al 19/11: 7 empresas, 13.809.506 acciones, 198,7 M€ estimados; programas en curso: 10; terminados en el periodo: Santander (28/10) y Cellnex (16/11).

## Despliegue y entrega a Tecnología

- Servidor: `servidor/ejecutar.sh recompras` (convención genérica: `recompras/recompras.py --salida $ESPEC_DATOS_DIR/recompras`; el listado se lee de `$ESPEC_DATOS_DIR/cnmv/datos/ibex35.csv`). Cron propuesto: martes y jueves a las 08:30 de Madrid (las empresas envían el informe el lunes o el martes por la mañana; el jueves recoge rezagados). Necesita `requests` y `poppler-utils` (ya en el servidor). Carpeta `recompras` en la lista blanca de nginx. La primera pasada lee los 40 comunicados del listado (unos dos minutos).
- Fragmento: `https://datos.elespeculador.com/recompras/fragmento-wp.html` (marcas `recompras:inicio`/`recompras:fin`); JSON `https://datos.elespeculador.com/recompras/datos/ultima.json`. Dato nuevo = cambia la huella de la primera línea (normalmente martes). Página de WordPress: `/recompras-ibex-35/`, en borrador hasta la regla de 48 horas.
- Ficha integrada (indicador 16): cuando este colector esté en el servidor, `empresas/<ISIN>.json` podrá añadir el bloque `recompra.ejecutado` (acciones y precio medio de la semana) leyendo `recompras/datos/informes.csv`.

Horas de Federico: 0 (fusionar; pasar al chat del IFG la línea de cron y la carpeta de nginx).

## Fase 0 (18-19/11/2026): viabilidad, cerrada

Sonda (flujo `recompras-validacion`, ejecuciones 44420762376 y 44422466552) sobre el último informe de ocho empresas con programa en marcha:

| Empresa | Maqueta del PDF | Lector genérico | Control |
|---|---|---|---|
| Repsol | fecha+ticker con un espacio, Compra, centro, acciones, precio; anexo con cada operación | 20 filas (5 días × 4 centros) | sin total declarado; filas = días × centros |
| IAG | fecha `09-Nov-26`, LON/MAD, miles con coma, `£ 4.448` / `€ 5.340`; anexo en inglés | 9 filas, medio por moneda | 5.110.635 acciones = «Total» del anexo |
| ACS | fecha, ACS.MA, centro, acciones, precio con tres decimales, intermediario | 3 filas | sin total declarado |
| Cellnex | fecha, CLNX, COMPRAR, centro, acciones, precio; línea «TOTAL:» | 20 filas | 492.309 = TOTAL declarado; medio 26,6982 (declara 26,70) |
| Banco Sabadell | fecha, SAB, COMPRA, centro, títulos, precio; «Total…»; anexo bilingüe | 10 filas | 3.305.308 = Total declarado |
| Ferrovial | centro «Centros de negociación estadounidenses», precio con dos decimales, total en estilo inglés | 6 filas | 330.000 = Total declarado; medio 54,6133 (declara 54.61) |
| BBVA | la tabla diaria no sale como texto (`pdftotext` solo devuelve el preámbulo y el importe acumulado) | 0 filas | no legible sin OCR |
| CaixaBank | instrumento, fecha, Compra, acciones, precio, importe, centro; «TOTAL»; anexo con hora | 16 filas | 743.453 = TOTAL declarado; medio 11,5934 exacto |

Siete de ocho maquetas se leen con un único lector sin reglas por empresa; en las cinco que declaran total, la suma coincide. BBVA incrusta la tabla como imagen: solo se lee el acumulado del texto (OCR no previsto).

Cómo lee `filas.py`: toda fila comparte tres señas, sea cual sea el orden de columnas: una fecha (`dd/mm/aaaa`, `aaaa-mm-dd`, `dd-Mon-aa` o `dd-oct.-aa`), un centro de negociación (código MIC o abreviatura: XMAD, CEUX, TQEX, AQEU, XLON, LON, MAD…, el texto «Centros de negociación estadounidenses» → EEUU, o, si no hay centro, un ISIN en la fila → «n/d», como en ArcelorMittal) y al menos dos cifras, de las que la primera es el número de acciones (entero) y la segunda el precio medio. El estilo numérico lo delata la cifra de acciones (`763.405` español, `391,656` inglés, `17 271` miles con espacio); si no tiene separador, lo sugiere la fecha; un único separador seguido de un grupo que no es de tres cifras es decimal en cualquier estilo (`54.61`, `42,9351`). Un símbolo de moneda delante del precio (£, $, €) fija la moneda; por defecto, euros. Solo se lee la primera tabla del documento: el texto se corta en la primera línea que empieza por «Anexo», «Se acompaña», «Detalle de/sobre las/cada», «Transaction details» o «Individual trade», porque los anexos repiten cada operación individual (con hora) y duplicarían la suma; si antes de esa marca no hay filas, se lee todo y se descartan las filas con hora. Las líneas «Total» se extraen aparte (`totales_declarados`) para contrastar la suma.

## 1.0.1 (25/11/2026): fechas en mes/día

ArcelorMittal escribe el resumen diario de algunos informes en mes/día (10/12/2026 = 12 de octubre) y el detalle en día/mes. El lector forzaba día/mes: del comunicado 43205 (12-16/10/2026) leía una sola fila, fechada el 10/12/2026, que creaba una semana futura en la página, y perdía las otras cuatro. Ahora:

- `filas.orden_fechas` deduce el orden de las fechas dd/dd/aaaa por el número mayor que 12, por separado en las líneas sin hora (resumen) y con hora (detalle).
- `analizar` comprueba que cada fila caiga entre `VENTANA_DIAS` (45) días antes del comunicado y el propio día. Si no, prueba mes/día y se queda con la lectura que deja más filas dentro; las que siguen fuera se descartan con aviso.
- `pendientes` relee una vez (con el límite de `INTENTOS_MAX`) lo ya leído con fechas fuera de plazo: con los datos del servidor del 24/11, solo el 43205, que pasa a 240.000 acciones del 12 al 16/10 y coincide con su total.

Ampliado el mismo día (25/11/2026):
- Las fechas sin cero delante (9/28/2026, 10/5/2026) también se reconocen. Dos informes de ArcelorMittal del 12/10 (43124 y 43125) quedaban «sin filas» por eso, y ahora se leen enteros: 206.534 y 300.000 acciones, que coinciden con sus totales.
- Cada informe anota el `lector` con que se leyó. Lo leído «sin filas» con un lector anterior se relee una vez.
- Con el estado del servidor del 24/11, de los 23 informes marcados («sin tabla legible» o sin coincidir con su total) cambian solo estos tres: 43205, 43124 y 43125.

## 1.1.0 (27/12/2026): fin de los programas, maquetas sin leer e importes incompletos

Se encontró al preparar las tarjetas. La página publicada decía tres cosas que no eran:

**1. Programas terminados y en curso.** La regla buscaba «finalización del programa» en el texto. Repsol (44173) y CaixaBank (44204) lo dicen de otra manera («se produce su finalización», «ha quedado finalizado») y salían en curso. Merlin (44185) anuncia un programa nuevo que menciona su futura «finalización», y salía como terminado. Ahora manda el título (`fin_en_titulo`) y, si calla, valen solo las frases que lo dan por hecho (`FIN_TEXTO`). Terminar un tramo no es terminar el programa. La regla se aplica también a lo ya leído, sin releerlo.

**2. Tablas que sí se podían leer.** De los 77 comunicados «sin filas» que no son de BBVA, 39 tenían su tabla en texto. El lector no reconocía:
- el día de una cifra con el mes en letras (`2-nov.-26`, Endesa); en las semanas que cruzaban el día 10 leía solo una parte;
- el año en dos cifras (`19/06/26`, Amadeus y Colonial);
- la fecha sin año (`11-jun`, Inditex): se pone el del comunicado;
- las filas sin centro ni ISIN (Fluidra y Amadeus): valen si dicen «compra» y no son una frase;
- la cabecera en día/mes con las filas en mes/día (ArcelorMittal 41723, 41618 y 41470).

En los que declaran total, la suma coincide. Los demás son anuncios, prórrogas y reducciones de capital: no llevan compras.

Regresión del 27/12/2026: lector viejo y nuevo sobre el texto real de 419 informes de los 420 que el servidor había leído (el otro no tiene documento). 371 dan las mismas filas y 48 cambian. De esos 48, los 24 que declaran total pasan a coincidir con él. Ninguno empeora.

**3. El importe semanal se quedaba corto.** La semana del 14/12/2026 publicaba 136,4 M€ y son 243,3:
- **BBVA** publica la tabla como imagen, pero declara el importe acumulado. El de cada informe es la diferencia con el anterior (`importes_declarados`), repartida por días hábiles. El que cierra un tramo no da el acumulado, sino que se ha alcanzado el máximo: vale lo mismo. El primer informe leído de una empresa solo sirve de base.
- **IAG** compra también en Londres, en libras, y esas filas quedaban fuera. Se convierten con el tipo de referencia del BCE de cada día, que `divisas` deja en `<datos>/divisas/datos/serie.csv`. Si no está, aviso e importe «(solo euros)», como antes.

La frase de la semana ya no cuenta como compras los avisos de un programa (Endesa y Merlin, el 22/12).

**Relectura.** Al cambiar `LECTOR` se releen una vez los comunicados «sin filas», los que no suman lo que declaran y los leídos antes de anotar el lector (a ACS 43584 le faltaba el último día). Si la descarga falla, se conserva lo leído. Con el estado del servidor del 24/12 son 193, más 211 del listado sin leer todavía: a 40 por pasada, once pasadas, de lo más reciente a lo más antiguo. La primera ya corrige desde el 02/11/2026, que es lo que enseña la página. Para tenerlo todo en una: `python recompras/recompras.py --salida $ESPEC_DATOS_DIR/recompras --max 450` (una media hora, con un segundo entre peticiones).

**JSON**: los nombres se mantienen. Nuevos: `importe_origen` en cada informe («tabla», «tabla y tipos del BCE», «tabla, solo euros» o «acumulado declarado») y `semana.empresas_con_compras`. `informes.csv` añade `acumulado_eur` al final.

**Sigue igual**: IAG 43801 y 43218 no suman lo que declara su propio anexo (a la tabla de resumen le falta una fila) y salen «a verificar».

## 1.1.1 (29/12/2026): la «última semana completa» no lo estaba

Hasta la 1.1.0 una semana contaba como completa desde el lunes siguiente. Los informes de esa semana llegan a lo largo de la siguiente, así que cada lunes y cada martes la página daba como «última semana completa» una a la que le faltaba buena parte. El martes 29/12/2026 decía «la última semana completa está en el percentil 2»: era la del 21/12, con 32,3 M€ y 5 de las 9 empresas.

Ahora una semana se da por cerrada doce días después de su lunes (`DIAS_SEMANA_COMPLETA`). Es la regla de la tarjeta (`tarjetas/LEEME.md`): medido el 27/12/2026 sobre 35 semanas, a los diez días faltaba por comunicar el 12 % del importe de mediana y, a los quince, nada. Con la serie publicada del 29/12, la última semana cerrada pasa a ser la del 14/12 (244,0 M€, percentil 19).

- `serie.ultima_completa`, `serie.percentil_ultima` y `serie.n_semanas` de `ultima.json` siguen llamándose igual y usan la regla nueva.
- La tabla de la página sigue enseñando las ocho últimas semanas, cerradas o no. El texto dice de qué semana es el percentil y por qué las dos más recientes aparecen incompletas.
- No cambian `semanal.csv`, los informes ni el lector (`LECTOR` sigue en 1.1.0: no hay que releer nada).
- Pruebas: 189 comprobaciones (eran 185); 7 mutaciones detectadas.
