# Buscador de Convocatorias SERVIR

Aplicación para buscar convocatorias de empleo (CAS) y prácticas publicadas en el portal de SERVIR (Perú). Un script descarga las ofertas y una página web local permite filtrarlas y revisarlas en una sola tabla.

Este proyecto es independiente y no pertenece a SERVIR. Los datos provienen del portal público. Antes de postular, confirma la información en el portal oficial.

## Motivación

El portal de SERVIR tiene la información completa, pero usarlo para buscar es incómodo:

- Carga lento y las ofertas están repartidas en muchas páginas.
- Para ver los requisitos de cada oferta hay que abrirla por separado.
- Los filtros son muy básicos: región, puesto, perfil y número de convocatoria. No se puede filtrar por sueldo y buscar por palabras clave es tedioso.

Este buscador descarga las ofertas una vez y las muestra en una tabla con filtros más completos.

| Necesidad | Portal oficial | Este buscador |
|---|---|---|
| Ver muchas ofertas a la vez | Página por página | Una sola tabla |
| Leer los requisitos | Abrir cada oferta | Ficha completa dentro de la app |
| Filtrar por sueldo mínimo preferente | No | Sí |
| Buscar por carrera o palabras clave | Limitado | Sí, con banco de palabras |
| Ordenar por cierre o sueldo | No | Sí |
| Descargar los resultados | No | Sí, en CSV |

La comparación se basa en lo que ofrecía el buscador del portal al momento de crear esta herramienta.

## Funciones

- Elegir entre empleos, prácticas o ambos.
- Filtrar por departamento y modalidad.
- Buscar por carrera o formación académica.
- Banco de palabras clave: se escribe una palabra, se presiona Enter y se agrega a la lista. Se quita con la X de cada etiqueta. Se puede elegir que coincida con cualquiera de las palabras o con todas.
- Filtrar por remuneración o subvención mínima, incluyendo o no las ofertas sin monto publicado.
- Ocultar convocatorias vencidas.
- Ordenar por cierre más próximo, mayor remuneración o publicación más reciente.
- Ver la ficha completa de cada oferta: requisitos, funciones, beneficios y enlace de postulación.
- Gráficos de convocatorias por departamento y por entidad.
- Descargar los resultados filtrados en CSV.

## Cómo funciona

```mermaid
flowchart LR
    A["Portal de SERVIR"] -->|"scraper.py"| B["data/servir_completo.csv"]
    B -->|"app.py"| C["Buscador en el navegador"]
```

1. `scraper.py` descarga las convocatorias y las guarda en un archivo CSV.
2. `app.py` lee ese archivo y lo muestra en una página web que corre en tu computadora.

## Instalación

Requiere Python 3.10 o superior.

1. Instala Python desde https://www.python.org/downloads/. En Windows, marca la casilla "Add Python to PATH" durante la instalación.
2. Descarga este repositorio: botón `Code` > `Download ZIP`, y extrae la carpeta.
3. Abre una terminal dentro de la carpeta.
   - Windows: abre la carpeta, haz clic en la barra de direcciones, escribe `cmd` y presiona Enter.
   - Mac: clic derecho sobre la carpeta > Servicios > Nueva terminal en la carpeta.
4. Instala las dependencias:

```bash
pip install -r requirements.txt
```

Si `pip` no se reconoce, usa `python -m pip install -r requirements.txt`.

## Uso

Descargar las convocatorias:

```bash
python scraper.py
```

La primera vez puede tardar varios minutos, porque el portal es lento y hay que recorrer todas sus páginas. El avance se muestra en la terminal (por ejemplo `Página 5/60`). En las ejecuciones siguientes el script reutiliza los detalles que ya descargó y solo pide las ofertas nuevas, por lo que termina mucho antes.

Abrir el buscador:

```bash
streamlit run app.py
```

Se abre una pestaña en el navegador. Si no, entra a http://localhost:8501. Para cerrar la aplicación, presiona Ctrl + C en la terminal.

Para ver ofertas nuevas, vuelve a ejecutar `python scraper.py` y recarga la página.

## Opciones del scraper

```bash
python scraper.py --max-paginas 2 --salida data/prueba.csv   # prueba rápida con pocas páginas
python scraper.py --sin-cache                                # vuelve a descargar todos los detalles
```

Si la descarga se interrumpe, el avance queda guardado en `data/servir_completo.csv.parcial` y se reutiliza al ejecutar de nuevo.

## Problemas frecuentes

**`streamlit` no se reconoce como un comando.** Ocurre cuando la carpeta de scripts de Python no está en el PATH de Windows. Usa `python -m streamlit run app.py`, que hace lo mismo sin depender del PATH. Si aparece "No module named streamlit", instala con `python -m pip install -r requirements.txt` para que las dependencias queden en la misma versión de Python que usas para ejecutar.

**La app dice que no encuentra el archivo de datos.** Falta ejecutar `python scraper.py` antes de abrir la app.

**Veo menos ofertas que en el portal.** Revisa los filtros de la barra lateral. Por defecto se ocultan las convocatorias vencidas; se puede desactivar con la casilla "Ocultar convocatorias vencidas".

**El scraper muestra avisos de desajuste o de página.** Son verificaciones internas: el script comprueba que cada ficha corresponda a su oferta y que el portal avance de página. Si una falla, esa oferta se registra sin detalle o se reintenta.

## Archivos

| Archivo | Descripción |
|---|---|
| `scraper.py` | Descarga las convocatorias del portal. |
| `app.py` | Interfaz web con Streamlit. |
| `requirements.txt` | Dependencias del proyecto. |
| `data/` | Se crea al ejecutar el scraper. No se incluye en el repositorio. |

## Contribuir

Si encuentras un error o tienes una sugerencia, abre un Issue en este repositorio.
