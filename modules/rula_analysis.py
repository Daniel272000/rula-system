import pandas as pd
import numpy as np
import os
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import plotly.express as px

def perform_rula_analysis(csv_filename, survey_data=None):
    """
    Realiza análisis RULA completo incluyendo datos de encuesta
    """
    try:
        data = pd.read_csv(csv_filename)
        
        # ---------------------------- INTEGRACIÓN ENCUESTA ----------------------------
        # Valores por defecto si no hay encuesta
        if survey_data is None:
            survey_data = {
                'activity_score': 0,
                'load_score': 0,
                'total_score': 0
            }
        
        activity_score = survey_data.get('activity_score', 0)
        load_score = survey_data.get('load_score', 0)
        survey_total = survey_data.get('total_score', 0)
        
        #print(f"📋 Usando datos encuesta - Actividad: +{activity_score}, Carga: +{load_score}, Total: +{survey_total}")
        
        # ---------------------------- FUNCIONES RULA ACTUALIZADAS ----------------------------
        
        def rula_brazo(pitch, roll, yaw, umbral_roll=20, umbral_yaw=20):
            """Calcula puntuación RULA para brazo (Tabla 1 y 2)"""
            if -20 <= pitch <= 20:
                score_base = 1
            elif pitch < -20 or (20 < pitch <= 45):
                score_base = 2
            elif 45 < pitch <= 90:
                score_base = 3
            else:
                score_base = 4
            
            modificacion = 0
            if abs(roll) > umbral_roll:
                modificacion += 1
            if abs(yaw) > umbral_yaw:
                modificacion += 1
            score_total = min(score_base + modificacion, 6)
            return score_base, score_total

        def rula_antebrazo(pitch, roll, yaw, umbral_roll=20, umbral_yaw=20):
            """Calcula puntuación RULA para antebrazo (Tabla 3 y 4)"""
            if -5 <= pitch <= 40:
                score_base = 1
            else:
                score_base = 2
            
            modificacion = 0
            score_total = min(score_base + modificacion, 3)
            return score_base, score_total

        def rula_muneca(pitch, roll, yaw, umbral_roll=30, umbral_yaw=35):
            """Calcula puntuación RULA para muñeca (Tabla 5, 6 y 7)"""
            if 0 < abs(pitch) < 5:
                score_base = 1
            elif 0 < abs(pitch) < 15:
                score_base = 2
            else:
                score_base = 3
            
            modificacion = 0
            if abs(roll) > umbral_roll:
                modificacion += 1
            
            score_total = min(score_base + modificacion, 4)
            
            if abs(yaw) <= umbral_yaw:
                score_giro = 1
            else:
                score_giro = 2
            
            return score_base, score_total, score_giro

        def rula_cabeza(pitch, roll, yaw, umbral_roll=20, umbral_yaw=20):
            """Calcula puntuación RULA para cabeza (Tabla 8 y 9)"""
            if 0 <= pitch <= 10:
                score_base = 1
            elif 10 < pitch <= 20:
                score_base = 2
            elif pitch > 20:
                score_base = 3
            else:
                score_base = 4
            
            modificacion = 0
            if abs(roll) > umbral_roll:
                modificacion += 1
            if abs(yaw) > umbral_yaw:
                modificacion += 1
            
            score_total = min(score_base + modificacion, 6)
            return score_base, score_total

        def rula_pecho(pitch, roll, yaw, umbral_roll=20, umbral_yaw=20):
            """Calcula puntuación RULA para tronco (Tabla 10 y 11)"""
            if 0 < abs(pitch) < 5:
                score_base = 1
            elif 0 < abs(pitch) < 20:
                score_base = 2
            elif 20 < pitch <= 60 or pitch < -20:
                score_base = 3
            else:
                score_base = 4
            
            modificacion = 0
            if abs(roll) > umbral_roll:
                modificacion += 1
            if abs(yaw) > umbral_yaw:
                modificacion += 1
            
            score_total = min(score_base + modificacion, 6)
            return score_base, score_total

        # ---------------------------- CÁLCULOS RULA CON ENCUESTA ----------------------------
        
        umbral_roll = 20
        umbral_yaw = 20

        time_data = data['Tiempo (s)'] if 'Tiempo (s)' in data.columns else pd.Series(range(len(data)))

        # Normalización de Yaw para el pecho
        calibration_period = time_data <= 8
        yaw_pecho_normalized = data['Yaw_Pecho'] - np.mean(data['Yaw_Pecho'][calibration_period])

        # Calcular puntuaciones RULA base para todos los segmentos
        rula_data_dict = {'Tiempo (s)': time_data}
        grupo_a_scores = {}  # Brazos
        grupo_b_scores = {}  # Tronco y cabeza
        all_scores_original = {}  # Todos los scores originales

        # Grupo B: Tronco y Cabeza
        if all(col in data.columns for col in ['Pitch_Pecho', 'Roll_Pecho']):
            scores_base_pecho, scores_total_pecho = zip(*[
                rula_pecho(data['Pitch_Pecho'].iloc[i], data['Roll_Pecho'].iloc[i], 
                          yaw_pecho_normalized.iloc[i], umbral_roll, umbral_yaw) 
                for i in range(len(data))
            ])
            rula_data_dict['RULA_Pecho'] = scores_total_pecho
            grupo_b_scores['Pecho'] = scores_total_pecho
            all_scores_original['Pecho'] = scores_total_pecho

        if all(col in data.columns for col in ['Pitch_Cabeza', 'Roll_Cabeza', 'Yaw_Cabeza']):
            scores_base_cabeza, scores_total_cabeza = zip(*[
                rula_cabeza(data['Pitch_Cabeza'].iloc[i], data['Roll_Cabeza'].iloc[i], 
                           data['Yaw_Cabeza'].iloc[i], umbral_roll, umbral_yaw) 
                for i in range(len(data))
            ])
            rula_data_dict['RULA_Cabeza'] = scores_total_cabeza
            grupo_b_scores['Cabeza'] = scores_total_cabeza
            all_scores_original['Cabeza'] = scores_total_cabeza

        # Grupo A: Brazos derechos
        if all(col in data.columns for col in ['Pitch_Brazo_Derecho', 'Roll_Brazo_Derecho', 'Yaw_Brazo_Derecho']):
            scores_base_brazo, scores_total_brazo = zip(*[
                rula_brazo(data['Pitch_Brazo_Derecho'].iloc[i], data['Roll_Brazo_Derecho'].iloc[i], 
                          data['Yaw_Brazo_Derecho'].iloc[i], umbral_roll, umbral_yaw) 
                for i in range(len(data))
            ])
            rula_data_dict['RULA_Brazo_Derecho'] = scores_total_brazo
            grupo_a_scores['Brazo_Derecho'] = scores_total_brazo
            all_scores_original['Brazo_Derecho'] = scores_total_brazo

        if all(col in data.columns for col in ['Pitch_Antebrazo_Derecho', 'Roll_Antebrazo_Derecho']):
            scores_base_antebrazo, scores_total_antebrazo = zip(*[
                rula_antebrazo(data['Pitch_Antebrazo_Derecho'].iloc[i], 
                              data['Roll_Antebrazo_Derecho'].iloc[i],
                              data.get('Yaw_Antebrazo_Derecho', pd.Series([0]*len(data))).iloc[i]) 
                for i in range(len(data))
            ])
            rula_data_dict['RULA_Antebrazo_Derecho'] = scores_total_antebrazo
            grupo_a_scores['Antebrazo_Derecho'] = scores_total_antebrazo
            all_scores_original['Antebrazo_Derecho'] = scores_total_antebrazo

        if all(col in data.columns for col in ['Pitch_Mano_Derecha', 'Roll_Mano_Derecha', 'Yaw_Mano_Derecha']):
            scores_base_muneca, scores_total_muneca, scores_giro_muneca = zip(*[
                rula_muneca(data['Pitch_Mano_Derecha'].iloc[i], 
                           data['Roll_Mano_Derecha'].iloc[i],
                           data['Yaw_Mano_Derecha'].iloc[i]) 
                for i in range(len(data))
            ])
            rula_data_dict['RULA_Muneca_Derecha'] = scores_total_muneca
            rula_data_dict['RULA_Giro_Muneca_Derecha'] = scores_giro_muneca
            grupo_a_scores['Muneca_Derecha'] = scores_total_muneca
            all_scores_original['Muneca_Derecha'] = scores_total_muneca

        # Grupo A: Brazos izquierdos
        if all(col in data.columns for col in ['Pitch_Brazo_Izquierdo', 'Roll_Brazo_Izquierdo', 'Yaw_Brazo_Izquierdo']):
            scores_base_brazo_izq, scores_total_brazo_izq = zip(*[
                rula_brazo(data['Pitch_Brazo_Izquierdo'].iloc[i], data['Roll_Brazo_Izquierdo'].iloc[i], 
                          data['Yaw_Brazo_Izquierdo'].iloc[i], umbral_roll, umbral_yaw) 
                for i in range(len(data))
            ])
            rula_data_dict['RULA_Brazo_Izquierdo'] = scores_total_brazo_izq
            grupo_a_scores['Brazo_Izquierdo'] = scores_total_brazo_izq
            all_scores_original['Brazo_Izquierdo'] = scores_total_brazo_izq

        if all(col in data.columns for col in ['Pitch_Antebrazo_Izquierdo', 'Roll_Antebrazo_Izquierdo']):
            scores_base_antebrazo_izq, scores_total_antebrazo_izq = zip(*[
                rula_antebrazo(data['Pitch_Antebrazo_Izquierdo'].iloc[i], 
                              data['Roll_Antebrazo_Izquierdo'].iloc[i],
                              data.get('Yaw_Antebrazo_Izquierdo', pd.Series([0]*len(data))).iloc[i]) 
                for i in range(len(data))
            ])
            rula_data_dict['RULA_Antebrazo_Izquierdo'] = scores_total_antebrazo_izq
            grupo_a_scores['Antebrazo_Izquierdo'] = scores_total_antebrazo_izq
            all_scores_original['Antebrazo_Izquierdo'] = scores_total_antebrazo_izq

        if all(col in data.columns for col in ['Pitch_Mano_Izquierda', 'Roll_Mano_Izquierda', 'Yaw_Mano_Izquierda']):
            scores_base_muneca_izq, scores_total_muneca_izq, scores_giro_muneca_izq = zip(*[
                rula_muneca(data['Pitch_Mano_Izquierda'].iloc[i], 
                           data['Roll_Mano_Izquierda'].iloc[i],
                           data['Yaw_Mano_Izquierda'].iloc[i]) 
                for i in range(len(data))
            ])
            rula_data_dict['RULA_Muneca_Izquierda'] = scores_total_muneca_izq
            rula_data_dict['RULA_Giro_Muneca_Izquierda'] = scores_giro_muneca_izq
            grupo_a_scores['Muneca_Izquierda'] = scores_total_muneca_izq
            all_scores_original['Muneca_Izquierda'] = scores_total_muneca_izq

        # ---------------------------- APLICAR FACTORES DE ENCUESTA ----------------------------
        
        #print("🔄 Aplicando factores de encuesta a puntuaciones RULA...")
        
        # Aplicar factores según el flujo RULA:
        # - Tipo de actividad afecta a ambos grupos
        # - Fuerzas/cargas afecta principalmente al Grupo A (brazos)
        
        # Grupo A: Brazos (afectado por actividad Y cargas)
        grupo_a_ajustado = {}
        for segment, scores in grupo_a_scores.items():
            scores_array = np.array(scores)
            # Aplicar ambos factores: actividad + cargas
            scores_ajustados = np.minimum(scores_array + activity_score + load_score, 6)
            grupo_a_ajustado[segment] = scores_ajustados
            # Actualizar en los datos finales
            rula_data_dict[f'RULA_{segment}_Ajustado'] = scores_ajustados.tolist()
        
        # Grupo B: Tronco y cabeza (afectado principalmente por actividad)
        grupo_b_ajustado = {}
        for segment, scores in grupo_b_scores.items():
            scores_array = np.array(scores)
            # Aplicar solo factor de actividad
            scores_ajustados = np.minimum(scores_array + activity_score, 6)
            grupo_b_ajustado[segment] = scores_ajustados
            # Actualizar en los datos finales
            rula_data_dict[f'RULA_{segment}_Ajustado'] = scores_ajustados.tolist()

        # Combinar todos los scores ajustados
        all_scores_ajustado = {**grupo_a_ajustado, **grupo_b_ajustado}

        # ---------------------------- CALCULAR PUNTUACIONES FINALES ----------------------------
        
        # Calcular puntuaciones finales por muestra de tiempo
        puntuaciones_finales = []
        puntuaciones_finales_ajustadas = []
        
        for i in range(len(data)):
            # Obtener máxima puntuación del Grupo A (brazos) - ORIGINAL
            max_grupo_a_original = 0
            for scores in grupo_a_scores.values():
                if i < len(scores):
                    max_grupo_a_original = max(max_grupo_a_original, scores[i])
            
            # Obtener máxima puntuación del Grupo B (tronco/cabeza) - ORIGINAL
            max_grupo_b_original = 0
            for scores in grupo_b_scores.values():
                if i < len(scores):
                    max_grupo_b_original = max(max_grupo_b_original, scores[i])
            
            # Obtener máxima puntuación del Grupo A (brazos) - AJUSTADO
            max_grupo_a_ajustado = 0
            for scores in grupo_a_ajustado.values():
                if i < len(scores):
                    max_grupo_a_ajustado = max(max_grupo_a_ajustado, scores[i])
            
            # Obtener máxima puntuación del Grupo B (tronco/cabeza) - AJUSTADO
            max_grupo_b_ajustado = 0
            for scores in grupo_b_ajustado.values():
                if i < len(scores):
                    max_grupo_b_ajustado = max(max_grupo_b_ajustado, scores[i])
            
            # Puntuación final original (máximo entre grupos)
            puntuacion_final_original = max(max_grupo_a_original, max_grupo_b_original)
            
            # Puntuación final ajustada (máximo entre grupos ajustados)
            puntuacion_final_ajustada = max(max_grupo_a_ajustado, max_grupo_b_ajustado)
            
            puntuaciones_finales.append(puntuacion_final_original)
            puntuaciones_finales_ajustadas.append(puntuacion_final_ajustada)
        
        rula_data_dict['RULA_Final'] = puntuaciones_finales
        rula_data_dict['RULA_Final_Ajustado'] = puntuaciones_finales_ajustadas

        # Crear DataFrame final
        rula_data = pd.DataFrame(rula_data_dict)
        
        # Generar estadísticas con y sin ajuste de encuesta
        stats_original = generate_rula_statistics(all_scores_original)
        stats_ajustado = generate_rula_statistics(all_scores_ajustado)
        
        # Agregar estadísticas de encuesta
        stats_ajustado['_encuesta'] = {
            'activity_score': activity_score,
            'load_score': load_score,
            'survey_total': survey_total,
            'descripcion': 'Puntuaciones ajustadas por encuesta'
        }
        
        # Agregar estadísticas de puntuaciones finales
        stats_ajustado['_final_scores'] = {
            'final_original_promedio': np.mean(puntuaciones_finales),
            'final_ajustado_promedio': np.mean(puntuaciones_finales_ajustadas),
            'final_original_max': np.max(puntuaciones_finales),
            'final_ajustado_max': np.max(puntuaciones_finales_ajustadas),
            'final_original_min': np.min(puntuaciones_finales),
            'final_ajustado_min': np.min(puntuaciones_finales_ajustadas)
        }
        
        # Generar gráficos
        figures = generate_rula_plots(rula_data, data, all_scores_ajustado, stats_ajustado, survey_data)
        
        return rula_data, figures, stats_ajustado
        
    except Exception as e:
        print(f"Error en análisis RULA: {e}")
        import traceback
        traceback.print_exc()
        return pd.DataFrame(), [], {}

def generate_rula_statistics(all_scores):
    """Genera estadísticas detalladas de las puntuaciones RULA"""
    stats = {}
    for segment, scores in all_scores.items():
        scores_array = np.array(scores)
        
        # Calcular muestras en riesgo (puntuación >= 3)
        muestras_riesgo = len([s for s in scores if s >= 3])
        total_muestras = len(scores)
        
        # CONVERTIR a tipos nativos de Python para JSON
        stats[segment] = {
            'Promedio': float(np.mean(scores_array)),  # float nativo
            'Máximo': int(np.max(scores_array)),       # int nativo
            'Mínimo': int(np.min(scores_array)),       # int nativo
            'Desviación Estándar': float(np.std(scores_array)),  # float nativo
            'Muestras_Riesgo': int(muestras_riesgo),   # int nativo
            'Porcentaje Riesgo': float(muestras_riesgo / total_muestras * 100) if total_muestras > 0 else 0.0
        }
    
    return stats

def generate_rula_plots(rula_data, original_data, all_scores, stats, survey_data=None):
    """
    Genera gráficos interactivos Plotly para el análisis RULA
    """
    figures = []
    time_data = rula_data['Tiempo (s)']
    
    # CONVERTIR time_data a lista para Plotly
    time_list = time_data.tolist()
    
    # Información de encuesta para títulos
    survey_info = ""
    if survey_data and survey_data.get('total_score', 0) > 0:
        survey_info = f" (Ajustado +{survey_data.get('total_score', 0)} por encuesta)"
    
    # 1. GRÁFICO DE PUNTUACIONES RULA AJUSTADAS
    fig_scores = go.Figure()
    
    for segment, scores in all_scores.items():
        fig_scores.add_trace(go.Scatter(
            x=time_list,
            y=scores.tolist() if hasattr(scores, 'tolist') else list(scores),
            mode='lines',
            name=segment.replace('_', ' '),
            line=dict(width=2)
        ))
    
    # Agregar línea de puntuación final ajustada
    if 'RULA_Final_Ajustado' in rula_data.columns:
        fig_scores.add_trace(go.Scatter(
            x=time_list,
            y=rula_data['RULA_Final_Ajustado'],
            mode='lines',
            name='Puntuación Final Ajustada',
            line=dict(width=4, color='black', dash='dash')
        ))
    
    fig_scores.update_layout(
        title=f'Puntuaciones RULA Ajustadas{survey_info}',
        xaxis_title='Tiempo (s)',
        yaxis_title='Puntuación RULA',
        height=500,
        showlegend=True
    )
    figures.append(fig_scores)
    
    # 2. COMPARACIÓN PUNTUACIONES ORIGINALES VS AJUSTADAS
    if 'RULA_Final' in rula_data.columns and 'RULA_Final_Ajustado' in rula_data.columns:
        fig_comparison = go.Figure()
        
        fig_comparison.add_trace(go.Scatter(
            x=time_list,
            y=rula_data['RULA_Final'],
            mode='lines',
            name='Puntuación Original',
            line=dict(width=2, color='blue')
        ))
        
        fig_comparison.add_trace(go.Scatter(
            x=time_list,
            y=rula_data['RULA_Final_Ajustado'],
            mode='lines',
            name='Puntuación Ajustada',
            line=dict(width=2, color='red')
        ))
        
        fig_comparison.update_layout(
            title=f'Comparación: Puntuaciones Originales vs Ajustadas{survey_info}',
            xaxis_title='Tiempo (s)',
            yaxis_title='Puntuación RULA',
            height=500,
            showlegend=True
        )
        figures.append(fig_comparison)
    
    # 3. GRÁFICOS DE ÁNGULOS PITCH
    pitch_columns = [col for col in original_data.columns if 'Pitch' in col]
    
    if pitch_columns:
        # Grupo A: Extremidades superiores
        pitch_grupo_a = [col for col in pitch_columns if any(segment in col for segment in 
                          ['Brazo', 'Antebrazo', 'Mano', 'Muneca'])]
        
        # Grupo B: Tronco y Cabeza
        pitch_grupo_b = [col for col in pitch_columns if any(segment in col for segment in 
                          ['Pecho', 'Cabeza'])]
        
        # Gráfico Grupo A - EXTREMIDADES SUPERIORES
        if pitch_grupo_a:
            fig_pitch_grupo_a = go.Figure()
            
            for col in pitch_grupo_a:
                if col in original_data.columns:
                    pitch_data = original_data[col].tolist()
                    
                    fig_pitch_grupo_a.add_trace(go.Scatter(
                        x=time_list,
                        y=pitch_data,
                        mode='lines',
                        name=col.replace('Pitch_', ''),
                        line=dict(width=2)
                    ))
            
            fig_pitch_grupo_a.update_layout(
                title='Ángulos Pitch - Grupo A (Extremidades Superiores)',
                xaxis_title='Tiempo (s)',
                yaxis_title='Ángulo Pitch (°)',
                height=500,
                showlegend=True
            )
            figures.append(fig_pitch_grupo_a)
        
        # Gráfico Grupo B - TRONCO Y CABEZA
        if pitch_grupo_b:
            fig_pitch_grupo_b = go.Figure()
            
            for col in pitch_grupo_b:
                if col in original_data.columns:
                    pitch_data = original_data[col].tolist()
                    
                    fig_pitch_grupo_b.add_trace(go.Scatter(
                        x=time_list,
                        y=pitch_data,
                        mode='lines',
                        name=col.replace('Pitch_', ''),
                        line=dict(width=2)
                    ))
            
            fig_pitch_grupo_b.update_layout(
                title='Ángulos Pitch - Grupo B (Tronco y Cabeza)',
                xaxis_title='Tiempo (s)',
                yaxis_title='Ángulo Pitch (°)',
                height=500,
                showlegend=True
            )
            figures.append(fig_pitch_grupo_b)
    
    # 4. HISTOGRAMA DE PUNTUACIONES RULA AJUSTADAS
    fig_hist = go.Figure()
    
    for segment, scores in all_scores.items():
        fig_hist.add_trace(go.Histogram(
            x=scores.tolist() if hasattr(scores, 'tolist') else list(scores),
            name=segment.replace('_', ' '),
            opacity=0.7,
            nbinsx=6
        ))
    
    fig_hist.update_layout(
        title=f'Distribución de Puntuaciones RULA Ajustadas{survey_info}',
        xaxis_title='Puntuación RULA',
        yaxis_title='Frecuencia',
        barmode='overlay',
        height=500
    )
    figures.append(fig_hist)
    
    # 5. GRÁFICO DE CALOR TEMPORAL
    scores_matrix = []
    labels = []
    for segment, scores in all_scores.items():
        scores_matrix.append(scores.tolist() if hasattr(scores, 'tolist') else list(scores))
        labels.append(segment.replace('_', ' '))
    
    if scores_matrix and len(scores_matrix[0]) > 0:
        fig_heatmap = go.Figure(data=go.Heatmap(
            z=scores_matrix,
            x=time_list,
            y=labels,
            colorscale=['#00FF00', '#FFFF00', '#FFA500', '#FF0000'],
            zmin=1,
            zmax=6
        ))
        
        fig_heatmap.update_layout(
            title=f'Mapa de Calor - Puntuaciones RULA Ajustadas{survey_info}',
            xaxis_title='Tiempo (s)',
            yaxis_title='Segmento Corporal',
            height=500
        )
        figures.append(fig_heatmap)
    
    # 6. GRÁFICO DE ESTADÍSTICAS RESUMEN
    stats_data = []
    for segment, segment_stats in stats.items():
        if not segment.startswith('_'):
            stats_data.append({
                'Segmento': segment.replace('_', ' '),
                'Promedio': segment_stats['Promedio'],
                'Máximo': segment_stats['Máximo'],
                'Riesgo (%)': segment_stats['Porcentaje Riesgo']
            })
    
    if stats_data:
        fig_stats = go.Figure()
        
        fig_stats.add_trace(go.Bar(
            name='Promedio', 
            x=[s['Segmento'] for s in stats_data],
            y=[s['Promedio'] for s in stats_data],
            marker_color='blue'
        ))
        
        fig_stats.add_trace(go.Bar(
            name='Máximo', 
            x=[s['Segmento'] for s in stats_data],
            y=[s['Máximo'] for s in stats_data],
            marker_color='red'
        ))
        
        fig_stats.add_trace(go.Bar(
            name='Riesgo %', 
            x=[s['Segmento'] for s in stats_data],
            y=[s['Riesgo (%)'] for s in stats_data],
            marker_color='orange'
        ))
        
        fig_stats.update_layout(
            title=f'Estadísticas RULA por Segmento{survey_info}',
            xaxis_title='Segmento Corporal',
            yaxis_title='Valor',
            barmode='group',
            height=500
        )
        figures.append(fig_stats)
    
    return figures