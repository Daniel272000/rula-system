import numpy as np
import pandas as pd
from scipy.spatial.transform import Rotation as R
import os

def process_angles_3d(csv_filename):
    """
    Procesa los datos de cuaterniones de 8 sensores y calcula ángulos de Euler
    Retorna DataFrame con los ángulos procesados
    """
    try:
        data = pd.read_csv(csv_filename)
        
        # Verificar que las columnas necesarias existen
        required_columns = ['Tiempo (s)'] + \
                          [f'Quat{i}_{c}' for i in range(1, 9) for c in ['w', 'x', 'y', 'z']] + \
                          ['Accel_X', 'Accel_Y', 'Accel_Z']
        
        missing_columns = [col for col in required_columns if col not in data.columns]
        if missing_columns:
            print(f"Advertencia: Faltan columnas: {missing_columns}")
            # Continuar con las columnas disponibles

        # Extraer cuaterniones para cada sensor (8 sensores)
        quaternions = {}
        for i in range(1, 9):
            quat_cols = [f'Quat{i}_w', f'Quat{i}_x', f'Quat{i}_y', f'Quat{i}_z']
            if all(col in data.columns for col in quat_cols):
                quaternions[i] = data[quat_cols].values
                # Aplicar corrección: invertir componente X (BNO055 está invertido en X)
                quaternions[i][:, 1] = -quaternions[i][:, 1]

        # Extraer datos de tiempo y acelerómetro
        time_data = data['Tiempo (s)'] if 'Tiempo (s)' in data.columns else pd.Series(range(len(data)))
        
        accel_pecho = None
        if all(col in data.columns for col in ['Accel_X', 'Accel_Y', 'Accel_Z']):
            accel_pecho = data[['Accel_X', 'Accel_Y', 'Accel_Z']].values

        # Definir periodo de calibración neutral (primeros 9 segundos)
        neutral_time = 9.0
        neutral_indices = time_data <= neutral_time

        # Mapeo de sensores a partes del cuerpo
        sensor_names = {
            1: 'pecho',
            2: 'cabeza', 
            3: 'brazo_derecho',
            4: 'antebrazo_derecho',
            5: 'mano_derecha',
            6: 'brazo_izquierdo',
            7: 'antebrazo_izquierdo',
            8: 'mano_izquierda'
        }

        # Ajustes personalizables para cada sensor
        sensor_adjustments = {
            'pecho': [0, 0, 0],      # Pecho
            'cabeza': [0, 90, 0],    # Cabeza
            'brazo_derecho': [0, 90, 0],     # Brazo derecho
            'antebrazo_derecho': [0, 90, 0], # Antebrazo derecho
            'mano_derecha': [0, 90, 0],      # Mano derecha
            'brazo_izquierdo': [0, 90, 0],   # Brazo izquierdo
            'antebrazo_izquierdo': [0, 90, 0], # Antebrazo izquierdo
            'mano_izquierda': [0, 90, 0]     # Mano izquierda
        }

        # Diccionarios para almacenar rotaciones
        rot_adjusted = {}
        rot_relative = {}
        euler_results = {}

        print("🔄 Iniciando procesamiento de sensores...")

        # --- PROCESAMIENTO DEL PECHO (con corrección por gravedad) ---
        if 1 in quaternions:
            try:
                print("📊 Procesando pecho con corrección de gravedad...")
                
                # Aplicar ajustes personalizables
                adjust_pecho = R.from_euler('xyz', sensor_adjustments['pecho'], degrees=True)
                rot_adjusted[1] = adjust_pecho * R.from_quat(quaternions[1])

                # Corrección de orientación usando acelerómetro
                if accel_pecho is not None:
                    accel_neutral = np.mean(accel_pecho[neutral_indices], axis=0)
                    gravity_sensor = accel_neutral / np.linalg.norm(accel_neutral)
                    gravity_global = np.array([0, 0, -1])
                    correction_pecho, _ = R.align_vectors([gravity_global], [gravity_sensor])
                    rot_pecho_corr = correction_pecho * rot_adjusted[1]

                    # Calcular cuaternión neutral del pecho
                    quat_pecho_corr_neutral = rot_pecho_corr.as_quat()[neutral_indices]
                    q_neutral_pecho = np.mean(quat_pecho_corr_neutral, axis=0)
                    q_neutral_pecho /= np.linalg.norm(q_neutral_pecho)
                    rot_relative[1] = rot_pecho_corr * R.from_quat(q_neutral_pecho).inv()
                else:
                    # Sin acelerómetro, usar ajuste directo
                    rot_relative[1] = rot_adjusted[1]

                print("✅ Pecho procesado con corrección de gravedad")

            except Exception as e:
                print(f"❌ Error procesando pecho: {e}")
                return pd.DataFrame()

        # --- PROCESAMIENTO DE LOS DEMÁS SENSORES ---
        for sensor_id, sensor_name in sensor_names.items():
            if sensor_id == 1:  # Pecho ya procesado
                continue
                
            if sensor_id not in quaternions:
                print(f"⚠️ Sensor {sensor_name} no disponible")
                continue
                
            try:
                print(f"📊 Procesando {sensor_name}...")
                
                # Aplicar ajustes personalizables
                adjust_sensor = R.from_euler('xyz', sensor_adjustments[sensor_name], degrees=True)
                rot_adjusted[sensor_id] = adjust_sensor * R.from_quat(quaternions[sensor_id])

                # Definir relaciones jerárquicas según la anatomía
                if sensor_name == 'cabeza':
                    # Cabeza sigue al pecho
                    if 1 in rot_adjusted:
                        rot_relative[sensor_id] = rot_adjusted[sensor_id] * rot_adjusted[1].inv()
                elif sensor_name == 'brazo_derecho':
                    # Brazo derecho sigue al pecho
                    if 1 in rot_adjusted:
                        rot_relative[sensor_id] = rot_adjusted[sensor_id] * rot_adjusted[1].inv()
                elif sensor_name == 'antebrazo_derecho':
                    # Antebrazo derecho sigue al brazo derecho
                    if 3 in rot_adjusted:
                        rot_relative[sensor_id] = rot_adjusted[sensor_id] * rot_adjusted[3].inv()
                elif sensor_name == 'mano_derecha':
                    # Mano derecha sigue al antebrazo derecho
                    if 4 in rot_adjusted:
                        rot_relative[sensor_id] = rot_adjusted[sensor_id] * rot_adjusted[4].inv()
                elif sensor_name == 'brazo_izquierdo':
                    # Brazo izquierdo sigue al pecho
                    if 1 in rot_adjusted:
                        rot_relative[sensor_id] = rot_adjusted[sensor_id] * rot_adjusted[1].inv()
                elif sensor_name == 'antebrazo_izquierdo':
                    # Antebrazo izquierdo sigue al brazo izquierdo
                    if 6 in rot_adjusted:
                        rot_relative[sensor_id] = rot_adjusted[sensor_id] * rot_adjusted[6].inv()
                elif sensor_name == 'mano_izquierda':
                    # Mano izquierda sigue al antebrazo izquierdo
                    if 7 in rot_adjusted:
                        rot_relative[sensor_id] = rot_adjusted[sensor_id] * rot_adjusted[7].inv()

                # Normalizar respecto a posición neutral
                if sensor_id in rot_relative:
                    q_neutral = np.mean(rot_relative[sensor_id].as_quat()[neutral_indices], axis=0)
                    q_neutral /= np.linalg.norm(q_neutral)
                    rot_relative[sensor_id] = rot_relative[sensor_id] * R.from_quat(q_neutral).inv()

                print(f"✅ {sensor_name} procesado")

            except Exception as e:
                print(f"❌ Error procesando {sensor_name}: {e}")
                continue

        # --- CALCULAR ÁNGULOS DE EULER CON INVERSIONES PARA RULA ---
        print("🎯 Calculando ángulos de Euler con inversiones RULA...")
        
        for sensor_id, sensor_name in sensor_names.items():
            if sensor_id not in rot_relative:
                continue
                
            try:
                # Calcular ángulos de Euler
                euler_angles = np.array([rot.as_euler('xyz', degrees=True) for rot in rot_relative[sensor_id]])
                
                # Aplicar inversiones específicas para mapeo RULA
                if sensor_name in ['pecho', 'cabeza', 'antebrazo_derecho', 'antebrazo_izquierdo']:
                    euler_angles = -euler_angles
                # Brazos y manos mantienen orientación original
                
                euler_results[sensor_name] = euler_angles
                
            except Exception as e:
                print(f"❌ Error calculando Euler para {sensor_name}: {e}")
                continue

        # Crear DataFrame con resultados
        euler_data_dict = {'Tiempo (s)': time_data}
        
        # Nombres para columnas
        column_names = {
            'pecho': 'Pecho',
            'cabeza': 'Cabeza',
            'brazo_derecho': 'Brazo_Derecho',
            'antebrazo_derecho': 'Antebrazo_Derecho',
            'mano_derecha': 'Mano_Derecha',
            'brazo_izquierdo': 'Brazo_Izquierdo',
            'antebrazo_izquierdo': 'Antebrazo_Izquierdo',
            'mano_izquierda': 'Mano_Izquierda'
        }
        
        for sensor_name, angles in euler_results.items():
            if sensor_name in column_names:
                prefix = column_names[sensor_name]
                euler_data_dict[f'Pitch_{prefix}'] = angles[:, 0]
                euler_data_dict[f'Roll_{prefix}'] = angles[:, 1]
                euler_data_dict[f'Yaw_{prefix}'] = angles[:, 2]

        euler_data = pd.DataFrame(euler_data_dict)
        
        # Guardar archivo procesado
        output_filename = "euler_angles_processed_8sensors.csv"
        euler_data.to_csv(output_filename, index=False)
        
        print(f"✅ Procesamiento 3D completado: {len(euler_data)} muestras")
        print(f"✅ Archivo guardado: {output_filename}")
        
        # Mostrar estadísticas
        #print(f"\n📊 Resumen de ángulos procesados:")
        for sensor_name in euler_results.keys():
            angles = euler_results[sensor_name]
            #print(f"   {sensor_name}:")
            #print(f"     Pitch: [{angles[:,0].min():.1f}°, {angles[:,0].max():.1f}°]")
            #print(f"     Roll:  [{angles[:,1].min():.1f}°, {angles[:,1].max():.1f}°]")
            #print(f"     Yaw:   [{angles[:,2].min():.1f}°, {angles[:,2].max():.1f}°]")
        
        return euler_data

    except Exception as e:
        print(f"❌ Error en process_angles_3d: {e}")
        # Retornar DataFrame vacío en caso de error
        return pd.DataFrame({'Tiempo (s)': [], 'Error': [str(e)]})

# Función adicional para análisis rápido
def quick_angles_analysis(euler_data):
    """
    Análisis rápido de los ángulos de Euler y retorna estadísticas organizadas
    """
    if euler_data.empty:
        print("❌ No hay datos para analizar")
        return {}
    
    # Inicializar estructura de resultados
    results = {
        'general': {
            'duracion': euler_data['Tiempo (s)'].max(),
            'muestras': len(euler_data),
            'frecuencia_promedio': len(euler_data) / euler_data['Tiempo (s)'].max() if euler_data['Tiempo (s)'].max() > 0 else 0
        },
        'sensores': {}
    }
    
    #print(f"\n📈 Análisis rápido de ángulos Euler:")
    #print(f"   Duración: {results['general']['duracion']:.2f}s")
    #print(f"   Muestras: {results['general']['muestras']}")
    #print(f"   Frecuencia: {results['general']['frecuencia_promedio']:.2f} Hz")
    
    # Encontrar columnas de ángulos y agrupar por sensor
    angle_columns = [col for col in euler_data.columns if col.startswith(('Pitch_', 'Roll_', 'Yaw_'))]
    
    if not angle_columns:
        print("❌ No se encontraron columnas de ángulos")
        return results
    
    # Agrupar columnas por sensor
    sensors_data = {}
    for col in angle_columns:
        # Extraer nombre del sensor (ej: 'Pitch_Pecho' -> 'Pecho')
        sensor_name = col.split('_', 1)[1]
        
        if sensor_name not in sensors_data:
            sensors_data[sensor_name] = {}
        
        angle_type = col.split('_')[0]  # 'Pitch', 'Roll', 'Yaw'
        sensors_data[sensor_name][angle_type] = euler_data[col]
    
    #print(f"   Sensores procesados: {len(sensors_data)}")
    
    # Calcular estadísticas para cada sensor
    for sensor_name, angles_dict in sensors_data.items():
        sensor_stats = {}
        
        print(f"\n   📊 {sensor_name}:")
        sensor_stats['sensor'] = sensor_name
        
        for angle_type, angle_data in angles_dict.items():
            if angle_data is not None and len(angle_data) > 0:
                min_val = angle_data.min()
                max_val = angle_data.max()
                mean_val = angle_data.mean()
                std_val = angle_data.std()
                
                sensor_stats[angle_type] = {
                    'min': min_val,
                    'max': max_val,
                    'mean': mean_val,
                    'std': std_val,
                    'range': max_val - min_val
                }
                
                print(f"     {angle_type}: [{min_val:.1f}°, {max_val:.1f}°] "
                      f"(avg: {mean_val:.1f}° ± {std_val:.1f}°)")
            else:
                sensor_stats[angle_type] = None
                print(f"     {angle_type}: Sin datos")
        
        results['sensores'][sensor_name] = sensor_stats
    
    return results

# Función para validar datos de entrada
def validate_sensor_data(data):
    """
    Valida que los datos de entrada tengan la estructura esperada
    """
    if data.empty:
        raise ValueError("El archivo CSV está vacío")
    
    required_base = ['Tiempo (s)']
    if not any(col in data.columns for col in required_base):
        raise ValueError("Faltan columnas básicas requeridas")
    
    # Verificar que hay al menos un sensor
    sensor_columns = [col for col in data.columns if col.startswith('Quat')]
    if not sensor_columns:
        raise ValueError("No se encontraron datos de sensores (columnas Quat)")
    
    return True

#if __name__ == "__main__":
#    # Ejemplo de uso
#    csv_file = "datos_cuaternios_8sensores_con_accel.csv"
#    if os.path.exists(csv_file):
#        print(f"🎯 Procesando archivo: {csv_file}")
#        euler_data = process_angles_3d(csv_file)
#        if not euler_data.empty:
#            results = quick_angles_analysis(euler_data)
#    else:
#        print(f"❌ Archivo no encontrado: {csv_file}")