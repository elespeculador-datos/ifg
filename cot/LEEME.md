# Posicionamiento especulativo, COT de la CFTC (indicador 20a)

De lunes a sábado a las 07:00 (hora de Madrid; hasta el cambio de cron, solo sábados y lunes), el servidor smpro-datos-1 (`servidor/ejecutar.sh cot`, ver `DESPLIEGUE.md`) descarga de la API pública de la CFTC (Socrata, conjunto «Commitments of Traders, Legacy, futures only», `6dca-aqww`) las posiciones desde 2015 de 18 futuros (un informe por semana hasta el 08/12/2026 y dos desde el 14/12/2026), por código de mercado (los nombres cambiaron en 2022; los códigos no), y publica en `$ESPEC_DATOS_DIR/cot/` (https://datos.elespeculador.com/cot/):

- `fragmento-wp.html`: lectura de la semana (mercados más largos y más cortos en términos de tres años, extremos), tabla mercado por mercado (neto de los especuladores, variación a una y a cuatro semanas, neto sobre interés abierto, índice COT de tres años, percentil de tres años, lectura, neto de los comerciales), cuatro gráficos SVG de tres años (euro, oro, WTI, S&P 500) y método, entre `<!-- cot:inicio HUELLA -->` y `<!-- cot:fin -->`;
- `index.html`: página propia de la salida;
- `datos/ultima.json` (versión 1.1.0) y `datos/serie.csv` (netos de todos los mercados en cada informe desde 2015).

Pregunta del lector (trader de tntbolsa; contenido premium según la decisión de Federico del 18/11/2026): ¿cómo están colocados los grandes especuladores en los futuros que mueven a los mercados y dónde hay un extremo?

Mercados (código CFTC): euro 099741, libra 096742, yen 097741, índice dólar 098662, bitcoin 133741, oro 088691, plata 084691, platino 076651, cobre 085692, WTI 067651, gas natural 023651, S&P 500 E-mini 13874A, Nasdaq 100 mini 209742, nota a 10 años 043602, VIX 1170E1, trigo SRW 001602, maíz 002602, soja 005602. Comprobados en la API el 19/11/2026.

Fuente y licencia: CFTC, Commitments of Traders, obra del Gobierno federal de EE. UU. (dominio público; anotado en el catálogo el 02/11/2026; la nota de copyright por escrito es opcional y no bloquea). Las cifras se reproducen sin modificar; neto, índice COT y percentiles son de El Especulador (CC BY 4.0).

Método: neto de los no comerciales = largos − cortos (futuros, sin opciones); variación a una y a cuatro semanas, contra el informe más cercano a 7 y a 28 días antes (a 3 días de ellos como mucho; si no lo hay, no se publica); neto sobre el interés abierto; índice COT = (neto − mínimo de 156 semanas) / (máximo − mínimo) × 100; percentil «débil» del neto en 156 semanas (caso de control contra scipy); ambos con una observación por semana, el último informe de cada una, y solo con 52 semanas de serie. Lectura: «largo extremo» o «corto extremo» desde 90 o hasta 10 en el índice o el percentil; «largo» o «corto» desde 75 o hasta 25; en medio, «zona media». Neto de los comerciales a título informativo. Sin predicción ni recomendación: «describe cómo están colocados, no lo que hará el precio».

Reglas: si la API no responde (cuatro reintentos), la respuesta no es JSON o está vacía, faltan columnas, hay posiciones negativas o el último informe tiene más de 30 días, el script se para sin publicar y `servidor/ejecutar.sh` abre la incidencia `cot-fallido`; con más de 12 días solo avisa (la CFTC retrasa el informe en festivos). Un mercado que falte en la respuesta se avisa y los demás salen. Sin cambio de huella (fecha del informe y netos) no reescribe; `--forzar` regenera.

Comprobaciones sin red: `python cot/pruebas_cot.py` (55 comprobaciones con un JSON simulado de la API y valores conocidos, y con las cifras reales del euro del cambio de calendario: lectura y paradas, netos, variaciones, índice COT en el máximo y en mitad del rango, percentil contra scipy, tramos, desfase, mercado ausente, huella, fragmento con cuatro gráficos, JSON, CSV, no reescritura).

Validado con datos reales el 19/11/2026 (flujo `cot-validacion`, ejecución 44419014071): informe del 10/11/2026, 18 mercados, 10.972 observaciones desde el 06/01/2015; extremos cortos de tres años en euro (−136.396 contratos, índice 6), plata, WTI, gas natural y nota a 10 años; yen, índice dólar y bitcoin largos. Verificados sobre el dato, no estimados.

Entrega a Tecnología: fragmento `https://datos.elespeculador.com/cot/fragmento-wp.html` (marcas `cot:inicio`/`cot:fin`), JSON `https://datos.elespeculador.com/cot/datos/ultima.json`; pasada de lunes a sábado a las 07:00 (la CFTC publica los miércoles y los viernes a las 15:30 de Washington, y uno o dos días después si hay festivo federal); dato nuevo cuando cambia la huella (dos veces por semana). Página de WordPress en borrador: /posicionamiento-especulativo-cot/ (zona premium cuando exista). Dependencias: `requests pandas`.

1.0.2 (25/11/2026): la frase de resumen nombra los mercados como se escriben en una frase (en minúscula, sin el paréntesis de la tabla) y une las listas con «y» («yen, índice dólar y soja»); los extremos se agrupan en largos y cortos. La huella incluye la versión: la página se reescribe en la primera pasada tras la fusión.

1.1.0 (27/12/2026): **la CFTC publica el informe dos veces por semana desde el 16/12/2026** (comunicado 9336-26, del 14/12/2026, y calendario oficial, leídos el 27/12/2026): el miércoles, con las posiciones del lunes, y el viernes, con las del miércoles. El colector siguió en «correcto», pero:
- «Semana» comparaba con el informe anterior, que ya no es el de una semana antes: con el del 21/12, con el del 16/12 (cinco días). En WTI y en soja cambiaba el signo.
- «4 semanas» comparaba con el último informe de al menos 28 días antes: con el del 21/12, con el del 17/11 (34 días). En cobre cambiaba el signo.
- El texto decía «martes 21/12/2026 (publicado el viernes siguiente)»: el 21/12/2026 es lunes y se publicó el miércoles 23.
- El percentil contaba dos veces las semanas con dos informes. Con el del 21/12 la diferencia era de 1,1 puntos como mucho (cobre) y ninguna lectura cambiaba.

Ahora las variaciones se miden en días, con la fecha del informe con que se comparan en el JSON (`variacion_semana_desde`, `variacion_4_semanas_desde`) y en la página; el percentil y el índice usan el último informe de cada semana (`semanal`), y el día de la semana sale de la fecha. `serie.csv` no cambia: lleva todos los informes. Los nombres de los campos del JSON se mantienen.
