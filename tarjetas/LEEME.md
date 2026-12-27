# Tarjetas: un fichero común para los objetos de elespeculador.com

Cada indicador publica su página con su propio formato. Este módulo lee lo que dejan los doce que están listos para un objeto visible y escribe, para cada uno, los mismos campos: cifra, lectura, serie corta para dibujar, fuente y fecha. La web pinta doce tarjetas con una sola plantilla y no calcula nada: la cifra de la tarjeta es la de la página.

- No descarga nada y no toca las salidas de los demás: solo lee `$ESPEC_DATOS_DIR/<colector>/datos/`.
- Salida, en `$ESPEC_DATOS_DIR/tarjetas/`: `datos/<id>.json` (una tarjeta) y `datos/ultima.json` (todas y los fallos de la pasada). En la web: `https://datos.elespeculador.com/tarjetas/datos/ultima.json`.
- El aspecto no está aquí: es de la plantilla de la web, y lo aprueba Federico.

## Contrato 1.0

| Campo | Qué es |
|---|---|
| `contrato`, `id` | «1.0» y el nombre del colector |
| `nombre`, `pregunta` | título corto (26 caracteres) y la pregunta que responde (60) |
| `cifra`, `unidad`, `unidad_corta` | la cifra ya escrita en español («−2,4») y lo que mide; la corta, para móvil |
| `valor`, `decimales` | la misma cifra como número, por si la web la necesita |
| `estado` | etiqueta `{texto, tono}` o `null`. Tono: `verde`, `ambar`, `rojo` o `neutro` |
| `lectura`, `destacado` | una o dos frases (160 caracteres) y el trozo que va en negrita, o `null` |
| `nota` | letra pequeña opcional: qué entra en la cifra |
| `grafico` | `null`, una `linea` o unas `barras` (abajo) |
| `fecha_dato`, `fecha_texto` | la fecha del dato y cómo se escribe |
| `fuente_texto` | la cita, con las fórmulas que piden la AIReF y el Banco de España, y qué cálculo es nuestro |
| `enlace` | la página del indicador |
| `aviso` | el aviso de contenido informativo |
| `valida_hasta` | último día en que se puede enseñar |
| `huella`, `construida` | cambian solo cuando cambia algo que se ve |
| `origen` | colector, versión, huella, fecha de publicación y última pasada |

`grafico` lleva siempre `tipo`, `nombre`, `unidad`, `decimales`, `hasta` y `descripcion` (el texto alternativo).
- `linea`: `puntos` como `[fecha, valor]`, de más antiguo a más reciente, `desde` y `referencia` (`{valor, texto}` o `null`). El último punto es la cifra de la tarjeta, salvo en estrés (la cifra es el percentil), en ciclo (son meses) y el día del avance del PIB.
- `barras`: `filas` con `texto`, `corto` (para móvil) y `valor`, y `maximo` (`null`: la mayor marca el tope). `nombre` se enseña debajo: es lo que dice qué miden.

## Lo que tiene que hacer la web

1. No enseñar una tarjeta si hoy es posterior a `valida_hasta`, o si `contrato` no empieza por «1.».
2. Enseñar siempre `fuente_texto`, `fecha_texto` y el enlace. Donde la tarjeta vaya suelta, también `aviso`; en un panel basta uno.
3. Escapar los textos: son texto, no HTML. `destacado` está literal dentro de `lectura`.
4. No recalcular, redondear ni reescribir. Si algo no gusta, se cambia aquí y cambia en todas partes.
5. El texto de la raya de referencia va del lado libre: debajo si la serie arranca por encima de ella.
6. El color nunca va solo: acompaña a `estado.texto`.

## Las doce

| Tarjeta | Cifra | Color | Vale |
|---|---|---|---|
| `cortos` | posiciones cortas publicadas y en cuántas empresas | no | 10 días |
| `estres` | percentil del indicador de estrés del BCE para España | percentil | 21 días |
| `ahorro` | rentabilidad real de un depósito de hasta un año | signo | 100 días desde fin de mes |
| `bonos` | tipo medio de la última subasta de Obligaciones a 10 años | no | 105 días |
| `directivos` | proporción de compras en trece semanas | no | 10 días |
| `divisas` | cesta de real, peso mexicano y lira frente al euro en doce meses | no | 10 días |
| `recompras` | importe de la última semana completa | no | 35 días |
| `cot` | cuántas de cuatro materias primas están en un extremo de tres años | no | 21 días |
| `expectativas` | inflación que esperan los hogares españoles a doce meses | no | 100 días desde fin de mes |
| `ciclo` | meses que lleva España en la fase actual | no | 75 días desde fin de mes |
| `nowcast` | estimación del PIB del trimestre; el día del avance, el dato del INE | no | 35 días |
| `morosidad` | créditos dudosos sobre el total | percentil | 125 días desde fin de mes |

- **Color por percentil**: verde por debajo de 50, ámbar de 50 a 90 y rojo desde 90, la misma regla del semáforo de la prima. **Color por signo**: el ahorro real, rojo si pierde y verde si gana. Donde no hay regla, no hay color: comprar, vender o estar en un extremo no es bueno ni malo.
- **`vale`** es mayor que el hueco normal entre dos datos de cada fuente. Mayor hueco medido: 98 días entre subastas a 10 años (2009-2010), 16 entre actualizaciones de la AIReF, 5 entre tipos del BCE.
- **Recompras, doce días**: una semana se enseña desde doce días después de su lunes. Con el calendario de pasadas (martes y jueves a las 08:30), a los diez días faltaba por comunicar el 12 % del importe de mediana y hasta el 34 %; a los quince, nada de mediana y como mucho el 6 % (35 semanas, 27/12/2026). Si hay informes que el lector nuevo tiene que releer, la línea empieza después del último.
- **Bonos**: la columna de 10 años del Tesoro alterna emisiones y títulos ya emitidos. Cuando al título le queda menos vida, lo dice la nota; cuando la subasta anterior fue de otra emisión (otro cupón), lo dice la lectura.
- **COT**: el colector marca un extremo por índice COT o por percentil. Las barras enseñan el percentil, que es lo que dice la frase («entre las más bajas de tres años»): el 21/12/2026 el gas estaba en un extremo con percentil 8 e índice 17, por encima del oro (21), que no lo estaba.
- **PIB**: los datos del INE van con un decimal, como los publica; las estimaciones de la AIReF, con dos.

## Cuándo no sale la tarjeta nueva

Falta un fichero, un campo o un mes; un número está fuera de lo posible; la serie no acaba en la cifra (el JSON y el CSV serían de pasadas distintas); la fase, el tramo o la rentabilidad no casan con sus datos; los sectores de cortos suman más empresas que el total; `recompras` es anterior a la 1.1.0; el texto nombra una empresa o un tenedor de los que salen en las fuentes, lleva vocabulario de señal o de pronóstico, o está mal formado.

En esos casos queda la tarjeta anterior, las demás se renuevan y la pasada termina con código 1: se abre `tarjetas-fallido`, que dice cuál y por qué. También termina con código 1 si alguna ha caducado: su colector se ha parado sin avisar.

## Añadir una tarjeta

Una entrada en `FICHAS`, una función que devuelva sus campos, su entrada en `FUNCIONES` y su caso en las pruebas. Letras y prima no están porque ya se ven en la web con los bloques de renta fija de Tecnología.

## Comprobaciones

`python tarjetas/pruebas_tarjetas.py`: 216, sin red y con datos simulados. Cubren la tarjeta exacta de cada indicador, sus variantes (singulares, signos, extremos, cambios de año), lo que tiene que parar, la barrera de nombres y vocabulario y la pasada completa. Control con otra biblioteca: ventanas de trece semanas contra pandas y cesta de divisas contra numpy. 57 versiones estropeadas a propósito, todas detectadas.

Con datos reales (27/12/2026, copia de lo publicado, con `cortos`, `cot` y `recompras` ya corregidos): doce de doce, código 0, 0,3 segundos. Las once cuya página no está pendiente de arreglo coinciden con ella cifra a cifra. Con los datos tal como estaban publicados salen diez: `cortos` y `recompras` se paran, y por eso van después de sus arreglos (PR #194 y #193).

## Despliegue

`45 8,12,14,18,21 * * 1-6`: después de cada tanda de colectores. La carpeta `tarjetas` tiene que estar en la lista blanca de nginx. Solo biblioteca estándar de Python.
