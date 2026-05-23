import os
import sys
import threading
import time
from datetime import datetime

ARCHIVO_BD = "fat_db.txt"
GPWD       = 0
lock       = threading.Lock()


def cargar_sistema():

    entradas = {}

    if not os.path.exists(ARCHIVO_BD):
        entradas[0] = _nueva_entrada(
            id_e=0, nombre="/", tipo="DIR",
            padre=-1, permisos="rwx", tamaño=0
        )
        _escribir_archivo_sin_lock(entradas)
        return entradas

    with open(ARCHIVO_BD, "r", encoding="utf-8") as f:
        for num_linea, linea in enumerate(f, start=1):
            linea = linea.strip()
            if not linea or linea.startswith("#"):
                continue

            partes = [p.strip() for p in linea.split("|")]

            if len(partes) < 6:
                print(f"[AVISO] Línea {num_linea} con formato inválido ({len(partes)} campos), ignorada.")
                continue

            try:
                id_e   = int(partes[0])
                nombre = partes[1]
                tipo   = partes[2].upper()
                padre  = int(partes[3])
                perms  = partes[4]
                tam_str = partes[5]
                tamaño = 0 if tam_str in ("-", "") else int(tam_str)
                creado = partes[6] if len(partes) > 6 else datetime.now().strftime("%Y-%m-%d %H:%M")

                if tipo not in ("DIR", "FILE"):
                    print(f"[AVISO] Línea {num_linea}: tipo desconocido '{tipo}', ignorada.")
                    continue

                entradas[id_e] = {
                    "id":       id_e,
                    "nombre":   nombre,
                    "tipo":     tipo,
                    "padre":    padre,
                    "permisos": perms,
                    "tamaño":   tamaño,
                    "creado":   creado,
                }
            except (ValueError, IndexError) as e:
                print(f"[AVISO] Error en línea {num_linea}: {e}. Línea ignorada.")

    if 0 not in entradas:
        print("[AVISO] No se encontró el directorio raíz. Recreando...")
        entradas[0] = _nueva_entrada(0, "/", "DIR", -1, "rwx", 0)
        _escribir_archivo_sin_lock(entradas)

    return entradas


def _nueva_entrada(id_e, nombre, tipo, padre, permisos, tamaño):
    return {
        "id":       id_e,
        "nombre":   nombre,
        "tipo":     tipo,
        "padre":    padre,
        "permisos": permisos,
        "tamaño":   tamaño,
        "creado":   datetime.now().strftime("%Y-%m-%d %H:%M"),
    }


def _escribir_archivo_sin_lock(entradas):
    with open(ARCHIVO_BD, "w", encoding="utf-8") as f:
        for id_e in sorted(entradas.keys()):
            e   = entradas[id_e]
            tam = "-" if e["tipo"] == "DIR" else str(e["tamaño"])
            linea = (
                f"{e['id']} | {e['nombre']} | {e['tipo']} | "
                f"{e['padre']} | {e['permisos']} | {tam} | {e['creado']}\n"
            )
            f.write(linea)


def guardar_sistema(entradas):
    with lock:
        _escribir_archivo_sin_lock(entradas)


def siguiente_id(entradas):
    return max(entradas.keys()) + 1 if entradas else 1


def obtener_ruta(entradas, id_e):
    if id_e == 0:
        return "/"
    partes  = []
    actual  = id_e
    visitados = set()

    while actual != 0 and actual != -1:
        if actual in visitados:
            break
        visitados.add(actual)

        if actual not in entradas:
            break
        entrada = entradas[actual]
        partes.append(entrada["nombre"])
        actual = entrada["padre"]

    partes.reverse()
    return "/" + "/".join(partes)


def buscar_hijo(entradas, padre_id, nombre):
    for e in entradas.values():
        if e["padre"] == padre_id and e["nombre"] == nombre:
            return e
    return None


def listar_descendientes(entradas, id_e):
    resultado = []
    cola = [id_e]
    while cola:
        actual = cola.pop()
        hijos  = [e["id"] for e in entradas.values() if e["padre"] == actual]
        resultado.extend(hijos)
        cola.extend(hijos)
    return resultado


def validar_nombre(nombre):
    CHARS_INVALIDOS = set('/|\\: \t\n\r"\'<>?*')
    NOMBRES_RESERVADOS = {".", ".."}

    if not nombre:
        return False, "El nombre no puede estar vacío."
    if nombre in NOMBRES_RESERVADOS:
        return False, f"'{nombre}' es un nombre reservado del sistema."
    if len(nombre) > 64:
        return False, f"El nombre supera los 64 caracteres (tiene {len(nombre)})."
    for ch in nombre:
        if ch in CHARS_INVALIDOS:
            return False, f"El nombre contiene un carácter inválido: '{ch}'."
    return True, ""


def validar_permisos(permisos_str):
    MAPEO_OCTAL = {
        "0": "---", "1": "--x", "2": "-w-", "3": "-wx",
        "4": "r--", "5": "r-x", "6": "rw-", "7": "rwx",
    }
    CHARS_VALIDOS = set("rwx-")

    if permisos_str.isdigit():
        if len(permisos_str) != 3:
            return False, "", "El formato octal debe tener exactamente 3 dígitos (ej: 755)."
        for d in permisos_str:
            if d not in MAPEO_OCTAL:
                return False, "", f"Dígito octal inválido: '{d}' (usar 0-7)."
        simbolico = "".join(MAPEO_OCTAL[c] for c in permisos_str)
        return True, simbolico, ""

    if len(permisos_str) not in (3, 9):
        return False, "", (
            "Formato de permisos inválido. Use:\n"
            "  - 3 chars simbólicos: rwx, rw-, r--, --- \n"
            "  - 9 chars simbólicos: rwxr-xr-x\n"
            "  - 3 dígitos octales : 755, 644, 000"
        )

    for ch in permisos_str:
        if ch not in CHARS_VALIDOS:
            return False, "", f"Carácter inválido en permisos: '{ch}'. Use r, w, x o -."

    ESPERADO = {0: ('r', '-'), 1: ('w', '-'), 2: ('x', '-')}
    for i, ch in enumerate(permisos_str):
        pos  = i % 3
        validos = ESPERADO[pos]
        nombre_pos = ['lectura (r/-)', 'escritura (w/-)', 'ejecución (x/-)'][pos]
        if ch not in validos:
            return False, "", (
                f"Posición {i+1}: se esperaba {nombre_pos}, "
                f"pero se recibió '{ch}'."
            )

    return True, permisos_str, ""


def comando_ls(entradas, dir_actual, banderas):
    hijos = [e for e in entradas.values() if e["padre"] == dir_actual]

    if not hijos:
        print("(directorio vacío)")
        return

    hijos.sort(key=lambda x: (x["tipo"] != "DIR", x["nombre"].lower()))

    if "-l" in banderas:
        sep = "-" * 62
        print(f"{'ID':<5} | {'TIPO':<5} | {'PERMISOS':<9} | {'TAMAÑO':>8} | NOMBRE")
        print(sep)
        for hijo in hijos:
            tam = "-" if hijo["tipo"] == "DIR" else str(hijo["tamaño"])
            print(
                f"{hijo['id']:<5} | {hijo['tipo']:<5} | "
                f"{hijo['permisos']:<9} | {tam:>8} | {hijo['nombre']}"
            )
    else:
        for hijo in hijos:
            prefijo = "[DIR] " if hijo["tipo"] == "DIR" else "      "
            print(f"{prefijo}{hijo['nombre']}")


def comando_cd(entradas, dir_actual, destino):
    global GPWD

    if destino == "..":
        entrada = entradas.get(dir_actual)
        if entrada is None or entrada["padre"] == -1:
            GPWD = 0
            print("Directorio actual cambiado a: /")
            return 0
        GPWD = entrada["padre"]
        print(f"Directorio actual cambiado a: {obtener_ruta(entradas, GPWD)}")
        return GPWD

    if destino == "/":
        GPWD = 0
        print("Directorio actual cambiado a: /")
        return 0

    if destino.startswith("/"):
        partes = [p for p in destino.split("/") if p]
        actual = 0
        for parte in partes:
            hijo = buscar_hijo(entradas, actual, parte)
            if hijo is None:
                print(f"cd: {destino}: No existe la ruta")
                return dir_actual
            if hijo["tipo"] != "DIR":
                print(f"cd: {parte}: No es un directorio")
                return dir_actual
            actual = hijo["id"]
        GPWD = actual
        print(f"Directorio actual cambiado a: {obtener_ruta(entradas, GPWD)}")
        return GPWD

    hijo = buscar_hijo(entradas, dir_actual, destino)
    if hijo is None:
        print(f"cd: {destino}: No existe el directorio")
        return dir_actual
    if hijo["tipo"] != "DIR":
        print(f"cd: {destino}: No es un directorio")
        return dir_actual

    GPWD = hijo["id"]
    print(f"Directorio actual cambiado a: {obtener_ruta(entradas, GPWD)}")
    return GPWD


def comando_mkdir(entradas, dir_actual, nombre):
    valido, msg = validar_nombre(nombre)
    if not valido:
        print(f"mkdir: {msg}")
        return entradas

    if buscar_hijo(entradas, dir_actual, nombre):
        print(f"mkdir: '{nombre}': Ya existe un archivo o directorio con ese nombre")
        return entradas

    id_e          = siguiente_id(entradas)
    entradas[id_e] = _nueva_entrada(id_e, nombre, "DIR", dir_actual, "rwx", 0)
    guardar_sistema(entradas)
    print(f"Directorio '{nombre}' creado correctamente.")
    return entradas


def comando_touch(entradas, dir_actual, nombre):
    valido, msg = validar_nombre(nombre)
    if not valido:
        print(f"touch: {msg}")
        return entradas

    existente = buscar_hijo(entradas, dir_actual, nombre)
    if existente:
        if existente["tipo"] == "DIR":
            print(f"touch: '{nombre}': Es un directorio, no un archivo")
        else:
            print(f"touch: '{nombre}': El archivo ya existe (sin cambios)")
        return entradas

    id_e          = siguiente_id(entradas)
    entradas[id_e] = _nueva_entrada(id_e, nombre, "FILE", dir_actual, "rw-", 0)
    guardar_sistema(entradas)
    print(f"Archivo '{nombre}' creado correctamente.")
    return entradas


def comando_rm(entradas, dir_actual, nombre, banderas):
    objetivo = buscar_hijo(entradas, dir_actual, nombre)
    forzar   = "-f" in banderas or "-rf" in banderas or "-fr" in banderas
    recursivo = "-r" in banderas or "-rf" in banderas or "-fr" in banderas

    if objetivo is None:
        if not forzar:
            print(f"rm: '{nombre}': No existe el archivo o directorio")
        return entradas

    if objetivo["tipo"] == "DIR":
        if not recursivo:
            print(
                f"rm: '{nombre}': Es un directorio\n"
                f"    Use 'rm -r {nombre}' para eliminar directorios y su contenido"
            )
            return entradas

        desc = listar_descendientes(entradas, objetivo["id"])
        for d_id in desc:
            del entradas[d_id]
        del entradas[objetivo["id"]]
        guardar_sistema(entradas)
        print(f"Directorio '{nombre}' y todo su contenido eliminado correctamente.")
    else:
        del entradas[objetivo["id"]]
        guardar_sistema(entradas)
        print(f"Archivo '{nombre}' eliminado correctamente.")

    return entradas


def comando_rmdir(entradas, dir_actual, nombre):
    objetivo = buscar_hijo(entradas, dir_actual, nombre)
    if objetivo is None:
        print(f"rmdir: '{nombre}': No existe el directorio")
        return entradas
    if objetivo["tipo"] != "DIR":
        print(f"rmdir: '{nombre}': No es un directorio (use 'rm' para eliminar archivos)")
        return entradas

    hijos = [e for e in entradas.values() if e["padre"] == objetivo["id"]]
    if hijos:
        print(
            f"rmdir: '{nombre}': El directorio no está vacío\n"
            f"       Use 'rm -r {nombre}' para eliminar con todo su contenido"
        )
        return entradas

    del entradas[objetivo["id"]]
    guardar_sistema(entradas)
    print(f"Directorio '{nombre}' eliminado correctamente.")
    return entradas


def comando_chmod(entradas, dir_actual, permisos_str, nombre):
    objetivo = buscar_hijo(entradas, dir_actual, nombre)
    if objetivo is None:
        print(f"chmod: '{nombre}': No existe el archivo o directorio")
        return entradas

    valido, permisos_norm, msg = validar_permisos(permisos_str)
    if not valido:
        print(f"chmod: {msg}")
        return entradas

    entradas[objetivo["id"]]["permisos"] = permisos_norm
    guardar_sistema(entradas)
    print(f"Permisos de '{nombre}' cambiados a {permisos_norm}.")
    return entradas


def comando_pwd(entradas, dir_actual):
    print(obtener_ruta(entradas, dir_actual))


def comando_tree(entradas, dir_actual, prefijo=""):
    hijos = [e for e in entradas.values() if e["padre"] == dir_actual]
    hijos.sort(key=lambda x: (x["tipo"] != "DIR", x["nombre"].lower()))

    for i, hijo in enumerate(hijos):
        es_ultimo = (i == len(hijos) - 1)
        conector  = "└── " if es_ultimo else "├── "
        icono     = "[D]" if hijo["tipo"] == "DIR" else "[F]"
        print(f"{prefijo}{conector}{icono} {hijo['nombre']}")

        if hijo["tipo"] == "DIR":
            extension = "    " if es_ultimo else "│   "
            comando_tree(entradas, hijo["id"], prefijo + extension)


def comando_stat(entradas, dir_actual, nombre):
    objetivo = buscar_hijo(entradas, dir_actual, nombre)
    if objetivo is None:
        print(f"stat: '{nombre}': No existe el archivo o directorio")
        return
    ruta = obtener_ruta(entradas, objetivo["id"])
    print(f"  Nombre   : {objetivo['nombre']}")
    print(f"  Ruta     : {ruta}")
    print(f"  ID       : {objetivo['id']}")
    print(f"  Tipo     : {objetivo['tipo']}")
    print(f"  Padre ID : {objetivo['padre']}")
    print(f"  Permisos : {objetivo['permisos']}")
    tam = "-" if objetivo["tipo"] == "DIR" else f"{objetivo['tamaño']} bytes"
    print(f"  Tamaño   : {tam}")
    print(f"  Creado   : {objetivo['creado']}")


def _crear_archivo_hilo(entradas, dir_actual, nombre_archivo, num_hilo):
    time.sleep(0.05)

    print(f"  Hilo {num_hilo} creando archivo {nombre_archivo}")

    with lock:
        if not buscar_hijo(entradas, dir_actual, nombre_archivo):
            id_e          = siguiente_id(entradas)
            entradas[id_e] = _nueva_entrada(
                id_e, nombre_archivo, "FILE", dir_actual, "rw-", 0
            )
            _escribir_archivo_sin_lock(entradas)


def comando_test_hilos(entradas, dir_actual, num_hilos=5):
    print(f"\nIniciando prueba concurrente con {num_hilos} hilos...")
    hilos = []

    for i in range(1, num_hilos + 1):
        nombre = f"hilo_{i}.txt"
        hilo   = threading.Thread(
            target=_crear_archivo_hilo,
            args=(entradas, dir_actual, nombre, i),
            name=f"Hilo-{i}",
            daemon=True,
        )
        hilos.append(hilo)

    for hilo in hilos:
        hilo.start()

    for hilo in hilos:
        hilo.join()

    print("Todos los hilos finalizaron correctamente.")
    return entradas


def imprimir_ayuda():
    print()
    print("Comandos disponibles:")
    print("  ls                          Lista el contenido del directorio actual")
    print("  ls -l                       Lista con detalles (ID, tipo, permisos, tamaño, nombre)")
    print("  cd <nombre>                 Cambia al directorio especificado")
    print("  cd ..                       Sube al directorio padre")
    print("  cd /                        Va al directorio raíz")
    print("  cd /ruta/absoluta           Navega por ruta absoluta")
    print("  mkdir <nombre>              Crea un nuevo directorio")
    print("  touch <archivo>             Crea un archivo vacío")
    print("  rm <archivo>                Elimina un archivo")
    print("  rm -r <directorio>          Elimina un directorio y su contenido (recursivo)")
    print("  rm -f <archivo>             Elimina sin mostrar error si no existe")
    print("  rmdir <directorio>          Elimina un directorio vacío")
    print("  chmod <permisos> <nombre>   Cambia permisos (ej: chmod r-- arch.txt ó chmod 755 dir)")
    print("  pwd                         Muestra la ruta del directorio actual")
    print("  tree                        Muestra árbol jerárquico de archivos")
    print("  stat <nombre>               Muestra información detallada de un archivo/dir")
    print("  test_hilos                  Prueba concurrente con 5 hilos (threading.Lock)")
    print("  help                        Muestra esta ayuda")
    print("  exit                        Sale del simulador")
    print()


def main():
    global GPWD

    print("=" * 50)
    print("         SIMULADOR FAT EN PYTHON")
    print("=" * 50)

    entradas = cargar_sistema()
    GPWD     = 0

    print("Sistema FAT inicializado correctamente.")
    print(f"Base de datos: {ARCHIVO_BD}")
    print(f"Directorio actual: {obtener_ruta(entradas, GPWD)}")
    imprimir_ayuda()

    while True:
        ruta = obtener_ruta(entradas, GPWD)
        try:
            entrada_usuario = input(f"> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            print("Saliendo del simulador FAT...")
            sys.exit(0)

        if not entrada_usuario:
            continue

        partes    = entrada_usuario.split()
        comando   = partes[0].lower()
        argumentos = partes[1:]

        if comando == "exit":
            print("Saliendo del simulador FAT...")
            break

        elif comando == "help":
            imprimir_ayuda()

        elif comando == "pwd":
            comando_pwd(entradas, GPWD)

        elif comando == "ls":
            comando_ls(entradas, GPWD, argumentos)

        elif comando == "cd":
            if not argumentos:
                GPWD = 0
                print("Directorio actual cambiado a: /")
            else:
                GPWD = comando_cd(entradas, GPWD, argumentos[0])

        elif comando == "mkdir":
            if not argumentos:
                print("mkdir: Falta el nombre del directorio")
                print("       Uso: mkdir <nombre_directorio>")
            else:
                entradas = comando_mkdir(entradas, GPWD, argumentos[0])

        elif comando == "touch":
            if not argumentos:
                print("touch: Falta el nombre del archivo")
                print("       Uso: touch <nombre_archivo>")
            else:
                entradas = comando_touch(entradas, GPWD, argumentos[0])

        elif comando == "rm":
            banderas = [a for a in argumentos if a.startswith("-")]
            nombres  = [a for a in argumentos if not a.startswith("-")]
            if not nombres:
                print("rm: Falta el nombre del archivo o directorio")
                print("    Uso: rm <archivo>  |  rm -r <directorio>")
            else:
                for nombre in nombres:
                    entradas = comando_rm(entradas, GPWD, nombre, banderas)

        elif comando == "rmdir":
            if not argumentos:
                print("rmdir: Falta el nombre del directorio")
                print("       Uso: rmdir <nombre_directorio>")
            else:
                entradas = comando_rmdir(entradas, GPWD, argumentos[0])

        elif comando == "chmod":
            args_sin_flags = [a for a in argumentos if not a.startswith("-")]
            if len(args_sin_flags) < 2:
                print("chmod: Uso correcto: chmod <permisos> <nombre>")
                print("       Ejemplos: chmod r-- archivo.txt")
                print("                chmod 755 mi_directorio")
                print("                chmod rwxr-xr-x archivo")
            else:
                entradas = comando_chmod(entradas, GPWD, args_sin_flags[0], args_sin_flags[1])

        elif comando == "tree":
            print(obtener_ruta(entradas, GPWD))
            comando_tree(entradas, GPWD)

        elif comando == "stat":
            if not argumentos:
                print("stat: Falta el nombre del archivo o directorio")
                print("      Uso: stat <nombre>")
            else:
                comando_stat(entradas, GPWD, argumentos[0])

        elif comando == "test_hilos":
            entradas = comando_test_hilos(entradas, GPWD)

        else:
            print(f"{comando}: comando no encontrado")
            print("Escriba 'help' para ver los comandos disponibles.")


main()