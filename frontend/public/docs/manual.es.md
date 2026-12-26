# Manual de usuario de DuckFlow

Actualizado: 25 dic 2026

DuckFlow es una aplicación web para analizar datos de principio a fin: cargarlos, explorarlos, limpiarlos, transformarlos, entrenar modelos de aprendizaje automático y presentar resultados en tableros, sin escribir código.

## 1. Introducción

Este manual explica cada pestaña de la aplicación en el orden en que normalmente se usa. Al final hay un glosario con los términos técnicos.

- **Para quién:** analistas, estudiantes y equipos que trabajan con tablas de datos.
- **Qué se necesita:** un navegador actual en computadora o celular. No hay que instalar nada.
- **Idioma y tema:** español e inglés, con tema claro, oscuro o automático (sección 9).
- **Flujo recomendado:** Cargar, Análisis, Limpiar, Transformar, Combinar, Entrenar, Modelos, Dashboard, Exportar o imprimir.

**Inicio de sesión.** Al abrir DuckFlow se pide usuario y contraseña. Cada persona ve únicamente sus propios datasets y modelos. En el engranaje, **Cuenta y usuarios** permite cambiar la contraseña y cerrar sesión. Los administradores también crean, desactivan, eliminan y restablecen la contraseña de otras cuentas. Las pestañas SQL y Código solo están disponibles para administradores. Las cuentas las crea únicamente el administrador y cada una requiere un correo electrónico válido y único. En **Cuenta y usuarios** puedes cambiar tu correo, activar o desactivar los avisos por correo y, si el servidor tiene el correo configurado, enviarte un correo de prueba. Cuando alguien te asigna una tarjeta en Equipos, recibes un aviso por correo.

**Sala de módulos y Equipos.** Después de iniciar sesión se abre la sala de módulos, con **Data Analyzer** y **Equipos**. El botón **Inicio** de cada módulo vuelve a la sala. En Equipos creas un equipo, agregas miembros por su nombre de usuario y creas tableros. Cada tablero tiene listas con tarjetas: arrastra las tarjetas entre listas (en el celular, cámbialas de lista desde la tarjeta), asigna responsable y fecha límite, marca etiquetas de color y comenta. Solo el propietario del equipo gestiona miembros y puede eliminar el equipo o sus tableros. Equipos requiere que el inicio de sesión esté activo.

## 2. Interfaz y primeros pasos

La pantalla tiene tres zonas: el panel lateral para cargar y elegir datasets, la barra superior con las pestañas de trabajo, y el área central donde se muestra cada herramienta.

| Zona | Para qué sirve |
| --- | --- |
| Panel lateral | Cargar archivos, ZIP o RAR, ver la lista de datasets cargados y elegir con cuál trabajar. |
| Pestañas | Análisis, Limpiar, Transformar, Combinar, Entrenar, Agrupar, Modelos, Dashboard, Gráficas, Kaggle y SQL. |
| Datos del dataset | Nombre, número de filas y de columnas del dataset activo. |
| Imprimir y Exportar | Imprimir el análisis, exportar el análisis completo o convertir el dataset a otro formato. |
| Engranaje | Menú de ajustes: tema, idioma y modelo de IA. |

En el celular el panel lateral se abre como un cajón con el botón de menú, y las pestañas se desplazan horizontalmente.

**Primer uso en tres pasos**

1. Pulsa **Seleccionar archivos** en el panel lateral y elige un CSV o Excel.
2. Haz clic en el dataset en la lista para activarlo.
3. Abre la pestaña **Análisis** para ver el resumen de tus datos.

Todas las pestañas trabajan sobre el dataset activo. Las operaciones de limpieza y transformación modifican ese dataset y quedan registradas en su historial.

## 3. Cargar datos

DuckFlow acepta datos desde archivos, comprimidos, direcciones web, Kaggle y bases de datos SQL.

**Archivos locales.** El botón **Seleccionar archivos** admite CSV, TSV, Excel (xlsx, xlsm, xls), OpenDocument (ods), JSON, JSON Lines, Parquet, XML, bases SQLite y scripts SQL. Los formatos permitidos aparecen debajo del botón. En un libro de Excel o una base SQLite, cada hoja o tabla se carga como un dataset independiente.

**Archivos comprimidos.** El botón **Archivo Comprimido** recibe ZIP o RAR. Si contiene varios archivos, puedes elegir cuáles extraer.

**Dirección web o API.** En la sección **Cargar desde URL / API** pega un enlace que devuelva CSV o JSON. Para JSON puedes indicar la ruta interna donde está la lista de registros. Por seguridad se bloquean direcciones privadas o locales.

**Kaggle.** La pestaña Kaggle permite buscar datasets públicos y descargarlos. Requiere que el administrador haya configurado las credenciales de Kaggle en el servidor.

**SQL.** La pestaña SQL conecta a un gestor de base de datos (TiDB, MySQL o MariaDB), muestra sus tablas y permite ejecutar consultas cuyo resultado se carga como dataset. Pide una clave de acceso configurada por el administrador.

Al cargar un CSV, la aplicación detecta automáticamente el separador, la codificación y si la primera fila es la cabecera, y lo informa en una nota de lectura.

## 4. Análisis exploratorio

La pestaña **Análisis** resume el dataset activo en cinco secciones.

| Sección | Qué muestra |
| --- | --- |
| Resumen | Filas, columnas, duplicados, valores nulos y la lista de columnas con su tipo y porcentaje de nulos. |
| Numérico | Media, mediana, desviación estándar, mínimo, máximo, cuartiles, asimetría y curtosis, más un histograma por columna. |
| Categórico | Valores más frecuentes de cada columna de texto. |
| Correlación | Matriz de Pearson: rojo indica correlación positiva, azul negativa y blanco ninguna. |
| Muestra | Primeras filas, últimas o una selección aleatoria. |

En **Muestra** eliges cuántas filas ver (5, 10, 15, 25, 50, 100 o un valor propio) y si son las primeras, las últimas o aleatorias. El valor inicial es 15 y se puede cambiar desde la configuración del servidor.

## 5. Limpiar y transformar

**Limpiar.** La pestaña Limpiar reúne las reglas de limpieza; se aplican todas juntas con **Aplicar Limpieza**.

- Eliminar duplicados.
- Eliminar filas con nulos, en todas las columnas o solo en algunas, o rellenarlos con un valor por regla.
- Eliminar o renombrar columnas.
- Filtrar filas con una condición sobre una columna.
- Convertir tipos de dato.

Puedes guardar el resultado como un dataset nuevo (con el nombre que indiques) o sobrescribir el original. Al terminar se muestra un resumen de filas, columnas, nulos y duplicados, y las operaciones realizadas.

**Transformar.** La pestaña Transformar prepara los datos para modelar.

- Escalado numérico de las columnas elegidas.
- Codificación categórica.
- Agrupar y agregar con una función como suma o promedio.
- Binning: dividir una columna numérica en intervalos.
- Extraer partes de una fecha (año, mes, día y similares).
- Transformación logarítmica.
- Ventana deslizante (rolling) y variables de rezago (lag).
- Concatenar datasets, apilando filas o uniendo columnas.
- Eliminar valores atípicos (outliers) según un umbral.
- Tabla pivote.

**Código.** La pestaña Código ejecuta Python (pandas y numpy) sobre el dataset activo, que llega en la variable `df`. Si asignas una tabla a la variable `resultado`, se muestra y puedes guardarla como dataset nuevo con **Ejecutar y guardar como dataset**. La ejecución corre aislada, con límite de tiempo y memoria, sin red ni acceso a archivos, y solo permite los módulos que aparecen listados en la pestaña. Pide una clave de acceso configurada por el administrador.

## 6. Combinar datasets

La pestaña **Combinar** une dos datasets con una operación JOIN, como en una base de datos.

1. Elige el dataset izquierdo y el derecho. Las columnas compartidas aparecen resaltadas.
2. Elige el tipo de JOIN (interno, izquierdo, derecho o completo).
3. Indica la columna de unión: la misma en ambos datasets o una distinta en cada uno.
4. Escribe un nombre para el resultado y pulsa **Ejecutar Merge**.

El resultado muestra las filas de cada lado, las filas finales y el porcentaje descartado, para que detectes uniones que pierden datos. Para apilar filas o unir columnas sin una clave usa **Concatenar datasets** en Transformar.

## 7. Entrenar, agrupar y usar modelos

**Entrenar.** En la pestaña Entrenar eliges la columna objetivo (target) y el tipo de tarea: clasificación si predices una categoría, regresión si predices un número. También defines:

- El tamaño de muestra: todas las filas, una cantidad fija o un porcentaje.
- La proporción de prueba (test) y los folds de validación cruzada.
- Si se escalan las variables y los modelos a comparar.

La comparación muestra métricas de cada modelo: Accuracy, F1, Precision, Recall y ROC-AUC en clasificación; R², MAE, RMSE y MAPE en regresión. Además ofrece importancia de variables, matriz de confusión y valores SHAP para explicar qué variables pesan más en las predicciones.

**Optimizar hiperparámetros.** Activa la optimización para buscar la mejor configuración de cada modelo por búsqueda aleatoria o en malla. Defines las combinaciones por modelo y la métrica a optimizar. Con más combinaciones el resultado puede mejorar, pero tarda más.

**Agrupar (clustering) y PCA.** En Agrupar eliges las columnas, el escalado y el algoritmo. El botón **Evaluar** calcula el número de grupos recomendado con el coeficiente de silhouette y el método del codo. El resultado puede guardarse como dataset con una columna de grupo. **Reducir dimensiones (PCA)** resume muchas columnas en pocos componentes y muestra la varianza explicada.

**Modelos.** La pestaña Modelos lista los modelos guardados, separados en clasificación y regresión. Con **Predecir** aplicas un modelo a un dataset cargado, a un archivo nuevo o a una fila escrita a mano. Las columnas que falten en una fila manual se rellenan con la mediana. Puedes guardar las predicciones como dataset, descargar o eliminar modelos.

## 8. Dashboard, asistente de IA y gráficas

**Dashboard.** Un tablero se arma con widgets: indicador (KPI), barras, pastel, histograma, línea, dispersión, mapa de puntos y mapa de países. Los filtros compartidos (por categoría, rango numérico o fechas) afectan a todos los widgets a la vez. Las columnas de fecha se detectan automáticamente.

**Asistente de IA.** En el Dashboard escribes una petición en lenguaje natural, por ejemplo “ventas por país en 2024”, y el asistente propone filtros y widgets. La propuesta se valida contra las columnas reales del dataset antes de mostrarse. Si el proveedor de IA está saturado, la aplicación reintenta y usa un modelo de respaldo. El modelo puede cambiarse en el menú de ajustes.

**Gráficas.** La pestaña Gráficas crea gráficos individuales eligiendo tipo de gráfico y columnas de categoría o valores.

## 9. Exportar, imprimir y ajustes

**Imprimir.** El botón **Imprimir** de la barra superior abre el cuadro de impresión del navegador. En Análisis imprime las cinco secciones seguidas; en las demás pestañas imprime lo que ves. El encabezado incluye dataset, pestaña, fecha y dimensiones. Para obtener un PDF, elige “Guardar como PDF” como destino de impresión.

**Exportar análisis.** Descarga un script reproducible (.py o .ipynb) que repite la carga y todos los pasos aplicados: limpieza, transformación, combinación, entrenamiento y gráficos.

**Convertir y exportar datos.** El selector **Convertir / Exportar como** guarda el dataset activo en CSV, TSV, Excel, ODS, JSON, JSON Lines, Parquet, XML, SQLite o script SQL.

**Ajustes (engranaje).**

| Opción | Valores |
| --- | --- |
| Tema | Sistema, claro u oscuro |
| Idioma | Español o inglés |
| Modelo de IA | Lista de modelos que ofrece el proveedor |

Los ajustes se guardan en el navegador de cada persona.

## 10. Problemas frecuentes

| Síntoma | Causa probable | Solución |
| --- | --- | --- |
| El CSV no carga desde el celular | El navegador no reconoce el tipo de archivo | Selecciona el archivo desde el gestor de archivos y verifica que termine en .csv |
| La nota de lectura muestra un separador o codificación inesperados | Detección automática equivocada en un archivo atípico | Revisa el archivo en un editor de texto y guárdalo como CSV estándar |
| El asistente de IA responde con error 429 o 503 | El proveedor está saturado o se alcanzó el límite de peticiones | Espera un minuto y repite, o elige otro modelo en Ajustes |
| Kaggle indica error de autenticación | Credenciales ausentes o incorrectas en el servidor | Avisa al administrador para que las revise |
| SQL rechaza la conexión | Clave de acceso ausente o datos de conexión incorrectos | Verifica la clave de acceso y la configuración con el administrador |
| La URL o API no carga | Dirección privada bloqueada, respuesta demasiado grande o tiempo agotado | Usa una dirección pública y verifica que devuelva CSV o JSON |
| Un gráfico sale cortado al imprimir | Ancho de página insuficiente | Imprime en horizontal o reduce la escala en el cuadro de impresión |

## 11. Glosario

| Término | Definición |
| --- | --- |
| Accuracy | Proporción de predicciones correctas en clasificación. |
| API | Servicio web que entrega datos a otros programas, normalmente en formato JSON. |
| Asimetría (skewness) | Medida de cuánto se inclina una distribución hacia un lado. Cero indica simetría. |
| Binning | Dividir una variable numérica en intervalos. |
| Clasificación | Tarea que predice una categoría, como sí o no. |
| Clustering (agrupamiento) | Técnica que reparte las filas en grupos de elementos parecidos, sin una etiqueta previa. |
| Codificación categórica | Conversión de columnas de texto a números para que un modelo las use. |
| Columna objetivo (target) | Variable que el modelo debe predecir. |
| Correlación | Relación entre dos variables numéricas, de -1 a 1. No implica causalidad. |
| CSV | Archivo de texto donde cada línea es una fila y los valores se separan por un delimitador. |
| Curtosis | Medida de qué tan pesadas son las colas de una distribución. |
| Dataset | Conjunto de datos organizado en filas y columnas. |
| Duplicado | Fila idéntica a otra del mismo dataset. |
| EDA | Análisis exploratorio de datos: revisar un dataset antes de modelar. |
| F1 | Equilibrio entre Precision y Recall en un solo número. |
| Feature (variable) | Columna que el modelo usa como entrada. |
| Fold | Cada una de las partes en que se divide el dataset en la validación cruzada. |
| Hiperparámetro | Ajuste de un modelo que se define antes de entrenar, como la profundidad de un árbol. |
| Histograma | Gráfico de barras que muestra cómo se distribuyen los valores de una columna. |
| Inercia | Suma de distancias de las filas al centro de su grupo. Se usa en el método del codo. |
| JOIN (merge) | Unión de dos tablas a partir de una columna común. |
| KPI | Indicador clave: una cifra resumen, como el total de ventas. |
| Lag | Valor de una columna en un periodo anterior, usado en series de tiempo. |
| MAE | Error absoluto medio: promedio de cuánto se equivoca la predicción, en las unidades de los datos. |
| MAPE | Error porcentual absoluto medio. |
| Método del codo | Gráfica de inercia que ayuda a elegir el número de grupos. |
| Mediana | Valor central de una columna ordenada. |
| Nulo | Celda sin valor. |
| Outlier (atípico) | Valor muy alejado del resto de la columna. |
| Parquet | Formato binario y comprimido para tablas grandes. |
| PCA | Análisis de componentes principales: resume muchas columnas en pocos componentes. |
| Pearson | Coeficiente que mide la correlación lineal entre dos variables. |
| Pivot (tabla pivote) | Tabla que reorganiza los datos con una columna como filas y otra como columnas. |
| Precision | De lo que el modelo marcó como positivo, cuánto lo era realmente. |
| Cuartil (Q25, Q75) | Valores que dejan por debajo el 25% o el 75% de los datos. |
| R² | Proporción de la variación que el modelo explica en regresión. Más cerca de 1 es mejor. |
| Recall | De los casos realmente positivos, cuántos detectó el modelo. |
| Regresión | Tarea que predice un número. |
| RMSE | Raíz del error cuadrático medio. Penaliza más los errores grandes. |
| ROC-AUC | Capacidad del modelo para separar clases. 0,5 equivale al azar y 1 es perfecto. |
| Rolling (ventana deslizante) | Cálculo sobre las últimas N filas, como un promedio móvil. |
| Escalado | Cambio de la escala de las columnas para que sean comparables. |
| SHAP | Método que explica cuánto aporta cada variable a una predicción. |
| Silhouette | Medida de qué tan bien separados quedan los grupos. Más alto es mejor. |
| Test (prueba) | Parte de los datos reservada para evaluar el modelo, que no se usa al entrenar. |
| Validación cruzada | Evaluación repetida con distintas partes de los datos para obtener un resultado más estable. |
| Varianza explicada | Porcentaje de la información original que conserva un componente de PCA. |
