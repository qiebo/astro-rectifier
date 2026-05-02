// ============================================================================
// 占星生时校正系统 - 前端逻辑
// ============================================================================

let currentStep = 1;
let selectedCity = null;
let chartData = null;
let correctedChart = null;

// ============================================================================
// Step navigation
// ============================================================================
function goToStep(step) {
    // Hide all panels
    document.querySelectorAll('.step-panel').forEach(p => p.classList.add('hidden'));
    // Show target
    document.getElementById('step' + step).classList.remove('hidden');

    // Update step indicators
    document.querySelectorAll('.step-item').forEach(item => {
        const s = parseInt(item.dataset.step);
        item.classList.remove('active', 'done');
        if (s === step) item.classList.add('active');
        else if (s < step) item.classList.add('done');
    });

    currentStep = step;
    window.scrollTo({ top: 0, behavior: 'smooth' });
}

// ============================================================================
// City search
// ============================================================================
const cityInput = document.getElementById('city_input');
const cityDropdown = document.getElementById('city_dropdown');
let searchTimeout = null;

cityInput.addEventListener('input', function() {
    clearTimeout(searchTimeout);
    const q = this.value.trim();
    if (q.length < 1) {
        cityDropdown.classList.remove('show');
        return;
    }
    searchTimeout = setTimeout(() => searchCity(q), 200);
});

cityInput.addEventListener('focus', function() {
    if (this.value.trim().length >= 1) {
        searchCity(this.value.trim());
    }
});

document.addEventListener('click', function(e) {
    if (!e.target.closest('.city-search-wrap')) {
        cityDropdown.classList.remove('show');
    }
});

async function searchCity(query) {
    try {
        const res = await fetch('/api/search_city?q=' + encodeURIComponent(query));
        const results = await res.json();
        if (results.length === 0) {
            cityDropdown.classList.remove('show');
            return;
        }
        cityDropdown.innerHTML = results.map(r => `
            <div class="city-option" onclick="selectCity('${r.label}', ${r.lat}, ${r.lon})">
                ${r.label}
                <div class="city-coords">${r.lat.toFixed(2)}°N, ${r.lon.toFixed(2)}°E</div>
            </div>
        `).join('');
        cityDropdown.classList.add('show');
    } catch (e) {
        console.error('City search error:', e);
    }
}

function selectCity(label, lat, lon) {
    cityInput.value = label;
    document.getElementById('lat_input').value = lat.toFixed(2);
    document.getElementById('lon_input').value = lon.toFixed(2);
    selectedCity = { label, lat, lon };
    cityDropdown.classList.remove('show');
}

// ============================================================================
// Events management
// ============================================================================
let events = [];

function addEvent() {
    const idx = events.length;
    events.push({
        category: 'career',
        date: '',
        description: '',
        confidence: 1.0
    });
    renderEvents();
}

function removeEvent(idx) {
    events.splice(idx, 1);
    renderEvents();
}

function updateEvent(idx, field, value) {
    events[idx][field] = value;
}

function renderEvents() {
    const list = document.getElementById('events_list');
    const categories = [
        { value: 'career', label: '事业' },
        { value: 'relationship', label: '感情' },
        { value: 'health', label: '健康' },
        { value: 'relocation', label: '搬迁' },
        { value: 'family', label: '家庭' },
        { value: 'education', label: '学业' },
        { value: 'finance', label: '财务' },
        { value: 'accident', label: '意外' },
        { value: 'other', label: '其他' },
    ];

    list.innerHTML = events.map((e, i) => `
        <div class="event-item">
            <select onchange="updateEvent(${i}, 'category', this.value)">
                ${categories.map(c => `<option value="${c.value}" ${c.value === e.category ? 'selected' : ''}>${c.label}</option>`).join('')}
            </select>
            <input type="date" value="${e.date}" onchange="updateEvent(${i}, 'date', this.value)" placeholder="日期">
            <input type="text" value="${e.description}" onchange="updateEvent(${i}, 'description', this.value)" placeholder="事件描述" style="flex:1">
            <select onchange="updateEvent(${i}, 'confidence', parseFloat(this.value))">
                <option value="1" ${e.confidence === 1 ? 'selected' : ''}>非常确定</option>
                <option value="0.8" ${e.confidence === 0.8 ? 'selected' : ''}>比较确定</option>
                <option value="0.6" ${e.confidence === 0.6 ? 'selected' : ''}>一般</option>
                <option value="0.4" ${e.confidence === 0.4 ? 'selected' : ''}>不太确定</option>
            </select>
            <button class="event-remove" onclick="removeEvent(${i})">✕</button>
        </div>
    `).join('');

    if (events.length === 0) {
        list.innerHTML = '<p style="color:var(--text-dim);text-align:center;padding:20px;">点击下方按钮添加人生事件</p>';
    }
}

// Initialize with 3 empty events
for (let i = 0; i < 3; i++) addEvent();

// ============================================================================
// Rectification
// ============================================================================
async function runRectification() {
    const birthDate = document.getElementById('birth_date').value;
    const birthTime = document.getElementById('birth_time').value;
    const lat = parseFloat(document.getElementById('lat_input').value);
    const lon = parseFloat(document.getElementById('lon_input').value);

    // Validate
    if (!birthDate || !birthTime) {
        alert('请填写出生日期和时间');
        return;
    }
    if (isNaN(lat) || isNaN(lon)) {
        alert('请选择出生城市或手动输入经纬度');
        return;
    }

    // Filter valid events
    const validEvents = events.filter(e => e.date && e.description);
    if (validEvents.length < 3) {
        alert('请至少添加3个包含日期和描述的事件');
        return;
    }

    // Show loading
    showLoading('正在进行生时校正...（扫描241个候选时间点）');

    try {
        const res = await fetch('/api/rectify', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                birth_date: birthDate,
                birth_time: birthTime,
                lat: lat,
                lon: lon,
                city: cityInput.value,
                events: validEvents,
            })
        });

        const data = await res.json();
        hideLoading();

        if (data.error) {
            alert('错误: ' + data.error);
            return;
        }

        chartData = data;
        correctedChart = data.corrected_chart;

        // Render rectification results
        renderRectResult(data);
        renderCharts(data);

        goToStep(3);

    } catch (e) {
        hideLoading();
        alert('请求失败: ' + e.message);
    }
}

function renderRectResult(data) {
    const div = document.getElementById('rect_result');

    if (!data.rectification) {
        div.innerHTML = '<p style="color:var(--text-dim)">事件不足，未执行校正。请返回添加更多事件。</p>';
        return;
    }

    const r = data.rectification;
    const confColor = r.confidence > 70 ? 'var(--success)' : r.confidence > 40 ? 'var(--warning)' : 'var(--danger)';

    div.innerHTML = `
        <div class="rect-result">
            <h3>✦ 校正结果</h3>
            <div class="rect-stats">
                <div class="rect-stat">
                    <div class="value">${r.corrected_time}</div>
                    <div class="label">校正后出生时间</div>
                </div>
                <div class="rect-stat">
                    <div class="value">${r.confidence}%</div>
                    <div class="label">置信度</div>
                    <div class="confidence-bar">
                        <div class="confidence-fill" style="width:${r.confidence}%; background: ${confColor}"></div>
                    </div>
                </div>
                <div class="rect-stat">
                    <div class="value">${r.score}</div>
                    <div class="label">匹配得分</div>
                </div>
            </div>

            ${r.top_candidates.length > 1 ? `
            <h4 style="color:var(--text-dim);font-size:0.85rem;margin-bottom:8px;">候选时间排名：</h4>
            <table class="info-table" style="margin-bottom:16px;">
                <tr><th>排名</th><th>时间</th><th>得分</th></tr>
                ${r.top_candidates.map((c, i) => `
                    <tr>
                        <td>#${i+1}</td>
                        <td style="color:${i===0?'var(--accent)':'var(--text)'}; font-weight:${i===0?'700':'400'}">${c.time}</td>
                        <td>${c.score}</td>
                    </tr>
                `).join('')}
            </table>
            ` : ''}

            ${r.evidence.length > 0 ? `
            <h4 style="color:var(--text-dim);font-size:0.85rem;margin-bottom:8px;">支持证据：</h4>
            <ul class="evidence-list">
                ${r.evidence.map(e => `<li>${e}</li>`).join('')}
            </ul>
            ` : ''}

            ${r.warnings.length > 0 ? `
            <div style="margin-top:12px;padding:12px;background:rgba(255,107,107,0.1);border-radius:8px;">
                <strong style="color:var(--danger);">⚠ 注意：</strong>
                <ul style="margin-top:4px;font-size:0.82rem;color:var(--text-dim);">
                    ${r.warnings.map(w => `<li>${w}</li>`).join('')}
                </ul>
            </div>
            ` : ''}
        </div>
    `;
}

function renderCharts(data) {
    document.getElementById('rough_chart_svg').innerHTML = data.rough_svg;
    if (data.corrected_svg) {
        document.getElementById('corrected_chart_svg').innerHTML = data.corrected_svg;
    } else {
        document.getElementById('corrected_chart_svg').innerHTML = '<p style="color:var(--text-dim)">未执行校正</p>';
    }
}

// ============================================================================
// Chart details (Step 4)
// ============================================================================
function showTab(name) {
    document.querySelectorAll('.tab-panel').forEach(p => p.classList.add('hidden'));
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
    document.getElementById('tab-' + name).classList.remove('hidden');
    event.target.classList.add('active');
}

function renderChartDetails(chart) {
    if (!chart) return;
    const c = chart.corrected_chart || chart.rough_chart;

    // Planets tab
    const planetOrder = ['Sun', 'Moon', 'Mercury', 'Venus', 'Mars', 'Jupiter', 'Saturn', 'Uranus', 'Neptune', 'Pluto'];
    document.getElementById('tab-planets').innerHTML = `
        <table class="info-table">
            <tr><th>行星</th><th>位置</th><th>星座</th><th>宫位</th><th>状态</th></tr>
            ${planetOrder.map(name => {
                const p = c.planets[name];
                if (!p) return '';
                return `<tr>
                    <td><span class="planet-symbol">${p.symbol}</span> ${p.name}</td>
                    <td>${p.formatted}</td>
                    <td>${p.sign}</td>
                    <td>House ${p.house}</td>
                    <td>${p.retrograde ? '<span class="retrograde">℞ 逆行</span>' : '顺行'}</td>
                </tr>`;
            }).join('')}
        </table>
    `;

    // Houses tab
    document.getElementById('tab-houses').innerHTML = `
        <table class="info-table">
            <tr><th>宫位</th><th>宫头</th><th>星座</th><th>落入行星</th></tr>
            ${c.houses.map(h => {
                const occupants = planetOrder.filter(name => {
                    const p = c.planets[name];
                    return p && p.house === h.number;
                }).map(name => c.planets[name].symbol).join(' ');
                return `<tr>
                    <td>House ${h.number}</td>
                    <td>${h.formatted}</td>
                    <td>${h.sign}</td>
                    <td>${occupants || '-'}</td>
                </tr>`;
            }).join('')}
        </table>
    `;

    // Aspects tab
    document.getElementById('tab-aspects').innerHTML = `
        <div style="display:flex;flex-wrap:wrap;gap:4px;margin-bottom:12px;">
            <span class="aspect-tag conjunction">合相 Conjunction</span>
            <span class="aspect-tag opposition">对冲 Opposition</span>
            <span class="aspect-tag trine">三合 Trine</span>
            <span class="aspect-tag square">刑 Square</span>
            <span class="aspect-tag sextile">六合 Sextile</span>
        </div>
        <table class="info-table">
            <tr><th>行星1</th><th>相位</th><th>行星2</th><th>容许度</th></tr>
            ${c.aspects.slice(0, 20).map(a => `
                <tr>
                    <td>${a.planet1}</td>
                    <td><span class="aspect-tag ${a.type.toLowerCase()}">${a.type}</span></td>
                    <td>${a.planet2}</td>
                    <td>${a.orb}°</td>
                </tr>
            `).join('')}
        </table>
    `;

    // Overview tab
    document.getElementById('tab-overview').innerHTML = `
        <div style="padding:16px;">
            <h3 style="color:var(--accent);margin-bottom:16px;">✦ 星盘概览</h3>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;">
                <div class="rect-stat">
                    <div class="value" style="font-size:1.4rem;">${c.sun_sign}</div>
                    <div class="label">太阳星座</div>
                </div>
                <div class="rect-stat">
                    <div class="value" style="font-size:1.4rem;">${c.moon_sign}</div>
                    <div class="label">月亮星座</div>
                </div>
                <div class="rect-stat">
                    <div class="value" style="font-size:1.4rem;">${c.asc_sign}</div>
                    <div class="label">上升星座</div>
                </div>
                <div class="rect-stat">
                    <div class="value" style="font-size:1.4rem;">${c.mc ? c.mc.sign : 'N/A'}</div>
                    <div class="label">天顶星座</div>
                </div>
            </div>
            <div style="margin-top:20px;">
                <p style="color:var(--text-dim);font-size:0.85rem;">
                    <strong style="color:var(--text);">太阳在${c.sun_sign}</strong>：核心自我认同和人生目标。<br>
                    <strong style="color:var(--text);">月亮在${c.moon_sign}</strong>：内在情感需求和本能反应。<br>
                    <strong style="color:var(--text);">上升在${c.asc_sign}</strong>：外在表现和给人的第一印象。<br>
                    <strong style="color:var(--text);">天顶在${c.mc ? c.mc.sign : 'N/A'}</strong>：事业方向和社会形象。
                </p>
            </div>
        </div>
    `;
}

// Override goToStep to load step-specific data
const _origGoToStep = goToStep;
goToStep = function(step) {
    _origGoToStep(step);
    if (step === 4 && chartData) {
        renderChartDetails(chartData);
    }
    if (step === 5) {
        loadPredictions();
    }
};

// ============================================================================
// Predictions (Step 5)
// ============================================================================
async function loadPredictions() {
    const content = document.getElementById('prediction_content');
    const loadingEl = document.getElementById('prediction_loading');

    if (!correctedChart) {
        content.innerHTML = '<p style="color:var(--text-dim)">请先完成生时校正。</p>';
        return;
    }

    loadingEl.classList.remove('hidden');
    content.innerHTML = '';

    try {
        const res = await fetch('/api/predict', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                chart: correctedChart,
                years: 3,
            })
        });

        const data = await res.json();
        loadingEl.classList.add('hidden');

        if (data.error) {
            content.innerHTML = '<p style="color:var(--danger)">错误: ' + data.error + '</p>';
            return;
        }

        let html = '';

        // Returns
        if (data.returns && data.returns.length > 0) {
            html += `<h4 style="color:var(--accent);margin-bottom:12px;">✦ 主要人生周期</h4>`;
            html += '<table class="info-table"><tr><th>周期</th><th>日期</th><th>年龄</th></tr>';
            data.returns.forEach(r => {
                html += `<tr><td>${r.name}</td><td>${r.date}</td><td>约${r.age}岁</td></tr>`;
            });
            html += '</table>';
        }

        // Yearly predictions
        if (data.yearly) {
            html += `<h4 style="color:var(--accent);margin:20px 0 12px;">✦ 未来${data.yearly.length}年推算</h4>`;
            data.yearly.forEach(y => {
                // Extract key lines from report
                const lines = y.report.split('\n').filter(l =>
                    l.includes('法达') || l.includes('主限') || l.includes('子限') ||
                    l.includes('太阳弧') || l.includes('推进') ||
                    l.includes('Conjunction') || l.includes('Trine') ||
                    l.includes('Square') || l.includes('Opposition')
                ).slice(0, 8);

                html += `
                    <div class="prediction-card">
                        <div class="prediction-year">${y.year}</div>
                        <div class="prediction-detail">${lines.join('\n') || '暂无重大推运触发'}</div>
                    </div>
                `;
            });
        }

        content.innerHTML = html;

    } catch (e) {
        loadingEl.classList.add('hidden');
        content.innerHTML = '<p style="color:var(--danger)">请求失败: ' + e.message + '</p>';
    }
}

// ============================================================================
// Utilities
// ============================================================================
function showLoading(text) {
    document.getElementById('loading-text').textContent = text || '正在计算...';
    document.getElementById('loading').classList.remove('hidden');
}

function hideLoading() {
    document.getElementById('loading').classList.add('hidden');
}

function resetAll() {
    chartData = null;
    correctedChart = null;
    events = [];
    for (let i = 0; i < 3; i++) addEvent();
    document.getElementById('birth_date').value = '1990-01-01';
    document.getElementById('birth_time').value = '14:00';
    document.getElementById('city_input').value = '';
    document.getElementById('lat_input').value = '';
    document.getElementById('lon_input').value = '';
    goToStep(1);
}
