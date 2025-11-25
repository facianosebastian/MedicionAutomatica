#!/usr/bin/env python3

"""
Medidas Electrónicas II

Grupo 5
- Sebastián Faciano
- Brian Ferreyra
- José María Basgall
- Alejandro Civitillo

Trabajo práctico de automatización de mediciones y visualización de resultados.
Realizado y probado para caracterizar el hfe de un transistor.
"""

import pyvisa
import time
import json
import os
import sys
import re
import glob
from datetime import datetime

class SCPITester:
    def __init__(self):
        self.rm = None
        self.instrumentos = []
        self.instrumentosAsociados = {}
        self.historialComandos = []
        self.modoContinuo = False
        self.comandosContinuos = []
        self.comandosEtiquetados = {}
        self.comandosGuardados = {}
        self.timeout = 7.0
        self.version = "0.19"
        self.tiempoEsperaGeneral = 0
        self.modoEtiquetadoArchivo = False
        self.esperaInstrumento = {}
        self.variables = {}
        self.modoMedicion = False
        self.archivoDestino = None

        try:
            self.rm = pyvisa.ResourceManager()
            print("*** PyVISA inicializado correctamente")
        except Exception as e:
            print(f"*** Error al inicializar PyVISA: {e}")
            sys.exit(1)
    
    def entradaControlada(self, prompt):
        try:
            entradaUsuario = input(prompt).strip()
            return entradaUsuario
        except KeyboardInterrupt:
            print("\n*** ...Operación cancelada.")
            return None
    
    def buscarInstrumentoCMDO(self, instrumentoIDN):
        try:
            parts = instrumentoIDN.split(',')
            if len(parts) >= 2:
                return f"{parts[0]},{parts[1]}.cmdo"
            else:
                return f"{instrumentoIDN}.cmdo"
        except:
            return None
    
    def cargarComandosCMDO(self, nomArchivoCMDO):
        comandos = {}
        comandoSinEtiqueta = []
        if not os.path.exists(nomArchivoCMDO):
            return comandos, comandoSinEtiqueta
        
        try:
            with open(nomArchivoCMDO, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith('#'):
                        if line.startswith('[') and ']' in line:
                            finEtiqueta = line.find(']')
                            partEtiqueta = line[1:finEtiqueta]
                            comando = line[finEtiqueta + 1:].strip()
                            
                            if '(' in partEtiqueta and ')' in partEtiqueta:
                                nomEtiqueta = partEtiqueta.split('(')[0]
                                comandos[nomEtiqueta] = comando
                            else:
                                comandos[partEtiqueta] = comando
                        else:
                            comandoSinEtiqueta.append(line)
        except Exception as e:
            print(f"*** No se pudo leer {nomArchivoCMDO}: {e}")
        return comandos, comandoSinEtiqueta
    
    def buscarInstrumentos(self):
        try:
            recursos = self.rm.list_resources()
            self.instrumentos = []
            
            for i, recurso in enumerate(recursos, 1):
                try:
                    instrumento = self.rm.open_resource(recurso)
                    instrumento.timeout = 2000  
                    
                    try:
                        idn = instrumento.query("*IDN?").strip()
                    except:
                        idn = "IDN no disponible"
                    
                    instrumento.close()
                    
                    self.instrumentos.append({
                        'indice': i,
                        'direccion': recurso,
                        'idn': idn,
                        'etiqueta': None
                    })
                    
                except Exception as e:
                    self.instrumentos.append({
                        'indice': i,
                        'direccion': recurso,
                        'idn': f"Error al obtener IDN: {str(e)}",
                        'etiqueta': None
                    })
            return True
        except Exception as e:
            print(f"*** Error al escanear instrumentos: {e}")
            return False
    
    def actualizarInstrumentos(self):
        print("\n*** Actualizando lista de instrumentos... (se borrarán las etiquetas asociadas)")
        if self.buscarInstrumentos():
            print(f"*** Se encontraron {len(self.instrumentos)} instrumentos")
            self.instrumentosAsociados = {}
            for instrumento in self.instrumentos:
                instrumento['etiqueta'] = None
        else:
            print("*** Error al actualizar instrumentos")
    
    def mostrarInstrumentos(self, mostrarDireccion=True, forzar=False):
        if not self.instrumentos or forzar:
            print("No hay instrumentos disponibles. Ejecutando escaneo...")
            if not self.buscarInstrumentos():
                return
        
        print(f"\n*** Lista de instrumentos disponibles ({len(self.instrumentos)} encontrados):")
        print("-" * 80)
        
        for instrumento in self.instrumentos:
            if instrumento['etiqueta']:
                print(f"[{instrumento['etiqueta']}] {instrumento['idn']}")
                if mostrarDireccion:
                    print(f"{' ' * (len(instrumento['etiqueta']) + 3)}    Dirección: {instrumento['direccion']}")
            else:
                print(f"[{instrumento['indice']}] {instrumento['idn']}")
                if mostrarDireccion:
                    print(f"    Dirección: {instrumento['direccion']}")
        
        print("-" * 80)
    
    def asociarInstrumento(self, renovarEtiqueta=False):
        if not self.instrumentos:
            print("No hay instrumentos disponibles. Ejecutando escaneo...")
            if not self.buscarInstrumentos():
                return
        
        print("\n*** Instrumentos disponibles para asociar:")
        for instrumento in self.instrumentos:
            if not instrumento['etiqueta'] or renovarEtiqueta:
                verEtiqueta = f" ({instrumento['etiqueta']})" if renovarEtiqueta and instrumento['etiqueta'] else ""
                print(f"[{instrumento['indice']}]{verEtiqueta} {instrumento['idn']}")
        
        try:
            numInstrumentoElegido = self.entradaControlada("\n*** Ingrese el número del instrumento: ")
            if numInstrumentoElegido is None:
                return
            numInstrumento = int(numInstrumentoElegido)

        except ValueError:
            print("*** Número inválido")
            return
        
        instrumento = None
        for inst in self.instrumentos:
            if inst['indice'] == numInstrumento and ((not inst['etiqueta']) or renovarEtiqueta):
                instrumento = inst
                break
        
        if not instrumento:
            print(f"*** No se encontró el instrumento número {numInstrumento} o ya está asociado. \n    Pruebe con otro número, con 'actualizar' para borrar las asociaciones \n    o con 'reasociar' (futuro) para renovar las etiquetas.")
            return
        
        etiqueta = self.entradaControlada(f"*** Ingrese la etiqueta para el instrumento {numInstrumento}: ")
        if etiqueta is None:
            return
        if not etiqueta:
            print("*** La etiqueta no puede estar vacía")
            return
        
        if etiqueta in self.instrumentosAsociados:
            print(f"*** La etiqueta '{etiqueta}' ya está en uso. Pruebe con otra diferente.")
            return
        
        instrumento['etiqueta'] = etiqueta
        self.instrumentosAsociados[etiqueta] = (numInstrumento, instrumento)
    
    def seleccionarInstrumentoParaComandos(self):
        if not self.instrumentos:
            print("*** No hay instrumentos disponibles. Ejecutando escaneo...")
            if not self.buscarInstrumentos():
                return None
        
        print("\n*** Instrumentos disponibles para comandos:")
        print("-" * 50)
        for i, instrumento in enumerate(self.instrumentos, 1):
            etiqueta = instrumento.get('etiqueta', 'Sin etiqueta')
            archivoCmdo = self.buscarInstrumentoCMDO(instrumento['idn'])
            existeArchivo = "OK" if archivoCmdo and os.path.exists(archivoCmdo) else "NO"
            print(f"[{i}] {etiqueta} - {instrumento['idn']}")
            print(f"    Archivo: {archivoCmdo} {existeArchivo}")
        print("-" * 50)
        
        try:
            entrada = self.entradaControlada("\n*** Ingrese el número del instrumento: ")
            if entrada is None:
                return None
            numInstrumento = int(entrada)
        except ValueError:
            print("*** Número inválido")
            return None
        
        if numInstrumento < 1 or numInstrumento > len(self.instrumentos):
            print("*** Número de instrumento inválido")
            return None
        
        instrumentoSeleccionado = self.instrumentos[numInstrumento - 1]
        archivoCmdo = self.buscarInstrumentoCMDO(instrumentoSeleccionado['idn'])
        
        print(f"*** Instrumento seleccionado: {instrumentoSeleccionado.get('etiqueta', 'Sin etiqueta')}")
        print(f"*** Archivo .cmdo: {archivoCmdo}")
        
        return instrumentoSeleccionado, archivoCmdo

    def mostrarComandosPorInstrumento(self):
        resultado = self.seleccionarInstrumentoParaComandos()
        if resultado is None:
            return
        
        instrumento, archivoCmdo = resultado
        
        if not archivoCmdo:
            print(f"*** No se pudo determinar el archivo .cmdo para {instrumento['idn']}")
            return
        
        if not os.path.exists(archivoCmdo):
            print(f"*** El archivo {archivoCmdo} no existe")
            print(f"*** Use 'etiquetar' para crear comandos para este instrumento")
            return
        
        comandos, comandosSinEtiqueta = self.cargarComandosCMDO(archivoCmdo)
        
        if not comandos and not comandosSinEtiqueta:
            print(f"*** El archivo {archivoCmdo} está vacío o no se pudo leer")
            return
        
        print(f"\n*** Comandos del instrumento {instrumento.get('etiqueta', 'Sin etiqueta')}:")
        print(f"*** Archivo: {archivoCmdo}")
        print("-" * 60)
        
        if comandosSinEtiqueta:
            print("\n*** Comandos sin etiqueta:")
            for i, cmd in enumerate(comandosSinEtiqueta, 1):
                print(f"[{i}] {cmd}")
        
        if comandos:
            print("\n*** Comandos con etiqueta:")
            for etiqueta, cmd in comandos.items():
                print(f"[{etiqueta}] {cmd}")
        
        print("-" * 60)
        print("--- Use 'etiquetar' para etiquetar comandos de este instrumento")
    
    def etiquetarComandosPorInstrumento(self):
        resultado = self.seleccionarInstrumentoParaComandos()
        if resultado is None:
            return
        
        instrumento, archivoCmdo = resultado
        
        if not archivoCmdo:
            print(f"*** No se pudo determinar el archivo .cmdo para {instrumento['idn']}")
            return
        
        comandos, comandosSinEtiqueta = self.cargarComandosCMDO(archivoCmdo)
        
        if not comandos and not comandosSinEtiqueta:
            print(f"*** El archivo {archivoCmdo} está vacío o no se pudo leer")
            print(f"*** Creando archivo nuevo para {instrumento.get('etiqueta', 'Sin etiqueta')}")
            with open(archivoCmdo, 'w', encoding='utf-8') as f:
                f.write("# Comandos para " + instrumento['idn'] + "\n")
            comandosSinEtiqueta = []
        
        print(f"\n*** Etiquetando comandos del instrumento: {instrumento.get('etiqueta', 'Sin etiqueta')}")
        print(f"*** Archivo: {archivoCmdo}")
        print("    Escriba 'atras' para salir del modo etiquetado\n")
        print("-" * 60)
        
        self.modoEtiquetadoArchivo = True
        
        todosLosComandos = []
        indiceComando = 1
        
        for cmd in comandosSinEtiqueta:
            todosLosComandos.append((indiceComando, cmd, None))
            indiceComando += 1
        
        for etiqueta, cmd in comandos.items():
            todosLosComandos.append((indiceComando, cmd, etiqueta))
            indiceComando += 1
        
        while True:
            print(f"\n*** Comandos disponibles para etiquetar:")
            print("-" * 40)
            for idx, cmd, etiquetaExistente in todosLosComandos:
                if etiquetaExistente:
                    print(f"[{idx}] [{etiquetaExistente}] {cmd}")
                else:
                    print(f"[{idx}] {cmd}")
            print("-" * 40)
            
            try:
                entradaNumComando = self.entradaControlada("\n SCPI(arch)> Ingrese el número del comando (o 'atras' para cancelar): ")
                if entradaNumComando is None or entradaNumComando.lower() == 'atras':
                    break
                numeroComando = int(entradaNumComando)
            except ValueError:
                print("*** Número inválido")
                continue
            
            if numeroComando < 1 or numeroComando > len(todosLosComandos):
                print("*** Número de comando inválido")
                continue
            
            idElegido, comandoElegido, etiquetaExistente = todosLosComandos[numeroComando - 1]
            
            etiqueta = self.entradaControlada(f"***  Ingrese la etiqueta para '{comandoElegido}': ")
            if etiqueta is None:
                continue
            if not etiqueta:
                print("*** La etiqueta no puede estar vacía")
                continue
            
            if etiqueta in [t for _, _, t in todosLosComandos if t]:
                sobreescribirEtiqueta = self.entradaControlada(f"***  La etiqueta '{etiqueta}' ya existe. Desea sobreescribirla? (S/N): ")
                if sobreescribirEtiqueta is None or sobreescribirEtiqueta.lower() not in ['s', 'si','sí', 'y', 'yes']:
                    print("*** Operación cancelada")
                    continue
            
            todosLosComandos[numeroComando - 1] = (idElegido, comandoElegido, etiqueta)
            
            print(f"*** Etiqueta '{etiqueta}' asignada al comando")
        
        print("*** Modo etiquetado finalizado")
        self.modoEtiquetadoArchivo = False
    
    def procesaSintaxisVariables(self, comando):
        patronVariables = r'>\{(\w+)\}$'
        coincidencia = re.search(patronVariables, comando)
        
        if coincidencia:
            nomVariable = coincidencia.group(1)
            comandoLimpio = re.sub(patronVariables, '', comando)
            return comandoLimpio, nomVariable
        else:
            return comando, None
    
    def reemplazarVariables(self, text):
        def replaceVar(match):
            varNom = match.group(1)
            if varNom in self.variables:
                return str(self.variables[varNom])
            else:
                return f"{{{varNom}}}"
        
        return re.sub(r'\{(\w+)\}', replaceVar, text)
    
    def mostrarVariable(self, varNom):
        if varNom in self.variables:
            print(f"*** {varNom} = {self.variables[varNom]}")
            return True
        else:
            print(f"*** Variable '{varNom}' no encontrada")
            return False
    
    def calcularExpresion(self, expresion, variableSalida=None):
        try:
            expresionSust = self.reemplazarVariables(expresion)
            
            if '{' in expresionSust and '}' in expresionSust:
                print("*** Error en el cálculo. Algunas variables no están definidas")
                return False
            
            patronCientífico = r'(\d+\.?\d*[eE][+-]?\d+)'
            
            def convertirCientifico(match):
                try:
                    return str(float(match.group(1)))
                except:
                    return match.group(1)
            
            expresionSust = re.sub(patronCientífico, convertirCientifico, expresionSust)
            
            caracteresPermitidos = set('0123456789+-*/.()eE ')
            if not all(c in caracteresPermitidos for c in expresionSust):
                print(f"*** Error en el cálculo. La expresión contiene caracteres no permitidos: '{expresionSust}'")
                print(f"*** Caracteres permitidos: números, +, -, *, /, (, ), e, E, espacios")
                return False
            
            resultado = eval(expresionSust)
            
            print(f"*** Cálculo: {expresion} = {resultado}")
            
            if variableSalida:
                self.variables[variableSalida] = resultado
                print(f"*** Resultado guardado en variable '{variableSalida}'")
            
            return True
            
        except Exception as e:
            print(f"*** Error en cálculo: {e}")
            return False
    
    def comenzarModoMedicion(self):
        self.modoMedicion = True
        print("*** Modo medición activado")
        print("    Comandos disponibles: ")
        print("\n        atras (salir) | medir | ver")
        print("\n    Escriba 'atras' para salir de esta función.")
        
        erroresConsecutivos = 0
        maxErrores = 5
        
        while self.modoMedicion:
            try:
                comando = input("\n SCPI(med)> ").strip().lower()
                
                if comando == "atras" or comando == "salir":
                    self.modoMedicion = False
                    print("*** Modo medición desactivado")
                elif comando == "ver":
                    erroresConsecutivos = 0
                    self.listarArchivosME2()
                elif comando == "medir":
                    erroresConsecutivos = 0
                    self.ejecutarArchivoME2()
                elif comando == "":
                    continue
                else:
                    erroresConsecutivos += 1
                    print("*** Comando no reconocido en modo medición")
                    
                    if erroresConsecutivos >= maxErrores:
                        print(f"***  Demasiados errores consecutivos ({erroresConsecutivos}). Saliendo del modo medición.")
                        self.modoMedicion = False
                        break

            except KeyboardInterrupt:
                print("\n***  Operación cancelada")
                self.modoMedicion = False
                print("*** Modo medición desactivado")
                break
            except EOFError:
                print("\n***  Fin de entrada detectado")
                self.modoMedicion = False
                print("*** Modo medición desactivado")
                break
            except Exception as e:
                print(f"\n*** Error inesperado: {e}")
                self.modoMedicion = False
                print("*** Modo medición desactivado")
                break
    
    def listarArchivosME2(self):
        try:
            archivosME2 = glob.glob("*.me2")
            
            if not archivosME2:
                print("*** No se encontraron archivos .me2 en el directorio actual")
                return
            
            print("*** Archivos .me2 disponibles:")
            print("-" * 50)
            for i, nomArchivo in enumerate(archivosME2, 1):
                print(f"[{i}] {nomArchivo}")
            print("-" * 50)

        except Exception as e:
            print(f"*** Error al listar archivos .me2: {e}")
    
    def ejecutarArchivoME2(self):
        try:
            archivosME2 = glob.glob("*.me2")
            
            if not archivosME2:
                print("*** No se encontraron archivos .me2 en el directorio actual")
                return
            
            print("*** Archivos .me2 disponibles:")
            print("-" * 50)
            for i, nomArchivo in enumerate(archivosME2, 1):
                print(f"[{i}] {nomArchivo}")
            print("-" * 50)
            
            try:
                eleccion = input("*** Ingrese el número del archivo a ejecutar: ").strip()
                indiceArchivo = int(eleccion) - 1
                
                if indiceArchivo < 0 or indiceArchivo >= len(archivosME2):
                    print("*** Número de archivo inválido")
                    return
                
                archivoElegido = archivosME2[indiceArchivo]
                print(f"*** Archivo seleccionado: {archivoElegido}")
                
                secciones = self.analizarArchivoME2(archivoElegido)
                
                if not secciones:
                    print("*** Error al analizar el archivo .me2")
                    return
                
                self.mostrarContenidoME2(secciones)
                
                confirmacion = input("*** Desea proceder con la ejecución? (S/N): ").strip().lower()
                if confirmacion in ['s', 'si', 'sí', 'y', 'yes']:
                    if secciones is None:
                        print("[*** Error: No se pudieron analizar las secciones del archivo")
                        return
                    self.ejecutarComandosME2(secciones)
                else:
                    print("*** Ejecución cancelada")
                    
            except ValueError:
                print("*** Ingrese un número válido")
                return
            except KeyboardInterrupt:
                print("\n*** Selección cancelada")
                return
                
        except Exception as e:
            print(f"*** Error al ejecutar archivo .me2: {e}")
    
    def analizarArchivoME2(self, nomArchivo):
        try:
            secciones = {}
            seccionActual = None
            with open(nomArchivo, 'r', encoding='utf-8') as archivo:
                for numLinea, linea in enumerate(archivo, 1):
                    linea = linea.strip()
                    
                    if linea.startswith('#') or not linea:
                        continue
                    
                    if linea.startswith('---inicio:'):
                        nombreSeccion = linea[10:] 
                        seccionActual = nombreSeccion
                        if nombreSeccion not in secciones:
                            secciones[nombreSeccion] = []
                        continue
                    
                    if linea.startswith('---fin:'):
                        seccionActual = None
                        continue
                    
                    if seccionActual is not None:
                        secciones[seccionActual].append(linea)
            
            return secciones
            
        except Exception as e:
            print(f"*** Error al analizar archivo {nomArchivo}: {e}")
            return None
    
    def mostrarContenidoME2(self, secciones):
        print("\n*** Contenido del archivo .me2:")
        print("=" * 50)
        
        for nombreSeccion, contenido in secciones.items():
            if contenido:  # Solo mostrar secciones con contenido
                print(f"*** Sección '{nombreSeccion}':")
                for i, item in enumerate(contenido, 1):
                    print(f"   [{i}] {item}")
                print()
    
    def ejecutarComandosME2(self, secciones):
        try:
            if not isinstance(secciones, dict):
                print(f"*** Error: secciones debe ser un diccionario, pero es {type(secciones)}")
                return
            
            seccionInstrumento = None
            for nombreSeccion in secciones.keys():
                if 'instrumento' in nombreSeccion.lower():
                    seccionInstrumento = nombreSeccion
                    break
            
            if not seccionInstrumento and 'instrumentos' in secciones:
                seccionInstrumento = 'instrumentos'
            
            if seccionInstrumento and secciones.get(seccionInstrumento):
                print(f"*** Procesando instrumentos desde sección '{seccionInstrumento}'...")
                for lineaInstrumento in secciones[seccionInstrumento]:
                    if ',' in lineaInstrumento:
                        etiqueta, idn = lineaInstrumento.split(',', 1)
                        etiqueta = etiqueta.strip()
                        idn = idn.strip()
                        
                        instrumentoEncontrado = None
                        for instrumento in self.instrumentos:
                            if idn in instrumento['idn']:
                                instrumentoEncontrado = instrumento
                                break
                        if instrumentoEncontrado:
                            numInstrumento = instrumentoEncontrado['indice']
                            self.instrumentosAsociados[etiqueta] = (numInstrumento, instrumentoEncontrado)
                            print(f"*** Instrumento '{etiqueta}' asociado a {idn}")
                        else:
                            print(f"*** Instrumento con IDN '{idn}' no encontrado") 
            
            seccionComandos = None
            for nombreSeccion in secciones.keys():
                if 'comando' in nombreSeccion.lower():
                    seccionComandos = nombreSeccion
                    break
            
            if seccionComandos and secciones.get(seccionComandos):
                print(f"\n*** Ejecutando comandos desde sección '{seccionComandos}'...")
                print("=" * 50)
                
                for i, comando in enumerate(secciones[seccionComandos], 1):
                    print(f"\n[{i}] Ejecutando: {comando}")
                    print("-" * 30)
                    
                    try:
                        self.procesarStringComando(comando)
                    except Exception as e:
                        print(f"*** Error en comando [{i}]: {e}")
                        continue
                
                print("\n*** Ejecución de archivo .me2 completada")
            else:
                print("*** No se encontró sección de comandos en el archivo .me2")
                
        except Exception as e:
            print(f"*** Error al ejecutar comandos del archivo .me2: {e}")
    
    def _manejarComandoEspera(self, stringComando):
        self.handleComandoEspera(stringComando, "Sistema")

    def _manejarComandoEsperageneral(self, stringComando):
        self.handleComandoEsperaGeneral(stringComando)

    def _manejarComandoCalcular(self, stringComando):
        expresion = stringComando[9:].strip()
        if '>' in expresion:
            parteExpresion, variableSalida = expresion.split('>', 1)
            parteExpresion = parteExpresion.strip()
            variableSalida = variableSalida.strip()
            if variableSalida.startswith('{') and variableSalida.endswith('}'):
                variableSalida = variableSalida[1:-1]
            self.calcularExpresion(parteExpresion, variableSalida)
        else:
            self.calcularExpresion(expresion)

    def _manejarComandoMostrar(self, stringComando):
        texto = stringComando[8:].strip()
        
        if texto.startswith('{') and texto.endswith('}') and ',' not in texto:
            varNom = texto[1:-1]
            self.mostrarVariable(varNom)
        else:
            try:
                textoProcesado = self.reemplazarVariables(texto)
                print(f"*** {textoProcesado}")
            except Exception as e:
                print(f"*** Error procesando texto: {e}")

    def _manejarComandoDestino(self, stringComando):
        nomArchivo = stringComando[8:].strip()
        self.handleComandoDestino(nomArchivo)

    def _manejarComandoAlmacenar(self, stringComando):
        text = stringComando[10:].strip()
        self.handleAlmacenarComando(text)

    def _manejarComandoNormal(self, stringComando):
        if ',' not in stringComando:
            print("*** Formato inválido. Use: 'etiqueta,comando' o '@instruN,comando'")
            return
        
        etiqueta, comando = stringComando.split(',', 1)
        etiqueta = etiqueta.strip()
        comando = comando.strip()
        
        if etiqueta.startswith('@instru'):
            try:
                numInstrumento = int(etiqueta[7:])
                for inst in self.instrumentos:
                    if inst['indice'] == numInstrumento:
                        self.instrumentosAsociados[etiqueta] = (numInstrumento, inst)
            except ValueError:
                pass

        if etiqueta not in self.instrumentosAsociados:
            print(f"*** Etiqueta '{etiqueta}' no está asociada a ningún instrumento")
            return
        
        infoInstrumento = self.instrumentosAsociados[etiqueta]
        if isinstance(infoInstrumento, tuple):
            if len(infoInstrumento) == 2:
                primero, segundo = infoInstrumento
                if isinstance(segundo, dict):
                    direccion = segundo['direccion']
                    idn = segundo['idn']
                elif isinstance(primero, str) and isinstance(segundo, str):
                    direccion = primero
                    idn = segundo
                else:
                    try:
                        numInstrumento = int(primero)
                        if 1 <= numInstrumento <= len(self.instrumentos):
                            instrumento = self.instrumentos[numInstrumento - 1]
                            direccion = instrumento['direccion']
                            idn = instrumento['idn']
                        else:
                            print(f"*** Error: número de instrumento inválido para '{etiqueta}'")
                            return
                    except (ValueError, TypeError):
                        print(f"*** Error: formato de número de instrumento inválido para '{etiqueta}'")
                        return
            else:
                print(f"*** Error: formato de información de instrumento inválido para '{etiqueta}'")
                return
        else:
            print(f"*** Error: información de instrumento inválida para '{etiqueta}'")
            return
        
        comando = self.sustituirEtiquetaComando(f"{etiqueta},{comando}")
        if ',' in comando:
            etiqueta, comando = comando.split(',', 1)
            etiqueta = etiqueta.strip()
            comando = comando.strip()
        
        comando, variableSalida = self.procesaSintaxisVariables(comando)
        
        comando, mapeoParam = self.procesaParamComandos(comando)
        
        comandoAEnviar = self.sustituyeParametros(comando, mapeoParam)
        
        try:
            instrument_resource = self.rm.open_resource(direccion)
            
            if comandoAEnviar.endswith('?'):
                try:
                    response = instrument_resource.query(comandoAEnviar)
                    print(f"*** Respuesta: {response}")
                    
                    if variableSalida:
                        respuestaLimpia = response.strip().replace('\n', '').replace('\r', '')
                        self.variables[variableSalida] = respuestaLimpia
                        print(f"*** Respuesta guardada en variable '{variableSalida}'")
                except Exception as e:
                    print(f"*** Error en consulta: {e}")
                    return
            else:
                try:
                    instrument_resource.write(comandoAEnviar)
                    print("*** Comando enviado correctamente")
                except Exception as e:
                    print(f"*** Error al enviar comando: {e}")
                    return
            
            instrument_resource.close()
            
            tiempoEspera = 0
            if etiqueta in self.esperaInstrumento:
                tiempoEspera = self.esperaInstrumento[etiqueta]
            elif self.tiempoEsperaGeneral > 0:
                tiempoEspera = self.tiempoEsperaGeneral
            
            if tiempoEspera > 0:
                print(f"*** Espera específica para '{etiqueta}': {tiempoEspera}ms...")
                time.sleep(tiempoEspera / 1000.0)
                print("*** Espera específica completada")
            
        except Exception as e:
            print(f"*** Error de comunicación: {e}")

    def procesarStringComando(self, stringComando):
        try:
            self._procesarComandoInterno(stringComando)
        except Exception as e:
            print(f"*** Error al procesar comando: {e}")
    
    def _procesarComandoInterno(self, stringComando):
        try:
            comandosEspeciales = {
                'espera': self._manejarComandoEspera,
                'esperar': self._manejarComandoEspera,
                'esperageneral': self._manejarComandoEsperageneral,
                'calcular': self._manejarComandoCalcular,
                'mostrar': self._manejarComandoMostrar,
                'destino': self._manejarComandoDestino,
                'almacenar': self._manejarComandoAlmacenar,
            }
            
            stringComandoLower = stringComando.lower()
            
            for cmdNombre, manejador in comandosEspeciales.items():
                if stringComandoLower.startswith(f"{cmdNombre}(") and stringComandoLower.endswith(")"):
                    manejador(stringComando)
                    return
            
            for cmdNombre, manejador in comandosEspeciales.items():
                if stringComandoLower.startswith(f"{cmdNombre},"):
                    manejador(stringComando)
                    return
            
            self._manejarComandoNormal(stringComando)
        except Exception as e:
            print(f"*** Error al procesar comando interno: {e}")
    
    def handleComandoEspera(self, comando, etiqueta):
        try:
            stringTiempoEspera = comando[7:-1]
            tiempoEsperaMS = int(stringTiempoEspera)
            
            if tiempoEsperaMS < 0:
                print("*** El tiempo de espera no puede ser negativo")
                return False
            
            if etiqueta in self.instrumentosAsociados:
                self.instrument_wait_times[etiqueta] = tiempoEsperaMS
                nomInstrumento = self.instrumentosAsociados[etiqueta][1]['idn']
                print(f"*** Tiempo de espera configurado para '{etiqueta}': {tiempoEsperaMS}ms")
                print(f"--- El instrumento {nomInstrumento} esperará {tiempoEsperaMS}ms después de cada comando")
                mensajeRespuesta = f"Espera configurada para {etiqueta}: {tiempoEsperaMS}ms"
            elif etiqueta == "Sistema":
                time.sleep(tiempoEsperaMS / 1000.0)
                mensajeRespuesta = f"Espera de {tiempoEsperaMS}ms completada"
            else:
                print(f"*** No se encontró el instrumento '{etiqueta}'")
                mensajeRespuesta = f"Error: Instrumento '{etiqueta}' no encontrado"
                return False
            
            if etiqueta == "Sistema":
                nomInstrumento = "Sistema"
                direccionInstrumento = "N/A"
            else:
                infoInstrumento = self.instrumentosAsociados.get(etiqueta, (None, {}))
                datosInstrumento = infoInstrumento[1] if len(infoInstrumento) > 1 else {}
                nomInstrumento = datosInstrumento.get('idn', "Sistema")
                direccionInstrumento = datosInstrumento.get('direccion', "N/A")
            
            registroComando = {
                'timestamp': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                'instrumento': nomInstrumento,
                'direccion': direccionInstrumento,
                'etiqueta': etiqueta,
                'comando': comando,
                'comandoProcesado': comando,
                'comandoEnviado': comando,
                'parameters': {},
                'response': mensajeRespuesta,
                'tiempoTranscurrido': f"{tiempoEsperaMS/1000:.2f}s",
                'success': True
            }
            
            self.historialComandos.append(registroComando)
            
            if self.modoContinuo:
                self.comandosContinuos.append(registroComando)
            return True
            
        except ValueError:
            print("*** Tiempo de espera inválido. Use: espera(tiempo_en_milisegundos)")
            return False
        except Exception as e:
            print(f"*** Error en comando espera: {e}")
            return False

    def handleComandoEsperaGeneral(self, comando):
        try:
            stringTiempoEspera = comando[14:-1]
            tiempoEsperaMS = int(stringTiempoEspera)
            
            if tiempoEsperaMS < 0:
                print("*** El tiempo de espera no puede ser negativo")
                return False
            
            self.general_wait_time = tiempoEsperaMS
            print(f"*** Tiempo de espera general configurado a {tiempoEsperaMS} milisegundos")
            print("--- Este tiempo se aplicará después de cada comando (excepto 'espera')")
            
            registroComando = {
                'timestamp': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                'instrumento': "Sistema",
                'direccion': "N/A",
                'etiqueta': "Sistema",
                'comando': comando,
                'comandoProcesado': comando,
                'comandoEnviado': comando,
                'parameters': {},
                'response': f"Espera general configurada a {tiempoEsperaMS}ms",
                'tiempoTranscurrido': "0.00s",
                'success': True
            }
            
            self.historialComandos.append(registroComando)
            
            if self.modoContinuo:
                self.comandosContinuos.append(registroComando)
            
            return True
            
        except ValueError:
            print("*** Tiempo de espera inválido. Use: esperageneral(tiempo_en_milisegundos)")
            return False
        except Exception as e:
            print(f"*** Error en comando esperageneral: {e}")
            return False
    
    def handleComandoDestino(self, nomArchivo):
        try:
            now = datetime.now()
            timestamp = now.strftime("%Y-%m-%d_%H-%M-%S")
            
            nomArchivoCSV = f"{nomArchivo}_{timestamp}.csv"
            
            with open(nomArchivoCSV, 'w', encoding='utf-8') as f:
                pass
            
            self.archivoDestino = nomArchivoCSV
            
            print(f"*** Archivo de destino creado: {nomArchivoCSV}")
            print(f"--- Use 'almacenar,texto' para agregar datos al archivo")
            
            return True
            
        except Exception as e:
            print(f"*** Error al crear archivo de destino: {e}")
            return False
    
    def handleAlmacenarComando(self, text):
        try:
            if not self.archivoDestino:
                print("*** No hay archivo de destino definido. Use 'destino,NOMBRE_DEL_ARCHIVO' primero")
                return False
            
            textoProcesado = self.reemplazarVariables(text)
            
            with open(self.archivoDestino, 'a', encoding='utf-8') as f:
                f.write(textoProcesado + '\n')
            
            print(f"*** Datos almacenados en {self.archivoDestino}: {textoProcesado}")
            
            return True
            
        except Exception as e:
            print(f"*** Error al almacenar datos: {e}")
            return False
    
    def procesaParamComandos(self, comando):
        patronParametros = r'\(([^)]+)\)'
        matches = re.findall(patronParametros, comando)
        
        if not matches:
            return comando, {}
        
        mapeoParam = {}
        comandoProcesado = comando
        
        for i, param in enumerate(matches, 1):
            claveParametro = f"@par{i}"
            mapeoParam[claveParametro] = param
            comandoProcesado = comandoProcesado.replace(f"({param})", claveParametro, 1)
        
        return comandoProcesado, mapeoParam
    
    def sustituyeParametros(self, comando, mapeoParam):
        comandoSustituido = comando
        for claveParametro, valorParametro in mapeoParam.items():
            comandoSustituido = comandoSustituido.replace(claveParametro, valorParametro)
        return comandoSustituido
    
    def sustituirEtiquetaComando(self, entradaComando):
        if ',' not in entradaComando:
            return entradaComando
        
        etiqueta, comando = entradaComando.split(',', 1)
        etiqueta = etiqueta.strip()
        comando = comando.strip()
        
        patronParentesis = r'\[([^\]]+)\]'
        matchesParentesis = re.findall(patronParentesis, comando)
        matches = [f"[{match}]" for match in matchesParentesis]
        
        if not matches:
            patronEtiqueta = r'^(\w+)\(([^)]+)\)'
            matchEtiqueta = re.match(patronEtiqueta, comando)
            if matchEtiqueta:
                nomEtiqueta = matchEtiqueta.group(1)
                etiquetaParametro = matchEtiqueta.group(2)
                matches = [f"{nomEtiqueta}({etiquetaParametro})"]
        
        if matches:
            instrumento = None
            if etiqueta in self.instrumentosAsociados:
                infoInstrumento = self.instrumentosAsociados[etiqueta]
                if isinstance(infoInstrumento, tuple) and len(infoInstrumento) == 2:
                    primero, segundo = infoInstrumento
                    if isinstance(segundo, dict):
                        instrumento = segundo
                    elif isinstance(primero, str) and isinstance(segundo, str):
                        for inst in self.instrumentos:
                            if segundo in inst['idn']:
                                instrumento = inst
                                break
                        if not instrumento:
                            print(f"*** Instrumento con IDN '{segundo}' no encontrado")
                            return entradaComando
                    else:
                        try:
                            numInstrumento = int(primero)
                            if 1 <= numInstrumento <= len(self.instrumentos):
                                instrumento = self.instrumentos[numInstrumento - 1]
                            else:
                                print(f"*** Número de instrumento inválido: {numInstrumento}")
                                return entradaComando
                        except (ValueError, TypeError):
                            print(f"*** Formato de número de instrumento inválido: {primero}")
                            return entradaComando
                else:
                    print(f"*** Formato de información de instrumento inválido para '{etiqueta}'")
                    return entradaComando
            elif etiqueta.startswith('@instru'):
                try:
                    numInstrumento = int(etiqueta[7:])
                    for inst in self.instrumentos:
                        if inst['indice'] == numInstrumento:
                            instrumento = inst
                            break
                except ValueError:
                    pass
            
            if instrumento and instrumento['idn'] != "IDN no disponible":
                nomArchivoCMDO = self.buscarInstrumentoCMDO(instrumento['idn'])
                if nomArchivoCMDO and os.path.exists(nomArchivoCMDO):
                    comandosCMDO, _ = self.cargarComandosCMDO(nomArchivoCMDO)
                    
                    comandoSustituido = comando
                    for tag in matches:
                        if tag.startswith('[') and tag.endswith(']'):
                            nomEtiqueta = tag[1:-1]
                            etiquetaConParentesis = True
                        else:
                            nomEtiqueta = tag.split('(')[0]
                            etiquetaConParentesis = False
                        
                        if nomEtiqueta in comandosCMDO:
                            comandoBase = comandosCMDO[nomEtiqueta]
                            
                            if etiquetaConParentesis:
                                patronParametros = r'\(([^)]+)\)'
                                coincidenciaParametro = re.findall(patronParametros, comando)
                                
                                if coincidenciaParametro and '@par' in comandoBase:
                                    todosValoresParametros = []
                                    for grupoParametros in coincidenciaParametro:
                                        if ',' in grupoParametros:
                                            valoresParametros = [p.strip() for p in grupoParametros.split(',')]
                                            todosValoresParametros.extend(valoresParametros)
                                        else:
                                            todosValoresParametros.append(grupoParametros.strip())
                                    
                                    comandoTemporal = comandoBase
                                    for i, valorParametro in enumerate(todosValoresParametros, 1):
                                        claveParametro = f"@par{i}"
                                        comandoTemporal = comandoTemporal.replace(claveParametro, valorParametro, 1)
                                    
                                    etiquetaConParametros = f"[{nomEtiqueta}]" + "".join([f"({p})" for p in coincidenciaParametro])
                                    comandoSustituido = comandoSustituido.replace(etiquetaConParametros, comandoTemporal)
                                    
                                    print(f"*** Sustituyendo: [{nomEtiqueta}] -> {comandoBase}")
                                    print(f"   Parámetros: {todosValoresParametros}")
                                    print(f"   Comando final: {comandoTemporal}")
                                else:
                                    comandoSustituido = comandoSustituido.replace(f"[{nomEtiqueta}]", comandoBase)
                                    print(f"*** Sustituyendo: [{nomEtiqueta}] -> {comandoBase}")
                            else:
                                patronParametros = r'\(([^)]+)\)'
                                matchParametro = re.search(patronParametros, tag)
                                
                                if matchParametro and '@par' in comandoBase:
                                    stringParametroing = matchParametro.group(1)
                                    valoresParametros = [p.strip() for p in stringParametroing.split(',')]
                                    
                                    comandoTemporal = comandoBase
                                    for i, valorParametro in enumerate(valoresParametros, 1):
                                        claveParametro = f"@par{i}"
                                        comandoTemporal = comandoTemporal.replace(claveParametro, valorParametro, 1)
                                    
                                    comandoSustituido = comandoSustituido.replace(tag, comandoTemporal)
                                    
                                    print(f"*** Sustituyendo: {tag} -> {comandoBase}")
                                    print(f"   Parámetros: {valoresParametros}")
                                    print(f"   Comando final: {comandoTemporal}")
                                else:
                                    comandoSustituido = comandoSustituido.replace(tag, comandoBase)
                                    print(f"*** Sustituyendo: {tag} -> {comandoBase}")
                        else:
                            print(f"*** Etiqueta '{nomEtiqueta}' no encontrada en archivo .cmdo")
                            return entradaComando
                    
                    print(f"    Comando original: {comando}")
                    print(f"    Comando sustituido: {comandoSustituido}")
                    return f"{etiqueta},{comandoSustituido}"
                else:
                    print(f"*** No se encontró archivo .cmdo para {instrumento['idn']}")
                    return entradaComando
            else:
                print(f"*** No se encontró instrumento '{etiqueta}' o IDN no disponible")
                return entradaComando
        
        return entradaComando
    
    def chequeoEstadoInstrumento(self, instrument_resource):
        try:
            respuestaBusy = instrument_resource.query("BUSY?")
            if respuestaBusy.strip() != "0":
                return False, f"Instrumento ocupado: BUSY={respuestaBusy.strip()}"
            
            respuestaOPC = instrument_resource.query("*OPC?")
            if respuestaOPC.strip() != "1":
                return False, f"Operación no completada: OPC={respuestaOPC.strip()}"
            
            return True, "OK"
        except Exception as e:
            return False, f"Error verificando estado: {e}"
    
    def comenzarModoContinuo(self):
        if not self.instrumentos and not self.instrumentosAsociados:
            print("No hay instrumentos disponibles. Ejecutando escaneo...")
            if not self.buscarInstrumentos():
                return
        
        self.modoContinuo = True
        self.comandosContinuos = []
        print("\n*** Modo continuo activado. Escriba 'atras' para salir.")
        
        while self.modoContinuo:
            try:
                entradaComando = input("\nSCPI(com)> ").strip()
                
                resultado = self._procesarComandoContinuo(entradaComando)
                
                if resultado == "salir":
                    self.modoContinuo = False
                    print("*** Modo continuo desactivado")
                    break
                elif resultado == "error":
                    print("*** Comando no reconocido")
                    
            except KeyboardInterrupt:
                print("\n*** Modo continuo interrumpido")
                self.modoContinuo = False
                break
            except Exception as e:
                print(f"*** Error en modo continuo: {e}")
    
    def _crearDiccionarioComandosContinuo(self):
        return {
            'atras': self._handleAtrasContinuo,
            'espera': self._handleEsperaContinuo,
            'esperageneral': self._handleEsperaGeneralContinuo,
            'mostrar': self._handleMostrarContinuo,
            'calcular': self._handleCalcularContinuo,
            'destino': self._handleDestinoContinuo,
            'almacenar': self._handleAlmacenarContinuo,
            'mostrar,': self._handleMostrarVariableContinuo,
            'calcular,': self._handleCalcularContinuo,
            'destino,': self._handleDestinoContinuo,
            'almacenar,': self._handleAlmacenarContinuo,
        }
    
    def _procesarComandoContinuo(self, entradaComando):
        if not entradaComando:
            return "continuar"
        
        comandosContinuo = self._crearDiccionarioComandosContinuo()
        comandoMinusc = entradaComando.lower()
        
        if comandoMinusc in comandosContinuo:
            return comandosContinuo[comandoMinusc](entradaComando)
        
        for prefijo, funcion in comandosContinuo.items():
            if prefijo.endswith(',') and comandoMinusc.startswith(prefijo):
                return funcion(entradaComando)
        
        return self._procesarComandoInstrumentoContinuo(entradaComando)
    
    def _procesarComandoInstrumentoContinuo(self, entradaComando):
        self.procesarStringComando(entradaComando)
        return "continuar"
    
    def _handleAtrasContinuo(self, comando):
        return "salir"
    
    def _handleEsperaContinuo(self, comando):
        self.handleComandoEspera(comando, "Sistema")
        return "continuar"
    
    def _handleEsperaGeneralContinuo(self, comando):
        self.handleComandoEsperaGeneral(comando)
        return "continuar"
    
    def _handleMostrarContinuo(self, comando):
        self._manejarComandoMostrar(comando)
        return "continuar"
    
    def _handleCalcularContinuo(self, comando):
        self._manejarComandoCalcular(comando)
        return "continuar"
    
    def _handleDestinoContinuo(self, comando):
        self._manejarComandoDestino(comando)
        return "continuar"
    
    def _handleAlmacenarContinuo(self, comando):
        self._manejarComandoAlmacenar(comando)
        return "continuar"
    
    def _handleMostrarVariableContinuo(self, comando):
        self._manejarComandoMostrar(comando)
        return "continuar"
    
    def etiquetarComando(self):
        self.etiquetarComandosPorInstrumento()
    
    def setearTimeout(self):
        try:
            ingresoNuevoTimeout = self.entradaControlada(f"*** Ingrese nuevo timeout en segundos (actual: {self.timeout}s): ")
            if ingresoNuevoTimeout is None:
                return
            nuevoTimeout = float(ingresoNuevoTimeout)
            if nuevoTimeout > 0:
                self.timeout = nuevoTimeout
                print(f"*** Timeout cambiado a {self.timeout} segundos")
            else:
                print("*** Timeout debe ser mayor a 0")
        except ValueError:
            print("*** Valor inválido")
    
    def _handleSalir(self, comando):
        print("Adiós!")
        return "salir"
    
    def _handleLista(self, comando):
        self.mostrarInstrumentos(mostrarDireccion=True)
        return "continuar"
    
    def _handleAsociar(self, comando):
        self.asociarInstrumento()
        return "continuar"
    
    def _handleComandos(self, comando):
        self.comenzarModoContinuo()
        return "continuar"
    
    def _handleActualizar(self, comando):
        self.actualizarInstrumentos()
        return "continuar"
    
    def _handleEtiquetar(self, comando):
        self.etiquetarComandosPorInstrumento()
        return "continuar"
    
    def _handleMostrar(self, comando):
        self.mostrarComandosPorInstrumento()
        return "continuar"
    
    def _handleEspera(self, comando):
        self.setearTimeout()
        return "continuar"
    
    def _handleEsperaGeneral(self, comando):
        if comando.lower() == "esperageneral":
            print("*** Comando 'esperageneral' requiere parámetros. Use: esperageneral(tiempo(ms))")
        elif comando.lower().startswith("esperageneral(") and comando.lower().endswith(")"):
            self.handleComandoEsperaGeneral(comando)
        return "continuar"
    
    def _handleMostrarVariable(self, comando):
        varNom = comando[8:].strip()
        if varNom.startswith('{') and varNom.endswith('}'):
            varNom = varNom[1:-1]
        self.mostrarVariable(varNom)
        return "continuar"
    
    def _handleCalcular(self, comando):
        expresion = comando[9:].strip()
        if '>' in expresion:
            parteExpresion, variableSalida = expresion.split('>', 1)
            parteExpresion = parteExpresion.strip()
            variableSalida = variableSalida.strip()
            if variableSalida.startswith('{') and variableSalida.endswith('}'):
                variableSalida = variableSalida[1:-1]
            self.calcularExpresion(parteExpresion, variableSalida)
        else:
            self.calcularExpresion(expresion)
        return "continuar"
    
    def _handleMedicion(self, comando):
        self.ejecutarArchivoME2()
        return "continuar"
    
    def _handleDesconocido(self, comando):
        print(f"*** Comando desconocido: '{comando}'")
        return "error"
    
    def run(self):
        print(f"*** Aplicación SCPI Tester v{self.version}")
        print("=" * 50)
        print("Escriba 'salir' para cerrar la aplicación")
        
        print("\n*** Escaneando instrumentos disponibles...")
        self.buscarInstrumentos()
        
        erroresConsecutivos = 0
        maxErrores = 5
        
        while True:
            try:
                comando = input("\nSCPI> ").strip()
                
                resultado = self._processComandoMain(comando)
                
                if resultado == "salir":
                    break
                elif resultado == "error":
                    erroresConsecutivos += 1
                    if erroresConsecutivos >= maxErrores:
                        print(f"\n*** Demasiados errores consecutivos ({maxErrores}). Cerrando aplicación.")
                        break
                else:
                    erroresConsecutivos = 0
                    
            except KeyboardInterrupt:
                print("\n*** Aplicación interrumpida por el usuario")
                break
            except EOFError:
                print("\n*** Fin de entrada detectado")
                break
            except Exception as e:
                print(f"\n*** Error inesperado: {e}")
                erroresConsecutivos += 1
                if erroresConsecutivos >= maxErrores:
                    print(f"\n*** Demasiados errores consecutivos ({maxErrores}). Cerrando aplicación.")
                    break
    
    def _crearDiccionarioComandos(self):
        return {
            'salir': self._handleSalir,
            'lista': self._handleLista,
            'asociar': self._handleAsociar,
            'comandos': self._handleComandos,
            'actualizar': self._handleActualizar,
            'etiquetar': self._handleEtiquetar,
            'mostrar': self._handleMostrar,
            'espera': self._handleEspera,
            'esperageneral': self._handleEsperaGeneral,
            'medicion': self._handleMedicion,
            'mostrar,': self._handleMostrarVariable,
            'calcular,': self._handleCalcular,
        }
    
    def _processComandoMain(self, comando):
        diccionarioComandos = self._crearDiccionarioComandos()
        
        comandoMinusc = comando.lower()
        if comandoMinusc in diccionarioComandos:
            return diccionarioComandos[comandoMinusc](comando)
        
        for prefijo, funcion in diccionarioComandos.items():
            if prefijo.endswith(',') and comandoMinusc.startswith(prefijo):
                return funcion(comando)
        
        return self._handleDesconocido(comando)

def main():
    try:
        app = SCPITester()
        app.run()
    except Exception as e:
        print(f"*** Error fatal: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
