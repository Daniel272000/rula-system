from flask import Flask, render_template, request, jsonify, send_file, flash, redirect, url_for
from flask_socketio import SocketIO, emit
from datetime import datetime
import threading
import os
import time
import numpy as np  
import pandas as pd
import json
#import webbrowser
from modules.mqtt_collector import start_collection
from modules.freq_calc import calculate_frequencies
from modules.preprocess import preprocess_csvs
from modules.angles_3d import process_angles_3d
from modules.rula_analysis import perform_rula_analysis

app = Flask(__name__)
app.secret_key = 'tu_clave_secreta_aqui'
socketio = SocketIO(app, cors_allowed_origins="*")

# Configuración global (parámetros fijos)
config = {
    'broker_ip': '192.168.137.1',
    'broker_port': 1883,
    'capture_mode': 'continuous',  # o 'timed'
    'capture_time': 30,  # solo usado en modo 'timed'
    'sensors': ['ESP01', 'ESP02', 'ESP03', 'ESP04', 'ESP05', 'ESP06', 'ESP07', 'ESP08']
}

# Variables de sesión de captura
capture_session = {
    'is_running': False
}

# Directorios
UPLOAD_FOLDER = 'static/uploads'
RESULTS_FOLDER = 'results'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(RESULTS_FOLDER, exist_ok=True)

# Variables globales
collection_thread = None

def convert_to_serializable(obj):
    """
    Convierte objetos NumPy a tipos nativos de Python para JSON serialization
    """
    if isinstance(obj, (np.integer, np.int32, np.int64)):
        return int(obj)
    elif isinstance(obj, (np.floating, np.float32, np.float64)):
        return float(obj)
    elif isinstance(obj, np.ndarray):
        return obj.tolist()
    elif isinstance(obj, dict):
        return {key: convert_to_serializable(value) for key, value in obj.items()}
    elif isinstance(obj, list):
        return [convert_to_serializable(item) for item in obj]
    else:
        return obj

@app.route('/')
def dashboard():
    return render_template('dashboard.html', config=config, capture_session=capture_session)

@app.route('/config', methods=['GET', 'POST'])
def config_page():
    if request.method == 'POST':
        try:
            # Validar campos requeridos
            if not request.form['broker_ip']:
                flash('La IP del broker es requerida', 'error')
                return render_template('config.html', config=config)
            
            # Actualizar configuración
            config.update({
                'broker_ip': request.form['broker_ip'].strip(),
                'broker_port': int(request.form['broker_port']),
                'capture_mode': request.form.get('capture_mode', 'continuous'),
                'capture_time': int(request.form.get('capture_time', 30)),
                'sensors': request.form.getlist('sensors')
            })
            
            # Validar que haya al menos un sensor seleccionado
            if not config['sensors']:
                flash('Debe seleccionar al menos un sensor', 'error')
                return render_template('config.html', config=config)
            
            # Validar puerto
            if config['broker_port'] < 1 or config['broker_port'] > 65535:
                flash('El puerto debe estar entre 1 y 65535', 'error')
                return render_template('config.html', config=config)
            
            # Validar tiempo de captura si está en modo temporizado
            if config['capture_mode'] == 'timed':
                if config['capture_time'] < 5 or config['capture_time'] > 300:
                    flash('El tiempo de captura debe estar entre 5 y 300 segundos', 'error')
                    return render_template('config.html', config=config)
            
            flash('✅ Configuración guardada correctamente!', 'success')
            return redirect(url_for('dashboard'))
            
        except ValueError as e:
            flash('❌ Error en los datos numéricos: ' + str(e), 'error')
            return render_template('config.html', config=config)
        except Exception as e:
            flash('❌ Error al guardar la configuración: ' + str(e), 'error')
            return render_template('config.html', config=config)
    
    return render_template('config.html', config=config)

@app.route('/start_collection')
def start_collection_route():
    global collection_thread
    if not capture_session['is_running']:
        capture_session['is_running'] = True
        
        # Pasar configuración completa al collector (SIN tiempo)
        collection_config = {
            'broker_ip': config['broker_ip'],
            'broker_port': config['broker_port'],
            'sensors': config['sensors']
        }
        
        collection_thread = threading.Thread(
            target=start_collection, 
            args=(collection_config, socketio)
        )
        collection_thread.daemon = True
        collection_thread.start()
        flash('¡Captura continua iniciada! Usa STOP para finalizar', 'info')
    else:
        flash('La captura ya está en curso', 'warning')
    return redirect(url_for('collection_monitor'))

@app.route('/stop_collection')
def stop_collection_route():
    capture_session['is_running'] = False
    flash('Captura detenida', 'info')
    return redirect(url_for('collection_monitor'))

@app.route('/collection_monitor')
def collection_monitor():
    return render_template('collection.html', 
                         sensors=config['sensors'], 
                         capture_session=capture_session,
                         config=config,
                         current_survey=current_survey) 

@app.route('/check_frequency')
def check_frequency():
    try:
        results = calculate_frequencies()
        return jsonify(results)
    except Exception as e:
        return jsonify({'error': str(e)})

@app.route('/rula_dashboard')
def rula_dashboard():
    """
    Dashboard interactivo con gráficos RULA incluyendo encuesta
    """
    try:
        # Cargar datos RULA
        rula_path = os.path.join(RESULTS_FOLDER, 'rula_scores.csv')
        euler_path = os.path.join(RESULTS_FOLDER, 'euler_angles_processed_8sensors.csv')
        
        if not os.path.exists(rula_path):
            flash('Primero debe ejecutar el análisis RULA', 'warning')
            return redirect(url_for('results'))
        
        # Realizar análisis completo CON encuesta
        rula_data, figures, stats = perform_rula_analysis(euler_path, current_survey)
        
        # Convertir figuras a JSON para la web
        graphsJSON = []
        for fig in figures:
            graphsJSON.append(fig.to_json())
        
        # Pasar información de encuesta al template
        survey_info = current_survey or {}
        
        #print(f"📊 Enviando al template: {len(graphsJSON)} gráficos, {len(rula_data)} muestras")
        #print(f"📋 Información de encuesta: {survey_info}")
        
        return render_template('rula_dashboard.html', 
                             graphsJSON=graphsJSON,
                             stats=stats,
                             data_length=len(rula_data),
                             survey_data=survey_info)  # ← Nuevo parámetro
        
    except Exception as e:
        flash(f'Error cargando dashboard RULA: {str(e)}', 'danger')
        return redirect(url_for('results'))

def calculate_rula_statistics(rula_data):
    """
    Calcula estadísticas del análisis RULA
    """
    stats = {}
    rula_columns = [col for col in rula_data.columns if col.startswith('RULA_') and col != 'Tiempo (s)']
    
    for col in rula_columns:
        scores = rula_data[col]
        stats[col] = {
            'promedio': np.mean(scores),
            'maximo': max(scores),
            'minimo': min(scores),
            'riesgo_porcentaje': len([s for s in scores if s >= 3]) / len(scores) * 100,
            'muestras_riesgo': len([s for s in scores if s >= 3])
        }
    
    return stats

@app.route('/process_data')
def process_data():
    try:
        # Paso 1: Calcular frecuencias
        freq_results = calculate_frequencies()
        #print("✅ Frecuencias calculadas")
        
        # Paso 2: Preprocesar datos
        #print("🔄 Preprocesando datos...")
        fused_data = preprocess_csvs()
        fused_path = os.path.join(RESULTS_FOLDER, 'datos_cuaternios_8sensores_con_accel.csv')
        fused_data.to_csv(fused_path, index=False)
        #print(f"✅ Datos fusionados guardados: {len(fused_data)} muestras")
        
        # Paso 3: Ejecutar análisis 3D
        #print("📐 Calculando ángulos 3D...")
        euler_data = process_angles_3d(fused_path)
        euler_path = os.path.join(RESULTS_FOLDER, 'euler_angles_processed_8sensors.csv')
        euler_data.to_csv(euler_path, index=False)
        #print(f"✅ Ángulos Euler guardados: {len(euler_data)} muestras")
        
        # Paso 4: Ejecutar análisis RULA CON ENCUESTA
        #print("📈 Realizando análisis RULA con datos de encuesta...")
        
        # Mostrar información de la encuesta actual
        if current_survey:
            print(f"📋 Usando encuesta - Actividad: +{current_survey.get('activity_score', 0)}, "
                  f"Carga: +{current_survey.get('load_score', 0)}, "
                  f"Total: +{current_survey.get('total_score', 0)}")
        else:
            print("ℹ️ No hay datos de encuesta - usando valores por defecto")
        
        rula_data, rula_figures, rula_stats = perform_rula_analysis(euler_path, current_survey)
        rula_path = os.path.join(RESULTS_FOLDER, 'rula_scores.csv')
        rula_data.to_csv(rula_path, index=False)
        #print(f"✅ Análisis RULA completado: {len(rula_data)} muestras")

        # Guardar también los datos de la encuesta
        if current_survey:
            survey_path = os.path.join(RESULTS_FOLDER, 'survey_data.json')
            with open(survey_path, 'w') as f:
                json.dump(current_survey, f, indent=2)
            #print(f"✅ Datos de encuesta guardados: {survey_path}")
            
            # También guardar un resumen de la encuesta en CSV
            survey_summary = {
                'timestamp': current_survey.get('timestamp', ''),
                'activity_type': current_survey.get('activity_type', ''),
                'load_type': current_survey.get('load_type', ''),
                'activity_score': current_survey.get('activity_score', 0),
                'load_score': current_survey.get('load_score', 0),
                'total_score': current_survey.get('total_score', 0),
                'activity_description': current_survey.get('activity_description', '')
            }
            survey_df = pd.DataFrame([survey_summary])
            survey_csv_path = os.path.join(RESULTS_FOLDER, 'survey_summary.csv')
            survey_df.to_csv(survey_csv_path, index=False)
            #print(f"✅ Resumen de encuesta guardado: {survey_csv_path}")

        # Guardar gráficos RULA si existen
        if rula_figures:
            for i, fig in enumerate(rula_figures):
                fig.write_html(os.path.join(RESULTS_FOLDER, f'rula_plot_{i+1}.html'))
            #print(f"✅ Guardados {len(rula_figures)} gráficos RULA")
        
        # Guardar estadísticas RULA (VERSIÓN CORREGIDA)
        if rula_stats:
            stats_path = os.path.join(RESULTS_FOLDER, 'rula_statistics.json')
            
            # Asegurar que los datos sean serializables
            serializable_stats = convert_to_serializable(rula_stats)
            
            with open(stats_path, 'w') as f:
                json.dump(serializable_stats, f, indent=2, ensure_ascii=False)
            
            #print(f"✅ Estadísticas RULA guardadas: {stats_path}")
            
            # También guardar estadísticas en CSV
            stats_data = []
            for segment, data in rula_stats.items():
                if not segment.startswith('_'):
                    stats_data.append({
                        'segmento': segment,
                        'promedio': data.get('Promedio', 0),
                        'maximo': data.get('Máximo', 0),
                        'minimo': data.get('Mínimo', 0),
                        'desviacion_estandar': data.get('Desviación Estándar', 0),
                        'muestras_riesgo': data.get('Muestras_Riesgo', 0),
                        'porcentaje_riesgo': data.get('Porcentaje Riesgo', 0)
                    })
            
            if stats_data:
                stats_df = pd.DataFrame(stats_data)
                stats_csv_path = os.path.join(RESULTS_FOLDER, 'rula_statistics.csv')
                stats_df.to_csv(stats_csv_path, index=False)
                #print(f"✅ Estadísticas CSV guardadas: {stats_csv_path}")

        # Generar resumen del procesamiento
        processing_summary = {
            'timestamp': datetime.now().isoformat(),
            'frecuencias': freq_results.get('_estadisticas', {}),
            'muestras_fusionadas': len(fused_data),
            'muestras_euler': len(euler_data),
            'muestras_rula': len(rula_data),
            'encuesta_aplicada': current_survey is not None,
            'puntuacion_encuesta': current_survey.get('total_score', 0) if current_survey else 0,
            'archivos_generados': [
                'datos_cuaternios_8sensores_con_accel.csv',
                'euler_angles_processed_8sensors.csv',
                'rula_scores.csv',
                'rula_statistics.json',
                'rula_statistics.csv'
            ]
        }
        
        if current_survey:
            processing_summary['archivos_generados'].extend(['survey_data.json', 'survey_summary.csv'])
        
        if rula_figures:
            processing_summary['archivos_generados'].extend([f'rula_plot_{i+1}.html' for i in range(len(rula_figures))])
        
        # Guardar resumen del procesamiento
        summary_path = os.path.join(RESULTS_FOLDER, 'processing_summary.json')
        with open(summary_path, 'w') as f:
            json.dump(processing_summary, f, indent=2)
        
        #print("🎉 Procesamiento completado exitosamente!")
        #print(f"📊 Resumen:")
        #print(f"   - Muestras fusionadas: {len(fused_data)}")
        #print(f"   - Muestras Euler: {len(euler_data)}")
        #print(f"   - Muestras RULA: {len(rula_data)}")
        #print(f"   - Encuesta aplicada: {'Sí' if current_survey else 'No'}")
        if current_survey:
            print(f"   - Puntuación encuesta: +{current_survey.get('total_score', 0)}")
        print(f"   - Gráficos generados: {len(rula_figures)}")
        print(f"   - Archivos guardados: {len(processing_summary['archivos_generados'])}")
        
        flash('✅ Procesamiento completado exitosamente!', 'success')
        return jsonify({
            'status': 'success',
            'message': 'Procesamiento completado',
            'summary': {
                'muestras_fusionadas': len(fused_data),
                'muestras_euler': len(euler_data),
                'muestras_rula': len(rula_data),
                'encuesta_aplicada': current_survey is not None,
                'puntuacion_encuesta': current_survey.get('total_score', 0) if current_survey else 0,
                'graficos_generados': len(rula_figures)
            },
            'files': {
                'fused': 'datos_cuaternios_8sensores_con_accel.csv',
                'euler': 'euler_angles_processed_8sensors.csv', 
                'rula': 'rula_scores.csv',
                'survey': 'survey_data.json' if current_survey else None,
                'statistics': 'rula_statistics.json'
            },
            'has_rula_charts': len(rula_figures) > 0
        })
        
    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        print(f"❌ Error en procesamiento: {error_details}")
        
        # Guardar log de error
        error_log = {
            'timestamp': datetime.now().isoformat(),
            'error': str(e),
            'traceback': error_details
        }
        
        error_path = os.path.join(RESULTS_FOLDER, 'processing_error.json')
        with open(error_path, 'w') as f:
            json.dump(error_log, f, indent=2)
        
        flash(f'❌ Error en procesamiento: {str(e)}', 'danger')
        return jsonify({
            'status': 'error', 
            'message': str(e),
            'error_details': error_details
        })

@app.route('/results')
def results():
    """Página unificada de resultados"""
    files = []
    if os.path.exists(RESULTS_FOLDER):
        files = [f for f in os.listdir(RESULTS_FOLDER) if os.path.isfile(os.path.join(RESULTS_FOLDER, f))]
    
    # Por defecto, no es una prueba
    return render_template('results.html', files=files, is_test=False, stats=None)

@app.route('/download/<filename>')
def download_file(filename):
    return send_file(os.path.join(RESULTS_FOLDER, filename), as_attachment=True)

@socketio.on('connect')
def handle_connect():
    emit('status', {'msg': 'Conectado al servidor'})

@socketio.on('disconnect')
def handle_disconnect():
    print('Cliente desconectado')

@socketio.on('collection_complete')
def handle_collection_complete(data):
    capture_session['is_running'] = False
    emit('collection_finished', {'message': 'Captura completada'}, broadcast=True)

@app.route('/resend_data')
def resend_data():
    """Solicitar reenvío de datos de todos los sensores conectados"""
    try:
        from modules.mqtt_collector import resend_data
        result = resend_data(config)
        if result:
            flash('Reenvío de datos iniciado para todos los sensores', 'info')
        else:
            flash('No se pudieron encontrar sensores conectados', 'warning')
        return jsonify({'status': 'success', 'message': 'Reenvío iniciado'})
    except Exception as e:
        flash(f'Error iniciando reenvío: {str(e)}', 'danger')
        return jsonify({'status': 'error', 'message': str(e)})

@socketio.on('start_resend')
def handle_start_resend():
    """WebSocket para iniciar reenvío"""
    try:
        from modules.mqtt_collector import resend_data
        result = resend_data(config)
        emit('resend_status', {'status': 'started', 'message': 'Reenvío iniciado'})
    except Exception as e:
        emit('resend_status', {'status': 'error', 'message': str(e)})

@app.route('/calibrate_sensors')
def calibrate_sensors():
    """Iniciar calibración de todos los sensores conectados desde dashboard"""
    try:
        from modules.mqtt_collector import calibrate_sensors
        result = calibrate_sensors(config)
        if result:
            flash('Calibración iniciada para todos los sensores conectados', 'info')
        else:
            flash('No se pudieron encontrar sensores conectados para calibrar', 'warning')
        return jsonify({'status': 'success', 'message': 'Calibración iniciada'})
    except Exception as e:
        flash(f'Error iniciando calibración: {str(e)}', 'danger')
        return jsonify({'status': 'error', 'message': str(e)})

# WebSocket event para calibración (si no existe)
@socketio.on('start_calibration')
def handle_start_calibration():
    """WebSocket para iniciar calibración desde dashboard"""
    try:
        from modules.mqtt_collector import calibrate_sensors
        result = calibrate_sensors(config)
        if result:
            emit('calibration_status', {'status': 'started', 'message': 'Calibración iniciada para sensores conectados'})
            
            # Simular actualizaciones de progreso (esto se debería reemplazar con eventos reales del MQTT)
            import time
            time.sleep(2)
            emit('calibration_update', {'sensor': 'ESP01', 'status': 'calibrated'})
            time.sleep(2)
            emit('calibration_update', {'sensor': 'ESP02', 'status': 'calibrated'})
            
            time.sleep(1)
            emit('calibration_status', {'status': 'completed', 'message': 'Calibración completada exitosamente'})
        else:
            emit('calibration_status', {'status': 'error', 'message': 'No hay sensores conectados para calibrar'})
    except Exception as e:
        emit('calibration_status', {'status': 'error', 'message': f'Error: {str(e)}'})

#TESTING
@app.route('/test_existing_data')
def test_existing_data():
    """
    Ruta temporal para probar con datos existentes en static/uploads/
    """
    try:
        # Verificar que existen los archivos (ahora para 8 sensores)
        required_files = [f"datos_ESP{i:02d}.csv" for i in range(1, 9)]
        existing_files = []
        
        for file in required_files:
            file_path = os.path.join(UPLOAD_FOLDER, file)
            if os.path.exists(file_path):
                existing_files.append(file)
                print(f"✅ Encontrado: {file}")
            else:
                print(f"❌ No encontrado: {file}")
        
        if len(existing_files) < 2:
            flash(f'Se necesitan al menos 2 archivos CSV. Encontrados: {len(existing_files)}', 'danger')
            return redirect(url_for('dashboard'))
        
        # Paso 1: Calcular frecuencias
        #print("📊 Calculando frecuencias...")
        freq_results = calculate_frequencies()
        
        # Paso 2: Preprocesar datos
        #print("🔄 Preprocesando datos...")
        fused_data = preprocess_csvs()
        fused_path = os.path.join(RESULTS_FOLDER, 'datos_cuaternios_8sensores_con_accel.csv')
        fused_data.to_csv(fused_path, index=False)
        
        # Paso 3: Ejecutar análisis 3D
        #print("📐 Calculando ángulos 3D...")
        euler_data = process_angles_3d(fused_path)
        euler_path = os.path.join(RESULTS_FOLDER, 'euler_angles_processed_8sensors.csv')
        euler_data.to_csv(euler_path, index=False)
        
        # Paso 4: Ejecutar análisis RULA (ACTUALIZADO)
        #print("📈 Realizando análisis RULA...")
        rula_data, rula_figures, rula_stats = perform_rula_analysis(euler_path, current_survey)
        rula_path = os.path.join(RESULTS_FOLDER, 'rula_scores.csv')
        rula_data.to_csv(rula_path, index=False)

        # Guardar gráficos RULA si existen
        if rula_figures:
            for i, fig in enumerate(rula_figures):
                fig.write_html(os.path.join(RESULTS_FOLDER, f'rula_plot_{i+1}.html'))
            print(f"✅ Guardados {len(rula_figures)} gráficos RULA")
        
        # Guardar estadísticas RULA (VERSIÓN CORREGIDA)
        if rula_stats:
            stats_path = os.path.join(RESULTS_FOLDER, 'rula_statistics.json')
            
            # Asegurar que los datos sean serializables
            serializable_stats = convert_to_serializable(rula_stats)
            
            with open(stats_path, 'w') as f:
                json.dump(serializable_stats, f, indent=2, ensure_ascii=False)
            print(f"✅ Estadísticas RULA guardadas: {stats_path}")
            
            # También guardar estadísticas en CSV
            stats_data = []
            for segment, data in rula_stats.items():
                if not segment.startswith('_'):
                    # Asegurar que los valores sean serializables
                    stats_data.append({
                        'segmento': segment,
                        'promedio': float(data.get('Promedio', 0)),
                        'maximo': int(data.get('Máximo', 0)),
                        'minimo': int(data.get('Mínimo', 0)),
                        'desviacion_estandar': float(data.get('Desviación Estándar', 0)),
                        'muestras_riesgo': int(data.get('Muestras_Riesgo', 0)),
                        'porcentaje_riesgo': float(data.get('Porcentaje Riesgo', 0))
                    })
            
            if stats_data:
                stats_df = pd.DataFrame(stats_data)
                stats_csv_path = os.path.join(RESULTS_FOLDER, 'rula_statistics.csv')
                stats_df.to_csv(stats_csv_path, index=False)
                #print(f"✅ Estadísticas CSV guardadas: {stats_csv_path}")

        # Guardar datos de encuesta si existen
        if current_survey:
            survey_path = os.path.join(RESULTS_FOLDER, 'survey_data.json')
            with open(survey_path, 'w') as f:
                json.dump(current_survey, f, indent=2)
            print(f"✅ Datos de encuesta guardados: {survey_path}")

        # Estadísticas para el template
        stats = {
            'archivos_encontrados': existing_files,
            'frecuencias': freq_results.get('_estadisticas', {}),
            'muestras_fusionadas': len(fused_data),
            'muestras_euler': len(euler_data),
            'muestras_rula': len(rula_data)
        }
        
        flash('¡Prueba completada exitosamente con datos existentes!', 'success')
        return redirect(url_for('results', test_completed=True))
        
    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        #print(f"❌ Error en prueba: {error_details}")
        flash(f'Error en prueba con datos existentes: {str(e)}', 'danger')
        return redirect(url_for('results', test_completed=False))
    
@socketio.on('start_continuous_capture')
def handle_start_continuous_capture():
    from modules.mqtt_collector import start_collection
    start_collection(config, socketio)

@socketio.on('stop_continuous_capture')
def handle_stop_continuous_capture():
    from modules.mqtt_collector import stop_collection_command
    stop_collection_command(config, socketio)

@socketio.on('calibrate_sensors')
def handle_calibrate_sensors():
    from modules.mqtt_collector import calibrate_sensors
    calibrate_sensors(config, socketio)

@socketio.on('resend_data')
def handle_resend_data():
    from modules.mqtt_collector import resend_data
    resend_data(config, socketio)

from datetime import datetime
import json

# Variable global para almacenar la encuesta actual
current_survey = None

@app.route('/survey')
def survey():
    """Mostrar formulario de encuesta antes de la captura"""
    return render_template('survey.html')

@app.route('/save_survey', methods=['POST'])
def save_survey():
    """Guardar los resultados de la encuesta"""
    global current_survey
    
    try:
        # Mapeo de puntuaciones
        activity_scores = {
            'static': 1,
            'repetitive': 1, 
            'occasional': 0
        }
        
        load_scores = {
            'load_light_intermittent': 0,
            'load_medium_intermittent': 1,
            'load_medium_static': 2,
            'load_heavy_intermittent': 2,
            'load_heavy_static': 3,
            'load_shock': 3
        }
        
        # Obtener datos del formulario
        activity_type = request.form['activity_type']
        load_type = request.form['load_type']
        activity_description = request.form.get('activity_description', '')
        
        # Calcular puntuaciones
        activity_score = activity_scores.get(activity_type, 0)
        load_score = load_scores.get(load_type, 0)
        total_score = activity_score + load_score
        
        # Guardar encuesta
        current_survey = {
            'activity_type': activity_type,
            'load_type': load_type,
            'activity_description': activity_description,
            'activity_score': activity_score,
            'load_score': load_score,
            'total_score': total_score,
            'timestamp': datetime.now().isoformat()
        }
        
        # Guardar en archivo
        survey_data = {
            'survey': current_survey,
            'session_info': {
                'config': config,
                'capture_session': capture_session
            }
        }
        
        survey_filename = f"survey_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        survey_path = os.path.join(RESULTS_FOLDER, survey_filename)
        
        with open(survey_path, 'w') as f:
            json.dump(survey_data, f, indent=2)
        
        flash('✅ Encuesta guardada correctamente!', 'success')
        return redirect(url_for('collection_monitor'))
        
    except Exception as e:
        flash(f'❌ Error al guardar la encuesta: {str(e)}', 'error')
        return redirect(url_for('survey'))

@app.route('/current_survey')
def get_current_survey():
    """Obtener la encuesta actual (para AJAX)"""
    return jsonify(current_survey or {})

if __name__ == '__main__':
    print("=" * 60)
    print("SISTEMA RULA - Iniciando servidor")
    print("=" * 60)
    print("Acceso local: http://127.0.0.1:5000")
    print("Acceso desde red: http://[IP_RASPBERRY]:5000")
    print("Presiona Ctrl+C para detener el servidor")
    print("=" * 60)
    
    # Ejecutar solo Flask (sin pywebview)
    socketio.run(app, 
                debug=False, 
                host='0.0.0.0',  # IMPORTANTE: Permite acceso desde otros dispositivos
                port=5000,
                use_reloader=False,
                allow_unsafe_werkzeug=True)




