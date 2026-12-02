# Salidas a bolsa en España desde 2000 (índice 12)

**Pregunta que responde.** Qué empresas han salido a la bolsa española con una oferta pública de acciones desde 2000, cuánto colocaron y cuáles siguen cotizando hoy.

**Página.** 8656, `/salidas-a-bolsa-espana/`, en borrador. Nombra empresas: no se publica sin permiso expreso de Federico.

## Fuentes y licencias

| Fuente | Qué da | Licencia |
|---|---|---|
| CNMV, informes anuales sobre los mercados de valores 2000-2025 | Las salidas con oferta de cada año: tipo, importe y fecha de registro (anexos de ofertas públicas y anexo I.2). Fecha y motivo de las exclusiones (anexo de sociedades excluidas). | Verificada el 02/11/2026 (aviso legal de la CNMV): reutilización citando la fuente. |
| CNMV, otra información relevante y registro de folletos de admisión | Las salidas de 2026, que aún no tienen informe anual (TSK y Digi). | La misma. |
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
  - `datos/ultima.json`.
- **Códigos de salida**: 0, correcto; 1, hay algo que curar; 2, registro inválido o FIRDS inaccesible.

## Pruebas

`python3 salidas_bolsa/pruebas_salidas_bolsa.py`, sin red:

- **Control.** El registro real cuadra, año a año, con el recuento de la CNMV (`trabajo/cnmv_resumen_anual.csv`), comprobado con pandas.
- **Datos simulados** con resultados conocidos.
- **Mutaciones** del registro, que tienen que parar la pasada.
- **FIRDS simulado.**
- **Línea de órdenes.**

## Pendiente antes de publicar

1. **Primera sesión.** Falta en 22 filas, todas de 2000 a 2014 sin ISIN vigente en FIRDS. Hay que sacarla del comunicado de cada empresa en la CNMV; mientras tanto, la tabla muestra «—».
2. **Importes.**
   - Sin importe por empresa en la CNMV: 2004 (Fadesa, Telecinco y Cintra), 2010 (Amadeus y Enel Green Power), 2024 (Puig y Cox) y la parte de venta de Digi.
   - 13 importes difieren en 1 M€ o más de los de la #48 (ver `trabajo/cnmv_salidas_trabajo.csv`). La página publica el de la CNMV y explica qué recoge.
3. **Exclusiones.** Iberia, Iberdrola Renovables y Riofisa no figuran en los anexos de sociedades excluidas: hay que confirmar su fecha y su motivo con un documento de la CNMV.
4. **Permiso expreso de Federico** para publicar.
