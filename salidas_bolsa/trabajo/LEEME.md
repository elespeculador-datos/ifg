# Índice 12 · Salidas a bolsa en España desde 2000 · ficheros de trabajo

Trabajo previo al colector `salidas_bolsa/` (la carpeta `salidas/` está en `.gitignore`). **No se publica nada desde aquí.** Sustituye a la base de la #48 (`salidas-borrador`), que salió del registro de ofertas públicas de BME (riesgo A de licencia).

## Fuentes

| Fuente | Qué da | Licencia |
|---|---|---|
| Informes anuales de la CNMV, 2000-2025 (`informes_cnmv_es.txt`, rutas bajo `https://www.cnmv.es`) | Qué empresas salieron a bolsa con oferta cada año, tipo, importe, fecha de registro; exclusiones con fecha y motivo | Verificada el 02/11/2026 (aviso legal de la CNMV): reutilización con cita de la fuente |
| CNMV, registro de folletos de admisión (`/portal/consultas/folletos/folletosadmision.aspx?nif=…&page=…`) y hechos relevantes hasta 08/02/2020 (formulario `/Portal/hr/busquedahr`, por entidad y fechas) | Fecha en que la CNMV registró la admisión de las acciones de cada salida; comunicados de la oferta, de la admisión y de las exclusiones por fusión | La misma que los informes anuales |
| FIRDS de ESMA (`registers.esma.europa.eu`, núcleo `esma_registers_firds`) | Si la acción sigue admitida hoy en BME (XMAD) y desde qué fecha | Verificada el 02/12/2026 (aviso legal de los registros de ESMA): reproducción autorizada citando la fuente; si se transforma, decirlo; sin logotipo ni apariencia de respaldo de ESMA |

## Ficheros

- `cnmv_salidas_trabajo.csv`: las 68 salidas con oferta de 2000 a 2025 según la CNMV, con página del PDF, cruzadas con las filas de la #48 (importe, tipo y fecha de las dos).
- `cnmv_resumen_anual.csv`: recuento por año de la CNMV frente a la #48 (coinciden los 26 años).
- `cnmv_no_realizadas.csv`: ofertas registradas que no llegaron a hacerse (Probitas, Lanetro Zed, Tremon).
- `cnmv_exclusiones.csv`: fecha y motivo de la CNMV para las 28 excluidas: 25 de los anexos de sociedades excluidas y 3 de hechos relevantes (Iberia, Iberdrola Renovables y Riofisa).
- `firds_estado.csv`: estado en FIRDS de las 42 filas con ISIN.
- `cnmv_admisiones.csv`: registro de admisión de 37 salidas (las 22 que FIRDS no tiene y 15 de control con FIRDS), con el «Alta» de los informes anuales 2000-2002 y otros documentos de la CNMV. De 2002 a 2018 la fecha de registro de la admisión es la primera sesión de FIRDS en los 13 controles; en 2026 (TSK y Digi), la víspera. Columna `uso`: control, primera sesión (se lleva al registro) o por confirmar.
- `scripts/`: los guiones de trabajo con los que se han generado (rutas del entorno de la sesión; no son el colector).

## Lo que falta antes de publicar

1. ~~Primera sesión de las 22 filas que FIRDS no confirma~~ Resuelta el 03/12 en 19 con el registro de folletos de admisión de la CNMV (`cnmv_admisiones.csv`). Quedan Prisa, Iberia y Enel Green Power, con dos fechas de la CNMV que no coinciden.
2. Importes con diferencia de 1 M€ o más frente a la #48 (13 filas, la mayor Acciona Energía) y los que la CNMV no da por empresa (2004, 2010 y 2024). Los hechos relevantes de cada oferta permiten calcularlos (acciones colocadas por precio); falta decidir si se publican como cálculo propio.
3. ~~Iberia, Iberdrola Renovables y Riofisa: fecha y motivo de exclusión~~ Resuelta el 03/12 con hechos relevantes registrados en la CNMV (ver `cnmv_exclusiones.csv`).
4. ~~TSK y Digi (2026)~~ Añadidas el 02/12 con sus comunicados en la CNMV (OIR 40655 y 40839 de TSK; 41897 y 41910 de Digi) y el registro de folletos de admisión (143207 y 143225). De Digi falta el importe de la parte de venta.
