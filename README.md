# Evidence-Locked Reviewer

**Un revisor de artículos científicos que no afirma nada sin pruebas que se puedan comprobar.**

Proyecto para el Hackathon de AI Robotix (diciembre 2026).

## Resumen para el jurado

| Criterio | Cómo lo cubre el sistema | Dónde verlo |
|---|---|---|
| **Calidad de la revisión** | Rehace los cálculos con los datos del artículo (Code Interpreter), recalcula valores p y medias, y un revisor escéptico busca problemas en métodos y resultados. | Secciones 3 y 4 de cada dossier |
| **Trazabilidad** | Cada cita se comprueba con código contra el PDF o el archivo citado. Las citas que no existen se descartan antes de llegar al dossier. | Sección 2 de este README; columna "Citas verificadas" del dossier |
| **Juicio bajo incertidumbre** | "Verificado" y "Contradicho" exigen evidencia comprobada; si falta, el veredicto es "No se puede evaluar". La confianza se ajusta a la solidez de la prueba. | Sección 2 de este README |
| **Velocidad y costo** | El modelo potente solo se usa como escéptico y juez; búsqueda de evidencia sin costo; afirmaciones en paralelo. Tiempo y costo de cada corrida en `usage.json`. | Sección 8 |
| **Reproducibilidad** | Un solo comando sobre cualquier carpeta de artículo, con las credenciales del evaluador (Azure o clave de API). Siempre genera un dossier. | Secciones 5 y 6 |
| **Claridad** | Diseño explicado paso a paso y fallos documentados. | Secciones 3 y 10 |

**Inicio rápido** (detalles en las secciones 5 y 6):
```bash
pip install -r requirements.txt
cp .env.example .env          # complete sus credenciales (Azure o clave de API)
python run.py "/ruta/a/la/carpeta_del_articulo"
```

---

## 1. ¿Qué hace este sistema?

Usted le entrega la carpeta de un artículo científico (el PDF, su README y, si existen, sus datos y materiales complementarios) y el sistema escribe un **dossier de revisión**, como lo haría un revisor experto.

Para cada afirmación importante del artículo, el sistema:

1. **Busca la prueba** en el propio artículo: texto, tablas, figuras y anexos.
2. **Rehace los cálculos** con los datos del artículo cuando están disponibles. Por ejemplo, vuelve a calcular porcentajes, odds ratios, estadísticos C o valores p.
3. **Intenta refutarla.** Un segundo revisor, "el escéptico", busca contradicciones, controles que faltan o conclusiones exageradas.
4. **Decide un veredicto** con su nivel de confianza:
   - ✅ **Verificado**: la evidencia del propio artículo la respalda.
   - ❌ **Contradicho**: los datos o el propio artículo muestran que no es correcta.
   - ❔ **No se puede evaluar**: no hay evidencia suficiente para decidir. El sistema lo dice en vez de adivinar.

Cada hallazgo indica **dónde está la prueba exacta**, por ejemplo `paper.pdf#P4` (página 4) o `data/table_3.csv`.

## 2. La idea central: el "candado de evidencia"

Los modelos de lenguaje a veces inventan citas. En esta competencia, **una cita inventada vale cero**, así que el sistema no confía en el modelo: **comprueba cada cita con código**.

- Toda cita debe incluir el texto literal y su ubicación.
- Un programa (sin inteligencia artificial) busca ese texto en el PDF o en el archivo indicado. Tolera los errores típicos de los PDF: palabras cortadas con guion, ligaduras y errores de OCR.
- Si la cita **no existe**, se descarta.
- Si existe pero en **otra página**, se corrige la ubicación.
- Un "Verificado" sin ninguna cita comprobada se convierte automáticamente en "No se puede evaluar".
- Un "Contradicho" también exige pruebas: o un cálculo con el mismo método que no coincide, o **dos citas comprobadas que se contradigan entre sí** (por ejemplo, el texto y la tabla). Un archivo de datos que cubre otra muestra no cuenta como contradicción.

Este candado también se aplica a las objeciones del escéptico y a la lista de deficiencias.

## 3. ¿Cómo funciona por dentro? (paso a paso)

| Paso | Qué ocurre | Quién lo hace |
|---|---|---|
| 1. Lectura | Se extrae el texto del PDF página por página, sus tablas, los archivos de datos (CSV/Excel) y el código. Cada pieza recibe un identificador. | Código (PyMuPDF, pandas) |
| 2. Afirmaciones | Se identifican de 3 a 7 afirmaciones principales y se resume el artículo en 150 palabras o menos. | Modelo económico (gpt-5-mini) |
| 3. Evidencia | Para cada afirmación se buscan los fragmentos más relevantes y se propone un veredicto. | Modelo económico |
| 4. Cálculos | Se recalculan los números reportados a partir de los datos, en un entorno seguro de Python en la nube. | Agente de Azure AI Foundry con Code Interpreter (gpt-5-mini) |
| 5. Revisión estadística | Se comprueba que los valores p coinciden con su estadístico (tipo *statcheck*) y que las medias son posibles (prueba GRIM). | Código, sin costo |
| 6. Escéptico | Intenta refutar cada "Verificado" propuesto. | Modelo potente (gpt-5) |
| 7. Juez | Decide el veredicto final y su confianza, teniendo en cuenta todo lo anterior. | Modelo potente + candado de evidencia |
| 8. Dossier | Se escribe el informe del artículo. | Código |
| 9. Colección | Se cruzan los artículos: datos compartidos, temas comunes y contradicciones. | Modelo potente |

Para ahorrar tiempo y dinero, el modelo potente solo se usa donde hace falta criterio (escéptico y juez), y el escéptico solo actúa cuando alguien propone "Verificado".

## 4. ¿Qué contiene cada dossier?

1. Resumen (150 palabras o menos)
2. Afirmaciones principales, numeradas, con su fuente
3. Verificación de pruebas: veredicto, confianza y citas comprobadas
4. Verificación de datos y código: qué se recalculó, qué coincidió, qué no y qué no se pudo ejecutar
5. Informe de deficiencias: problemas documentados, separados de la información que falta
6. Preguntas para los autores
7. Recomendación: Aceptar / Revisión menor / Revisión mayor / Rechazar, con nivel de confianza

Además se genera un **resumen de la colección** completa.

---

## 5. Instalación paso a paso

### Lo que necesita antes de empezar
- **Python 3.10 o superior** ([python.org](https://www.python.org/downloads/)).
- **Una de estas dos opciones** para usar los modelos:
  - **Opción A (recomendada):** un proyecto de Azure AI Foundry con dos modelos desplegados: uno económico (por ejemplo `gpt-5-mini`) y uno potente (por ejemplo `gpt-5`). Además, la [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli) instalada.
  - **Opción B:** una clave de API de OpenAI, o de cualquier servicio compatible. En este caso los cálculos se ejecutan en su propio equipo, no en Azure.

### Paso 1: Descargar el proyecto
```bash
git clone <URL-de-este-repositorio>
cd evidence-locked-reviewer
```

### Paso 2: Crear un entorno de Python e instalar las dependencias

**En Windows (PowerShell):**
```powershell
python -m venv .venv
Set-ExecutionPolicy -Scope Process RemoteSigned   # solo si PowerShell no deja activar el entorno
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**En macOS o Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Paso 3: Configurar las credenciales
Copie el archivo de ejemplo:
```bash
copy .env.example .env      # Windows
cp .env.example .env        # macOS / Linux
```
Abra `.env` con cualquier editor de texto y complete **una** de las dos opciones.

**Opción A: Azure AI Foundry**
```
ELR_BACKEND=azure
AZURE_AI_PROJECT_ENDPOINT=https://<su-recurso>.services.ai.azure.com/api/projects/<su-proyecto>
ELR_MODEL_CHEAP=gpt-5-mini
ELR_MODEL_STRONG=gpt-5
```
El *Project endpoint* está en la página principal de su proyecto en [ai.azure.com](https://ai.azure.com). Después inicie sesión una vez:
```bash
az login
```
No hace falta poner ninguna clave en el archivo: el sistema usa su sesión de Azure.

**Opción B: clave de API**
```
ELR_BACKEND=openai
OPENAI_API_KEY=<su-clave>
ELR_MODEL_CHEAP=gpt-5-mini
ELR_MODEL_STRONG=gpt-5
```
Si usa el endpoint compatible de Azure (`https://<su-recurso>.services.ai.azure.com/openai/v1/`), añádalo como `OPENAI_BASE_URL`.

> 🔒 Las claves solo se leen desde `.env` o desde variables de entorno. Nunca están en el código ni en este repositorio.

### Paso 4 (opcional): Comprobar que todo está bien instalado
```bash
pytest -q
```
Estas pruebas usan un modelo simulado: no consumen la API ni cuestan nada.

---

## 6. Cómo ejecutarlo (un solo comando)

### Formato de entrada esperado
Cada artículo va en su propia carpeta, con el formato de la competencia:
```
<carpeta_del_articulo>/
├── paper.pdf        el artículo original (obligatorio)
├── README.md        breve descripción de la carpeta (se lee como contexto)
├── datos/           tablas, conjuntos de datos o documentación (opcional)
└── Suplementos/     materiales complementarios (opcional)
```
- `datos/` y `Suplementos/` son opcionales: si no existen, el sistema revisa solo con el PDF y marca como "No se puede evaluar" lo que requiera datos.
- Se leen todos los archivos de la carpeta y sus subcarpetas: PDF (página por página), CSV/TSV/Excel (todas las hojas), código y texto (`.py`, `.R`, `.ipynb`, `.md`, `.txt`, etc.). También se aceptan las variantes en inglés `data/` y `supplements/`.
- Si el PDF principal no se llama `paper.pdf`, se usa el PDF de la raíz de la carpeta.


**Revisar un artículo** (cualquier carpeta que tenga el PDF del artículo):
```bash
python run.py "/ruta/a/papers/03_Strittmatter_1993_APOE_Alzheimers"
```

**Revisar una colección completa** (una carpeta que contiene varias carpetas de artículos):
```bash
python run.py "/ruta/a/papers/AI_Robotix_Hackathon_Papers" --out runs/coleccion
```

> 💡 Si la ruta tiene espacios, escríbala entre comillas. En Windows, una ruta típica es `"C:\Users\<usuario>\Downloads\papers\AI_Robotix_Hackathon_Papers"`.

### ¿Dónde quedan los resultados?
En la carpeta `runs/<fecha-y-hora>/`, o en la que indique con `--out`:

| Archivo | Contenido |
|---|---|
| `<artículo>.md` | El dossier de revisión, listo para leer |
| `<artículo>.json` | El detalle completo: cada cita, cada cálculo y cada objeción |
| `resumen_coleccion.md` | El resumen de toda la colección |
| `claim_graph.json` | El grafo de afirmaciones, datos compartidos y temas comunes |
| `usage.json` | Tiempo, número de llamadas, tokens y costo estimado |

### Ajustes opcionales (en `.env`)
| Variable | Para qué sirve | Valor por defecto |
|---|---|---|
| `ELR_WORKERS` | Cuántas afirmaciones se evalúan en paralelo. Use `2` si su modelo potente tiene un límite bajo (100K tokens/min o menos). | `3` |
| `ELR_REASONING_EFFORT` | Cuánto "piensa" el modelo. `low` es más rápido y barato. | `low` |
| `ELR_MODEL_CODE` | Modelo del agente que rehace los cálculos. Por defecto el económico (es el que más tokens usa); puede cambiarse a `gpt-5` para análisis más complejos. | `gpt-5-mini` |
| `ELR_MAX_RETRIES` | Reintentos automáticos si Azure responde "límite excedido". | `6` |

---

## 7. Probar que detecta errores (error injection)

Para medir si el sistema detecta problemas reales, este comando **altera a propósito** un número de los datos de un artículo (en una copia temporal, nunca en el original) y comprueba si el sistema lo descubre:
```bash
python run.py "/ruta/a/papers/03_Strittmatter_1993_APOE_Alzheimers" --out runs/base          # corrida normal (línea base)
python inject_eval.py "/ruta/a/papers/03_Strittmatter_1993_APOE_Alzheimers" --baseline runs/base/03_Strittmatter_1993_APOE_Alzheimers.json --seed 0
```
Solo cuenta como "detectado" si falla una reproducción que usó el archivo alterado, o si una afirmación que depende de ese archivo pasa a "Contradicho" respecto a la línea base. Los cambios en afirmaciones que no usan ese archivo se reportan aparte como ruido, para no inflar el resultado.

---

## 8. Detalles de ejecución

| | |
|---|---|
| Modelo económico | `gpt-5-mini` (2025-08-07), Azure AI Foundry, despliegue Global Standard |
| Modelo potente | `gpt-5` (2025-08-07), Azure AI Foundry, despliegue Global Standard, `reasoning_effort=low` |
| Cálculos | Azure AI Foundry Agent Service + Code Interpreter, con `gpt-5-mini` |
| Tiempo por artículo | **~4.7 min de media** (281 s; entre 3.1 y 7.2 min) en la colección de 5 artículos (1406 s en total), con 2 afirmaciones en paralelo y un límite de 100K tokens/min en gpt-5. El más lento es Mathys (7 hojas de cálculo, una de 24 MB). |
| Costo por artículo | **~US$0.44 de media** (US$2.19 los 5 artículos; 102 llamadas) |

El costo se estima con los precios públicos por millón de tokens (gpt-5-mini: US$0.25 de entrada y US$2 de salida; gpt-5: US$1.25 y US$10) más US$0.03 por sesión de Code Interpreter. Puede cambiarlos con las variables `ELR_PRICE_*`.

### Ejemplos de salida
La carpeta [`examples/`](examples/) contiene los dossiers que generó el sistema para los 5 artículos iniciales, el resumen de la colección, el grafo de afirmaciones y el `usage.json` de la corrida oficial.

## 9. Reglas que respeta el sistema
- **Solo usa la carpeta del artículo.** No navega por internet, así que no puede consultar revisiones, réplicas, comentarios ni retracciones de otras personas.
- **Nada está hecho a medida de los 5 artículos de ejemplo.** Funciona con cualquier carpeta del mismo formato y con cualquier nombre de PDF.
- **Siempre entrega un dossier.** Si un paso falla, la afirmación queda como "No se puede evaluar" con la razón. Si falla todo, entrega una revisión que lo explica, en lugar de no entregar nada.
- Algunas carpetas incluyen PDF de *correcciones* publicadas (Meigs, Mathys). Como vienen dentro de la carpeta del artículo, el sistema los usa como evidencia permitida.

## 10. Fallos documentados

**Fallo 1: confundir un cálculo aproximado con una contradicción (Meigs et al., 2008).**
El artículo reporta odds ratios *ajustados por sexo* (2.60). Los datos disponibles solo permiten calcular el odds ratio *crudo* a partir de los conteos de la Figura 1B, que da 2.79. En la primera versión, esa diferencia hizo que el sistema marcara la afirmación como "Contradicho", y era un error: la diferencia se explica por el método, no porque el artículo esté equivocado.
**Corrección:** el agente de cálculo ahora indica si usó el mismo método que el artículo. Una diferencia con un método aproximado ya no basta para declarar una contradicción; el juez la evalúa como una limitación.

**Fallo 2: errores al ejecutar en paralelo.**
Las afirmaciones se evalúan en paralelo. Al principio, todos los cálculos creaban un agente con el mismo nombre en Azure, y Azure rechazaba los simultáneos. El sistema no inventó nada: marcó esas afirmaciones como "No se puede evaluar", que es lo correcto ante la falta de evidencia, pero perdió información. Algo parecido ocurrió con el límite de tokens por minuto del modelo (error 429).
**Corrección:** cada cálculo usa un agente con nombre único y hay reintentos automáticos con espera.

**Fallo 3: contradicciones demasiado duras y una prueba de detección que se engañaba a sí misma (Parsons et al., 2008; Strittmatter et al., 1993).**
En Parsons, el artículo reporta IDH1 mutado en 18 de 149 tumores, pero el archivo de datos solo contiene un subconjunto (12 de 105). El sistema lo marcó como "Contradicho", cuando en realidad los datos disponibles no permiten comprobar la cifra completa. Además, nuestra primera prueba de *error injection* daba "detectado" en 2 de 2 casos, pero al revisarla vimos que las contradicciones encontradas no tenían relación con el dato alterado: el recall real era 0 de 2.
**Corrección:** un "Contradicho" ahora necesita una reproducción fallida con el mismo método o dos citas comprobadas que se contradigan; si no, el veredicto es "No se puede evaluar". Con este cambio, Parsons pasó de tres "Contradicho" a ninguno, y el caso IDH1 quedó como "No se puede evaluar". La evaluación por *error injection* ahora compara contra una corrida base y solo cuenta las detecciones relacionadas con el archivo alterado.

**Fallo 4 (abierto): el sistema todavía no detecta datos corrompidos (Strittmatter et al., 1993).** Con la evaluación honesta, el resultado es **0 de 2 errores detectados, sin falsas alarmas**:
- *Semilla 0:* se alteró una columna (cromosomas de los controles) que ninguna afirmación llegó a usar en sus cálculos.
- *Semilla 2:* la afirmación C4 sí usó el archivo alterado, pero recalculó con los tamaños de muestra que dice el texto y no con la columna corrompida, así que no notó el cambio.

Aunque las instrucciones del agente de cálculo piden tomar los N y los conteos de los datos, el modelo a veces los toma del texto. Una mejora futura sería forzar con código un chequeo de consistencia entre los N del texto y los de los datos.

**Decisión de diseño: velocidad frente a precisión en los cálculos.** Mover el agente de Code Interpreter de gpt-5 a gpt-5-mini redujo el tiempo de ~10 a ~4.7 min por artículo y el costo de US$0.57 a US$0.44, y eliminó las afirmaciones perdidas por límite de cuota (4 → 0). A cambio, en un caso (sensibilidad por estadio de CancerSEEK), gpt-5-mini calculó una sensibilidad agregada en lugar de la mediana y no reprodujo 43/73/78 %, mientras que gpt-5 sí lo había hecho. El sistema lo marcó como "No se puede evaluar", no como contradicción. Quien tenga más cuota puede usar `ELR_MODEL_CODE=gpt-5`.

**Limitaciones conocidas.** Los archivos en formato R (`.rda`, como en Parsons) no se leen directamente. El sistema **no hace OCR**: las páginas escaneadas sin capa de texto se señalan en el dossier, pero su contenido no se lee, así que un PDF totalmente escaneado produciría una revisión casi vacía (todo "No se puede evaluar"). Entre corridas puede variar el número de afirmaciones extraídas (por ejemplo, 4 o 5 en Strittmatter).

## 11. Créditos
- [PyMuPDF](https://pymupdf.readthedocs.io), [rapidfuzz](https://github.com/rapidfuzz/RapidFuzz), [pandas](https://pandas.pydata.org), [SciPy](https://scipy.org), [Azure AI Projects SDK](https://learn.microsoft.com/azure/foundry/).
- Prueba GRIM: Brown y Heathers (2016). Idea de *statcheck*: Nuijten et al. (2016).
- Modelos: OpenAI gpt-5 y gpt-5-mini, servidos a través de Azure AI Foundry.
