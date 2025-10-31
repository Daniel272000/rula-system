import pandas as pd
import numpy as np
import os

def preprocess_csvs(input_dir='static/uploads', target_freq=None):
    # Mapeo de ESP IDs a partes del cuerpo - ahora soporta hasta 8 sensores
    sensor_map = {
        'ESP01': 'Quat1',  # Pecho (incluye aceleración)
        'ESP02': 'Quat2',  # Cabeza
        'ESP03': 'Quat3',  # Brazo derecho
        'ESP04': 'Quat4',  # Antebrazo derecho
        'ESP05': 'Quat5',  # Mano derecha
        'ESP06': 'Quat6',  # Brazo izquierdo
        'ESP07': 'Quat7',  # Antebrazo izquierdo
        'ESP08': 'Quat8'   # Mano izquierda
    }
    
    output_filename = "datos_cuaternios_8sensores_con_accel.csv"
    dfs = {}
    
    # Primero, calcular frecuencia promedio de los datos
    frequencies = []
    sensor_info = {}
    
    for sensor_id, quat_label in sensor_map.items():
        csv_file = f"datos_{sensor_id}.csv"
        file_path = os.path.join(input_dir, csv_file)
        
        if not os.path.exists(file_path):
            print(f"⚠️ Archivo no encontrado: {csv_file}")
            continue
        
        df = pd.read_csv(file_path)
        if "timestamp_ms" in df.columns and len(df) > 1:
            start_time = df["timestamp_ms"].iloc[0] / 1000.0
            end_time = df["timestamp_ms"].iloc[-1] / 1000.0
            duration = end_time - start_time
            freq = len(df) / duration if duration > 0 else 0
            frequencies.append(freq)
            sensor_info[sensor_id] = {
                'samples': len(df),
                'duration': duration,
                'frequency': freq,
                'start_time': start_time,
                'end_time': end_time
            }
            #print(f"📊 {sensor_id}: {len(df)} muestras, {duration:.2f}s, {freq:.2f} Hz")
    
    # Mostrar resumen de sensores cargados
    if sensor_info:
        print(f"\n🎯 Resumen: {len(sensor_info)} sensores cargados")
        for sensor_id, info in sensor_info.items():
            print(f"   {sensor_id}: {info['samples']} muestras, {info['duration']:.2f}s, {info['frequency']:.2f}Hz")
    
    # Calcular frecuencia objetivo automáticamente si no se especifica
    if frequencies and target_freq is None:
        target_freq = np.mean(frequencies)
        #print(f"🎯 Frecuencia objetivo calculada: {target_freq:.2f} Hz")
    elif target_freq is None:
        target_freq = 15  # Valor por defecto
        #print(f"🎯 Usando frecuencia objetivo por defecto: {target_freq:.2f} Hz")

    # Cargar y procesar cada archivo CSV
    for sensor_id, quat_label in sensor_map.items():
        csv_file = f"datos_{sensor_id}.csv"
        file_path = os.path.join(input_dir, csv_file)
        
        if not os.path.exists(file_path):
            print(f"⚠️ Archivo no encontrado: {csv_file}")
            continue
        
        df = pd.read_csv(file_path)
        df['Tiempo (s)'] = df['timestamp_ms'] / 1000.0
        df = df.set_index('Tiempo (s)')
        
        # Renombrar columnas
        rename_dict = {
            'qw': f'{quat_label}_w',
            'qx': f'{quat_label}_x', 
            'qy': f'{quat_label}_y',
            'qz': f'{quat_label}_z',
        }
        
        # Solo el sensor ESP01 mantiene las columnas de aceleración con nombres principales
        if sensor_id == 'ESP01':
            rename_dict.update({
                'ax': 'Accel_X',
                'ay': 'Accel_Y', 
                'az': 'Accel_Z',
            })
        else:
            # Para otros sensores, renombrar pero luego eliminar las columnas de aceleración
            rename_dict.update({
                'ax': f'accel_x_{sensor_id}',
                'ay': f'accel_y_{sensor_id}',
                'az': f'accel_z_{sensor_id}',
            })
        
        df = df.rename(columns=rename_dict)
        
        # Eliminar columnas de aceleración de sensores que no son ESP01
        if sensor_id != 'ESP01':
            df = df.drop(columns=[f'accel_x_{sensor_id}', f'accel_y_{sensor_id}', f'accel_z_{sensor_id}'], errors='ignore')
        
        dfs[sensor_id] = df
        print(f"✅ Cargado {csv_file}: {len(df)} muestras, duración ~{df.index.max():.2f}s")

    if not dfs:
        raise Exception("❌ No se cargaron archivos")

    # Encontrar rango común de tiempo
    min_time = max(df.index.min() for df in dfs.values())
    max_time = min(df.index.max() for df in dfs.values())
    
    #print(f"🕒 Alineando en rango común: {min_time:.2f}s - {max_time:.2f}s")
    #print(f"📈 Duración común: {max_time - min_time:.2f}s")

    # Crear grid de tiempo común
    time_grid = np.arange(min_time, max_time + 1/target_freq, 1/target_freq)
    merged_df = pd.DataFrame(index=time_grid)
    merged_df.index.name = 'Tiempo (s)'

    # Interpolar datos de cada sensor al grid común
    for sensor_id, df in dfs.items():
        quat_label = sensor_map[sensor_id]
        
        # Interpolar cuaterniones
        for col in [f'{quat_label}_w', f'{quat_label}_x', f'{quat_label}_y', f'{quat_label}_z']:
            if col in df.columns:
                merged_df[col] = df[col].reindex(merged_df.index, method='nearest').interpolate(method='linear')
        
        # Interpolar aceleración solo del sensor ESP01
        if sensor_id == 'ESP01':
            for col in ['Accel_X', 'Accel_Y', 'Accel_Z']:
                if col in df.columns:
                    merged_df[col] = df[col].reindex(merged_df.index, method='nearest').interpolate(method='linear')

    # Eliminar filas con valores NaN
    initial_rows = len(merged_df)
    merged_df = merged_df.dropna()
    final_rows = len(merged_df)
    
    if initial_rows != final_rows:
        print(f"📊 Eliminadas {initial_rows - final_rows} filas con NaN")

    # Guardar archivo procesado
    output_path = os.path.join(input_dir, output_filename)
    merged_df.reset_index().to_csv(output_path, index=False)
    
    #print(f"✅ Guardado {output_path}")
    #print(f"📊 Archivo final: {len(merged_df)} muestras, duración {merged_df.index.max() - merged_df.index.min():.2f}s")
    #print(f"📈 Frecuencia efectiva: {len(merged_df)/(merged_df.index.max() - merged_df.index.min()):.2f} Hz")
    
    # Mostrar preview del resultado
    #print("\n📋 Primeras filas del archivo combinado:")
    #print(merged_df.head())
    #print("\n📋 Últimas filas del archivo combinado:")
    #print(merged_df.tail())
    
    return merged_df.reset_index()