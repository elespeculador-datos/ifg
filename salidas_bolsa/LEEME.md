# Salidas a bolsa en España desde 2000 (índice 12)

**Pregunta que responde.** Qué empresas han salido a la bolsa española con una oferta pública de acciones desde 2000, cuánto colocaron y cuáles siguen cotizando hoy.

**Página.** 8656, `/salidas-a-bolsa-espana/`, en borrador. Nombra empresas: no se publica sin permiso expreso de Federico.

## Fuentes y licencias

| Fuente | Qué da | Licencia |
|---|---|---|
| CNMV, informes anuales sobre los mercados de valores 2000-2025 | Las salidas con oferta de cada año: tipo, importe (o, si no lo desglosa, los totales con los que cuadra el cálculo propio) y fecha de registro (anexos de ofertas públicas y anexo I.2). Fecha y motivo de las exclusiones (anexo de sociedades excluidas). | Verificada el 02/11/2026 (aviso legal de la CNMV): reutilización citando la fuente. |
| CNMV, registro de folletos de admisión, hechos relevantes y otra información relevante | Las salidas de 2026, que aún no tienen informe anual (TSK y Digi). La primera sesión que FIRDS no tiene: fecha en que la CNMV registró la admisión de las acciones (`trabajo/cnmv_admisiones.csv`). Las tres exclusiones que no están en los informes anuales (Iberia, Iberdrola Renovables y Riofisa). | La misma. |
| ESMA, FIRDS | Si la acción sigue admitida en XMAD, su fecha de inicio de negociación y las acciones nuevas que aparecen en XMAD. | Verificada el 02/12/2026 (aviso legal de los registros de ESMA). Reproducción autorizada citando la fuente. Si se transforma, hay que decirlo. Sin logotipo ni apariencia de respaldo de ESMA. |

No hay precios ni cotizaciones. La versión anterior (#48, rama `salidas-borrador`) salía del registro de ofertas públicas de BME (riesgo A) y queda archivada. La lista de la CNMV coincide con ella en las 68 salidas de 2000 a 2025: ni una más ni una menos.

## Cómo funciona

- **Lista curada.** La lista es `registro.csv`, curada a mano, con la fuente de cada dato en su columna (`fuente_oferta`, `fuente_primera_sesion`, `fuente_exclusion`).
  - El colector valida el registro antes de publicar: formato, fechas, dígito de control del ISIN, coherencia entre estado y exclusión, y fuente de la CNMV en cada oferta y en cada exclusión.
- **Pasada diaria.** `salidas_bolsa.py --salida <carpeta>` hace dos o tres consultas a FIRDS:
  - comprueba que las admitidas siguen admitidas en XMAD;
  - busca acciones nuevas en XMAD desde el 1 de enero, o en los últimos 120 días si abarca más.
- **Qué hace con lo que encuentra.** Una acción nueva que no esté en el registro ni en `descartes.csv`, o una admitida que FIRDS ya no tenga, hace terminar la pasada con código 1.
  - Las salidas se escriben igualmente.
  - El servidor abre la incidencia `salidas_bolsa-fallido`, que se cierra sola en la primera pasada limpia.
- **Curar una alerta.**
  - Si es una salida con oferta, se añade su fila con el documento de la CNMV.
  - Si no lo es (cambio de ISIN, paso desde BME Growth, ampliación, derechos), se anota en `descartes.csv` con la prueba.
- **Salidas** (solo se reescriben si cambian los datos publicados):
  - `fragmento-wp.html`, con las marcas `<!-- salidas_bolsa:inicio HUELLA -->` y `<!-- salidas_bolsa:fin -->`;
  - `index.html`;
  - `datos/salidas.csv`;
  - `datos/descartes.csv` (desde la 1.3.0: las admisiones en XMAD que no son salidas con oferta, con el motivo);
  - `datos/ultima.json`.
  - Dos excepciones: `datos/ultima.json` se escribe en cada pasada, y `datos/descartes.csv`, en cuanto cambia `descartes.csv`. Los descartes no entran en la huella, así que antes del 27/12/2026 un descarte nuevo no llegaba al CSV público hasta que cambiaba el registro.
- **Datos abiertos** (1.3.0, 14/12/2026):
  - El fragmento lleva los enlaces «Descargar los datos» a `ESPEC_DATOS_BASE` + `salidas_bolsa/`. Por defecto, `https://datos.elespeculador.com/salidas_bolsa/`: la web no enlaza a GitHub Pages (P10) y este colector solo corre en smpro-datos-1.
  - Todos los ficheros se escriben con permisos 644, para que nginx los sirva (antes, `mkstemp` los dejaba en 600 y datos.elespeculador.com daba 403).
  - La huella incluye la dirección de los datos: si cambia `ESPEC_DATOS_BASE`, cambian los enlaces y el fragmento se vuelve a escribir en WordPress.
- **FIRDS, consulta de altas** (18/12/2026, sin cambio de versión ni de huella): el intervalo de fechas va como filtro (`fq`) y no dentro de `q`. Desde el 17/12, FIRDS daba 504 a la consulta con el intervalo y los códigos CFI juntos; con `fq` responde en menos de un segundo. El intervalo se vuelve a comprobar en el colector.
- **FIRDS lenta a la hora de la pasada** (1.4.0, 31/12/2026): a las 06:50 UTC, ESMA deja a menudo sin contestar la búsqueda de altas nuevas (504 el 29 y el 31/12/2026, tras cuatro intentos y tres minutos; el mismo día contestaba en segundos a las 08:52 y a las 08:55). Esa búsqueda solo sirve para curar el registro a mano y el estado de cada salida ya está comprobado, así que un día sin ella no cambia nada de lo publicado. Desde la 1.4.0, `ultima.json` guarda `altas_consultadas`, la fecha de la última búsqueda buena. Si falla y esa fecha tiene tres días naturales o menos (`DIAS_SIN_ALTAS`), la pasada avisa en el registro y termina con código 0; con más de tres días, sin fecha o con una fecha posterior a la de la pasada, termina con código 1 como antes. Tres días cubren el fin de semana detrás de un viernes fallido y abren la incidencia al segundo día hábil seguido. Una admitida que FIRDS ya no tenga o una acción nueva sin revisar siguen parando siempre. También desde la 1.4.0, la fecha de «consultado el …» de la página avanza con cada consulta a FIRDS, aunque no cambie ninguna salida: antes se quedaba con la del último cambio de los datos (el 30/12/2026 el borrador decía «consultado el 23/12/2026» con FIRDS consultado esa mañana). «Datos actualizados el …» sigue siendo la fecha del último cambio. 139 comprobaciones (eran 122); 14 mutaciones detectadas.
- **Códigos de salida**: 0, correcto; 1, hay algo que curar; 2, registro inválido o FIRDS inaccesible.

## Pruebas

`python3 salidas_bolsa/pruebas_salidas_bolsa.py`, sin red:

- **Control.** El registro real cuadra, año a año, con el recuento de la CNMV (`trabajo/cnmv_resumen_anual.csv`), comprobado con pandas.
- **Control de la primera sesión.** Con pandas: de 2002 a 2018, la fecha de registro de la admisión en la CNMV es la de FIRDS en las 13 salidas que tienen las dos; cada primera sesión tomada del registro de admisión coincide con `trabajo/cnmv_admisiones.csv`.
- **Datos simulados** con resultados conocidos.
- **Mutaciones** del registro, que tienen que parar la pasada.
- **FIRDS simulado.**
- **Línea de órdenes.**

## Pendiente antes de publicar

1. **Primera sesión.** Falta en 3 filas; la tabla muestra «—». En las otras 19 que FIRDS no tiene se usa la fecha en que la CNMV registró la admisión de las acciones: de 2002 a 2018 coincide con la de FIRDS en las 13 salidas que tienen las dos (`trabajo/cnmv_admisiones.csv`; en 2026 la CNMV la registra la víspera). En 2000 y 2001 se exige además que coincida con el «Alta» del anexo A.2.18 del informe anual.
   - Prisa e Iberia: el informe anual da el alta el día anterior al registro de la admisión (27/06/2000 frente a 28/06/2000; 02/04/2001 frente a 03/04/2001).
   - Enel Green Power: la CNMV registró la admisión el 03/11/2010 y el hecho relevante de fijación del precio la preveía para el 04/11/2010.
2. **Importes.**
   - Sin importe por empresa en la CNMV. Desde la 1.2.0 (07/12), cinco van como cálculo propio, con asterisco en la tabla y el detalle en `importe_nota`. Son acciones colocadas por su precio, con los comunicados de la oferta registrados en la CNMV. Cuatro cuadran con los totales anuales de la CNMV; Telecinco no se puede cuadrar, porque el total de 2004 incluye a Fadesa y Cintra:
     - Telecinco, 865,9 M€ (74.185.584 acciones y el green shoe entero, 11.127.837, a 10,15 €);
     - Amadeus, 1.444,4 M€, y Enel Green Power, 71,4 M€ (tramo español). Juntas dan los 605,7 M€ de OPV de 2010;
     - Puig, 2.744,5 M€, y Cox, 176,9 M€. Juntas dan los 1.559,5 M€ de OPS de 2024.
   - Siguen con «—» Fadesa y Cintra (2004): los comunicados están escaneados y no hay total de la CNMV con el que cuadrarlos. También falta la parte de venta de Digi.
   - 13 importes difieren en 1 M€ o más de los de la #48 (ver `trabajo/cnmv_salidas_trabajo.csv`). La página publica el de la CNMV y explica qué recoge.
3. **Permiso expreso de Federico** para publicar: dado el 09/12/2026 (19:54). Revisión de Cumplimiento del 09/12 sobre la salida de la 1.2.0 con FIRDS de ese día: publicable; solo pedía corregir una mayúscula tras punto y coma en la nota de método (1.2.1).
