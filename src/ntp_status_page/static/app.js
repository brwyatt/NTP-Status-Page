async function fetchTime() {
    try {
        const response = await fetch('/api/v1/time');
        const data = await response.json();
        
        const date = new Date(data.time_iso);
        
        const utcTimeString = date.toLocaleTimeString(undefined, { 
            timeZone: 'UTC', 
            hourCycle: 'h23', 
            timeZoneName: 'short',
            hour: '2-digit', 
            minute: '2-digit', 
            second: '2-digit' 
        });
        
        const localTimeString = date.toLocaleTimeString(undefined, { 
            hourCycle: 'h23', 
            timeZoneName: 'short',
            hour: '2-digit', 
            minute: '2-digit', 
            second: '2-digit' 
        });

        document.getElementById('server-time').textContent = utcTimeString;
        
        const localEl = document.getElementById('local-time');
        if (localEl) {
            localEl.textContent = `Local: ${localTimeString}`;
        }
        
        updateHostInfo(data.host);
    } catch (e) {
        console.error("Failed to fetch time", e);
    }
}

// Global history cache so renderStatus can build the mini sparklines
let globalHistoryCache = [];
let globalLocalStatus = null;
let globalLocalHost = null;
let peerVipCache = {}; // ip -> badge html

async function fetchStatus() {
    try {
        const response = await fetch('/api/v1/status');
        const data = await response.json();
        globalLocalStatus = data.status;
        globalLocalHost = data.host;
        
        updateHostInfo(data.host);
        renderStatus(data.status);
        if (currentView === 'cluster') {
            renderClusterView();
        }
    } catch (e) {
        console.error("Failed to fetch status", e);
    }
}

async function fetchHistoryAndDrawGraphs() {
    try {
        const response = await fetch('/api/v1/history');
        const data = await response.json();
        
        // Cache history for the table to use
        globalHistoryCache = data.history || [];
        globalHistoryCache.sort((a, b) => new Date(a.timestamp) - new Date(b.timestamp));
        
        // Draw source table sparklines first so they don't delay if renderGraphs is slow or errors
        document.querySelectorAll('canvas[id^="sparkline-"]').forEach(canvas => {
            const addr = canvas.getAttribute('data-address');
            if (addr) drawSparkline(canvas.id, addr);
        });
        
        renderGraphs(globalHistoryCache);
    } catch (e) {
        console.error("Failed to fetch history for graphs", e);
    }
}

function updateHostInfo(host) {
    const el = document.getElementById('host-info');
    
    let html = `<span>Host: ${host.hostname}</span>`;
    
    if (host.server_ip) {
        if (host.server_name && host.server_name !== host.server_ip) {
            html += `<br><span>Served via: ${host.server_name} (${host.server_ip})</span>`;
        } else {
            html += `<br><span>Served via: ${host.server_ip}</span>`;
        }
    }
    
    if (host.is_vip) {
        html += `<span class="vip-badge">VIP</span>`;
    }
    
    if (host.listening_ips && host.listening_ips.length > 0) {
        html += `<div class="ip-list">Listening on port 123 (or all assigned):<ul>`;
        host.listening_ips.forEach(ipInfo => {
            html += `<li>${ipInfo.ip} ${ipInfo.rdns ? `(${ipInfo.rdns})` : ''} ${ipInfo.is_vip ? '<span class="vip-badge">VIP</span>' : ''}</li>`;
        });
        html += `</ul></div>`;
    }

    
    el.innerHTML = html;
}

function isPrivateIP(ip) {
    if (!ip) return false;
    return /^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[0-1])\.)/.test(ip);
}

async function fetchSourceListeners(ip) {
    try {
        let res = await fetch(`/api/v1/cluster/nodes/${ip}/listeners`);
        if (!res.ok) return;
        let hostInfo = await res.json();
        
        let vipIps = (hostInfo.listening_ips || []).filter(item => item.is_vip);
        let badgeHtml = '';
        if (vipIps.length > 0) {
            let tooltips = vipIps.map(v => `${v.ip}${v.rdns ? ` (${v.rdns})` : ''}`).join(", ");
            badgeHtml = `<span class="vip-badge" title="Holds VIP(s): ${tooltips}">VIP</span>`;
        }
        
        peerVipCache[ip] = badgeHtml;
        let container = document.querySelector(`tr[data-source-ip="${ip}"] .vip-container`);
        if (container && container.innerHTML !== badgeHtml) {
            container.innerHTML = badgeHtml;
        }
    } catch (e) {
        // Silently ignore fetch errors for peers
    }
}

function renderStatus(status) {
    const el = document.getElementById('status-content');
    if (!status) {
        el.textContent = "No status data available yet. Waiting for backend poll...";
        return;
    }
    
    if (!status.is_running) {
        el.innerHTML = `<div style="color: #ef4444; font-weight: bold;">NTP Daemon (${status.daemon_name}) is NOT running or unreachable!</div>`;
        return;
    }
    
    let trackingHtml = '';
    if (status.tracking) {
        trackingHtml = `
            <div class="sync-health">
                <div class="health-item">
                    <span class="health-label">Daemon</span>
                    <span class="health-value">${status.daemon_name}</span>
                </div>
                <div class="health-item">
                    <span class="health-label">Reference ID</span>
                    <span class="health-value">${status.tracking.reference_id}</span>
                </div>
                <div class="health-item">
                    <span class="health-label">Stratum</span>
                    <span class="health-value">${status.tracking.stratum}</span>
                </div>
                <div class="health-item">
                    <span class="health-label">System Offset</span>
                    <span class="health-value">${(status.tracking.system_time_offset_sec * 1000).toFixed(3)} ms</span>
                </div>
                <div class="health-item">
                    <span class="health-label">RMS Offset</span>
                    <span class="health-value">${(status.tracking.rms_offset_sec * 1000).toFixed(3)} ms</span>
                </div>
                <div class="health-item">
                    <span class="health-label">Frequency</span>
                    <span class="health-value">${status.tracking.frequency_ppm.toFixed(2)} ppm</span>
                </div>
                <div class="health-item">
                    <span class="health-label">Leap Status</span>
                    <span class="health-value">${status.tracking.leap_status}</span>
                </div>
            </div>
        `;
    } else {
        trackingHtml = `
            <div style="margin-bottom: 1.5rem">
                <strong>Daemon:</strong> ${status.daemon_name}<br>
                <em>Tracking data unavailable.</em>
            </div>
        `;
    }
    
    let html = `
        ${trackingHtml}
        
        <h3>Sources</h3>
        <table>
            <thead>
                <tr>
                    <th>State</th>
                    <th>Type</th>
                    <th>Name/IP</th>
                    <th>Stratum</th>
                    <th>Poll</th>
                    <th>Reach</th>
                    <th>Last Rx</th>
                    <th>Offset</th>
                </tr>
            </thead>
            <tbody>
    `;
    
    const sparklineCanvases = [];
    
    if (status.sources && status.sources.length > 0) {
        status.sources.forEach((src, idx) => {
            let stateClass = src.state.toLowerCase();
            
            const stateLabels = {
                'selected': 'Selected (System Peer)',
                'candidate': 'Candidate',
                'unselected': 'Unselected / Backup',
                'falseticker': 'Falseticker',
                'variable': 'Variable',
                'unreachable': 'Unreachable',
                'invalid': 'Invalid',
                'discarded': 'Discarded / Unselectable'
            };
            let stateTitle = stateLabels[stateClass] || (src.state.charAt(0).toUpperCase() + src.state.slice(1));
            
            const modeInfo = {
                server: ['SRV', 'Server: upstream source we sync from'],
                peer: ['PEER', 'Peer: symmetric peer (mutual sync)'],
                local: ['REF', 'Local reference clock (e.g. GPS/PPS)'],
            }[src.mode] || ['?', 'Unknown source type'];
            const modeHtml = `<div class="tooltip"><span class="mode-badge mode-${src.mode}">${modeInfo[0]}</span><span class="tooltiptext">${modeInfo[1]}</span></div>`;

            let reachOctalStr = src.reachability.toString();
            let reachVal = parseInt(reachOctalStr, 8);
            let reachBinStr = reachVal.toString(2).padStart(8, '0');
            
            let reachHtml = `<div class="tooltip"><div class="reach-bar">`;
            for (let i = 0; i < 8; i++) {
                let bit = reachBinStr[i];
                let reachClass = bit === '1' ? 'reach-yes' : 'reach-no';
                reachHtml += `<span class="reach-block ${reachClass}"></span>`;
            }
            reachHtml += `</div><span class="tooltiptext">Reach: ${reachOctalStr}</span></div>`;
            
            let offsetText = src.offset_sec != null ? (src.offset_sec * 1000).toFixed(3) + ' ms' : 'N/A';
            let canvasId = `sparkline-${idx}`;
            
            html += `
                <tr data-source-ip="${src.address}">
                    <td>
                        <div class="tooltip">
                            <span class="status-dot ${stateClass}"></span>
                            <span class="tooltiptext">${stateTitle}</span>
                        </div>
                    </td>
                    <td>${modeHtml}</td>
                    <td>${src.hostname ? `${src.hostname} <small>(${src.address})</small>` : src.address} <span class="vip-container">${peerVipCache[src.address] || ''}</span></td>
                    <td>${src.stratum}</td>
                    <td>${src.poll_interval_sec}s</td>
                    <td>${reachHtml}</td>
                    <td>${src.last_rx_sec}s</td>
                    <td class="offset-cell">
                        <span class="offset-val">${offsetText}</span>
                        <div class="sparkline-container">
                            <canvas id="${canvasId}" data-address="${src.address}" width="60" height="20"></canvas>
                        </div>
                    </td>
                </tr>
            `;
            
            // Queue drawing the sparkline after the HTML is inserted
            sparklineCanvases.push({
                id: canvasId,
                address: src.address
            });
        });
    } else {
        html += `<tr><td colspan="8">No sources found</td></tr>`;
    }
    
    html += `</tbody></table>`;
    el.innerHTML = html;
    
    // Draw sparklines
    sparklineCanvases.forEach(spark => {
        drawSparkline(spark.id, spark.address);
    });

    // Async fetch listener data for private IP sources to populate VIP badges
    if (status.sources && status.sources.length > 0) {
        status.sources.forEach(src => {
            if (isPrivateIP(src.address)) {
                fetchSourceListeners(src.address);
            }
        });
    }
}


// Initial fetch
fetchTime();
fetchHistoryAndDrawGraphs();
fetchStatus();

// Polling
setInterval(fetchTime, 1000);  // Update clock every second
setInterval(fetchStatus, 10000);
setInterval(fetchHistoryAndDrawGraphs, 10000); // Update status every 10 seconds

let historyChart = null;

function renderGraphs(history) {
    if (!history || history.length === 0) {
        document.getElementById('graphs-content').innerHTML = "No historical data available yet.";
        return;
    }

    const canvasEl = document.getElementById('historyChart');
    if (!canvasEl) return;
    
    // Make sure we have a context
    const ctx = canvasEl.getContext('2d');
    
    // Sort history by timestamp just in case
    history.sort((a, b) => new Date(a.timestamp) - new Date(b.timestamp));
    
    const offsets = [];
    const rmsOffsets = [];
    
    history.forEach(item => {
        if (!item.tracking) return;
        
        const timestamp = new Date(item.timestamp).getTime();
        
        // Convert to milliseconds
        offsets.push({ x: timestamp, y: item.tracking.system_time_offset_sec * 1000 });
        rmsOffsets.push({ x: timestamp, y: item.tracking.rms_offset_sec * 1000 });
    });
    
    if (offsets.length === 0) {
        document.getElementById('graphs-content').innerHTML = "No tracking data available in history.";
        return;
    }

    const minTime = offsets[0].x;
    const maxTime = offsets[offsets.length - 1].x;

    if (historyChart) {
        historyChart.data.datasets[0].data = offsets;
        historyChart.data.datasets[1].data = rmsOffsets;
        historyChart.options.scales.x.min = minTime;
        historyChart.options.scales.x.max = maxTime;
        historyChart.update();
    } else {
        // Init chart
        historyChart = new Chart(ctx, {
            type: 'line',
            data: {
                datasets: [
                    {
                        label: 'System Offset (ms)',
                        data: offsets,
                        borderColor: 'rgba(59, 130, 246, 1)', // blue-500
                        backgroundColor: 'rgba(59, 130, 246, 0.1)',
                        borderWidth: 2,
                        tension: 0.2,
                        pointRadius: 1,
                    },
                    {
                        label: 'RMS Offset (ms)',
                        data: rmsOffsets,
                        borderColor: 'rgba(234, 88, 12, 1)', // orange-600
                        backgroundColor: 'rgba(234, 88, 12, 0.1)',
                        borderWidth: 2,
                        tension: 0.2,
                        pointRadius: 1,
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                animation: false,
                interaction: {
                    mode: 'index',
                    intersect: false,
                },
                plugins: {
                    legend: {
                        position: 'top',
                    },
                    tooltip: {
                        enabled: true,
                        callbacks: {
                            title: function(context) {
                                if (context && context.length > 0) {
                                    const val = context[0].parsed.x;
                                    const date = new Date(val);
                                    return date.toLocaleTimeString(undefined, {
                                        hourCycle: 'h23',
                                        hour: '2-digit', 
                                        minute: '2-digit', 
                                        second: '2-digit'
                                    });
                                }
                                return '';
                            }
                        }
                    }
                },
                scales: {
                    x: {
                        type: 'linear',
                        min: minTime,
                        max: maxTime,
                        display: true,
                        title: {
                            display: true,
                            text: 'Time'
                        },
                        ticks: {
                            callback: function(value) {
                                const date = new Date(value);
                                return date.toLocaleTimeString(undefined, {
                                    hourCycle: 'h23',
                                    hour: '2-digit', 
                                    minute: '2-digit', 
                                    second: '2-digit'
                                });
                            }
                        }
                    },
                    y: {
                        display: true,
                        beginAtZero: true,
                        title: {
                            display: true,
                            text: 'Milliseconds (ms)'
                        },
                        grid: {
                            color: (ctx) => ctx.tick.value === 0 ? '#9ca3af' : 'rgba(0,0,0,0.1)',
                            lineWidth: (ctx) => ctx.tick.value === 0 ? 2 : 1
                        }
                    }
                }
            }
        });
    }
}

function drawSparkline(canvasId, sourceAddress) {
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    
    // Extract the offsets for this specific source from the history
    const dataPoints = [];
    globalHistoryCache.forEach(hist => {
        if (!hist.sources) return;
        const src = hist.sources.find(s => s.address === sourceAddress);
        if (src && src.offset_sec != null) {
            dataPoints.push(src.offset_sec * 1000);
        }
    });
    
    if (dataPoints.length === 0) return;
    
    const width = canvas.width;
    const height = canvas.height;
    
    // Find min and max for scaling
    let min = Math.min(...dataPoints);
    let max = Math.max(...dataPoints);
    
    // Ensure 0 is always visible in the sparkline
    min = Math.min(min, 0);
    max = Math.max(max, 0);
    
    const range = max - min === 0 ? 1 : max - min; // avoid div by 0
    
    ctx.clearRect(0, 0, width, height);
    
    // Draw a faint horizontal line at 0
    if (min <= 0 && max >= 0) {
        let yZero = height - (((0 - min) / range) * (height - 4) + 2);
        
        // If max == min == 0, the single line will be drawn at the center
        if (max === 0 && min === 0) {
            yZero = height / 2;
        }

        ctx.beginPath();
        ctx.strokeStyle = '#e5e7eb'; // Tailwind gray-200 for a faint line
        ctx.lineWidth = 1;
        ctx.moveTo(0, yZero);
        ctx.lineTo(width, yZero);
        ctx.stroke();
    }

    ctx.beginPath();
    ctx.strokeStyle = '#3b82f6'; // blue-500
    ctx.lineWidth = 1.5;
    
    const xStep = width / Math.max(1, (dataPoints.length - 1));
    
    dataPoints.forEach((val, i) => {
        const x = i * xStep;
        // Invert Y so higher values are higher on the canvas (smaller Y)
        let y = height - (((val - min) / range) * (height - 4) + 2); // 2px padding top/bottom
        
        // If max == min, center it vertically
        if (max === min) {
            y = height / 2;
        }

        if (i === 0) {
            ctx.moveTo(x, y);
            if (dataPoints.length === 1) {
                ctx.lineTo(width, y); // draw horizontal line if only 1 point
            }
        } else {
            ctx.lineTo(x, y);
        }
    });
    
    ctx.stroke();
}



// View Toggling
const btnLocalView = document.getElementById('btn-local-view');
const btnClusterView = document.getElementById('btn-cluster-view');
const localViewContainer = document.querySelector('main');
const clusterViewContainer = document.getElementById('cluster-view-container');

let currentView = 'local'; // 'local' or 'cluster'

if (btnLocalView && btnClusterView) {
    btnLocalView.addEventListener('click', () => {
        currentView = 'local';
        btnLocalView.classList.add('active');
        btnClusterView.classList.remove('active');
        localViewContainer.style.display = 'block';
        clusterViewContainer.style.display = 'none';
    });

    btnClusterView.addEventListener('click', () => {
        currentView = 'cluster';
        btnClusterView.classList.add('active');
        btnLocalView.classList.remove('active');
        localViewContainer.style.display = 'none';
        clusterViewContainer.style.display = 'block';
        renderClusterView();
    });
}

let clusterNodes = [];
let clusterDataCache = {}; // ip -> {status, history}

async function fetchClusterNodes() {
    try {
        const response = await fetch('/api/v1/cluster/nodes');
        if (response.ok) {
            clusterNodes = await response.json();
            // Fetch data for all nodes
            clusterNodes.forEach(node => {
                fetchClusterNodeData(node.ip);
            });
        }
    } catch (e) {
        console.error("Failed to fetch cluster nodes", e);
    }
}

async function fetchClusterNodeData(ip) {
    try {
        const [statusRes, historyRes] = await Promise.all([
            fetch(`/api/v1/cluster/nodes/${ip}/status`),
            fetch(`/api/v1/cluster/nodes/${ip}/history`)
        ]);
        
        if (statusRes.ok && historyRes.ok) {
            const statusData = await statusRes.json();
            const historyData = await historyRes.json();
            
            clusterDataCache[ip] = {
                status: statusData,
                history: historyData.history || []
            };
            
            if (currentView === 'cluster') {
                renderClusterView();
            }
        }
    } catch (e) {
        console.error(`Failed to fetch data for cluster node ${ip}`, e);
    }
}

function renderClusterView() {
    const gridEl = document.getElementById('cluster-grid');
    if (!gridEl) return;
    
    if (clusterNodes.length === 0) {
        gridEl.innerHTML = '<div class="card" style="grid-column: 1 / -1;">No cluster nodes configured or discovered yet.</div>';
        return;
    }
    
    let html = '';
    
    clusterNodes.forEach((node, idx) => {
        const data = clusterDataCache[node.ip];
        
        
        let titleHtml = node.hostname || node.ip;
        
        if (!data || !data.status) {
            let tagsHtml = `<div class="node-tags"></div>`;
            
            html += `
                <div class="cluster-card">
                    <h3>${titleHtml}</h3>
                    <div class="node-ip">${node.ip}</div>
                    ${tagsHtml}
                    <div style="text-align: center; margin-top: 2rem; color: var(--text-muted);">
                        Loading data...
                    </div>
                </div>
            `;
            return;
        }
        
        const hostInfo = data.status.host;
        const status = data.status.status;
        
        let tagsHtml = `<div class="node-tags">`;
        
        let isSelf = (globalLocalHost && globalLocalHost.server_ip === node.ip);
        
        // Check if this is the self node
        if (isSelf) {
            tagsHtml += `<span class="mode-badge mode-ref" style="background: var(--primary-color);">Self</span>`;
        } else if (globalLocalStatus && globalLocalStatus.sources) {
            // Source tags relative to local node
            const src = globalLocalStatus.sources.find(s => s.address === node.ip);
            if (src) {
                const modeInfo = {
                    server: 'SRV',
                    peer: 'PEER',
                    local: 'REF',
                }[src.mode] || 'Unknown';
                tagsHtml += `<span class="mode-badge mode-${src.mode}">${modeInfo}</span>`;
                
                let stateClass = src.state.toLowerCase();
                const stateLabels = {
                    'selected': 'Selected',
                    'candidate': 'Candidate',
                    'unselected': 'Backup',
                    'falseticker': 'Falseticker',
                    'variable': 'Variable',
                    'unreachable': 'Unreachable',
                    'invalid': 'Invalid',
                    'discarded': 'Discarded'
                };
                let stateText = stateLabels[stateClass] || src.state;
                tagsHtml += `<span class="state-tag state-tag-${stateClass}">${stateText}</span>`;
            }
        }
        
        if (hostInfo && hostInfo.listening_ips) {
            const vipIps = hostInfo.listening_ips.filter(ip => ip.is_vip);
            if (vipIps.length > 0) {
                const tooltips = vipIps.map(v => `${v.ip}${v.rdns ? ` (${v.rdns})` : ''}`).join(", ");
                tagsHtml += `<span class="vip-badge" style="margin-left:0; margin-right:4px;" title="Holds VIP(s): ${tooltips}">VIP</span>`;
            }
        }
        
        tagsHtml += `</div>`;

        
        let contentHtml = '';
        if (!status.is_running) {
            contentHtml = `
                <div class="sync-status unsynced" style="margin-top: 2rem;">
                    Daemon Offline
                </div>
            `;
        } else if (status.tracking) {
            const offsetMs = (status.tracking.system_time_offset_sec * 1000).toFixed(3);
            const rmsMs = (status.tracking.rms_offset_sec * 1000).toFixed(3);
            const isSynced = status.tracking.stratum < 16;
            
            contentHtml = `
                <div class="metric">
                    <span class="metric-label">Stratum</span>
                    <span>${status.tracking.stratum}</span>
                </div>
                <div class="metric">
                    <span class="metric-label">Offset</span>
                    <span>${offsetMs} ms</span>
                </div>
                <div class="metric">
                    <span class="metric-label">RMS</span>
                    <span>${rmsMs} ms</span>
                </div>
                <div class="metric">
                    <span class="metric-label">Ref ID</span>
                    <span>${status.tracking.reference_id}</span>
                </div>
                
                <div class="cluster-sparkline-container" style="margin: 1rem 0; height: 40px;">
                    <canvas id="cluster-spark-${idx}" width="250" height="40"></canvas>
                </div>
                
                <div class="sync-status ${isSynced ? 'synced' : 'unsynced'}">
                    ${isSynced ? 'Synchronized' : 'Unsynchronized'}
                </div>
            `;
        } else {
            contentHtml = `
                <div class="sync-status unsynced" style="margin-top: 2rem;">
                    Tracking Unavailable
                </div>
            `;
        }
        
        html += `
            <div class="cluster-card">
                <h3>${titleHtml}</h3>
                <div class="node-ip">${node.ip}</div>
                ${tagsHtml}
                ${contentHtml}
            </div>
        `;
    });
    
    gridEl.innerHTML = html;
    
    // Draw sparklines for cluster nodes
    clusterNodes.forEach((node, idx) => {
        const data = clusterDataCache[node.ip];
        if (data && data.status && data.status.status && data.status.status.tracking) {
            drawClusterSparkline(`cluster-spark-${idx}`, data.history);
        }
    });
}

function drawClusterSparkline(canvasId, history) {
    if (!history || history.length === 0) return;
    
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    
    // Extract system offsets and RMS from history
    const dataPoints = [];
    const rmsPoints = [];
    history.forEach(hist => {
        if (hist.tracking && hist.tracking.system_time_offset_sec != null) {
            dataPoints.push(hist.tracking.system_time_offset_sec * 1000);
            rmsPoints.push((hist.tracking.rms_offset_sec || 0) * 1000);
        }
    });
    
    if (dataPoints.length === 0) return;
    
    const width = canvas.width;
    const height = canvas.height;
    
    let min = Math.min(...dataPoints, ...rmsPoints);
    let max = Math.max(...dataPoints, ...rmsPoints);
    
    min = Math.min(min, 0);
    max = Math.max(max, 0);
    
    const range = max - min === 0 ? 1 : max - min;
    
    ctx.clearRect(0, 0, width, height);
    
    // Draw 0 line
    if (min <= 0 && max >= 0) {
        let yZero = height - (((0 - min) / range) * (height - 4) + 2);
        if (max === 0 && min === 0) {
            yZero = height / 2;
        }

        ctx.beginPath();
        ctx.strokeStyle = '#e5e7eb';
        ctx.lineWidth = 1;
        ctx.moveTo(0, yZero);
        ctx.lineTo(width, yZero);
        ctx.stroke();
    }

    const xStep = width / Math.max(1, (dataPoints.length - 1));

    // Draw RMS line
    ctx.beginPath();
    ctx.strokeStyle = 'rgba(234, 88, 12, 0.8)'; // orange-600
    ctx.lineWidth = 1.5;
    rmsPoints.forEach((val, i) => {
        const x = i * xStep;
        let y = height - (((val - min) / range) * (height - 4) + 2);
        if (max === min) {
            y = height / 2;
        }
        if (i === 0) {
            ctx.moveTo(x, y);
            if (rmsPoints.length === 1) ctx.lineTo(width, y);
        } else {
            ctx.lineTo(x, y);
        }
    });
    ctx.stroke();

    // Draw System Offset line
    ctx.beginPath();
    ctx.strokeStyle = '#3b82f6';
    ctx.lineWidth = 1.5;
    dataPoints.forEach((val, i) => {
        const x = i * xStep;
        let y = height - (((val - min) / range) * (height - 4) + 2);
        if (max === min) {
            y = height / 2;
        }
        if (i === 0) {
            ctx.moveTo(x, y);
            if (dataPoints.length === 1) ctx.lineTo(width, y);
        } else {
            ctx.lineTo(x, y);
        }
    });
    ctx.stroke();
}

// Add to setInterval loop
setInterval(() => {
    if (currentView === 'cluster') {
        clusterNodes.forEach(node => {
            fetchClusterNodeData(node.ip);
        });
    }
}, 10000);

// Initial cluster fetch
fetchClusterNodes();
