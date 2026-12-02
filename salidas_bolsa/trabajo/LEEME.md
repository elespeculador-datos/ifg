# Índice 12 · Salidas a bolsa en España desde 2000 · ficheros de trabajo

Trabajo previo al colector `salidas_bolsa/` (la carpeta `salidas/` está en `.gitignore`). **No se publica nada desde aquí.** Sustituye a la base de la #48 (`salidas-borrador`), que salió del registro de ofertas públicas de BME (riesgo A de licencia).

## Fuentes

| Fuente | Qué da | Licencia |
|---|---|---|
| Informes anuales de la CNMV, 2000-2025 (`informes_cnmv_es.txt`, rutas bajo `https://www.cnmv.es`) | Qué empresas salieron a bolsa con oferta cada año, tipo, importe, fecha de registro; exclusiones con fecha y motivo | Verificada el 02/11/2026 (aviso legal de la CNMV): reutilización con cita de la fuente |
| FIRDS de ESMA (`registers.esma.europa.eu`, núcleo `esma_registers_firds`) | Si la acción sigue admitida hoy en BME (XMAD) y desde qué fecha | Verificada el 02/12/2026 (aviso legal de los registros de ESMA): reproducción autorizada citando la fuente; si se transforma, decirlo; sin logotipo ni apariencia de respaldo de ESMA |

## Ficheros

- `cnmv_salidas_trabajo.csv`: las 68 salidas con oferta de 2000 a 2025 según la CNMV, con página del PDF, cruzadas con las filas de la #48 (importe, tipo y fecha de las dos).
- `cnmv_resumen_anual.csv`: recuento por año de la CNMV frente a la #48 (coinciden los 26 años).
- `cnmv_no_realizadas.csv`: ofertas registradas que no llegaron a hacerse (Probitas, Lanetro Zed, Tremon).
- `cnmv_exclusiones.csv`: fecha y motivo literal de la CNMV para 25 de las 28 excluidas.
- `firds_estado.csv`: estado en FIRDS de las 42 filas con ISIN.
- `scripts/`: los guiones de trabajo con los que se han generado (rutas del entorno de la sesión; no son el colector).

## Lo que falta antes del colector

1. Primera sesión de las 22 filas que FIRDS no confirma (ni por ISIN vigente ni por nombre o ISIN anterior): comunicado de la empresa en la CNMV.
2. Importes con diferencia de 1 M€ o más frente a la #48 (13 filas, la mayor Acciona Energía) y los que la CNMV no da por empresa (2004, 2010 y 2024).
3. Iberia, Iberdrola Renovables y Riofisa: fecha y motivo de exclusión con un documento de la CNMV.
4. ~~TSK y Digi (2026)~~ Añadidas el 02/12 con sus comunicados en la CNMV (OIR 40655 y 40839 de TSK; 41897 y 41910 de Digi) y el registro de folletos de admisión (143207 y 143225). De Digi falta el importe de la parte de venta.
