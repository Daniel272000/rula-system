// Inicialización al cargar la página
document.addEventListener('DOMContentLoaded', function() {
    // Conectar a SocketIO para updates en vivo
    const socket = io(); // De CDN en base.html

    socket.on('connect', function() {
        console.log('Conectado a SocketIO');
    });

    // === NUEVOS EVENTOS SOCKET PARA LOS 3 MODOS ===
    
    // Timer para captura continua
    socket.on('timer_update', function(data) {
        const timerEl = document.getElementById('capture-timer');
        const progressEl = document.getElementById('global-progress');
        
        if (timerEl) {
            timerEl.textContent = data.elapsed_time;
            timerEl.className = 'text-success fw-bold'; // Verde para indicar activo
        }
        
        if (progressEl) {
            progressEl.style.width = data.progress + '%';
            progressEl.textContent = 'Captura en curso';
        }
    });

    // Estados de captura
    socket.on('capture_started', function(data) {
        showNotification('🎯 Captura continua iniciada', 'success');
        updateButtonStates('capture_started');
    });

    socket.on('capture_stopped', function(data) {
        showNotification('🛑 Captura detenida: ' + data.message, 'info');
        updateButtonStates('capture_stopped');
    });

    socket.on('collection_complete', function(data) {
        showNotification('✅ ' + data.message, 'success');
        updateButtonStates('collection_complete');
    });

    // Estados de calibración
    socket.on('calibration_status', function(data) {
        if (data.status === 'started') {
            showNotification('🔧 Calibración iniciada: ' + data.message, 'warning');
            updateButtonStates('calibration_started');
        } else if (data.status === 'completed') {
            showNotification('✅ Calibración completada', 'success');
            updateButtonStates('calibration_completed');
        } else if (data.status === 'error') {
            showNotification('❌ Error en calibración: ' + data.message, 'error');
            updateButtonStates('calibration_error');
        }
    });

    // Estados de reenvío
    socket.on('resend_status', function(data) {
        if (data.status === 'started') {
            showNotification('📤 Reenvío de datos iniciado', 'info');
            updateButtonStates('resend_started');
        } else if (data.status === 'completed') {
            showNotification('✅ Reenvío completado: ' + data.message, 'success');
            updateButtonStates('resend_completed');
        } else if (data.status === 'timeout') {
            showNotification('⚠️ Reenvío incompleto: ' + data.message, 'warning');
            updateButtonStates('resend_timeout');
        } else if (data.status === 'error') {
            showNotification('❌ Error en reenvío: ' + data.message, 'error');
            updateButtonStates('resend_error');
        }
    });

    // Calibration updates individuales
    socket.on('calibration_update', function(data) {
        const sensor = data.sensor;
        const status = data.status;
        
        // Actualizar estado específico del sensor en calibración
        const statusEl = document.getElementById(`status-${sensor}`);
        if (statusEl) {
            statusEl.textContent = 'Calibrando: ' + status;
            statusEl.className = 'status status-calibrating';
        }
    });

    // === FUNCIONES DE CONTROL DE BOTONES ===

    function updateButtonStates(state) {
        const startBtn = document.getElementById('startContinuousBtn');
        const stopBtn = document.getElementById('stopCaptureBtn');
        const calibrateBtn = document.getElementById('calibrateBtn');
        const resendBtn = document.getElementById('resendBtn');
        const timerSection = document.getElementById('timerSection');
        const stopSection = document.getElementById('stopSection');

        switch(state) {
            case 'capture_started':
                if (startBtn) startBtn.disabled = true;
                if (calibrateBtn) calibrateBtn.disabled = true;
                if (resendBtn) resendBtn.disabled = true;
                if (stopBtn) stopBtn.disabled = false;
                if (stopSection) stopSection.style.display = 'block';
                if (timerSection) timerSection.style.display = 'block';
                break;
                
            case 'capture_stopped':
            case 'collection_complete':
                if (startBtn) startBtn.disabled = false;
                if (calibrateBtn) calibrateBtn.disabled = false;
                if (resendBtn) resendBtn.disabled = false;
                if (stopBtn) stopBtn.disabled = true;
                if (stopSection) stopSection.style.display = 'none';
                if (timerSection) timerSection.style.display = 'none';
                break;
                
            case 'calibration_started':
                if (startBtn) startBtn.disabled = true;
                if (calibrateBtn) calibrateBtn.disabled = true;
                if (resendBtn) resendBtn.disabled = true;
                if (stopBtn) stopBtn.disabled = true;
                break;
                
            case 'calibration_completed':
            case 'calibration_error':
                if (startBtn) startBtn.disabled = false;
                if (calibrateBtn) calibrateBtn.disabled = false;
                if (resendBtn) resendBtn.disabled = false;
                break;
                
            case 'resend_started':
                if (startBtn) startBtn.disabled = true;
                if (calibrateBtn) calibrateBtn.disabled = true;
                if (resendBtn) resendBtn.disabled = true;
                break;
                
            case 'resend_completed':
            case 'resend_timeout':
            case 'resend_error':
                if (startBtn) startBtn.disabled = false;
                if (calibrateBtn) calibrateBtn.disabled = false;
                if (resendBtn) resendBtn.disabled = false;
                break;
        }
    }

    // === LISTENERS PARA LOS BOTONES (si existen en el DOM) ===

    // Captura continua
    const startContinuousBtn = document.getElementById('startContinuousBtn');
    if (startContinuousBtn) {
        startContinuousBtn.addEventListener('click', function() {
            if (confirm('¿Iniciar captura continua? Los sensores comenzarán a capturar datos hasta que se detengan manualmente.')) {
                socket.emit('start_continuous_capture');
                showLoading(this, 'Iniciando captura...');
            }
        });
    }

    // Detener captura
    const stopCaptureBtn = document.getElementById('stopCaptureBtn');
    if (stopCaptureBtn) {
        stopCaptureBtn.addEventListener('click', function() {
            socket.emit('stop_continuous_capture');
            showLoading(this, 'Deteniendo...');
        });
    }

    // Calibrar sensores
    const calibrateBtn = document.getElementById('calibrateBtn');
    if (calibrateBtn) {
        calibrateBtn.addEventListener('click', function() {
            if (confirm('¿Calibrar todos los sensores? Esto tomará aproximadamente 5 minutos. Asegúrate de que los sensores estén en superficie plana.')) {
                socket.emit('calibrate_sensors');
                showLoading(this, 'Calibrando...');
            }
        });
    }

    // Reenviar datos
    const resendBtn = document.getElementById('resendBtn');
    if (resendBtn) {
        resendBtn.addEventListener('click', function() {
            if (confirm('¿Reenviar datos de todos los sensores conectados?')) {
                socket.emit('resend_data');
                showLoading(this, 'Reenviando...');
            }
        });
    }

    // === CÓDIGO EXISTENTE (mantener pero actualizar) ===

    // Evento para updates de sensores (de mqtt_collector.py via emit_status)
    socket.on('sensor_update', function(data) {
        const sensor = data.sensor;
        const status = data.status;
        const chunks = data.chunks || 0;

        // Actualizar status en card
        const statusEl = document.getElementById(`status-${sensor}`);
        const chunksEl = document.getElementById(`chunks-${sensor}`);
        const progressEl = document.getElementById(`progress-${sensor}`);
        const cardEl = document.getElementById(`card-${sensor}`);

        if (statusEl) {
            statusEl.textContent = status.charAt(0).toUpperCase() + status.slice(1);
            
            // Actualizar clases CSS según estado
            if (status.includes('Calibración')) {
                statusEl.className = 'status status-calibrating';
            } else if (status.includes('Error')) {
                statusEl.className = 'status status-error';
            } else if (status.includes('Conectado') || status.includes('Online')) {
                statusEl.className = 'status status-connected';
            } else if (status.includes('Recibiendo')) {
                statusEl.className = 'status status-receiving';
            } else if (status.includes('completo')) {
                statusEl.className = 'status status-complete';
            } else {
                statusEl.className = 'status status-default';
            }
        }

        if (chunksEl) {
            chunksEl.textContent = chunks;
        }

        // Progreso: Basado en chunks
        if (progressEl) {
            const progressPercent = Math.min((chunks / 20) * 100, 100); // Aumentado a 20 chunks max
            progressEl.style.width = progressPercent + '%';
            progressEl.setAttribute('aria-valuenow', progressPercent);
        }

        // Animación: Fade-in si completado
        if (status.includes('completo')) {
            cardEl.classList.add('fade-in');
        }
    });

    // Evento global para errores (de backend)
    socket.on('error', function(data) {
        showNotification('❌ Error: ' + data.msg, 'error');
    });

    // === FUNCIONES AUXILIARES ===

    function showNotification(message, type) {
        console.log(`${type.toUpperCase()}: ${message}`);
        
        // Usar tu sistema de notificaciones actual
        const alertClass = type === 'error' ? 'danger' : 
                          type === 'warning' ? 'warning' : 
                          type === 'info' ? 'info' : 'success';
        
        // Crear notificación Bootstrap
        const notificationContainer = document.getElementById('notifications') || document.body;
        const alertDiv = document.createElement('div');
        alertDiv.className = `alert alert-${alertClass} alert-dismissible fade show mt-2`;
        alertDiv.innerHTML = `
            ${message}
            <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
        `;
        notificationContainer.appendChild(alertDiv);
        
        // Auto-remover después de 5 segundos
        setTimeout(() => {
            if (alertDiv.parentNode) {
                alertDiv.remove();
            }
        }, 5000);
    }

    function showLoading(button, text) {
        const originalHTML = button.innerHTML;
        button.innerHTML = `<span class="spinner-border spinner-border-sm me-2"></span> ${text}`;
        button.disabled = true;
        
        // Restaurar después de 3 segundos (como fallback)
        setTimeout(() => {
            button.innerHTML = originalHTML;
            button.disabled = false;
        }, 3000);
    }

    // Plotly: Renderizar gráficos desde JSON (en /results) - MANTENER
    const plotlyDivs = document.querySelectorAll('[data-plotly]');
    plotlyDivs.forEach(function(div) {
        const figJson = div.getAttribute('data-plotly');
        if (figJson) {
            const figure = JSON.parse(figJson);
            Plotly.newPlot(div.id, figure.data, figure.layout);
        }
    });

    // Validación de formularios (e.g., config) - MANTENER
    const forms = document.querySelectorAll('form');
    forms.forEach(function(form) {
        form.addEventListener('submit', function(e) {
            const captureTime = document.querySelector('input[name="capture_time"]');
            if (captureTime && (captureTime.value < 5 || captureTime.value > 300)) {
                e.preventDefault();
                showNotification('Tiempo de captura debe ser entre 5 y 300 segundos.', 'error');
            }
        });
    });
});

// Función utilitaria: Actualizar progreso global (para procesamiento)
function updateGlobalProgress(percent) {
    const globalProgress = document.getElementById('global-progress');
    if (globalProgress) {
        globalProgress.style.width = percent + '%';
        globalProgress.textContent = percent + '%';
    }
}