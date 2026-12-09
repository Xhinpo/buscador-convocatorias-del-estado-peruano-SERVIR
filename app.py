import os
import re
import unicodedata
from datetime import datetime

import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="Buscador de Convocatorias SERVIR",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
        [data-testid="stElementToolbar"] {
            display: none !important;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

RUTA_CSV = "data/servir_completo.csv"

COLUMNAS_ESPERADAS = [
    "tipo", "modalidad", "puesto", "entidad", "departamento",
    "ubicacion", "monto_num", "formacion_carrera", "experiencia",
    "conocimientos", "especializacion", "actividades", "beneficios",
    "nro_convocatoria", "vacantes", "fecha_inicio", "fecha_fin",
    "enlace_postulacion",
]
COLUMNAS_TEXTO = [c for c in COLUMNAS_ESPERADAS if c not in ("monto_num",)]


def normalizar_texto(texto):
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", t).strip().lower()


def normalizar_serie(s):
    return (
        s.str.normalize("NFKD")
        .str.encode("ascii", "ignore")
        .str.decode("ascii")
        .str.replace(r"\s+", " ", regex=True)
        .str.lower()
    )


def separar_terminos(consulta):
    return [t for t in (normalizar_texto(x) for x in consulta.split(",")) if t]


def coincide(serie, terminos, todas=False):
    if not terminos:
        return pd.Series(True, index=serie.index)
    mascaras = [serie.str.contains(t, regex=False) for t in terminos]
    resultado = mascaras[0]
    for m in mascaras[1:]:
        resultado = (resultado & m) if todas else (resultado | m)
    return resultado


@st.cache_data(show_spinner="Cargando convocatorias...")
def cargar_datos(ruta, mtime):
    df = pd.read_csv(ruta, dtype={"nro_convocatoria": str})
    for col in COLUMNAS_ESPERADAS:
        if col not in df.columns:
            df[col] = pd.NA

    for col in COLUMNAS_TEXTO:
        df[col] = df[col].fillna("").astype(str)

    mapa_tipos = {"empleos": "Empleos", "practicas": "Prácticas"}
    df["tipo_esp"] = df["tipo"].str.lower().map(mapa_tipos).fillna(df["tipo"])

    df["modalidad"] = (
        df["modalidad"].replace("", "Sin especificar").str.replace("Practicas", "Prácticas", regex=False)
    )
    df["nro_convocatoria"] = df["nro_convocatoria"].replace("", "Sin número")

    df["enlace_postulacion"] = df["enlace_postulacion"].where(
        df["enlace_postulacion"].str.startswith("http"), None
    )

    df["monto_num"] = pd.to_numeric(df["monto_num"], errors="coerce")
    df["vacantes_num"] = pd.to_numeric(df["vacantes"], errors="coerce").fillna(1).astype(int)

    for origen, destino in (("fecha_fin", "fecha_fin_dt"), ("fecha_inicio", "fecha_inicio_dt")):
        extraido = df[origen].str.extract(r"(\d{1,2}/\d{1,2}/\d{4})")[0]
        df[destino] = pd.to_datetime(extraido, format="%d/%m/%Y", errors="coerce")

    df["_busqueda"] = normalizar_serie(
        df["puesto"] + " " + df["entidad"] + " " + df["nro_convocatoria"] + " "
        + df["formacion_carrera"] + " " + df["conocimientos"] + " "
        + df["especializacion"] + " " + df["actividades"]
    )
    df["_perfil"] = normalizar_serie(df["formacion_carrera"] + " " + df["puesto"])
    df["_fila"] = normalizar_serie(
        df["puesto"] + " " + df["entidad"] + " " + df["ubicacion"] + " "
        + df["formacion_carrera"] + " " + df["nro_convocatoria"]
    )
    return df


@st.cache_data
def a_csv(df):
    return df.to_csv(index=False, encoding="utf-8-sig")


st.title("Buscador de Convocatorias y Prácticas - SERVIR")

if not os.path.exists(RUTA_CSV):
    st.error(f"No se encontró el archivo `{RUTA_CSV}`. Ejecuta primero `python scraper.py`.")
    st.stop()

mtime = os.path.getmtime(RUTA_CSV)
df = cargar_datos(RUTA_CSV, mtime)

with st.sidebar:
    st.header("Filtros de búsqueda")

    st.caption(f"Datos actualizados: {datetime.fromtimestamp(mtime):%d/%m/%Y %H:%M}")

    st.markdown("**Tipo de convocatoria**")
    col_t1, col_t2 = st.columns(2)
    ver_empleos = col_t1.checkbox("Empleos", value=True)
    ver_practicas = col_t2.checkbox("Prácticas", value=True)

    modalidades_disp = sorted(df["modalidad"].unique().tolist())
    modalidades_sel = st.multiselect(
        "Modalidad",
        modalidades_disp,
        default=modalidades_disp,
        placeholder="Selecciona una o más opciones",
    )

    deptos_disp = sorted(d for d in df["departamento"].unique().tolist() if d.strip())
    deptos_sel = st.multiselect(
        "Departamento",
        deptos_disp,
        placeholder="Todos los departamentos",
    )

    carrera_query = st.text_input(
        "Carrera o formación académica",
        placeholder="Ej: Economía, Administración, Sistemas",
        help="Separa varias carreras con comas. No distingue tildes ni mayúsculas.",
    )

    palabras_sel = st.multiselect(
        "Palabras clave o N° de convocatoria",
        options=[],
        default=[],
        accept_new_options=True,
        placeholder="Escribe una palabra y presiona Enter",
        help="Escribe una palabra y presiona Enter para agregarla al banco. Busca en puesto, entidad, "
             "N° de convocatoria, conocimientos y funciones. Quita una con la ✕ de su etiqueta.",
    )
    modo_palabras = st.radio(
        "Coincidencia de palabras clave",
        ["Cualquiera de las palabras", "Todas las palabras"],
        horizontal=True,
    )

    sueldo_desde = st.number_input(
        "Remuneración o subvención desde (S/)",
        min_value=0,
        value=0,
        step=100,
        help="Deja en 0 para mostrar todos los montos.",
    )
    incluir_sin_monto = st.checkbox("Incluir ofertas sin monto publicado", value=True)
    ocultar_vencidas = st.checkbox(
        "Ocultar convocatorias vencidas",
        value=True,
        help="Oculta las que ya pasaron su fecha de cierre (útil si el CSV no es reciente).",
    )

mask = pd.Series(True, index=df.index)

tipos_activos = []
if ver_empleos:
    tipos_activos.append("Empleos")
if ver_practicas:
    tipos_activos.append("Prácticas")
mask &= df["tipo_esp"].isin(tipos_activos)

if modalidades_sel:
    mask &= df["modalidad"].isin(modalidades_sel)

if deptos_sel:
    mask &= df["departamento"].isin(deptos_sel)

mask &= coincide(df["_perfil"], separar_terminos(carrera_query))
terminos_palabras = [t for t in (normalizar_texto(p) for p in palabras_sel) if t]
mask &= coincide(df["_busqueda"], terminos_palabras, todas=(modo_palabras == "Todas las palabras"))

if sueldo_desde > 0:
    cond_monto = df["monto_num"] >= sueldo_desde
    mask &= (cond_monto | df["monto_num"].isna()) if incluir_sin_monto else cond_monto

if ocultar_vencidas:
    hoy = pd.Timestamp.today().normalize()
    mask &= (df["fecha_fin_dt"] >= hoy) | df["fecha_fin_dt"].isna()

df_filtrado = df[mask]

c_busq, c_ord = st.columns([2, 1.2])
busqueda_tabla = c_busq.text_input(
    "Buscar dentro de los resultados",
    placeholder="Escribe puesto, entidad o N° de convocatoria...",
)
orden = c_ord.selectbox(
    "Ordenar por",
    ["Cierre más próximo", "Mayor remuneración / subvención", "Publicación más reciente"],
)

if busqueda_tabla.strip():
    df_filtrado = df_filtrado[df_filtrado["_fila"].str.contains(normalizar_texto(busqueda_tabla), regex=False)]

if orden == "Cierre más próximo":
    df_filtrado = df_filtrado.sort_values(by=["fecha_fin_dt", "monto_num"], ascending=[True, False])
elif orden == "Mayor remuneración / subvención":
    df_filtrado = df_filtrado.sort_values(by=["monto_num", "fecha_fin_dt"], ascending=[False, True])
else:
    df_filtrado = df_filtrado.sort_values(by=["fecha_inicio_dt", "monto_num"], ascending=[False, False])

col1, col2, col3, col4 = st.columns(4)
col1.metric("Convocatorias encontradas", len(df_filtrado))
col2.metric("Total de vacantes", int(df_filtrado["vacantes_num"].sum()))
col3.metric("Empleos", int((df_filtrado["tipo_esp"] == "Empleos").sum()))
col4.metric("Prácticas", int((df_filtrado["tipo_esp"] == "Prácticas").sum()))

st.divider()

tab_tabla, tab_detalle, tab_graficos = st.tabs([
    "Lista de resultados",
    "Ficha completa de convocatoria",
    "Resumen por región y entidad",
])

with tab_tabla:
    st.download_button(
        label="Descargar tabla (.csv)",
        data=a_csv(df_filtrado[COLUMNAS_ESPERADAS]),
        file_name="convocatorias_servir.csv",
        mime="text/csv",
    )

    columnas_tabla = [
        "tipo_esp", "modalidad", "nro_convocatoria", "puesto", "entidad",
        "departamento", "ubicacion", "monto_num", "formacion_carrera",
        "vacantes_num", "fecha_inicio", "fecha_fin", "enlace_postulacion",
    ]

    st.dataframe(
        df_filtrado[columnas_tabla],
        width="stretch",
        hide_index=True,
        height=540,
        column_config={
            "tipo_esp": st.column_config.TextColumn("Tipo", width="small"),
            "modalidad": st.column_config.TextColumn("Modalidad", width="medium"),
            "nro_convocatoria": st.column_config.TextColumn("N° Convocatoria", width="medium"),
            "puesto": st.column_config.TextColumn("Puesto", width="large"),
            "entidad": st.column_config.TextColumn("Entidad", width="medium"),
            "departamento": st.column_config.TextColumn("Región", width="small"),
            "ubicacion": st.column_config.TextColumn("Ubicación", width="medium"),
            "monto_num": st.column_config.NumberColumn("Monto (S/)", format="S/ %.2f"),
            "formacion_carrera": st.column_config.TextColumn("Formación / Carrera", width="large"),
            "vacantes_num": st.column_config.NumberColumn("Vacantes", width="small"),
            "fecha_inicio": st.column_config.TextColumn("Inicio", width="small"),
            "fecha_fin": st.column_config.TextColumn("Cierre", width="small"),
            "enlace_postulacion": st.column_config.LinkColumn("Postulación", display_text="Abrir enlace"),
        },
    )

with tab_detalle:
    if df_filtrado.empty:
        st.info("No hay convocatorias que coincidan con los filtros seleccionados.")
    else:
        opciones = (
            "[" + df_filtrado["departamento"] + "] " + df_filtrado["puesto"]
            + " | Conv. " + df_filtrado["nro_convocatoria"] + " — " + df_filtrado["entidad"]
            + " (Cierre: " + df_filtrado["fecha_fin"] + ")"
        ).tolist()
        indice_sel = st.selectbox(
            "Elige una convocatoria para ver todos los detalles:",
            range(len(opciones)),
            format_func=lambda i: opciones[i],
        )
        oferta = df_filtrado.iloc[indice_sel]

        st.subheader(oferta["puesto"])
        st.caption(f"{oferta['entidad']} | {oferta['ubicacion']} | Convocatoria: {oferta['nro_convocatoria']}")

        c1, c2, c3, c4 = st.columns(4)
        c1.write(f"**Modalidad:** {oferta['modalidad']}")
        c2.write(f"**Monto:** S/ {oferta['monto_num']:,.2f}" if pd.notna(oferta["monto_num"]) else "**Monto:** No publicado")
        c3.write(f"**Vacantes:** {oferta['vacantes_num']}")
        c4.write(f"**Cierre:** {oferta['fecha_fin']}")

        if pd.notna(oferta["enlace_postulacion"]):
            st.link_button("Ir al enlace de postulación", oferta["enlace_postulacion"])

        st.markdown("---")
        campos_ficha = [
            ("Formación académica / Carrera", "formacion_carrera"),
            ("Experiencia requerida", "experiencia"),
            ("Conocimientos", "conocimientos"),
            ("Especialización / Cursos", "especializacion"),
            ("Actividades", "actividades"),
            ("Beneficios y horario", "beneficios"),
        ]
        for etiqueta, col_nombre in campos_ficha:
            valor = oferta[col_nombre]
            if str(valor).strip():
                st.markdown(f"**{etiqueta}:**")
                st.write(str(valor))

with tab_graficos:
    if df_filtrado.empty:
        st.info("No hay datos para mostrar con los filtros actuales.")
    else:
        g1, g2 = st.columns(2)
        with g1:
            st.subheader("Convocatorias por departamento")
            st.bar_chart(df_filtrado["departamento"].value_counts().head(15))
        with g2:
            st.subheader("Entidades con más convocatorias")
            st.bar_chart(df_filtrado["entidad"].value_counts().head(10))
