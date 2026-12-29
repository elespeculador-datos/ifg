# Vigilancia de los comunicados de la CNMV

Que ninguna empresa del IBEX 35 se quede sin comunicados sin que nadie lo vea.

**Por qué**: el 24/11/2026 se vio que Logista y Colonial llevaban trece meses sin un solo comunicado en el colector `cnmv`. Firman en la CNMV como «Logista Integral» y «Colonial SFL», y sus alias de `cnmv/empresas.csv` eran los antiguos. El colector terminaba siempre en «correcto», así que sus fichas salían vacías y no se abría ninguna incidencia. Arreglado en la PR #124; esta pasada evita que vuelva a pasar en silencio.

**Qué hace** (`vigilancia.py` 1.1.0, todos los días a las 09:25, después de `cnmv`):
- Lee los dos ficheros que deja `cnmv`: `cnmv/datos/ibex35.csv`, el listado de trece meses de los comunicados que entran en un recuadro, con el ISIN de cada empresa, y `cnmv/datos/comunicados.csv`, con todos los comunicados leídos, de cualquier emisor y sin clasificar. A cada empresa se le atribuyen los suyos por su alias de `cnmv/empresas.csv`, como hace `cnmv`.
- Para con error, que abre la incidencia `vigilancia-fallido`, si alguna empresa del IBEX 35:
  - no tiene ningún comunicado en el listado: su alias no reconoce el nombre con el que firma hoy (si firma comunicados de otro tipo, el error lo dice: entonces el alias funciona y lo que falla es que ninguno entra en un recuadro);
  - lleva más de 150 días sin firmar ningún comunicado, de ningún tipo. En los catorce meses hasta el 28/12/2026, el hueco más largo entre dos comunicados de una misma empresa fue de 110 días (Puig), y ninguna llevaba más de 61 días callada (Naturgy);
  - está en el listado pero no aparece en el fichero de todos: los dos ficheros no casan.
- También para si falta cualquiera de los dos ficheros o si alguno está vacío.
- **Aviso, sin parar**: una empresa con más de 150 días sin nada en los recuadros pero con comunicados recientes de otro tipo queda en `avisos` de la salida y en el registro. No es un fallo de lectura; es para mirar si alguno de sus comunicados tendría que entrar en un recuadro.
- El error nombra la empresa y su alias.
- No descarga nada ni toca las salidas de otros colectores. Deja `vigilancia/datos/ultima.json` con el recuento, el último comunicado y los días de silencio de cada empresa, en los recuadros (`comunicados`, `ultimo`, `dias`) y de cualquier tipo (`comunicados_todos`, `ultimo_todos`, `dias_todos`), los `problemas` y los `avisos`.

**Por qué cambió en la 1.1.0 (incidencia #196, 28/12/2026)**: hasta la 1.0.0 el silencio se medía solo en los recuadros. Acciona saltó con 151 días: su último comunicado en un recuadro era del 30/07/2026 (cuentas del primer semestre). Comprobado en la CNMV el 29/12/2026: no se había perdido nada. Su alias reconoce 39 comunicados en catorce meses, el último del 17/12/2026 (información privilegiada 3450, el proyecto de fusión con Acciona Energía), y la numeración de información privilegiada no tiene huecos. Lo que pasa es que Acciona presenta cuentas cada semestre y lo que publicó desde julio (el informe de tendencias de negocio del tercer trimestre, el contrato de liquidez, la fusión) no entra en ninguno de los recuadros. Si el informe de tendencias tendría que salir en «Resultados» es una decisión de criterio que no toca este cambio: hoy los datos operativos no cuentan como resultados (revisión del 24/11/2026).

**Comprobado con los datos reales**: con el listado del servidor del 25/11 a las 17:25 (todavía con los alias antiguos), la 1.0.0 avisaba justo de Logista y Colonial. Con los dos ficheros del servidor del 29/12/2026 a las 07:05, la 1.1.0 termina con código 0, 35 de 35 empresas, ningún problema y un aviso, el de Acciona.

**Pruebas**: `python3 vigilancia/pruebas_vigilancia.py` (sin red, 25 comprobaciones; 20 mutaciones detectadas el 29/12/2026). Cubren:
- empresa sin comunicados, con y sin comunicados de otro tipo;
- empresa callada 151 días de verdad, y 150 justos;
- el caso de Acciona: 151 días sin recuadros con comunicados recientes de otro tipo (aviso, no problema);
- emisor de nombre parecido que el alias no reconoce;
- listado vacío, fichero de todos vacío y ficheros que no casan;
- filas sin ISIN, sin emisor o sin fecha;
- seis pasadas completas con la composición y los alias reales del IBEX 35 (código 0, aviso, código 1, sin `comunicados.csv` y con `--comunicados`).

**Composición**: usa `cnmv.comunicados.empresas_ibex`, así que vence con ella (`IBEX35_VALIDA_HASTA`). Si vence, también para con error, y eso también es algo que hay que ver.
