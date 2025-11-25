#!/usr/bin/env python3

# Medidas Electrónicas II
#
# Grupo 5
# - Sebastián Faciano
# - Brian Ferreyra
# - José María Basgall
# - Alejandro Civitillo
#
# Trabajo práctico de automatización de mediciones y visualización de resultados.
# Realizado y probado para caracterizar el hfe de un transistor.

from flask import Flask, render_template, request, jsonify
import pandas as pd
import plotly.graph_objs as go
import plotly.utils
import json
import os
import glob

class verCSVetr:
        
    def __init__(self):
        self.archivoActual = None
        self.datos = None
        self.columnas = []
        
    def verArchivosCSV(self):
        archivosCSV = []
        for archivo in os.listdir('.'):
            if archivo.lower().endswith('.csv'):
                try:
                    info = os.stat(archivo)
                    archivosCSV.append({
                        'name': archivo,
                        'size': info.st_size,
                        'modified': pd.Timestamp(info.st_mtime, unit='s').strftime('%Y-%m-%d %H:%M:%S')
                    })
                except OSError:
                    continue
        return sorted(archivosCSV, key=lambda x: x['name'].lower())
    
    def cargarCSV(self, nombreArchivo):
        try:
            if not os.path.exists(nombreArchivo):
                return False, f"Archivo {nombreArchivo} no encontrado"
            
            self.datos = pd.read_csv(nombreArchivo)
            self.columnas = list(self.datos.columns)
            self.archivoActual = nombreArchivo
            
            return True, f"Archivo cargado: {len(self.datos)} filas, {len(self.columnas)} columnas"
            
        except Exception as e:
            return False, f"Error al cargar archivo: {str(e)}"
    
    def crearGrafico(self, columnaX, columnasY, escalaX='linear', escalaY='linear'):
        try:
            if self.datos is None or self.datos.empty:
                return False, "No hay datos cargados"
            
            if columnaX not in self.columnas:
                return False, f"Columna X '{columnaX}' no encontrada"
            
            for columnaY in columnasY:
                if columnaY not in self.columnas:
                    return False, f"Columna Y '{columnaY}' no encontrada"
            
            trazas = []
            colores = ['#FF6384', '#36A2EB', '#FFCE56', '#4BC0C0', '#9966FF']
            
            for i, columnaY in enumerate(columnasY):
                datosX = pd.to_numeric(self.datos[columnaX], errors='coerce')
                datosY = pd.to_numeric(self.datos[columnaY], errors='coerce')
                
                mascaraValida = ~(datosX.isna() | datosY.isna())
                xValido = datosX[mascaraValida]
                yValido = datosY[mascaraValida]
                
                if len(xValido) == 0:
                    continue
                
                listaX = xValido.tolist()
                listaY = yValido.tolist()
                
                traza = go.Scatter(
                    x=listaX,
                    y=listaY,
                    mode='lines+markers',
                    name=columnaY,
                    line=dict(
                        shape='spline',
                        smoothing=1.3,
                        color=colores[i % len(colores)]
                    ),
                    marker=dict(
                        size=4,
                        color=colores[i % len(colores)]
                    )
                )
                trazas.append(traza)
            
            if not trazas:
                return False, "No se encontraron datos válidos para graficar"
            
            layout = go.Layout(
                title=f'Gráfico: {self.archivoActual}',
                xaxis=dict(
                    title=columnaX,
                    type=escalaX,
                    showgrid=True,
                    zeroline=True,
                    showline=True
                ),
                yaxis=dict(
                    title=', '.join(columnasY) if len(columnasY) > 1 else columnasY[0],
                    type=escalaY,
                    showgrid=True,
                    zeroline=True,
                    showline=True
                ),
                hovermode='closest',
                showlegend=True if len(columnasY) > 1 else False,
                margin=dict(l=50, r=50, t=50, b=50)
            )
            
            figura = go.Figure(data=trazas, layout=layout)
            
            graficoJSON = json.dumps(figura, cls=plotly.utils.PlotlyJSONEncoder)
            
            return True, graficoJSON
            
        except Exception as e:
            return False, f"Error al crear gráfico: {str(e)}"

app = Flask(__name__)
visualizer = verCSVetr()

@app.route('/')
def index():
    archivosCSV = visualizer.verArchivosCSV()
    return render_template('index.html', archivosCSV=archivosCSV)

@app.route('/cargar_csv', methods=['POST'])
def cargarCSV():
    nombreArchivo = request.json.get('filename')
    archivosCSV = visualizer.verArchivosCSV()
    
    if nombreArchivo:
        exito, mensaje = visualizer.cargarCSV(nombreArchivo)
        
        return jsonify({
            'exito': exito,
            'mensaje': mensaje,
            'columnas': visualizer.columnas,
            'archivosCSV': archivosCSV
        })
    else:
        return jsonify({
            'exito': True,
            'mensaje': 'Lista de archivos obtenida',
            'archivosCSV': archivosCSV
        })

@app.route('/crear_grafico', methods=['POST'])
def endpointCrearGrafico():
    datos = request.json
    columnaX = datos.get('x_column')
    columnasY = datos.get('y_columns', [])
    escalaX = datos.get('x_scale', 'linear')
    escalaY = datos.get('y_scale', 'linear')
    
    exito, resultado = visualizer.crearGrafico(columnaX, columnasY, escalaX, escalaY)
    
    if exito:
        return jsonify({
            'exito': True,
            'mensaje': 'Gráfico creado exitosamente',
            'grafico': resultado
        })
    else:
        return jsonify({'exito': False, 'mensaje': resultado})

if __name__ == '__main__':
    
    print("ahoraCSV - Visualizador CSV")
    
    app.run(host='0.0.0.0', port=5000, debug=False)

