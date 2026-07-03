/**
 * Drone Filo Yönetim Sistemi — Frontend JavaScript
 * Canvas tabanlı 2D harita, API iletişimi, canlı güncelleme
 */

// ==========================================
// GLOBAL STATE
// ==========================================
const state = {
    drones: [],
    logs: [],
    autoSimInterval: null,
    lastLogCount: 0,
    mapOffset: { x: 0, y: 0 },
    mapScale: 3.0,
    isDragging: false,
    dragStart: { x: 0, y: 0 },
    mousePos: { x: 0, y: 0 },
    droneTrails: {},  // drone id -> [{x, y}]
};

// ==========================================
// API HELPERS
// ==========================================
async function apiGet(url) {
    const res = await fetch(url);
    return res.json();
}

async function apiPost(url, data = {}) {
    const res = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data)
    });
    return res.json();
}

// ==========================================
// TOAST NOTIFICATIONS
// ==========================================
function showToast(message, type = 'info') {
    const container = document.getElementById('toastContainer');
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.textContent = message;
    container.appendChild(toast);

    setTimeout(() => {
        toast.style.animation = 'toastOut 0.3s ease-in forwards';
        setTimeout(() => toast.remove(), 300);
    }, 3500);
}

// ==========================================
// FLEET DATA
// ==========================================
async function refreshFleet() {
    try {
        const data = await apiGet('/api/fleet');
        state.drones = data.drones || [];
        updateHeaderStats();
        renderDroneCards();
        renderMap();
    } catch (e) {
        console.error('Fleet refresh error:', e);
    }
}

async function refreshLogs() {
    try {
        const data = await apiGet('/api/logs?count=200');
        const logs = data.logs || [];
        if (logs.length !== state.lastLogCount) {
            state.logs = logs;
            state.lastLogCount = logs.length;
            renderLogs();
        }
    } catch (e) {
        console.error('Log refresh error:', e);
    }
}

// ==========================================
// HEADER STATS
// ==========================================
function updateHeaderStats() {
    const total = state.drones.length;
    const active = state.drones.filter(d => d.statusEnum === 1).length;
    const idle = state.drones.filter(d => d.statusEnum === 0).length;
    const lowBat = state.drones.filter(d => d.statusEnum === 2).length;

    document.getElementById('statTotal').textContent = total;
    document.getElementById('statActive').textContent = active;
    document.getElementById('statIdle').textContent = idle;
    document.getElementById('statLowBat').textContent = lowBat;
}

// ==========================================
// DRONE CARDS (RIGHT PANEL)
// ==========================================
function renderDroneCards() {
    const container = document.getElementById('droneList');

    if (state.drones.length === 0) {
        container.innerHTML = `
            <div class="empty-state">
                <div class="empty-state-icon">🛸</div>
                <div class="empty-state-text">Filoda kayıtlı drone bulunmuyor.<br>Sol panelden yeni drone ekleyebilirsiniz.</div>
            </div>
        `;
        return;
    }

    container.innerHTML = state.drones.map(drone => {
        const statusClass = drone.statusEnum === 0 ? 'idle' : drone.statusEnum === 1 ? 'mission' : 'lowbat';
        const cardStatusClass = drone.statusEnum === 0 ? 'status-idle' : drone.statusEnum === 1 ? 'status-mission' : 'status-lowbat';
        const typeClass = drone.type === 'RECON' ? 'recon' : 'cargo';
        const typeLabel = drone.type === 'RECON' ? '🔍 Keşif' : '📦 Kargo';
        const batteryClass = drone.battery > 50 ? 'high' : drone.battery > 20 ? 'medium' : 'low';

        let extraInfo = '';
        if (drone.type === 'RECON') {
            extraInfo = `
                <div class="telemetry-item">
                    <span class="telemetry-label">Kamera</span>
                    <span class="telemetry-value">${drone.cameraResolution || '-'}</span>
                </div>
                <div class="telemetry-item">
                    <span class="telemetry-label">Gece Görüş</span>
                    <span class="telemetry-value">${drone.hasNightVision ? '✅ Var' : '❌ Yok'}</span>
                </div>
            `;
        } else {
            extraInfo = `
                <div class="telemetry-item">
                    <span class="telemetry-label">Kapasite</span>
                    <span class="telemetry-value">${drone.cargoCapacity || 0} kg</span>
                </div>
                <div class="telemetry-item">
                    <span class="telemetry-label">Yük</span>
                    <span class="telemetry-value">${drone.currentCargoWeight || 0} kg</span>
                </div>
            `;
        }

        return `
            <div class="drone-card ${cardStatusClass}">
                <div class="drone-card-header">
                    <div>
                        <div class="drone-card-id">Drone #${drone.id}</div>
                        <div class="drone-card-model">${drone.model}</div>
                    </div>
                    <span class="drone-card-type ${typeClass}">${typeLabel}</span>
                </div>
                <span class="drone-card-status ${statusClass}">
                    <span class="stat-dot ${statusClass === 'mission' ? 'active' : statusClass === 'idle' ? 'idle' : 'low'}"></span>
                    ${drone.status}
                </span>
                <div class="battery-bar-container">
                    <div class="battery-label">
                        <span>Batarya</span>
                        <span>%${Math.round(drone.battery)}</span>
                    </div>
                    <div class="battery-bar">
                        <div class="battery-fill ${batteryClass}" style="width: ${drone.battery}%"></div>
                    </div>
                </div>
                <div class="telemetry-grid">
                    <div class="telemetry-item">
                        <span class="telemetry-label">Konum X</span>
                        <span class="telemetry-value">${drone.x.toFixed(1)}</span>
                    </div>
                    <div class="telemetry-item">
                        <span class="telemetry-label">Konum Y</span>
                        <span class="telemetry-value">${drone.y.toFixed(1)}</span>
                    </div>
                    <div class="telemetry-item">
                        <span class="telemetry-label">Hız</span>
                        <span class="telemetry-value">${drone.speed} m/s</span>
                    </div>
                    <div class="telemetry-item">
                        <span class="telemetry-label">İrtifa</span>
                        <span class="telemetry-value">${drone.altitude} m</span>
                    </div>
                    ${extraInfo}
                </div>
                ${drone.currentTask !== 'Yok' ? `
                    <div class="drone-task">
                        📋 ${drone.currentTask}
                        ${drone.statusEnum === 1 ? ` → (${drone.targetX}, ${drone.targetY})` : ''}
                    </div>
                ` : ''}
            </div>
        `;
    }).join('');
}

// ==========================================
// LOG CONSOLE
// ==========================================
function renderLogs() {
    const container = document.getElementById('logBody');
    const wasScrolledToBottom = container.scrollHeight - container.scrollTop - container.clientHeight < 30;

    container.innerHTML = state.logs.map(log => `
        <div class="log-entry">
            <span class="log-timestamp">${log.timestamp}</span>
            <span class="log-level ${log.level}">[${log.level}]</span>
            <span class="log-message">${log.message}</span>
        </div>
    `).join('');

    if (wasScrolledToBottom) {
        container.scrollTop = container.scrollHeight;
    }
}

// ==========================================
// CANVAS MAP
// ==========================================
function initMap() {
    const canvas = document.getElementById('droneMap');
    const wrapper = canvas.parentElement;

    function resize() {
        canvas.width = wrapper.clientWidth;
        canvas.height = wrapper.clientHeight;
        renderMap();
    }

    window.addEventListener('resize', resize);
    resize();

    // Pan & Zoom
    canvas.addEventListener('wheel', (e) => {
        e.preventDefault();
        const zoomFactor = e.deltaY > 0 ? 0.9 : 1.1;
        state.mapScale = Math.max(0.3, Math.min(20, state.mapScale * zoomFactor));
        renderMap();
    });

    canvas.addEventListener('mousedown', (e) => {
        state.isDragging = true;
        state.dragStart = { x: e.clientX - state.mapOffset.x, y: e.clientY - state.mapOffset.y };
        canvas.style.cursor = 'grabbing';
    });

    canvas.addEventListener('mousemove', (e) => {
        const rect = canvas.getBoundingClientRect();
        const mx = e.clientX - rect.left;
        const my = e.clientY - rect.top;

        // Calculate world coordinates for display
        const worldX = (mx - canvas.width / 2 - state.mapOffset.x) / state.mapScale;
        const worldY = -(my - canvas.height / 2 - state.mapOffset.y) / state.mapScale;
        document.getElementById('coordDisplay').textContent = `X: ${worldX.toFixed(1)}  Y: ${worldY.toFixed(1)}`;

        if (state.isDragging) {
            state.mapOffset.x = e.clientX - state.dragStart.x;
            state.mapOffset.y = e.clientY - state.dragStart.y;
            renderMap();
        }
    });

    canvas.addEventListener('mouseup', () => {
        state.isDragging = false;
        canvas.style.cursor = 'crosshair';
    });

    canvas.addEventListener('mouseleave', () => {
        state.isDragging = false;
        canvas.style.cursor = 'crosshair';
    });
}

function renderMap() {
    const canvas = document.getElementById('droneMap');
    const ctx = canvas.getContext('2d');
    const w = canvas.width;
    const h = canvas.height;

    // Clear
    ctx.clearRect(0, 0, w, h);

    // Background
    const bgGrad = ctx.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, Math.max(w, h) * 0.7);
    bgGrad.addColorStop(0, '#0f172a');
    bgGrad.addColorStop(1, '#020617');
    ctx.fillStyle = bgGrad;
    ctx.fillRect(0, 0, w, h);

    ctx.save();
    ctx.translate(w / 2 + state.mapOffset.x, h / 2 + state.mapOffset.y);

    // Grid
    drawGrid(ctx, w, h);

    // Draw drone trails, targets, and drones
    state.drones.forEach(drone => {
        // Update trail
        if (!state.droneTrails[drone.id]) {
            state.droneTrails[drone.id] = [];
        }
        const trail = state.droneTrails[drone.id];
        const sx = drone.x * state.mapScale;
        const sy = -drone.y * state.mapScale;

        if (trail.length === 0 || Math.abs(trail[trail.length - 1].x - sx) > 0.01 || Math.abs(trail[trail.length - 1].y - sy) > 0.01) {
            trail.push({ x: sx, y: sy });
            if (trail.length > 200) trail.shift();
        }

        // Draw trail
        if (trail.length > 1) {
            ctx.beginPath();
            ctx.moveTo(trail[0].x, trail[0].y);
            for (let i = 1; i < trail.length; i++) {
                ctx.lineTo(trail[i].x, trail[i].y);
            }
            ctx.strokeStyle = drone.type === 'RECON'
                ? 'rgba(59, 130, 246, 0.25)'
                : 'rgba(168, 85, 247, 0.25)';
            ctx.lineWidth = 2;
            ctx.stroke();
        }

        // Draw target line + target marker
        if (drone.statusEnum === 1) {
            const tx = drone.targetX * state.mapScale;
            const ty = -drone.targetY * state.mapScale;

            // Dashed line to target
            ctx.beginPath();
            ctx.setLineDash([6, 4]);
            ctx.moveTo(sx, sy);
            ctx.lineTo(tx, ty);
            ctx.strokeStyle = 'rgba(245, 158, 11, 0.4)';
            ctx.lineWidth = 1.5;
            ctx.stroke();
            ctx.setLineDash([]);

            // Target marker
            ctx.beginPath();
            ctx.arc(tx, ty, 8, 0, Math.PI * 2);
            ctx.strokeStyle = '#f59e0b';
            ctx.lineWidth = 2;
            ctx.stroke();

            // Crosshair
            ctx.beginPath();
            ctx.moveTo(tx - 12, ty);
            ctx.lineTo(tx + 12, ty);
            ctx.moveTo(tx, ty - 12);
            ctx.lineTo(tx, ty + 12);
            ctx.strokeStyle = 'rgba(245, 158, 11, 0.5)';
            ctx.lineWidth = 1;
            ctx.stroke();
        }

        // Draw drone
        drawDrone(ctx, drone, sx, sy);
    });

    // Origin marker
    ctx.beginPath();
    ctx.arc(0, 0, 4, 0, Math.PI * 2);
    ctx.fillStyle = 'rgba(255, 255, 255, 0.3)';
    ctx.fill();

    ctx.restore();
}

function drawGrid(ctx, w, h) {
    const scale = state.mapScale;
    const ox = state.mapOffset.x;
    const oy = state.mapOffset.y;

    // Calculate grid spacing that looks good at current zoom
    let gridSize = 50;
    if (scale < 1) gridSize = 200;
    else if (scale < 2) gridSize = 100;
    else if (scale < 5) gridSize = 50;
    else if (scale < 10) gridSize = 20;
    else gridSize = 10;

    const gridPixels = gridSize * scale;

    // Horizontal and vertical lines
    const startX = -(w / 2 + ox);
    const startY = -(h / 2 + oy);

    ctx.strokeStyle = 'rgba(255, 255, 255, 0.04)';
    ctx.lineWidth = 0.5;

    const minX = Math.floor(startX / gridPixels) * gridPixels;
    const maxX = minX + w + gridPixels * 2;

    for (let x = minX; x <= maxX; x += gridPixels) {
        ctx.beginPath();
        ctx.moveTo(x, startY);
        ctx.lineTo(x, startY + h + gridPixels);
        ctx.stroke();
    }

    const minY = Math.floor(startY / gridPixels) * gridPixels;
    const maxY = minY + h + gridPixels * 2;

    for (let y = minY; y <= maxY; y += gridPixels) {
        ctx.beginPath();
        ctx.moveTo(startX, y);
        ctx.lineTo(startX + w + gridPixels, y);
        ctx.stroke();
    }

    // Axis lines
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.12)';
    ctx.lineWidth = 1;

    // X axis
    ctx.beginPath();
    ctx.moveTo(startX, 0);
    ctx.lineTo(startX + w + gridPixels, 0);
    ctx.stroke();

    // Y axis
    ctx.beginPath();
    ctx.moveTo(0, startY);
    ctx.lineTo(0, startY + h + gridPixels);
    ctx.stroke();

    // Axis labels
    ctx.fillStyle = 'rgba(255, 255, 255, 0.2)';
    ctx.font = '10px Inter';
    ctx.textAlign = 'center';

    for (let x = minX; x <= maxX; x += gridPixels) {
        const worldX = Math.round(x / scale);
        if (worldX !== 0) {
            ctx.fillText(worldX.toString(), x, 14);
        }
    }

    ctx.textAlign = 'left';
    for (let y = minY; y <= maxY; y += gridPixels) {
        const worldY = Math.round(-y / scale);
        if (worldY !== 0) {
            ctx.fillText(worldY.toString(), 6, y - 4);
        }
    }
}

function drawDrone(ctx, drone, sx, sy) {
    const isRecon = drone.type === 'RECON';
    const isActive = drone.statusEnum === 1;
    const isLowBat = drone.statusEnum === 2;

    const mainColor = isLowBat ? '#ef4444' : (isRecon ? '#3b82f6' : '#a855f7');
    const glowColor = isLowBat ? 'rgba(239,68,68,0.3)' : (isRecon ? 'rgba(59,130,246,0.3)' : 'rgba(168,85,247,0.3)');

    // Glow effect
    if (isActive || isLowBat) {
        const pulsePhase = (Date.now() % 2000) / 2000;
        const pulseSize = 18 + Math.sin(pulsePhase * Math.PI * 2) * 6;

        ctx.beginPath();
        ctx.arc(sx, sy, pulseSize, 0, Math.PI * 2);
        ctx.fillStyle = glowColor;
        ctx.fill();
    }

    // Outer ring
    ctx.beginPath();
    ctx.arc(sx, sy, 12, 0, Math.PI * 2);
    ctx.fillStyle = 'rgba(0,0,0,0.6)';
    ctx.fill();
    ctx.strokeStyle = mainColor;
    ctx.lineWidth = 2;
    ctx.stroke();

    // Inner drone icon
    ctx.beginPath();
    ctx.arc(sx, sy, 6, 0, Math.PI * 2);
    ctx.fillStyle = mainColor;
    ctx.fill();

    // Drone icon (propellers)
    ctx.strokeStyle = mainColor;
    ctx.lineWidth = 1.5;
    const armLength = 9;
    const angles = isRecon ? [0.785, 2.356, 3.927, 5.498] : [0, 1.571, 3.142, 4.712];

    angles.forEach(angle => {
        const ax = sx + Math.cos(angle) * armLength;
        const ay = sy + Math.sin(angle) * armLength;
        ctx.beginPath();
        ctx.moveTo(sx, sy);
        ctx.lineTo(ax, ay);
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(ax, ay, 3, 0, Math.PI * 2);
        ctx.strokeStyle = mainColor;
        ctx.lineWidth = 1;
        ctx.stroke();
    });

    // ID label
    ctx.fillStyle = '#fff';
    ctx.font = 'bold 10px Inter';
    ctx.textAlign = 'center';
    ctx.fillText(`#${drone.id}`, sx, sy - 18);

    // Battery indicator below
    const batWidth = 24;
    const batX = sx - batWidth / 2;
    const batY = sy + 17;
    ctx.fillStyle = 'rgba(0,0,0,0.5)';
    ctx.fillRect(batX, batY, batWidth, 4);
    const batColor = drone.battery > 50 ? '#10b981' : drone.battery > 20 ? '#f59e0b' : '#ef4444';
    ctx.fillStyle = batColor;
    ctx.fillRect(batX, batY, batWidth * (drone.battery / 100), 4);
}

// ==========================================
// ACTIONS
// ==========================================
async function addDrone() {
    const typeSelect = document.getElementById('addDroneType');
    const droneType = typeSelect.value;
    const id = parseInt(document.getElementById('addDroneId').value);
    const model = document.getElementById('addDroneModel').value.trim();

    if (!id || id < 1) {
        showToast('Geçerli bir Drone ID girin!', 'error');
        return;
    }
    if (!model) {
        showToast('Model adı boş olamaz!', 'error');
        return;
    }

    const payload = { type: droneType, id, model };

    if (droneType === 'RECON') {
        payload.cameraResolution = document.getElementById('addCameraRes').value || '1080p';
        payload.hasNightVision = document.getElementById('addNightVision').checked;
    } else {
        payload.cargoCapacity = parseFloat(document.getElementById('addCargoCap').value) || 10;
        payload.currentCargoWeight = parseFloat(document.getElementById('addCargoWeight').value) || 0;
    }

    const result = await apiPost('/api/drone/add', payload);
    if (result.success) {
        showToast(result.message, 'success');
        // Clear form
        document.getElementById('addDroneId').value = '';
        document.getElementById('addDroneModel').value = '';
        await refreshFleet();
        await refreshLogs();
    } else {
        showToast(result.error || 'Hata oluştu!', 'error');
    }
}

async function assignTask() {
    const droneId = parseInt(document.getElementById('taskDroneId').value);
    const taskName = document.getElementById('taskName').value.trim();
    const targetX = parseFloat(document.getElementById('taskTargetX').value);
    const targetY = parseFloat(document.getElementById('taskTargetY').value);
    const targetSpeed = parseFloat(document.getElementById('taskSpeed').value);
    const targetAlt = parseFloat(document.getElementById('taskAltitude').value);

    if (!droneId || droneId < 1) {
        showToast('Geçerli bir Drone ID girin!', 'error');
        return;
    }
    if (!taskName) {
        showToast('Görev adı boş olamaz!', 'error');
        return;
    }

    const payload = {
        taskName,
        targetX: targetX || 0,
        targetY: targetY || 0,
        targetSpeed: targetSpeed || 10,
        targetAltitude: targetAlt || 50
    };

    // Check if cargo loading is requested
    const loadCargoCheck = document.getElementById('taskLoadCargo');
    if (loadCargoCheck && loadCargoCheck.checked) {
        payload.loadCargo = true;
        payload.cargoWeight = parseFloat(document.getElementById('taskCargoWeight').value) || 0;
    }

    const result = await apiPost(`/api/drone/${droneId}/task`, payload);
    if (result.success) {
        showToast(result.message, 'success');
        await refreshFleet();
        await refreshLogs();
    } else {
        showToast(result.error || 'Görev atanamadı!', 'error');
    }
}

async function simulateSteps() {
    const steps = parseInt(document.getElementById('simSteps').value) || 1;
    const result = await apiPost('/api/simulate', { steps });
    if (result.success) {
        showToast(result.message, 'success');
        state.drones = result.drones || state.drones;
        updateHeaderStats();
        renderDroneCards();
        renderMap();
        await refreshLogs();
    } else {
        showToast(result.error || 'Simülasyon hatası!', 'error');
    }
}

async function chargeAll() {
    const result = await apiPost('/api/charge-all');
    if (result.success) {
        showToast(result.message, 'success');
        await refreshFleet();
        await refreshLogs();
    } else {
        showToast(result.error || 'Şarj hatası!', 'error');
    }
}

async function saveState() {
    const result = await apiPost('/api/save');
    if (result.success) {
        showToast(result.message, 'success');
        await refreshLogs();
    } else {
        showToast(result.error || 'Kayıt hatası!', 'error');
    }
}

function clearLogs() {
    document.getElementById('logBody').innerHTML = '';
}

// ==========================================
// AUTO SIMULATION
// ==========================================
function toggleAutoSim() {
    const toggle = document.getElementById('autoSimToggle');
    if (toggle.checked) {
        state.autoSimInterval = setInterval(async () => {
            await simulateSteps();
        }, 1200);
        showToast('Otomatik simülasyon başlatıldı', 'info');
    } else {
        if (state.autoSimInterval) {
            clearInterval(state.autoSimInterval);
            state.autoSimInterval = null;
        }
        showToast('Otomatik simülasyon durduruldu', 'info');
    }
}

// ==========================================
// TAB SYSTEM
// ==========================================
function switchTab(tabName) {
    document.querySelectorAll('.tab-btn').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.tab === tabName);
    });
    document.querySelectorAll('.tab-content').forEach(content => {
        content.classList.toggle('active', content.id === `tab-${tabName}`);
    });
}

// ==========================================
// CONDITIONAL FIELDS
// ==========================================
function onDroneTypeChange() {
    const type = document.getElementById('addDroneType').value;
    document.getElementById('reconFields').classList.toggle('visible', type === 'RECON');
    document.getElementById('cargoFields').classList.toggle('visible', type === 'CARGO');
}

function onLoadCargoChange() {
    const checked = document.getElementById('taskLoadCargo').checked;
    document.getElementById('cargoWeightField').classList.toggle('visible', checked);
}

// ==========================================
// ANIMATION LOOP
// ==========================================
function animationLoop() {
    // Re-render map for pulse animations
    if (state.drones.some(d => d.statusEnum === 1 || d.statusEnum === 2)) {
        renderMap();
    }
    requestAnimationFrame(animationLoop);
}

// ==========================================
// INITIALIZATION
// ==========================================
document.addEventListener('DOMContentLoaded', async () => {
    initMap();
    await refreshFleet();
    await refreshLogs();

    // Periodic refresh
    setInterval(refreshFleet, 2000);
    setInterval(refreshLogs, 2000);

    // Animation loop
    requestAnimationFrame(animationLoop);

    // Tab click handlers
    document.querySelectorAll('.tab-btn').forEach(btn => {
        btn.addEventListener('click', () => switchTab(btn.dataset.tab));
    });

    // Initial conditional fields state
    onDroneTypeChange();
});
