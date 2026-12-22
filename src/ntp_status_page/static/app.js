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

async function fetchStatus() {
    try {
        const response = await fetch('/api/v1/status');
        const data = await response.json();
        
        updateHostInfo(data.host);
        renderStatus(data.status);
    } catch (e) {
        console.error("Failed to fetch status", e);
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
            html += `<li>${ipInfo.ip} ${ipInfo.rdns ? `(${ipInfo.rdns})` : ''}</li>`;
        });
        html += `</ul></div>`;
    }
    
    el.innerHTML = html;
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
    
    if (status.sources && status.sources.length > 0) {
        status.sources.forEach(src => {
            let stateClass = src.state.toLowerCase();
            let stateTitle = src.state.charAt(0).toUpperCase() + src.state.slice(1);
            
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
            
            html += `
                <tr>
                    <td>
                        <div class="tooltip">
                            <span class="status-dot ${stateClass}"></span>
                            <span class="tooltiptext">${stateTitle}</span>
                        </div>
                    </td>
                    <td>${modeHtml}</td>
                    <td>${src.address}</td>
                    <td>${src.stratum}</td>
                    <td>${src.poll_interval_sec}s</td>
                    <td>${reachHtml}</td>
                    <td>${src.last_rx_sec}s</td>
                    <td>${src.offset_sec != null ? (src.offset_sec * 1000).toFixed(3) + ' ms' : 'N/A'}</td>
                </tr>
            `;
        });
    } else {
        html += `<tr><td colspan="8">No sources found</td></tr>`;
    }
    
    html += `</tbody></table>`;
    el.innerHTML = html;
}

// Initial fetch
fetchTime();
fetchStatus();

// Polling
setInterval(fetchTime, 1000);  // Update clock every second
setInterval(fetchStatus, 10000); // Update status every 10 seconds
