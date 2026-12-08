# Accionistas del IBEX 35 (indicador 13): solo personas jurídicas

Los accionistas significativos de cada empresa del IBEX 35, tal y como figuran en el registro de participaciones significativas de la CNMV (última notificación de cada accionista, Real Decreto 1362/2007), **limitados a las personas jurídicas**: empresas, fondos, bancos, fundaciones, administraciones y acciones concertadas. Las participaciones de personas físicas se cuentan por empresa y no se publican ni se guardan (decisión de Federico del 18/11/2026; regla 2 del catálogo: datos de personas físicas pasan por Cumplimiento, y aquí la solución es no publicarlos).

- Script: `accionistas/duenos.py --salida $ESPEC_DATOS_DIR/accionistas` (servidor smpro-datos-1, `servidor/ejecutar.sh accionistas`, 06:45 de martes a sábado; ver `DESPLIEGUE.md`).
- Salida (https://datos.elespeculador.com/accionistas/): `fragmento-wp.html` (entre `<!-- accionistas:inicio HUELLA -->` y `<!-- accionistas:fin -->`, con el marcado Dataset), `index.html`, `datos/accionistas.csv`, `datos/ultima.json`. La huella de la primera línea solo cambia si cambian los datos (incluida la cuenta de participaciones excluidas): el escenario de Make solo escribe cuando hay datos nuevos.
- Página de WordPress: /accionistas-ibex-35/ (8632, publicada el 24/11/2026; retirada el 21/10/2026 por los datos de personas físicas).
- Comprobaciones sin red: `python accionistas/pruebas_accionistas.py` (117: clasificador con nombres reales de entidades y nombres **inventados** de personas, lista de revisados, filtro, avisos y errores sin nombres, retención, barrera, huella, escritura , pasada completa con `main` y el auditor de copias). Flujo `accionistas-validacion` (a mano): pasa el colector sobre la última consulta real del servidor sin volver a consultar a la CNMV; su registro es público y solo da recuentos.

## Regla: en las tablas de accionistas no se publican personas físicas (Legal, 08/12/2026)

Cuatro capas, cada una independiente de las demás; las pruebas rompen cada capa por separado y comprueban que las otras paran a la persona.

1. **Filtro al leer** (`filtrar_empresa`, dentro de `consultar`): las filas que no son de personas jurídicas se cuentan (`fisicas_excluidas`) y se descartan antes de guardar nada, también antes de los avisos y del respaldo de la consulta anterior. La «información adicional» de la CNMV se vacía siempre: puede nombrar a quien controla una sociedad o a los miembros de una acción concertada.
2. **Lista cerrada** (`titulares_revisados.csv`): solo se publica un titular que una persona ha revisado. Uno nuevo se retiene (no se guarda ni se nombra en el registro), se cuenta en `pendientes_revision` («Hay una participación nueva en revisión») y la pasada termina con **código 1**, que abre la incidencia `accionistas-fallido`. Para darlo de alta: mirar el titular en la ficha de la CNMV de esa empresa, comprobar que es una entidad y añadirlo al CSV con fecha y, si hace falta, nota; la PR pasa las pruebas, que exigen que todo el CSV pase el clasificador y no tenga la forma de persona. Sin el fichero, no se publica nada.
3. **Barrera** (`comprobar_publicable`, justo antes de escribir): cada fila publicable debe no tener la forma «APELLIDOS , NOMBRE», pasar el clasificador, estar en la lista, llevar la información adicional vacía y no traer campos nuevos. Si falla algo, `PersonaFisicaEnSalida`, **código 4** y no se escribe ningún fichero: se queda la última salida buena y se abre la incidencia.
4. **Registros sin nombres**: avisos y errores nombran a las filas de personas como «una participación de persona física» (`_quien`). Los registros del servidor acaban en las incidencias de GitHub, que son públicas.

Cómo se decide qué es una persona jurídica (`persona_juridica`), por este orden y comparando palabras enteras sin tildes ni puntos:
1. Nombre con la forma «APELLIDOS , NOMBRE» de la CNMV (una coma, sin cifras): es entidad solo si lo que va tras la coma es una forma societaria (`FORMAS`: S.A., S.L., S.A.U., B.V., INC, LLC, LTD, SARL…). «PONTEGADEA INVERSIONES, S.L.» sí; «REAL MARTIN , ANA» no.
2. Sin esa forma: es entidad si lleva una palabra propia de entidades (`PALABRAS_JURIDICAS`: FUND, BANK, CAPITAL, FUNDACIÓN, SOCIEDAD, ESTATAL, AUTHORITY, CONCERTADA…), o si el nombre termina en una forma societaria. Las formas que coinciden con apellidos o partículas (SÁ, AS, SE, CO…, `FORMAS_AMBIGUAS`) solo cuentan al final. «REAL» ya no es palabra de entidad: es apellido.
3. Si no, solo es entidad si está en la lista corta `CONOCIDAS` (BlackRock, Vanguard, Norges, FROB, Sonatrach…). En la duda, persona física: mejor perder cobertura que publicar a una persona.

«ACCION CONCERTADA» es la fila con la que la CNMV recoge una notificación de acción concertada (varios titulares que se ponen de acuerdo para votar). Se trata como entidad por la palabra CONCERTADA: la fila no nombra a nadie y su información adicional no se publica.

Validación del 08/12/2026 con la consulta real del servidor (`ultima.json` de las 06:45 del día anterior): 133 participaciones de 83 titulares, todas en la lista revisada; 26 de personas físicas excluidas; el fragmento y el CSV salen idénticos byte a byte (huella `9a4d698dcc40`).

Notas:
- La CNMV no tiene enlaces fijos por NIF: cada vez se busca la entidad por nombre (formulario ASP.NET), se elige si hay varias y se sigue el enlace de un solo uso de la ficha. Si cambia el nombre de una empresa en la CNMV, hay que tocar `EMPRESAS`.
- Ferrovial (Países Bajos) y ArcelorMittal (Luxemburgo) no se toman de la CNMV: sus accionistas comunican al supervisor de su país.
- Condiciones de la CNMV (nota legal verificada el 02/11/2026): reproducción fiel, sin alterar; se permiten cálculos; si entra en un producto de pago, decir al comprador que es gratis en cnmv.es. Los nombres de las entidades se reproducen como los publica la CNMV.

Auditor de copias (`accionistas/auditar_copias.py`): recorre carpetas, ficheros y tar y da, por fichero, cuántos nombres de personas físicas lleva, sin imprimir ninguno. Sirve para limpiar copias antiguas en el servidor (respaldos, instalación anterior y registros anteriores al 08/12/2026). Código 1 si encuentra algo.
