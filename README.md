# Subtitle Vocabulary Assistant

Web app local para aprender vocabulario en inglés a partir de los subtítulos de películas y series.
Analiza un `.srt`/`.vtt`, se queda con las palabras que probablemente no conocés y las traduce
**según el contexto de la escena** con Gemini. Las podés estudiar antes de ver la película o
verlas aparecer sincronizadas mientras la mirás.

## Uso

```bash
cp .env.example .env        # completar GEMINI_API_KEY
uv run subvocab             # abre http://127.0.0.1:8765
```

Cargá un subtítulo con **+ Subtítulo**. Hay tres pestañas:

- **En vivo**: tarjetas con las palabras difíciles a medida que aparecen. La fuente de tiempo puede ser:
  - **Manual**: play/pausa (espacio), ±0,5/1/5 s (←/→, Shift para 5 s) y escribir un tiempo exacto en el reloj + Enter.
  - **VLC / mpv**: lee el tiempo del reproductor (respeta pausas y saltos). Los botones ± ajustan el desfase entre el subtítulo y el video.
- **Pre-estudio**: todas las palabras visibles del episodio con traducción y la frase de ejemplo. El timestamp salta a ese momento en la vista en vivo.
- **Mis palabras**: palabras marcadas como conocidas u ocultas, para volver a mostrarlas.

**✓ La sé** marca el lema como conocido en todas las películas (marcar `kill` también oculta `killed` y `kills`).
**Ocultar** es para nombres, ruido o palabras que no te interesan.

### VLC

Abrí VLC con la interfaz web activada (la contraseña tiene que coincidir con `VLC_HTTP_PASSWORD`, por defecto `subvocab`):

```bash
/Applications/VLC.app/Contents/MacOS/VLC --extraintf http --http-password subvocab pelicula.mkv
```

Para dejarlo permanente: Preferencias → Mostrar todo → Interfaz → Interfaces principales → marcar *Web*, y en *Lua* → *Lua HTTP* poner la contraseña.

### mpv

```bash
mpv --input-ipc-server=/tmp/mpvsocket pelicula.mkv
```

## Cómo se filtran las palabras

1. **Limpieza del subtítulo**: etiquetas (`<i>`, `{\an8}`), efectos de sonido (`[music]`, `(laughs)`), letras de canciones con ♪ y nombres de hablante (`JOHN:`).
2. **spaCy** (`en_core_web_sm`): tokenización (separa contracciones), lemas, categoría gramatical y entidades. Solo quedan sustantivos, verbos, adjetivos y adverbios. Se descartan stopwords (lista de spaCy más muletillas como *gonna*, *okay*), nombres propios (por NER y porque siempre aparecen con mayúscula aunque estén a mitad de oración) y palabras que wordfreq no conoce.
3. **Phrasal verbs** (`give up`, `figure out`): se detectan con el parser de dependencias y se traducen como frase.
4. **Dificultad**: frecuencia en escala Zipf de [wordfreq](https://github.com/rspeer/wordfreq) (7 ≈ *the*, 5 ≈ las ~2000 más comunes, 3 ≈ rara). El deslizador oculta las palabras más comunes que el umbral elegido.
5. **Palabras conocidas y ocultas**: se guardan en SQLite y se excluyen siempre.

## Traducción

La traducción es **por sentido**. Gemini (`gemini-3.5-flash-lite` por defecto) recibe cada palabra junto con todas las frases de la película donde aparece (hasta 15, repartidas a lo largo de la película). Agrupa las frases según el significado y devuelve una traducción corta por sentido, en JSON estructurado. Por ejemplo, *desert* puede salir como "abandonar" en una escena y "desierto" en otra. La tarjeta en vivo muestra el sentido de la línea actual; en pre-estudio se ven todos, cada uno con su ejemplo.

Las frases muy cortas ("...shall appear") van con la línea anterior como contexto. Los pedidos se agrupan en lotes (hasta 40 palabras o 160 frases) respetando `GEMINI_RPM` (14 por defecto). De entrada solo se traducen las palabras con Zipf < 5, los phrasal verbs y las compuestas; si subís el umbral, las que faltan se piden en ese momento. Una película completa lleva unos 15 a 20 pedidos.

## Qué se guarda (`~/.subvocab/subvocab.db`)

| Tabla | Clave | Contenido |
|---|---|---|
| `word_status` | lema | `known` / `ignored`, válido para todas las películas |
| `word_sense` | episodio + lema | sentidos de la palabra en esa película: traducción, categoría y en qué subtítulos aplica cada uno |
| `translation` | lema + categoría | caché de la versión anterior (una traducción por palabra); hoy solo se usa para migrar |
| `episode` | id / hash del archivo | nombre, texto original del subtítulo y el análisis en JSON (subtítulos, palabras, frecuencias, apariciones) |

## Configuración (`.env`)

| Variable | Por defecto | |
|---|---|---|
| `GEMINI_API_KEY` | — | sin ella, la app funciona pero sin traducciones |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | |
| `GEMINI_RPM` | `14` | pedidos por minuto |
| `SUBVOCAB_DATA` | `~/.subvocab` | dónde vive `subvocab.db` |
| `VLC_HTTP_PORT` / `VLC_HTTP_PASSWORD` | `8080` / `subvocab` | |
| `MPV_SOCKET` | `/tmp/mpvsocket` | |
| `SUBVOCAB_PORT` | `8765` | |

## Desarrollo

```bash
uv run pytest
```

Estructura: `src/subvocab/` → `subtitles.py` (parser), `nlp.py` (extracción y filtrado), `translate.py` (Gemini),
`players.py` (VLC/mpv), `store.py` (SQLite), `server.py` (API FastAPI), `static/` (frontend sin build).
