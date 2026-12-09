import argparse
import os
import re
import time
import xml.etree.ElementTree as ET

import pandas as pd
import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

DEPARTAMENTOS_FILTRO = []
DETALLE_SOLO_FILTRADOS = False

RUTA_CSV = "data/servir_completo.csv"
REINTENTOS_PAGINA = 3
PAUSA_DETALLE = 0.15
PAUSA_PAGINA = 0.2
CHECKPOINT_CADA = 15

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0"

HEADERS_HTML = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Origin": "https://app.servir.gob.pe",
}

HEADERS_AJAX = {
    "User-Agent": USER_AGENT,
    "Accept": "application/xml, text/xml, */*; q=0.01",
    "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
    "Faces-Request": "partial/ajax",
    "X-Requested-With": "XMLHttpRequest",
    "Origin": "https://app.servir.gob.pe",
}

CONFIG_PORTALES = {
    "empleos": {
        "url": "https://app.servir.gob.pe/DifusionOfertasExterno/faces/consultas/ofertas_laborales.xhtml",
        "form_id": "frmLstOfertsLabo",
        "btn_siguiente": "frmLstOfertsLabo:j_idt56",
        "payload_base": {
            "frmLstOfertsLabo:modalidadAcceso": "03",
            "frmLstOfertsLabo:txtPerfil": "",
            "frmLstOfertsLabo:cboDep_focus": "",
            "frmLstOfertsLabo:cboDep_input": "0",
            "frmLstOfertsLabo:txtPuesto": "",
            "frmLstOfertsLabo:autocompletar_input": "",
            "frmLstOfertsLabo:autocompletar_hinput": "",
            "frmLstOfertsLabo:txtNroConv": "",
        },
    },
    "practicas": {
        "url": "https://app.servir.gob.pe/DifusionOfertasExterno/faces/consultas/modalidades_formativas.xhtml",
        "form_id": "frmLstModFormativas",
        "btn_siguiente": "frmLstModFormativas:j_idt57",
        "payload_base": {
            "frmLstModFormativas:txtCriterio": "",
            "frmLstModFormativas:cboModFormativa_focus": "",
            "frmLstModFormativas:cboModFormativa_input": "",
            "frmLstModFormativas:autocompletar_input": "",
            "frmLstModFormativas:autocompletar_hinput": "",
            "frmLstModFormativas:txtNroConv": "",
            "frmLstModFormativas:cboDep_focus": "",
            "frmLstModFormativas:cboDep_input": "0",
        },
    },
}

MAPEO_COLUMNAS = {
    "Ubicación": "ubicacion",
    "Número de Convocatoria": "nro_convocatoria",
    "Cantidad de Vacantes": "vacantes",
    "Número de Vacante": "vacantes",
    "Remuneración": "remuneracion_raw",
    "Subvención": "remuneracion_raw",
    "Fecha Inicio de Publicación": "fecha_inicio",
    "Inicio de Publicación": "fecha_inicio",
    "Fecha Fin de Publicación": "fecha_fin",
    "Cierre de Publicación": "fecha_fin",
    "Tipo de Modalidad": "modalidad",
}

COLUMNAS_ORDENADAS = [
    "tipo", "modalidad", "puesto", "entidad", "departamento",
    "ubicacion", "monto_num", "formacion_carrera", "experiencia",
    "conocimientos", "especializacion", "actividades", "beneficios",
    "nro_convocatoria", "vacantes", "fecha_inicio", "fecha_fin",
    "enlace_postulacion",
]

CAMPOS_CLAVE = ("tipo", "nro_convocatoria", "puesto", "entidad", "ubicacion", "vacantes")
CAMPOS_DETALLE = (
    "formacion_carrera", "experiencia", "conocimientos", "especializacion",
    "actividades", "beneficios", "enlace_postulacion", "monto_num",
)


def limpiar_texto(texto):
    if not texto:
        return ""
    return " ".join(texto.replace("¿", " ").split())


def texto_respuesta(resp):
    if "charset" not in resp.headers.get("Content-Type", "").lower():
        resp.encoding = "utf-8"
    return resp.text


def crear_sesion():
    sesion = requests.Session()
    retry = Retry(
        total=4,
        backoff_factor=1.0,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset(["GET"]),
    )
    adaptador = HTTPAdapter(max_retries=retry, pool_connections=4, pool_maxsize=4)
    sesion.mount("https://", adaptador)
    sesion.mount("http://", adaptador)
    return sesion


def clave_oferta(registro):
    return "|".join(str(registro.get(k) or "").strip().upper() for k in CAMPOS_CLAVE)


def guardar_csv(df, ruta):
    os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
    tmp = ruta + ".tmp"
    df.to_csv(tmp, index=False, encoding="utf-8-sig")
    os.replace(tmp, ruta)


def cargar_cache(*rutas):
    cache = {}
    for ruta in rutas:
        if not os.path.exists(ruta):
            continue
        try:
            df = pd.read_csv(ruta, dtype=str).fillna("")
        except Exception as exc:
            print(f"  [Aviso] No se pudo leer caché {ruta}: {exc}")
            continue
        for rec in df.to_dict("records"):
            detalle = {k: rec[k] for k in CAMPOS_DETALLE if rec.get(k)}
            if any(k in detalle for k in ("formacion_carrera", "conocimientos", "actividades")):
                cache[clave_oferta(rec)] = detalle
    return cache


def extraer_tarjetas(html_fragmento, tipo_portal):
    soup = BeautifulSoup(html_fragmento, "html.parser")
    registros = []

    for card in soup.select("div.cuadro-vacantes"):
        titulo_el = card.select_one(".titulo-vacante label")
        entidad_el = card.select_one(".nombre-entidad")
        if not titulo_el:
            continue

        btn_ver_mas = card.select_one("button[name*='idPnlRepeatPuestos']")
        btn_name = btn_ver_mas.get("name", "") if btn_ver_mas else ""

        datos = {
            "tipo": tipo_portal,
            "modalidad": "CAS / Régimen Laboral" if tipo_portal == "empleos" else "",
            "puesto": limpiar_texto(titulo_el.get_text()),
            "entidad": limpiar_texto(entidad_el.get_text()) if entidad_el else "",
            "_btn_detalle": btn_name,
        }

        for fila in card.select("div.row"):
            clave_el = fila.find("div", class_="sub-titulo", recursive=False) or fila.select_one(":scope > div > .sub-titulo")
            valor_el = fila.find("div", class_="detalle-sp", recursive=False) or fila.select_one(":scope > div > .detalle-sp")
            if clave_el and valor_el:
                clave_raw = limpiar_texto(clave_el.get_text().replace(":", ""))
                datos[MAPEO_COLUMNAS.get(clave_raw, clave_raw)] = limpiar_texto(valor_el.get_text())

        datos["departamento"] = datos.get("ubicacion", "").split("-")[0].strip()
        registros.append(datos)

    m = re.search(r"Página\s+(\d+)\s+de\s+(\d+)", soup.get_text(" ", strip=True))
    pagina_actual = int(m.group(1)) if m else None
    total_paginas = int(m.group(2)) if m else None
    return registros, pagina_actual, total_paginas


def obtener_detalle_oferta(sesion_detalle, cookies_origen, cfg, viewstate, oferta, tipo_portal):
    btn_name = oferta.get("_btn_detalle", "")
    if not btn_name:
        return {}

    try:
        sesion_detalle.cookies.update(cookies_origen)
        payload = {
            cfg["form_id"]: cfg["form_id"],
            **cfg["payload_base"],
            btn_name: "",
            "javax.faces.ViewState": viewstate,
        }
        headers = {**HEADERS_HTML, "Referer": cfg["url"]}
        resp = sesion_detalle.post(cfg["url"], headers=headers, data=payload, timeout=30)
        resp.raise_for_status()
    except requests.RequestException as exc:
        print(f"  [Aviso] Detalle no disponible para '{oferta.get('puesto', '')[:40]}': {type(exc).__name__}")
        return {}

    soup = BeautifulSoup(texto_respuesta(resp), "html.parser")
    if not soup.select("div.cuadro-seccion"):
        return {}

    texto_pagina = limpiar_texto(soup.get_text(" ", strip=True)).upper()
    puesto_esperado = oferta.get("puesto", "").upper()
    entidad_esperada = oferta.get("entidad", "").upper()
    if (puesto_esperado and puesto_esperado not in texto_pagina) or (
        entidad_esperada and entidad_esperada not in texto_pagina
    ):
        print(f"  [Aviso] Desajuste detectado en '{puesto_esperado[:40]}', detalle omitido.")
        return {}

    detalle = {}

    if tipo_portal == "empleos":
        for item in soup.select("div.cuadro-seccion ul li"):
            titulo_el = item.select_one(".sub-titulo-2")
            valor_el = item.select_one(".detalle-sp")
            if titulo_el and valor_el:
                clave = limpiar_texto(titulo_el.get_text().replace(":", "")).upper()
                valor = limpiar_texto(valor_el.get_text())
                if "FORMACIÓN" in clave or "FORMACION" in clave:
                    detalle["formacion_carrera"] = valor
                elif "EXPERIENCIA" in clave:
                    detalle["experiencia"] = valor
                elif "ESPECIALIZACIÓN" in clave or "ESPECIALIZACION" in clave:
                    detalle["especializacion"] = valor
                elif "CONOCIMIENTO" in clave:
                    detalle["conocimientos"] = valor

        for enlace_el in soup.select("div.cuadro-seccion a[href]"):
            href = enlace_el.get("href", "").strip()
            if href.startswith("http"):
                detalle["enlace_postulacion"] = href
                break

    elif tipo_portal == "practicas":
        for bloque in soup.select("div.cuadro-seccion div.row.box-mb"):
            titulo_el = bloque.select_one(".sub-titulo-2")
            items_li = [limpiar_texto(li.get_text()) for li in bloque.select("ul li")]
            if not titulo_el or not items_li:
                continue

            titulo = limpiar_texto(titulo_el.get_text())
            texto_unido = " | ".join(items_li)

            if "Requerimientos" in titulo:
                detalle["formacion_carrera"] = texto_unido
            elif "Conocimientos" in titulo:
                detalle["conocimientos"] = texto_unido
            elif "Actividades" in titulo:
                detalle["actividades"] = texto_unido
            elif "Beneficios" in titulo:
                detalle["beneficios"] = texto_unido
                for li_txt in items_li:
                    if "Subvención" in li_txt:
                        detalle["remuneracion_raw"] = li_txt

    return detalle


def parsear_xml_jsf(xml_texto, form_id, viewstate_actual):
    html_actualizado = ""
    nuevo_viewstate = viewstate_actual
    try:
        root = ET.fromstring(xml_texto)
    except ET.ParseError:
        return html_actualizado, nuevo_viewstate

    for update in root.findall(".//update"):
        update_id = update.attrib.get("id", "")
        if update_id == form_id and update.text:
            html_actualizado = update.text
        elif "ViewState" in update_id and update.text:
            nuevo_viewstate = update.text.strip()

    return html_actualizado, nuevo_viewstate


def pedir_siguiente_pagina(sesion, cfg, tipo_portal, viewstate, pagina_actual):
    for intento in range(1, REINTENTOS_PAGINA + 1):
        payload = {
            "javax.faces.partial.ajax": "true",
            "javax.faces.source": cfg["btn_siguiente"],
            "javax.faces.partial.execute": "@all",
            "javax.faces.partial.render": f"{cfg['form_id']}:mensaje {cfg['form_id']}",
            cfg["btn_siguiente"]: cfg["btn_siguiente"],
            cfg["form_id"]: cfg["form_id"],
            **cfg["payload_base"],
            "javax.faces.ViewState": viewstate,
        }
        try:
            resp = sesion.post(cfg["url"], headers=HEADERS_AJAX, data=payload, timeout=30)
            resp.raise_for_status()
            html, viewstate = parsear_xml_jsf(texto_respuesta(resp), cfg["form_id"], viewstate)
            ofertas, pag_leida, _ = extraer_tarjetas(html, tipo_portal)
            if pag_leida is None and ofertas:
                pag_leida = pagina_actual + 1
            if ofertas and pag_leida is not None and pag_leida > pagina_actual:
                return ofertas, pag_leida, viewstate
            print(f"  [Aviso] El servidor no avanzó de la página {pagina_actual} (intento {intento}).")
        except requests.RequestException as exc:
            print(f"  [Aviso] Error de red al pasar de página {pagina_actual}: {type(exc).__name__} (intento {intento}).")
        time.sleep(2 * intento)
    return None


def scrapear_portal(nombre_portal, resultados, cache, max_paginas=None, checkpoint=None):
    cfg = CONFIG_PORTALES[nombre_portal]
    sesion = crear_sesion()
    sesion_detalle = crear_sesion()

    print(f"\nIniciando extracción completa de [{nombre_portal.upper()}]...")
    resp_get = sesion.get(cfg["url"], headers=HEADERS_HTML, timeout=30)
    resp_get.raise_for_status()
    html_inicial = texto_respuesta(resp_get)

    campo_vs = BeautifulSoup(html_inicial, "html.parser").find("input", {"name": "javax.faces.ViewState"})
    if campo_vs is None:
        raise RuntimeError("No se encontró javax.faces.ViewState: el portal pudo haber cambiado.")
    viewstate = campo_vs["value"]

    ofertas_pag, pagina, total_pags = extraer_tarjetas(html_inicial, nombre_portal)
    pagina = pagina or 1
    limite = min(total_pags or 1, max_paginas) if max_paginas else (total_pags or 1)
    paginas_hechas = 0

    while True:
        nuevos = reutilizados = 0
        for oferta in ofertas_pag:
            clave = clave_oferta(oferta)
            pasa_depto = not DEPARTAMENTOS_FILTRO or oferta["departamento"] in DEPARTAMENTOS_FILTRO

            if clave in cache:
                oferta.update(cache[clave])
                reutilizados += 1
            elif not DETALLE_SOLO_FILTRADOS or pasa_depto:
                info = obtener_detalle_oferta(
                    sesion_detalle, sesion.cookies, cfg, viewstate, oferta, nombre_portal
                )
                for k, v in info.items():
                    if k == "remuneracion_raw" and oferta.get(k):
                        continue
                    oferta[k] = v
                if info:
                    nuevos += 1
                time.sleep(PAUSA_DETALLE)

            oferta.pop("_btn_detalle", None)
            resultados.append(oferta)

        paginas_hechas += 1
        print(
            f"Página {pagina}/{limite} -> {len(ofertas_pag)} tarjetas "
            f"({nuevos} detalles nuevos, {reutilizados} reutilizados)"
        )

        if checkpoint and paginas_hechas % CHECKPOINT_CADA == 0:
            checkpoint()

        if pagina >= limite:
            break

        time.sleep(PAUSA_PAGINA)
        siguiente = pedir_siguiente_pagina(sesion, cfg, nombre_portal, viewstate, pagina)
        if siguiente is None:
            print(f"  [Error] No se pudo continuar después de la página {pagina}; se detiene este portal.")
            break
        ofertas_pag, pag_leida, viewstate = siguiente
        if pag_leida != pagina + 1:
            print(f"  [Aviso] Se esperaba la página {pagina + 1} y el servidor devolvió la {pag_leida}.")
        pagina = pag_leida


def limpiar_datos(registros):
    df = pd.DataFrame(registros)
    if df.empty:
        return df

    if "remuneracion_raw" in df.columns:
        extraido = pd.to_numeric(
            df["remuneracion_raw"]
            .fillna("")
            .astype(str)
            .str.extract(r"(\d[\d,]*\.?\d*)")[0]
            .str.replace(",", "", regex=False),
            errors="coerce",
        )
        if "monto_num" in df.columns:
            extraido = extraido.fillna(pd.to_numeric(df["monto_num"], errors="coerce"))
        df["monto_num"] = extraido
    elif "monto_num" in df.columns:
        df["monto_num"] = pd.to_numeric(df["monto_num"], errors="coerce")

    subset = [c for c in (*CAMPOS_CLAVE, "fecha_inicio", "fecha_fin") if c in df.columns]
    antes = len(df)
    df = df.drop_duplicates(subset=subset, keep="first")
    if len(df) < antes:
        print(f"  Se eliminaron {antes - len(df)} registros duplicados.")

    return df[[c for c in COLUMNAS_ORDENADAS if c in df.columns]]


def main():
    ap = argparse.ArgumentParser(description="Scraper de convocatorias SERVIR")
    ap.add_argument("--max-paginas", type=int, default=None, help="Límite de páginas por portal (pruebas)")
    ap.add_argument("--sin-cache", action="store_true", help="Vuelve a descargar todos los detalles")
    ap.add_argument("--salida", default=RUTA_CSV, help="Ruta del CSV final")
    args = ap.parse_args()

    ruta_parcial = args.salida + ".parcial"
    cache = {} if args.sin_cache else cargar_cache(args.salida, ruta_parcial)
    if cache:
        print(f"Caché: {len(cache)} detalles reutilizables de ejecuciones anteriores.")

    resultados = []
    completado = False

    def checkpoint():
        guardar_csv(limpiar_datos(resultados), ruta_parcial)

    try:
        for portal in ("empleos", "practicas"):
            scrapear_portal(portal, resultados, cache, args.max_paginas, checkpoint)
        completado = True
    finally:
        df_total = limpiar_datos(resultados)
        if df_total.empty:
            print("\nNo se obtuvo ningún registro; no se modifica el CSV existente.")
        elif completado:
            guardar_csv(df_total, args.salida)
            if os.path.exists(ruta_parcial):
                os.remove(ruta_parcial)
            print(f"\nExtracción finalizada: {len(df_total)} registros guardados en {args.salida}")
        else:
            guardar_csv(df_total, ruta_parcial)
            print(f"\nExtracción interrumpida: progreso guardado en {ruta_parcial} "
                  f"({len(df_total)} registros). Al volver a ejecutar se reutilizará.")


if __name__ == "__main__":
    main()
