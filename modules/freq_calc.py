import pandas as pd
import os

def calculate_frequencies(files_path='static/uploads'):
    """
    Calcula la frecuencia de muestreo para múltiples archivos CSV de sensores.
    Basado en la lógica de CalcularFrecuenciaMultiple.py
    """
    results = {}
    
    # Lista completa de archivos según CalcularFrecuenciaMultiple.py
    archivos = [
        "datos_ESP01.csv",
        "datos_ESP02.csv",
        "datos_ESP03.csv",
        "datos_ESP04.csv",
        "datos_ESP05.csv",
        "datos_ESP06.csv",
        "datos_ESP07.csv",
        "datos_ESP08.csv"
    ]

    for archivo in archivos:
        file_path = os.path.join(files_path, archivo)
        try:
            # Verificar si el archivo existe
            if not os.path.exists(file_path):
                results[archivo] = {
                    "estado": "⚠️ Archivo no encontrado",
                    "muestras": 0,
                    "duracion": 0,
                    "frecuencia": 0
                }
                continue
                
            # Leer el CSV (con separador coma explícito)
            df = pd.read_csv(file_path, sep=',')

            # Verificar que existe la columna de tiempo
            if "timestamp_ms" not in df.columns:
                results[archivo] = {
                    "estado": "❌ No tiene columna 'timestamp_ms'",
                    "muestras": len(df),
                    "duracion": 0,
                    "frecuencia": 0
                }
                continue

            # Primer y último timestamp
            t_inicio = df["timestamp_ms"].iloc[0]
            t_final = df["timestamp_ms"].iloc[-1]

            # Duración en segundos
            duracion_s = (t_final - t_inicio) / 1000.0

            # Número de muestras
            n_muestras = len(df)

            # Frecuencia de muestreo promedio (Hz)
            frecuencia = n_muestras / duracion_s if duracion_s > 0 else 0

            # Resultados detallados
            results[archivo] = {
                "estado": "✅ Procesado correctamente",
                "muestras": n_muestras,
                "duracion": round(duracion_s, 2),
                "frecuencia": round(frecuencia, 2),
                "timestamp_inicio": int(t_inicio),
                "timestamp_final": int(t_final)
            }

        except Exception as e:
            results[archivo] = {
                "estado": f"❌ Error: {str(e)}",
                "muestras": 0,
                "duracion": 0,
                "frecuencia": 0,
                "timestamp_inicio": 0,
                "timestamp_final": 0
            }
    
    # Calcular estadísticas generales
    stats = calculate_overall_stats(results)
    results['_estadisticas'] = stats
    
    return results

def calculate_overall_stats(results):
    """
    Calcula estadísticas generales de todos los archivos procesados
    """
    frecuencias = []
    duraciones = []
    muestras_totales = 0
    archivos_procesados = 0
    
    for archivo, data in results.items():
        if archivo.startswith('_'):
            continue
            
        if data.get('frecuencia', 0) > 0:
            frecuencias.append(data['frecuencia'])
            duraciones.append(data['duracion'])
            muestras_totales += data['muestras']
            archivos_procesados += 1
    
    if not frecuencias:
        return {
            "archivos_procesados": 0,
            "muestras_totales": 0,
            "frecuencia_promedio": 0,
            "frecuencia_min": 0,
            "frecuencia_max": 0,
            "duracion_promedio": 0
        }
    
    return {
        "archivos_procesados": archivos_procesados,
        "muestras_totales": muestras_totales,
        "frecuencia_promedio": round(sum(frecuencias) / len(frecuencias), 2),
        "frecuencia_min": round(min(frecuencias), 2),
        "frecuencia_max": round(max(frecuencias), 2),
        "duracion_promedio": round(sum(duraciones) / len(duraciones), 2)
    }

#def print_frequency_report(results):
    """
    Imprime un reporte detallado de frecuencias en consola
    Similar al formato de CalcularFrecuenciaMultiple.py
    """
    stats = results.get('_estadisticas', {})
    
    print("\n" + "="*60)
    print("📊 REPORTE DE FRECUENCIAS DE MUESTREO")
    print("="*60)
    
    for archivo, data in results.items():
        if archivo.startswith('_'):
            continue
            
        print(f"\n📈 {archivo}:")
        print(f"   Estado    : {data.get('estado', 'N/A')}")
        print(f"   Muestras  : {data.get('muestras', 0)}")
        print(f"   Duración  : {data.get('duracion', 0):.2f} s")
        print(f"   Frecuencia: {data.get('frecuencia', 0):.2f} Hz")
        
        if data.get('timestamp_inicio', 0) > 0:
            print(f"   T. Inicio : {data.get('timestamp_inicio', 0)} ms")
            print(f"   T. Final  : {data.get('timestamp_final', 0)} ms")
    
    # Mostrar estadísticas generales
    if stats.get('archivos_procesados', 0) > 0:
        print(f"\n{'='*60}")
        print("📈 ESTADÍSTICAS GENERALES")
        print(f"{'='*60}")
        print(f"   Archivos procesados : {stats['archivos_procesados']}")
        print(f"   Muestras totales    : {stats['muestras_totales']}")
        print(f"   Frecuencia promedio : {stats['frecuencia_promedio']} Hz")
        print(f"   Frecuencia mínima   : {stats['frecuencia_min']} Hz")
        print(f"   Frecuencia máxima   : {stats['frecuencia_max']} Hz")
        print(f"   Duración promedio   : {stats['duracion_promedio']} s")
        print(f"{'='*60}")

# Función adicional para uso en consola
#if __name__ == "__main__":
#    results = calculate_frequencies()
#    print_frequency_report(results)