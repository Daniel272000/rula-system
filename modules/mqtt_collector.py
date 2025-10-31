import paho.mqtt.client as mqtt
import pandas as pd
import json
import time
import os
from threading import Thread, Lock
import threading

class MQTTCollector:
    def __init__(self, config, socketio=None):
        self.config = config
        self.socketio = socketio
        self.data_lock = Lock()
        self.sensor_data = {sensor: [] for sensor in config['sensors']}
        self.running = False
        self.client = None
        self.calib_status = {sensor: False for sensor in config['sensors']}
        self.pong_received = {sensor: False for sensor in config['sensors']}
        self.fin_count = 0
        self.capture_start_time = None
        self.timer_running = False
        
    def on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            print("Conectado al broker MQTT")
            # Suscribirse a todos los sensores configurados
            for sensor in self.config['sensors']:
                client.subscribe(f"control/{sensor}/csv", qos=1)
                client.subscribe(f"datos/{sensor}/csv", qos=1)
                client.subscribe(f"status/{sensor}", qos=1)
                self.emit_status(sensor, "Conectado")
        else:
            print(f"Error de conexión: {rc}")
            
    def on_message(self, client, userdata, msg):
        try:
            topic = msg.topic
            payload = msg.payload.decode('utf-8', errors='ignore')
            parts = topic.split('/')
            
            if len(parts) < 2:
                return
                
            sensor = parts[1]
            if sensor not in self.config['sensors']:
                return

            # Manejar mensajes de status
            if "status" in topic:
                if payload == "ONLINE":
                    self.emit_status(sensor, "Online - Listo")
                elif payload == "PONG":
                    self.pong_received[sensor] = True
                    self.emit_status(sensor, "Respondió PONG")
                elif payload == "CALIBRATED":
                    self.calib_status[sensor] = True
                    self.emit_status(sensor, "Calibración completa")
                    if self.socketio:
                        self.socketio.emit('calibration_update', {
                            'sensor': sensor,
                            'status': 'calibrated'
                        })
                elif "ERROR" in payload:
                    self.emit_status(sensor, f"Error: {payload}")
                else:
                    try:
                        doc = json.loads(payload)
                        if "calib" in doc:
                            calib_msg = f"Calib: G{doc['calib']['gyro']} A{doc['calib']['accel']} M{doc['calib']['mag']}"
                            self.emit_status(sensor, calib_msg)
                    except json.JSONDecodeError:
                        pass

            # Manejar datos CSV
            if "datos" in topic:
                if payload == "FIN":
                    self.fin_count += 1
                    self.emit_status(sensor, "Archivo enviado completo")
                    if self.socketio:
                        self.socketio.emit('sensor_complete', {'sensor': sensor})
                    
                    # Verificar si todos los sensores han enviado FIN
                    connected_sensors = self.check_connected_sensors()
                    if self.fin_count >= len(connected_sensors):
                        print("✅ Todos los archivos recibidos")
                        if self.socketio:
                            self.socketio.emit('all_files_received', {
                                'message': f'Todos los archivos recibidos ({self.fin_count}/{len(connected_sensors)} sensores)'
                            })
                else:
                    # Procesar chunk de datos
                    if sensor not in self.sensor_data:
                        self.sensor_data[sensor] = []
                    self.sensor_data[sensor].append(payload)
                    chunks = len(self.sensor_data[sensor])
                    self.emit_status(sensor, f"Recibiendo datos ({chunks} chunks)", chunks)
                    
        except Exception as e:
            print(f"Error procesando mensaje: {e}")
    
    def emit_status(self, sensor, status, chunks=0):
        if self.socketio:
            self.socketio.emit('sensor_update', {
                'sensor': sensor, 
                'status': status, 
                'chunks': chunks
            })
    
    def timer_thread(self):
        """Hilo para mostrar el timer en tiempo real durante la captura continua"""
        self.timer_running = True
        while self.timer_running and self.running:
            if self.capture_start_time:
                elapsed = time.time() - self.capture_start_time
                if self.socketio:
                    self.socketio.emit('timer_update', {
                        'elapsed_time': f"{elapsed:.1f}s",
                        'progress': 50  # Progreso fijo para captura continua
                    })
            time.sleep(0.1)
    
    def check_connected_sensors(self):
        """Verificar qué sensores están conectados"""
        self.pong_received = {sensor: False for sensor in self.config['sensors']}
        self.client.publish("control/all/ping", "PING", qos=1)
        print("Enviado PING a todos. Esperando respuestas...")
        
        # Esperar respuestas con timeout
        start_time = time.time()
        while time.time() - start_time < 5:  # Timeout de 5 segundos
            time.sleep(1)
        
        connected = [sensor for sensor in self.config['sensors'] if self.pong_received[sensor]]
        print(f"Sensores conectados: {connected}")
        return connected
    
    def wait_for_all_fin(self, connected_sensors, timeout=60):
        """Esperar hasta que todos los sensores envíen FIN con timeout"""
        start_time = time.time()
        while time.time() - start_time < timeout and self.running:
            if self.fin_count >= len(connected_sensors):
                print("✅ Todos los archivos recibidos")
                return True
            missing = len(connected_sensors) - self.fin_count
            if missing > 0 and int(time.time() - start_time) % 5 == 0:
                print(f"Esperando FIN de {missing} sensores...")
            time.sleep(1)
        
        print(f"❌ Timeout: Recibidos solo {self.fin_count}/{len(connected_sensors)} FIN")
        return False
    
    def calibrate_all(self):
        """Calibrar todos los sensores conectados secuencialmente"""
        connected_sensors = self.check_connected_sensors()
        if not connected_sensors:
            if self.socketio:
                self.socketio.emit('calibration_status', {
                    'status': 'error', 
                    'message': 'No hay sensores conectados'
                })
            return False
            
        if self.socketio:
            self.socketio.emit('calibration_status', {
                'status': 'started', 
                'message': f'Iniciando calibración de {len(connected_sensors)} sensores'
            })
        
        for sensor in connected_sensors:
            self.calib_status[sensor] = False
            payload = json.dumps({"calibrate": 1})
            self.client.publish(f"control/{sensor}/csv", payload, qos=1)
            self.emit_status(sensor, "Iniciando calibración")
            
            # Esperar calibración con timeout
            start_time = time.time()
            while not self.calib_status[sensor] and self.running:
                if time.time() - start_time > 300:  # 5min timeout
                    self.emit_status(sensor, "Timeout en calibración")
                    break
                time.sleep(1)
                
            if self.calib_status[sensor]:
                self.emit_status(sensor, "Calibrado exitosamente")
            time.sleep(2)  # Pausa entre sensores
        
        if self.socketio:
            self.socketio.emit('calibration_status', {
                'status': 'completed', 
                'message': 'Calibración completada'
            })
        return True
    
    def resend_all(self):
        """Solicitar reenvío de datos a todos los sensores conectados"""
        connected_sensors = self.check_connected_sensors()
        if not connected_sensors:
            if self.socketio:
                self.socketio.emit('resend_status', {
                    'status': 'error', 
                    'message': 'No hay sensores conectados'
                })
            return False
            
        self.fin_count = 0
        self.sensor_data = {sensor: [] for sensor in self.config['sensors']}
        
        if self.socketio:
            self.socketio.emit('resend_status', {
                'status': 'started', 
                'message': f'Solicitando reenvío a {len(connected_sensors)} sensores'
            })
        
        for sensor in connected_sensors:
            payload = json.dumps({"resend": 1})
            self.client.publish(f"control/{sensor}/csv", payload, qos=1)
            self.emit_status(sensor, "Solicitando reenvío")
        
        # Esperar FIN de todos con timeout mejorado
        success = self.wait_for_all_fin(connected_sensors, 60)
        
        if self.socketio:
            status_msg = 'completed' if success else 'timeout'
            message = (f'Reenvío completado ({self.fin_count}/{len(connected_sensors)} sensores)' 
                      if success else f'Reenvío incompleto ({self.fin_count}/{len(connected_sensors)} sensores)')
            
            self.socketio.emit('resend_status', {
                'status': status_msg,
                'message': message
            })
        
        return success
    
    def start_collection(self):
        self.running = True
        self.client = mqtt.Client()
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        
        try:
            self.client.connect(self.config['broker_ip'], self.config['broker_port'], 60)
            self.client.loop_start()
            
            # Enviar START a todos los sensores conectados (SIN tiempo - captura continua)
            connected_sensors = self.check_connected_sensors()
            if not connected_sensors:
                if self.socketio:
                    self.socketio.emit('capture_error', {
                        'message': 'No hay sensores conectados'
                    })
                self.stop_collection()
                return
            
            self.fin_count = 0
            self.sensor_data = {sensor: [] for sensor in self.config['sensors']}
            
            for sensor in connected_sensors:
                payload = json.dumps({"start": 1})  # SIN parámetro "time" para captura continua
                self.client.publish(f"control/{sensor}/csv", payload, qos=1)
                self.emit_status(sensor, "Iniciando captura continua")
            
            if self.socketio:
                self.socketio.emit('capture_started', {
                    'message': 'Captura continua iniciada - Sensores desconectando WiFi'
                })
            
            # Timer para captura continua (muestra tiempo transcurrido)
            self.capture_start_time = time.time()
            timer_thread = threading.Thread(target=self.timer_thread, daemon=True)
            timer_thread.start()
            
            # En captura continua, NO detenemos automáticamente
            # La captura continúa hasta que el usuario llame a stop_collection()
            print("🔄 Captura continua en progreso - Esperando comando STOP...")
            
            # Mantener el loop activo para seguir recibiendo mensajes
            while self.running:
                time.sleep(1)
                
        except Exception as e:
            print(f"Error en MQTT: {e}")
            self.emit_status("system", f"Error: {e}")
            self.stop_collection()
    
    def stop_collection(self):
        """Detener captura continua y solicitar datos"""
        if not self.running:
            return
        
        print("🛑 Deteniendo captura continua...")
        self.running = False
        self.timer_running = False
        
        # Enviar STOP a todos los sensores
        self.stop_all_sensors()
        
        # Esperar un poco adicional para recepción de datos
        time.sleep(10)
        
        if self.client:
            self.client.loop_stop()
            self.client.disconnect()
        
        # Guardar datos recibidos
        self.save_data()
        
        # Notificar finalización
        if self.socketio:
            self.socketio.emit('collection_complete', {
                'message': f'Captura completada - {self.fin_count} sensores respondieron'
            })
    
    def save_data(self):
        os.makedirs('static/uploads', exist_ok=True)
        for sensor, data_list in self.sensor_data.items():
            if data_list:
                # Unir todos los chunks
                full_data = "".join(data_list)
                filename = f"static/uploads/datos_{sensor}.csv"
                with open(filename, 'w') as f:
                    f.write(full_data)
                print(f"Datos guardados: {filename}")

# Funciones de nivel módulo
def start_collection(config, socketio):
    collector = MQTTCollector(config, socketio)
    collector.start_collection()

def calibrate_sensors(config, socketio=None):
    """Función para calibrar sensores (con o sin SocketIO)"""
    collector = MQTTCollector(config, socketio)
    collector.client = mqtt.Client()
    collector.client.on_connect = collector.on_connect
    collector.client.on_message = collector.on_message
    
    try:
        collector.client.connect(config['broker_ip'], config['broker_port'], 60)
        collector.client.loop_start()
        time.sleep(2)  # Esperar conexión
        
        result = collector.calibrate_all()
        
        collector.client.loop_stop()
        collector.client.disconnect()
        return result
    except Exception as e:
        print(f"Error en calibración: {e}")
        if socketio:
            socketio.emit('calibration_status', {
                'status': 'error', 
                'message': f'Error: {e}'
            })
        return False

def resend_data(config, socketio=None):
    """Función para reenviar datos (con o sin SocketIO)"""
    collector = MQTTCollector(config, socketio)
    collector.client = mqtt.Client()
    collector.client.on_connect = collector.on_connect
    collector.client.on_message = collector.on_message
    
    try:
        collector.client.connect(config['broker_ip'], config['broker_port'], 60)
        collector.client.loop_start()
        time.sleep(2)  # Esperar conexión
        
        result = collector.resend_all()
        
        collector.client.loop_stop()
        collector.client.disconnect()
        return result
    except Exception as e:
        print(f"Error en reenvío: {e}")
        if socketio:
            socketio.emit('resend_status', {
                'status': 'error', 
                'message': f'Error: {e}'
            })
        return False

def stop_all_sensors(self):
    """Enviar STOP a todos los sensores conectados para finalizar captura continua"""
    connected_sensors = self.check_connected_sensors()
    if not connected_sensors:
        return False
    
    print("🛑 Enviando STOP a todos los sensores...")
    for sensor in connected_sensors:
        payload = json.dumps({"stop": 1})
        self.client.publish(f"control/{sensor}/csv", payload, qos=1)
        self.emit_status(sensor, "Deteniendo captura")
    
    # Esperar que todos envíen FIN
    success = self.wait_for_all_fin(connected_sensors, 60)
    
    if success:
        print("✅ Captura detenida correctamente")
        if self.socketio:
            self.socketio.emit('capture_stopped', {
                'message': f'Captura detenida - {self.fin_count} sensores respondieron'
            })
    else:
        print("⚠️ Algunos sensores no respondieron al STOP")
    
    return success

def stop_collection_command(config, socketio=None):
    """Función para detener captura continua"""
    collector = MQTTCollector(config, socketio)
    collector.client = mqtt.Client()
    collector.client.on_connect = collector.on_connect
    collector.client.on_message = collector.on_message
    
    try:
        collector.client.connect(config['broker_ip'], config['broker_port'], 60)
        collector.client.loop_start()
        time.sleep(2)  # Esperar conexión
        
        result = collector.stop_all_sensors()
        
        collector.client.loop_stop()
        collector.client.disconnect()
        return result
    except Exception as e:
        print(f"Error deteniendo captura: {e}")
        if socketio:
            socketio.emit('capture_error', {
                'message': f'Error deteniendo captura: {e}'
            })
        return False