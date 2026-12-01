# PIB de España en tiempo real (indicador 20e)

Cada día hábil a las 13:15 y a las 18:15 (hora de Madrid), el servidor smpro-datos-1 (`servidor/ejecutar.sh nowcast`, ver `DESPLIEGUE.md`) lee el último Excel «Evolución MIPred» de AIReF y publica en `$ESPEC_DATOS_DIR/nowcast/` (https://datos.elespeculador.com/nowcast/):

- `fragmento-wp.html`: la estimación vigente del trimestre, cómo ha cambiado con cada dato nuevo (gráfico de escalones y tabla), el historial de la primera y la última estimación frente al avance del INE (gráfico, tabla y errores medios) y el método, entre `<!-- nowcast:inicio HUELLA -->` y `<!-- nowcast:fin -->`;
- `index.html`: página propia de la salida;
- `datos/trimestres.csv` (por trimestre: primera y última estimación, avance y dato actual del INE, diferencias), `datos/estimaciones.csv` (cada estimación de MIPred que trae el Excel y cada avance, con el fichero de AIReF y el origen en cada fila) y `datos/ultima.json` (versión 1.0.0).

Pregunta del lector: ¿cuánto está creciendo la economía española este trimestre, antes de que el INE publique el dato, y cuánto suele acertar esa estimación? Motivo para volver: AIReF actualiza la estimación cada vez que se publica uno de los indicadores del modelo (82 veces en los doce meses hasta el 20/11/2026).

## Fuente y licencia

AIReF, página «Previsiones del PIB en tiempo real» (`https://www.airef.es/es/datalab/previsiones-del-pib-en-tiempo-real/`), que enlaza el Excel `Datos_MIPred-AAAAMMDD.xlsx` (hoja `MIPRED-2024`): por cada actualización del modelo, su fecha, el indicador que incorpora y la tasa intertrimestral del PIB en volumen (corregida de efectos estacionales y de calendario) de cada trimestre desde 2017, con la leyenda de colores de AIReF (estimación inicial MIPred, última estimación de MIPred, primera estimación del INE, datos observados). Si la página en castellano no lo enlaza, el colector prueba la inglesa (`/en/quarterly-gdp-forecast-spain/`) y avisa.

Licencia **verificada en la página directa el 29/11/2026** (sonda del flujo de validación; levanta la reserva de la sesión B del 24/11): el [aviso legal de AIReF](https://www.airef.es/es/aviso-legal/) aplica las condiciones generales de reutilización de la información del sector público (las de datos.gob.es/avisolegal, Real Decreto 1495/2011). Permiten la reutilización comercial y no comercial, incluidas la copia, la difusión, la modificación, la adaptación, la extracción, la reordenación y la combinación, con cinco condiciones que la página cumple:

1. no desnaturalizar el sentido de la información: la cifra se presenta como estimación de AIReF, con su fecha, y el dato oficial es el del INE;
2. citar la fuente: «Origen de los datos: Autoridad Independiente de Responsabilidad Fiscal» (en el pie y en cada fila de `estimaciones.csv`);
3. mencionar la fecha de la última actualización: «Excel del 20/11/2026»;
4. no sugerir que AIReF participa, patrocina o apoya: «AIReF no participa en esta página, ni la patrocina ni la respalda»;
5. conservar los metadatos de fecha y condiciones: nombre y fecha del fichero de AIReF en el JSON y en los CSV.

Los logotipos, marcas e imágenes del portal de AIReF están excluidos (el mismo aviso legal) y no se usan: los gráficos son de El Especulador. El título y la dirección de la página no llevan el nombre de AIReF. Los datos observados del PIB que trae el Excel son del INE (CC BY 4.0, citando la fuente). Las siglas de los indicadores vienen del PDF «Evolución de la Predicción del PIB en tiempo real» de AIReF del 20/11/2026 (mismas condiciones). Las diferencias, las medias, las tablas y los gráficos son de El Especulador (CC BY 4.0).

### Certificado de airef.es

airef.es solo envía su propio certificado, sin el intermedio de la FNMT que lo firma («AC Componentes Informáticos»), así que `requests` falla con `CERTIFICATE_VERIFY_FAILED` aunque la cadena sea válida. El colector añade ese intermedio público (`nowcast/fnmt_ac_componentes_informaticos.pem`, sacado de la dirección AIA del certificado, `http://www.cert.fnmt.es/certs/ACCOMP.crt`) a los certificados raíz de certifi y verifica con ese paquete. La verificación TLS no se desactiva nunca: la cadena termina en la raíz «AC RAIZ FNMT-RCM» de certifi (`openssl verify` en el flujo de validación). El colector comprueba la huella SHA-256 del intermedio (`F0:38:42:1F:…:38:76:AB`) antes de usarlo y para si no coincide. Caduca el 24/06/2028: desde 90 días antes, cada pasada avisa; se renueva bajando el nuevo de la misma dirección, comprobando que encadena con `openssl verify` y cambiando el fichero y la huella en `nowcast.py`.

## Método

1. Marcas de cada trimestre: la columna de la primera estimación de MIPred (I), la de la última antes del avance (U) y la del avance del INE (E). Se deducen de las fechas, porque cada columna «PIB(av)» es el avance del trimestre que MIPred estimaba justo antes (el de la primera columna del Excel, el anterior al del avance siguiente), y se contrastan con los colores de la leyenda de AIReF: si no coinciden, el colector para. Sin leyenda en el Excel, sigue con las fechas y avisa.
2. Estimación vigente: el último trimestre con valor en la última actualización. Si esa columna es el avance del INE y AIReF aún no estima el trimestre siguiente, la página cuenta el avance frente a la última estimación (estado «avance»).
3. Historial: los trimestres con las tres marcas (en el Excel del 20/11/2026, del primer trimestre de 2024 al tercero de 2026). Diferencia = estimación menos avance, en puntos; error medio absoluto, raíz del error cuadrático medio y sesgo (media con signo) de la primera y de la última estimación; mayor diferencia de la última; revisión del INE = dato actual menos avance.
4. Sin predicción: la estimación es de AIReF; el historial describe el pasado y la página dice que no indica cuánto se desviará la estimación esta vez.

## Reglas

- Para (`::error::nowcast`, código 1, incidencia `nowcast-fallido`, no se publica nada nuevo): página sin enlace al Excel, error de TLS o intermedio manipulado, fichero que no es xlsx, sin hoja MIPRED, sin las filas de fecha o indicador, menos de diez actualizaciones, fechas desordenadas o repetidas, trimestres no consecutivos, valores no numéricos o fuera de ±30 %, actualización sin valores o sin indicador, colores de AIReF incoherentes con los avances, actualización con fecha futura o más de 35 días sin actualización de MIPred (el mayor hueco hasta hoy fue de 16 días, en agosto de 2026).
- Avisos: más de 21 días sin actualización, sigla nueva (falta en el glosario: se muestra tal cual), leyenda incompleta, varias hojas MIPRED (se usa la del año más alto), enlace sacado de la página inglesa, nombre del fichero distinto de su última fecha y caducidad cercana del intermedio.
- La huella cambia con cualquier fecha, indicador, valor o color del Excel, o con la versión. Sin cambio de huella no se reescribe nada; `--forzar` regenera. Un cambio de texto en el código necesita subir `VERSION` para que la página lo reciba.
- El `<style>` de los SVG en línea vale para toda la página de WordPress: las clases llevan el prefijo `nc-`. Los «&» van escapados para que WordPress guarde exactamente lo enviado.

## Comprobaciones

`python nowcast/pruebas_nowcast.py`: 89 comprobaciones sin red con el Excel real del 20/11/2026 (`nowcast/pruebas_nowcast/Datos_MIPred-20261120.xlsx`, reutilizado según las condiciones de AIReF) y sus valores conocidos; un Excel simulado con valores conocidos (primera estimación el día de un avance, revisión del INE, siglas combinadas, día de avance); mutaciones que deben parar; textos (atribución, origen, fecha, sin predicción); gráficos (SVG bien formado, accesible, clases con prefijo); huella, escritura y CSV; descarga simulada (página inglesa, TLS, sin enlace) e intermedio manipulado; línea de órdenes, y un control con pandas (los 41 × 225 valores y las 225 fechas del Excel) y numpy (error medio absoluto, raíz del error cuadrático medio y sesgo). Además, ocho mutaciones del código comprobadas a mano el 29/11 (todas hacen fallar alguna comprobación).

## Validación con datos reales (29/11/2026, flujo `nowcast-validacion`)

Descarga directa de airef.es con el paquete de certificados del colector (sin `REQUESTS_CA_BUNDLE`), Excel `Datos_MIPred-20261120.xlsx` (Last-Modified: 20/11/2026, 11:07:39 GMT), huella `e396cae012f5`; segunda pasada «Sin cambios».

**Cuarto trimestre de 2026: AIReF estima un 0,77 % (0,769842) frente al tercero**, actualizado el 20/11/2026 con la cifra de negocios de los servicios (IASS); sexta estimación del trimestre (primera, 0,66 % el 04/11 con el PMI de servicios; anterior, 0,75 % el 17/11). Avance del INE del tercer trimestre: 0,63 % (30/10/2026). Historial de 11 trimestres (2024T1 a 2026T3): la última estimación se ha quedado de media a 0,185 puntos del avance (raíz del error cuadrático medio, 0,210; sesgo, −0,072) y la primera, a 0,108; mayor diferencia de la última, −0,34 puntos en el primer trimestre de 2026; revisión media del INE sobre su avance, 0,103 puntos. Verificado sobre el dato, no estimado.

## Entrega a Tecnología

- Fragmento: `https://datos.elespeculador.com/nowcast/fragmento-wp.html` (marcas `nowcast:inicio` / `nowcast:fin`); muestra en `nowcast/ejemplos/fragmento-wp.html`. JSON: `https://datos.elespeculador.com/nowcast/datos/ultima.json` (muestra en `nowcast/ejemplos/ultima.json`).
- Página: 9787, `/pib-espana-tiempo-real/`, en borrador desde el 29/11/2026 con el contenido de la validación (entero entre las marcas, dentro de un bloque `wp:html`; comprobado con la longitud y el MD5 del contenido guardado).
- Copia a la página: **sin escenario DIARIO de Make**. La escribe el propio servidor (`servidor/escribir_wp.py`, fila `nowcast` de `servidor/paginas_wp.csv`) cuando se encienda la escritura directa, en su fase 1 (`ESPEC_WP_SOLO=morosidad,ciclo,nowcast`).
- Horario: 13:15 y 18:15 de lunes a viernes. Dato nuevo: cambia la huella cuando AIReF sube un Excel con otra fecha, indicador, valor o color; casi todas las pasadas terminan en «Sin cambios».
