# Buscador de Convocatorias SERVIR

Herramienta para consultar las convocatorias de empleo (CAS) y prácticas publicadas en el portal de SERVIR (Perú). Un scraper descarga las ofertas y una aplicación web permite filtrarlas por región, carrera, palabras clave, remuneración y más.

## Instalación

```bash
pip install -r requirements.txt
```

## Uso

1. Descargar las convocatorias (genera `data/servir_completo.csv`):

```bash
python scraper.py
```

Opciones útiles:

```bash
python scraper.py --max-paginas 2 --salida data/prueba.csv   # prueba rápida
python scraper.py --sin-cache                                # vuelve a descargar todos los detalles
```

En ejecuciones posteriores el scraper reutiliza los detalles ya descargados, por lo que es mucho más rápido.

2. Abrir la aplicación:

```bash
streamlit run app.py
```

## Archivos

- `scraper.py`: extracción de datos del portal.
- `app.py`: interfaz web con Streamlit.
- `data/`: se genera al ejecutar el scraper (no se incluye en el repositorio).
