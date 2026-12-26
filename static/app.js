let currentSessionToken = null;
let currentConfig = null;
let originalVoice = null;
let originalTtsMode = null;
let pendingTtsModeSelected = true;
let selectedSetupTtsMode = null;
let currentServerTtsMode = 'local';
let isExistingInstallUpdate = false;

const EDGE_TTS_GERMAN_VOICES = [
    { val: 'de-DE-KillianNeural', label: 'Killian (Deutschland, Männlich — Standard / Empfohlen)' },
    { val: 'de-DE-ConradNeural', label: 'Conrad (Deutschland, Männlich)' },
    { val: 'de-DE-ChristophNeural', label: 'Christoph (Deutschland, Männlich)' },
    { val: 'de-DE-FlorianMultilingualNeural', label: 'Florian Multilingual (Deutschland, Männlich)' },
    { val: 'de-DE-KatjaNeural', label: 'Katja (Deutschland, Weiblich)' },
    { val: 'de-DE-AmalaNeural', label: 'Amala (Deutschland, Weiblich)' },
    { val: 'de-DE-TanjaNeural', label: 'Tanja (Deutschland, Weiblich)' },
    { val: 'de-DE-SeraphinaMultilingualNeural', label: 'Seraphina Multilingual (Deutschland, Weiblich)' },
    { val: 'de-AT-JonasNeural', label: 'Jonas (Österreich, Männlich)' },
    { val: 'de-AT-IngridNeural', label: 'Ingrid (Österreich, Weiblich)' },
    { val: 'de-CH-JanNeural', label: 'Jan (Schweiz, Männlich)' },
    { val: 'de-CH-LeniNeural', label: 'Leni (Schweiz, Weiblich)' }
];

// --- Initialization & Auth ---
document.addEventListener('DOMContentLoaded', () => {
    const urlParams = new URLSearchParams(window.location.search);
    const hash = urlParams.get('hash');
    if (hash) {
        localStorage.setItem('durchsage_pwd', hash);
        window.history.replaceState({}, document.title, window.location.pathname);
    }

    checkAuth();

    document.getElementById('form-login').addEventListener('submit', async (e) => {
        e.preventDefault();
        const pwd = document.getElementById('login-password').value;
        try {
            const res = await fetch('/api/login', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ password: pwd })
            });
            if (res.ok) {
                const data = await res.json();
                localStorage.setItem('durchsage_pwd', pwd);
                handleLoginSuccess(data.password_changed, data.role || 'admin', data.tts_mode_selected, data.tts_mode);
            } else {
                showLoginError('Falsches Passwort.');
            }
        } catch (e) {
            showLoginError('Netzwerkfehler.');
        }
    });

    document.getElementById('form-change-password').addEventListener('submit', async (e) => {
        e.preventDefault();
        const pwd1 = document.getElementById('new-password').value;
        const pwd2 = document.getElementById('new-password-confirm').value;

        if (pwd1 !== pwd2) {
            showCpError('Passwörter stimmen nicht überein.');
            return;
        }

        try {
            const res = await fetch('/api/change_password', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ password: pwd1 })
            });
            if (res.ok) {
                localStorage.setItem('durchsage_pwd', pwd1);
                if (!pendingTtsModeSelected) {
                    showTtsModeSetupView(isExistingInstallUpdate, currentServerTtsMode);
                } else {
                    applyRoleUi(window.currentRole);
                    showView('view-app');
                    initApp();
                }
            } else {
                showCpError('Fehler beim Speichern.');
            }
        } catch (e) {
            showCpError('Netzwerkfehler.');
        }
    });

    // Formulare umschalten basierend auf Gong
    window.updateFormFields = function () {
        const val = parseInt(document.getElementById('announce-gong').value);
        let isAlarm = false;

        if (currentConfig && currentConfig.gongs) {
            const gongInfo = currentConfig.gongs.find(g => g.id === val);
            if (gongInfo && gongInfo.is_alarm) {
                isAlarm = true;
            }
        } else if ([1, 2, 3].includes(val)) {
            // Fallback while config is loading
            isAlarm = true;
        }

        const $einsatz = $('#einsatz-container');
        const $text = $('#text-container');
        const $btn = $('#submit-announce-btn');

        if (isAlarm) {
            $text.hide();
            $einsatz.show();
            $('#announce-text').prop('required', false);
            $('#announce-stichwort, #announce-schlagwort, #announce-strasse, #announce-ort, #announce-gemeinde').prop('required', true);
            $btn.addClass('btn-danger').removeClass('btn-primary').text('Alarmdurchsage durchführen');
        } else {
            $text.show();
            $einsatz.hide();
            $('#announce-text').prop('required', true);
            $('#announce-stichwort, #announce-schlagwort, #announce-strasse, #announce-ort, #announce-gemeinde').prop('required', false);
            $btn.addClass('btn-primary').removeClass('btn-danger').text('Durchsage durchführen');
        }
    };
    // Init state
    if (document.getElementById('announce-gong')) {
        updateFormFields();
    }

    // Submit Announce
    document.getElementById('form-announce').addEventListener('submit', async (e) => {
        e.preventDefault();
        const gong = parseInt(document.getElementById('announce-gong').value);
        let isAlarm = false;
        if (currentConfig && currentConfig.gongs) {
            const gongInfo = currentConfig.gongs.find(g => g.id === gong);
            isAlarm = Boolean(gongInfo && gongInfo.is_alarm);
        } else {
            isAlarm = [1, 2].includes(gong);
        }

        let body = { gong: gong };

        if (isAlarm) {
            body.stichwort = document.getElementById('announce-stichwort').value.trim();
            body.schlagwort = document.getElementById('announce-schlagwort').value.trim();
            body.strasse = document.getElementById('announce-strasse').value.trim();
            body.ort = document.getElementById('announce-ort').value.trim();
            body.gemeinde = document.getElementById('announce-gemeinde').value.trim();
            body.zusatzinfo = document.getElementById('announce-zusatzinfo').value.trim();
        } else {
            body.text = document.getElementById('announce-text').value.trim();
        }

        try {
            const res = await fetch('/api/announce', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(body)
            });
            if (res.ok) {
                alert('Erfolgreich ausgelöst!');
            } else {
                alert('Fehler beim Auslösen.');
            }
        } catch (e) {
            alert('Netzwerkfehler beim Auslösen.');
        }
    });

    // Auto-save Alarm Mode on radio change
    $('input[name="alarm_mode"]').on('change', async function () {
        const mode = $(this).val();
        try {
            const res = await fetch('/api/settings/alarm_mode', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ mode: mode })
            });
            if (!res.ok) alert('Fehler beim Speichern des Modus.');
        } catch (e) { }
    });

    if (document.getElementById('form-upload-gong')) {
        document.getElementById('form-upload-gong').addEventListener('submit', async (e) => {
            e.preventDefault();
            const name = document.getElementById('new-gong-name').value;
            const isAlarm = document.getElementById('new-gong-alarm').value === "true";
            const fileInput = document.getElementById('new-gong-file');

            if (fileInput.files.length === 0) return;

            const formData = new FormData();
            formData.append('name', name);
            formData.append('is_alarm', isAlarm);
            formData.append('file', fileInput.files[0]);

            try {
                const res = await fetch('/api/gongs', {
                    method: 'POST',
                    body: formData
                });
                if (res.ok) {
                    document.getElementById('form-upload-gong').reset();
                    loadGongs();
                    loadConfig(); // Refresh dropdown
                } else {
                    alert("Fehler beim Hochladen.");
                }
            } catch (err) {
                alert("Netzwerkfehler beim Hochladen.");
            }
        });
    }

    // --- Internet / WLAN Logic ---
    $('input[name="internet_mode"]').on('change', function () {
        if (this.value === 'wlan') {
            $('#wlan-settings-container').slideDown();
            $('#label-mode-wlan').css({ background: 'var(--primary-color)', color: '#fff', borderColor: 'var(--primary-color)' });
            $('#label-mode-wlan .text-muted').css('color', 'rgba(255,255,255,0.8)').removeClass('text-muted');
            $('#label-mode-lan').css({ background: '#fff', color: 'var(--text-main)', borderColor: '#e0e0e0' });
            $('#label-mode-lan small').addClass('text-muted').css('color', '');

            // Require fields
            $('#wifi-ssid').prop('required', true);
            // Password is required unless we pre-filled an active connection (handled in loadNetworkStatus)
            $('#wifi-password').prop('required', true);
            scanWifi();
        } else {
            $('#wlan-settings-container').slideUp();
            $('#label-mode-lan').css({ background: 'var(--primary-color)', color: '#fff', borderColor: 'var(--primary-color)' });
            $('#label-mode-lan .text-muted').css('color', 'rgba(255,255,255,0.8)').removeClass('text-muted');
            $('#label-mode-wlan').css({ background: '#fff', color: 'var(--text-main)', borderColor: '#e0e0e0' });
            $('#label-mode-wlan small').addClass('text-muted').css('color', '');

            // Remove required
            $('#wifi-ssid, #wifi-password').prop('required', false);
        }
    });

    if (document.getElementById('form-internet')) {
        document.getElementById('form-internet').addEventListener('submit', async (e) => {
            e.preventDefault();
            const mode = document.querySelector('input[name="internet_mode"]:checked').value;
            const ssid = document.getElementById('wifi-ssid').value;
            const password = document.getElementById('wifi-password').value;

            if (mode === 'wlan' && !ssid) {
                alert('Bitte wähle ein WLAN-Netzwerk aus.');
                return;
            }

            if (!confirm("Bist du sicher? Falsche WLAN-Daten können dazu führen, dass du die Verbindung verlierst!")) return;

            const btn = document.getElementById('btn-save-network');
            const oldText = btn.innerHTML;
            btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin me-2"></i>Wende an...';
            btn.disabled = true;

            try {
                const res = await fetch('/api/network/connect', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ mode, ssid, password })
                });

                if (res.ok) {
                    const data = await res.json();
                    alert(data.message || 'Einstellung erfolgreich angewendet.');
                } else {
                    const err = await res.json();
                    alert('Fehler: ' + (err.detail || 'Unbekannt'));
                }
            } catch (err) {
                alert('Netzwerkfehler! Möglicherweise wurde die Verbindung durch den Wechsel kurz unterbrochen. Bitte warte einen Moment und lade die Seite neu.');
            } finally {
                btn.innerHTML = oldText;
                btn.disabled = false;
            }
        });
    }
});

async function checkAuth() {
    try {
        const res = await fetch('/api/auth_status');
        const data = await res.json();
        if (data.authenticated) {
            handleLoginSuccess(data.password_changed, data.role || 'admin', data.tts_mode_selected, data.tts_mode);
            return;
        }
    } catch (e) {
        console.error("Auth status error:", e);
    }

    const localPwd = localStorage.getItem('durchsage_pwd');
    if (localPwd) {
        try {
            const loginRes = await fetch('/api/login', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ password: localPwd })
            });
            if (loginRes.ok) {
                const data = await loginRes.json();
                handleLoginSuccess(data.password_changed, data.role || 'admin', data.tts_mode_selected, data.tts_mode);
                return;
            } else {
                localStorage.removeItem('durchsage_pwd');
            }
        } catch (e) {
            console.error("Auto-login error:", e);
        }
    }

    showView('view-login');
}

window.currentRole = 'admin';

window.selectSetupTtsMode = function (mode) {
    selectedSetupTtsMode = mode;
    document.querySelectorAll('#view-select-tts-mode .tts-mode-card').forEach(card => {
        const isMatch = card.getAttribute('data-tts-mode') === mode;
        card.classList.toggle('selected', isMatch);
        const radio = card.querySelector('input[type="radio"]');
        if (radio) radio.checked = isMatch;
    });
    const btn = document.getElementById('btn-confirm-tts-mode');
    if (btn) btn.disabled = false;
    const err = document.getElementById('tts-mode-error');
    if (err) err.style.display = 'none';
};

function applyRoleUi(role) {
    if (role === 'user') {
        const configTab = document.getElementById('nav-item-config');
        if (configTab) configTab.style.display = 'none';
        const internetTab = document.getElementById('nav-item-internet');
        if (internetTab) internetTab.style.display = 'none';
        const wartungBox = document.getElementById('system-wartung-box');
        if (wartungBox) wartungBox.style.display = 'none';
        const gongAdmin = document.getElementById('gong-admin-section');
        if (gongAdmin) gongAdmin.style.display = 'none';
        const gongsTab = document.getElementById('nav-item-gongs');
        if (gongsTab) gongsTab.style.display = 'block';

        const roleBadge = document.getElementById('role-badge');
        if (roleBadge) {
            roleBadge.className = 'badge bg-primary me-2';
            roleBadge.textContent = 'User-View';
        }
    } else {
        const configTab = document.getElementById('nav-item-config');
        if (configTab) configTab.style.display = 'block';
        const gongsTab = document.getElementById('nav-item-gongs');
        if (gongsTab) gongsTab.style.display = 'block';
        const wartungBox = document.getElementById('system-wartung-box');
        if (wartungBox) wartungBox.style.display = 'block';
        const gongAdmin = document.getElementById('gong-admin-section');
        if (gongAdmin) gongAdmin.style.display = 'block';

        const roleBadge = document.getElementById('role-badge');
        if (roleBadge) {
            roleBadge.className = 'badge bg-danger me-2';
            roleBadge.textContent = 'Admin-View';
        }
    }
}

function showTtsModeSetupView(isUpdate, activeMode) {
    const updateInfo = document.getElementById('tts-update-info');
    const modeLabelEl = document.getElementById('tts-update-current-mode');
    const normalizedMode = activeMode === 'external' ? 'external' : 'local';

    document.querySelectorAll('#view-select-tts-mode .tts-active-badge').forEach(b => {
        b.style.display = 'none';
    });

    if (isUpdate) {
        if (modeLabelEl) {
            modeLabelEl.textContent = normalizedMode === 'external'
                ? 'Extern (Bing TTS API)'
                : 'Lokal (Offline / Piper)';
        }
        if (updateInfo) updateInfo.style.display = 'block';
        const activeCard = document.querySelector(`#view-select-tts-mode .tts-mode-card[data-tts-mode="${normalizedMode}"]`);
        if (activeCard) {
            const badge = activeCard.querySelector('.tts-active-badge');
            if (badge) badge.style.display = 'inline-block';
        }
    } else {
        if (updateInfo) updateInfo.style.display = 'none';
    }

    selectedSetupTtsMode = null;
    document.querySelectorAll('#view-select-tts-mode .tts-mode-card').forEach(card => {
        card.classList.remove('selected');
        const radio = card.querySelector('input[type="radio"]');
        if (radio) radio.checked = false;
    });
    const confirmBtn = document.getElementById('btn-confirm-tts-mode');
    if (confirmBtn) confirmBtn.disabled = true;

    showView('view-select-tts-mode');
}

window.confirmSetupTtsMode = async function () {
    if (!selectedSetupTtsMode) return;
    const btn = document.getElementById('btn-confirm-tts-mode');
    const err = document.getElementById('tts-mode-error');
    const oldText = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin me-2"></i>Richte Sprachmodus ein... (Bibliothek/Modell wird ggf. heruntergeladen)';
    if (err) err.style.display = 'none';
    try {
        const res = await fetch('/api/tts_mode', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ mode: selectedSetupTtsMode })
        });
        if (res.ok) {
            pendingTtsModeSelected = true;
            currentServerTtsMode = selectedSetupTtsMode;
            applyRoleUi(window.currentRole);
            showView('view-app');
            initApp();
        } else {
            let detail = 'Fehler beim Einrichten des Sprachmodus.';
            try { const d = await res.json(); if (d.detail) detail = d.detail; } catch (e) { }
            if (err) { err.innerText = detail; err.style.display = 'block'; }
            btn.disabled = false;
            btn.innerHTML = oldText;
        }
    } catch (e) {
        if (err) { err.innerText = 'Netzwerkfehler beim Einrichten des Sprachmodus.'; err.style.display = 'block'; }
        btn.disabled = false;
        btn.innerHTML = oldText;
    }
};

function handleLoginSuccess(passwordChanged, role, ttsModeSelected = true, ttsMode = 'local') {
    window.currentRole = role;
    currentServerTtsMode = ttsMode === 'external' ? 'external' : 'local';
    isExistingInstallUpdate = Boolean(passwordChanged);
    pendingTtsModeSelected = (role !== 'admin') ? true : Boolean(ttsModeSelected);

    if (!passwordChanged && role === 'admin') {
        showView('view-change-password');
        return;
    }
    if (!pendingTtsModeSelected && role === 'admin') {
        showTtsModeSetupView(isExistingInstallUpdate, currentServerTtsMode);
        return;
    }

    applyRoleUi(role);
    showView('view-app');
    initApp();
}

async function logout() {
    localStorage.removeItem('durchsage_pwd');
    await fetch('/api/logout', { method: 'POST' });
    showView('view-login');
    document.getElementById('login-password').value = '';
}

// --- UI Navigation ---
function showView(viewId) {
    document.querySelectorAll('.view-section').forEach(v => v.classList.remove('active'));
    document.getElementById(viewId).classList.add('active');


}

function switchTab(tabId) {
    document.querySelectorAll('.tab-content').forEach(t => t.style.display = 'none');
    document.querySelectorAll('.nav-link').forEach(l => l.classList.remove('active'));

    document.getElementById(`tab-${tabId}`).style.display = 'block';
    const targetLink = Array.from(document.querySelectorAll('.nav-link')).find(l => l.getAttribute('onclick') && l.getAttribute('onclick').includes(`switchTab('${tabId}')`));
    if (targetLink) targetLink.classList.add('active');

    if (tabId === 'config') loadConfig();
    if (tabId === 'logs') loadLogs();
    if (tabId === 'gongs') loadGongs();
    if (tabId === 'internet') {
        loadNetworkStatus();
    }


}

function showLoginError(msg) {
    const el = document.getElementById('login-error');
    el.innerText = msg;
    el.style.display = 'block';
}

function showCpError(msg) {
    const el = document.getElementById('cp-error');
    el.innerText = msg;
    el.style.display = 'block';
}

// --- App Logic ---
async function checkSystemStatus() {
    try {
        const res = await fetch('/api/system_status');
        if (res.status === 401) {
            window.location.reload();
            return;
        }
        if (res.ok) {
            const status = await res.json();

            if (status.critical_error) {
                document.getElementById('crit-error-msg').innerText = status.critical_error;
                document.getElementById('crit-error-alert').style.display = 'block';
            } else {
                const ce = document.getElementById('crit-error-alert');
                if (ce) ce.style.display = 'none';
            }

            if (status.alarm_mode) {
                const radio = document.querySelector(`input[name="alarm_mode"][value="${status.alarm_mode}"]`);
                if (radio) radio.checked = true;
            }

            const navbarEl = document.querySelector('nav.navbar');
            if (navbarEl) {
                navbarEl.classList.toggle('navbar-dev', Boolean(status.is_dev));
            }

            // OS Dependent UI
            const navItem = document.getElementById('nav-item-internet');
            const uninstallContainer = document.getElementById('uninstall-container');

            if (uninstallContainer) {
                uninstallContainer.style.display = (window.currentRole === 'admin') ? 'block' : 'none';
            }

            if (status.os === 'Windows' || status.network_disabled) {
                if (navItem) navItem.style.display = 'none';
            } else {
                if (navItem) navItem.style.display = 'block';
            }

            if (!status.ffmpeg_installed) {
                document.getElementById('ffmpeg-warning').style.display = 'block';
                // Disable manual announce button
                const announceBtn = document.getElementById('submit-announce-btn');
                if (announceBtn) {
                    announceBtn.disabled = true;
                    announceBtn.innerHTML = '<i class="fa-solid fa-triangle-exclamation"></i> FFmpeg fehlt';
                    announceBtn.classList.replace('btn-primary', 'btn-secondary');
                }

                if (status.os === 'Windows') {
                    document.getElementById('ffmpeg-cmd-win').style.display = 'block';
                    document.getElementById('ffmpeg-cmd-lin').style.display = 'none';
                } else {
                    document.getElementById('ffmpeg-cmd-win').style.display = 'none';
                    document.getElementById('ffmpeg-cmd-lin').style.display = 'block';
                }
            } else {
                document.getElementById('ffmpeg-warning').style.display = 'none';
                const announceBtn = document.getElementById('submit-announce-btn');
                if (announceBtn && announceBtn.disabled) {
                    announceBtn.disabled = false;
                    if (typeof window.updateFormFields === 'function') {
                        window.updateFormFields();
                    } else {
                        announceBtn.innerHTML = 'Durchsage durchführen';
                        announceBtn.classList.replace('btn-secondary', 'btn-primary');
                    }
                }
            }
        }
    } catch (e) { }
}

async function initApp() {
    document.getElementById('status-badge').className = 'badge-status success me-3';
    document.getElementById('status-badge').innerText = 'Verbunden';

    // Check system capabilities like FFmpeg and Connection Error periodically
    await checkSystemStatus();
    setInterval(checkSystemStatus, 5000);

    if (window.currentRole === 'admin') {
        // Load config to set alarm mode initially
        await loadConfig();

        // Check for updates
        checkUpdate();
    } else {
        // User Mode: Fetch only gongs to populate dropdown
        try {
            const res = await fetch('/api/gongs');
            if (res.ok) {
                currentConfig = { gongs: await res.json() };
                populateGongsSelect();
            }
        } catch (e) { }
    }
}

async function clearQueue() {
    try {
        const preview = document.getElementById('audio-preview');
        if (preview) {
            preview.pause();
            preview.currentTime = 0;
        }
        const res = await fetch('/api/queue', { method: 'DELETE' });
        if (res.ok) alert('Alle Ausgaben (inkl. Sprachausgabe, Gongs und Wiederholungen) gestoppt!');
    } catch (e) { }
}

function previewGongId(id) {
    const audio = document.getElementById('audio-preview');
    audio.src = `/api/gongs/${id}/audio?t=${Date.now()}`;
    audio.play().catch(e => alert("Gong-Datei nicht gefunden oder Fehler beim Abspielen."));
}

function previewGong() {
    const gongId = document.getElementById('announce-gong').value;
    if (gongId == "0" || gongId == "-1") return;

    previewGongId(gongId);
}

let availableAudioDevices = [];

// --- Config Management ---
async function loadConfig() {
    try {
        const res = await fetch('/api/config');
        if (res.ok) {
            currentConfig = await res.json();
            originalVoice = currentConfig.audio ? currentConfig.audio.voice : null;
            originalTtsMode = currentConfig.audio ? (currentConfig.audio.tts_mode || 'local') : 'local';

            try {
                const devRes = await fetch('/api/audio_devices');
                if (devRes.ok) {
                    const data = await devRes.json();
                    availableAudioDevices = data.devices || [];
                }
            } catch (e) { }

            renderConfigEditor();
            populateGongsSelect();
        }
    } catch (e) { }
}


window.regenerateUserHash = async function () {
    if (!confirm("Bist du sicher? Alle bisherigen User-Links werden dadurch ungültig!")) return;
    try {
        const res = await fetch('/api/user_hash/regenerate', { method: 'POST' });
        if (res.ok) {
            alert("Erfolgreich generiert!");
            loadConfig();
        } else {
            alert("Fehler beim Generieren.");
        }
    } catch (e) {
        alert("Netzwerkfehler");
    }
};

function renderConfigEditor() {
    const container = document.getElementById('config-editor-container');
    container.innerHTML = '';

    if (!currentConfig) return;

    const createInput = (label, path, value, type = "text", helpText = "", advanced = false, placeholder = "", extraAttrs = "") => {
        const advancedClass = advanced ? 'advanced-input' : '';
        return `
            <div class="mb-3">
                <label class="form-label ${advanced ? 'text-muted' : ''}">${label}</label>
                <input type="${type}" class="form-control ${advancedClass}" data-path="${path}" value="${value}" ${placeholder ? `placeholder="${placeholder}"` : ''} ${extraAttrs}>
                ${helpText ? `<div class="form-text">${helpText}</div>` : ''}
            </div>
        `;
    };

    const createSelect = (label, path, value, options, helpText = "", advanced = false) => {
        const advancedClass = advanced ? 'advanced-input' : '';
        let optionsHtml = '<option value="">Standardgerät (Keines explizit ausgewählt)</option>';

        let found = false;
        options.forEach(opt => {
            const isSelected = (opt === value) ? 'selected' : '';
            if (opt === value) found = true;
            optionsHtml += `<option value="${opt}" ${isSelected}>${opt}</option>`;
        });

        if (value && !found) {
            optionsHtml += `<option value="${value}" selected>${value} (Aktuell konfiguriert, aber offline?)</option>`;
        }

        return `
            <div class="mb-3">
                <label class="form-label ${advanced ? 'text-muted' : ''}">${label}</label>
                <select class="form-select ${advancedClass}" data-path="${path}">
                    ${optionsHtml}
                </select>
                ${helpText ? `<div class="form-text">${helpText}</div>` : ''}
            </div>
        `;
    };

    const createDictEditor = (title, path, obj, helpText = "") => {
        let rows = '';
        for (let key in obj) {
            rows += `
                <div class="d-flex mb-2 gap-2 dict-row" data-path="${path}">
                    <input type="text" class="form-control dict-key" value="${key}" placeholder="Schlüssel">
                    <input type="text" class="form-control dict-val" value="${obj[key]}" placeholder="Wert">
                    <button type="button" class="btn btn-outline-danger" onclick="this.parentElement.remove()"><i class="fa-solid fa-trash"></i></button>
                </div>
            `;
        }
        return `
            <div class="config-group">
                <h5 class="text-primary mb-3">${title}</h5>
                ${helpText ? `<p class="text-muted small">${helpText}</p>` : ''}
                <div id="container-${path.replace('.', '-')}">${rows}</div>
                <button type="button" class="btn btn-sm btn-outline-primary mt-2" onclick="addDictRow('container-${path.replace('.', '-')}', '${path}')">+ Eintrag hinzufügen</button>
            </div>
        `;
    };

    let html = '';

    // User Level Link
    html += '<div class="config-group"><h5 class="text-primary mb-3">👤 User Level Control</h5>';
    html += '<p class="text-muted small">Mit diesem Link können Benutzer manuell Durchsagen triggern, ohne Zugriff auf die Konfiguration zu haben.</p>';
    if (currentConfig.ui && currentConfig.ui.user_hash) {
        const userLink = window.location.origin + "/?hash=" + currentConfig.ui.user_hash;
        html += `<div class="mb-3"><label class="form-label">Direkt-Link für Benutzer</label><div class="input-group"><input type="text" class="form-control" id="user-level-link" readonly value="${userLink}"><button class="btn btn-outline-secondary" type="button" onclick="navigator.clipboard.writeText(document.getElementById('user-level-link').value); alert('Link kopiert!')"><i class="fa-solid fa-copy"></i></button></div></div>`;
    }
    html += '<button type="button" class="btn btn-outline-warning w-100" onclick="regenerateUserHash()"><i class="fa-solid fa-rotate me-2"></i>User-Hash (Link) neu generieren</button>';
    html += '</div>';

    // UI & Server
    html += '<div class="config-group"><h5 class="text-primary mb-3">🖥️ System & Web-UI</h5>';
    html += createInput('Web UI Port', 'ui.port', currentConfig.ui.port, 'number', 'Auf welchem Port soll diese Webseite laufen? (Standard ist 80. Beispiel: Wenn hier 5000 steht, erreichst du die Seite unter der IP deines Servers mit Port 5000. ACHTUNG: Nach einer Änderung muss das Programm komplett neu gestartet werden!)');
    html += createInput('Log Aufbewahrung (Tage)', 'logging.retention_days', currentConfig.logging.retention_days, 'number', 'Wie viele Tage sollen vergangene Einsätze in der Historie sichtbar bleiben, bevor sie automatisch gelöscht werden? (Gib -1 ein für unendlich. Empfohlen: 365)');
    html += '</div>';

    // UI
    html += '<div class="config-group"><h5 class="text-primary mb-3">🔒 Web-Interface</h5>';
    html += createInput('Login-Passwort', 'ui.password', currentConfig.ui?.password || '122', 'password', 'Das Passwort, um diese Oberfläche zu öffnen.');
    html += '</div>';

    // Connection
    html += '<div class="config-group"><h5 class="text-primary mb-3">🌍 Verbindung zum FWEI-Server (Leitstellenverbund Kärnten)</h5>';

    let baseUrl = currentConfig.credentials.base_url || 'https://feuerwehr.einsatz.or.at';
    let isCustomUrl = baseUrl !== 'https://feuerwehr.einsatz.or.at';
    html += `
        <div class="mb-3">
            <label class="form-label text-muted">Serveradresse</label>
            <select class="form-select advanced-input mb-2" onchange="const inp = this.nextElementSibling; if(this.value==='custom') { inp.style.display='block'; inp.value=''; } else { inp.style.display='none'; inp.value=this.value; }">
                <option value="https://feuerwehr.einsatz.or.at" ${!isCustomUrl ? 'selected' : ''}>Leitstellenverbund Kärnten (https://feuerwehr.einsatz.or.at)</option>
                <option value="custom" ${isCustomUrl ? 'selected' : ''}>Eigener Server</option>
            </select>
            <input type="text" class="form-control advanced-input" data-path="credentials.base_url" value="${baseUrl}" style="display: ${isCustomUrl ? 'block' : 'none'};" placeholder="https://mein-server.at">
            <div class="form-text">Die Haupt-Internetadresse, von der die Einsatzdaten bezogen werden.</div>
        </div>
    `;

    html += createInput('Benutzername', 'credentials.username', currentConfig.credentials.username, 'text', 'Dein Benutzername für den FWEI Zugang.', false, 'ff12345678');
    html += createInput('Passwort', 'credentials.password', currentConfig.credentials.password, 'password', 'Das dazugehörige Passwort für den FWEI Zugang.');
    html += '<button type="button" class="btn btn-outline-info mt-3 w-100" onclick="testConnection()"><i class="fa-solid fa-rotate me-2"></i>Konfiguration speichern & Neu verbinden & Verbindung Testen</button>';
    html += '</div>';

    // Audio
    html += '<div class="config-group"><h5 class="text-primary mb-3">🔊 Audio & Sprachausgabe</h5>';

    const audioCfg = currentConfig.audio || {};
    const activeTtsMode = audioCfg.tts_mode === 'external' ? 'external' : 'local';
    const extVoice = audioCfg.external_voice || (activeTtsMode === 'external' && audioCfg.voice && !audioCfg.voice.startsWith('de_DE-') ? audioCfg.voice : 'de-DE-KillianNeural');
    const locVoiceCandidates = [
        { val: "de_DE-thorsten-medium", label: "Thorsten (Männlich, Standard, Empfohlen)" },
        { val: "de_DE-thorsten-high", label: "Thorsten (Männlich, Höchste Qualität, langsamer)" },
        { val: "de_DE-thorsten-low", label: "Thorsten (Männlich, Schnell)" },
        { val: "de_DE-kerstin-low", label: "Kerstin (Weiblich, Schnell)" },
        { val: "de_DE-pavoque-low", label: "Pavoque (Männlich, Schnell)" },
        { val: "de_DE-ramona-low", label: "Ramona (Weiblich, Schnell)" },
        { val: "de_DE-karlsson-low", label: "Karlsson (Männlich, Schnell)" },
        { val: "de_DE-eva_k-x_low", label: "Eva K (Weiblich, Sehr Schnell)" }
    ];
    let locVoice = audioCfg.local_voice || (locVoiceCandidates.some(v => v.val === audioCfg.voice) ? audioCfg.voice : 'de_DE-thorsten-medium');
    if (!locVoiceCandidates.some(v => v.val === locVoice)) {
        locVoice = 'de_DE-thorsten-medium';
    }
    const extRate = audioCfg.external_rate || (activeTtsMode === 'external' ? audioCfg.rate : '-10%') || '-10%';
    const locRate = audioCfg.local_rate || (activeTtsMode === 'local' ? audioCfg.rate : '-30%') || '-30%';
    const locSentenceSilence = (audioCfg.local_sentence_silence !== undefined && audioCfg.local_sentence_silence !== null) ? audioCfg.local_sentence_silence : 0.4;
    const locNoiseScale = (audioCfg.local_noise_scale !== undefined && audioCfg.local_noise_scale !== null) ? audioCfg.local_noise_scale : 0.667;
    const locNoiseWScale = (audioCfg.local_noise_w_scale !== undefined && audioCfg.local_noise_w_scale !== null) ? audioCfg.local_noise_w_scale : 0.8;
    const locNormalizeAudio = audioCfg.local_normalize_audio !== undefined ? Boolean(audioCfg.local_normalize_audio) : true;

    const isPresetExtVoice = EDGE_TTS_GERMAN_VOICES.some(v => v.val === extVoice);
    let extVoiceOptionsHtml = '';
    EDGE_TTS_GERMAN_VOICES.forEach(v => {
        extVoiceOptionsHtml += `<option value="${v.val}" ${v.val === extVoice ? 'selected' : ''}>${v.label}</option>`;
    });
    extVoiceOptionsHtml += `<option value="custom" ${!isPresetExtVoice ? 'selected' : ''}>Eigene Stimme (Modellname manuell eingeben)...</option>`;

    let voiceOptionsHtml = '';
    locVoiceCandidates.forEach(v => {
        voiceOptionsHtml += `<option value="${v.val}" ${v.val === locVoice ? 'selected' : ''}>${v.label}</option>`;
    });

    html += `
        <div class="mb-3">
            <label class="form-label fw-bold">Sprachmodus</label>
            <div class="row g-2">
                <div class="col-md-6">
                    <div class="tts-mode-card h-100 ${activeTtsMode === 'external' ? 'selected' : ''}" data-config-tts-mode="external" onclick="onConfigTtsModeChange('external')">
                        <div class="d-flex justify-content-between align-items-start mb-1">
                            <span class="fw-bold text-dark"><i class="fa-solid fa-cloud text-primary me-2"></i>Extern (Bing TTS API)</span>
                            <input class="form-check-input mt-1" type="radio" name="config_tts_mode" data-path="audio.tts_mode" value="external" ${activeTtsMode === 'external' ? 'checked' : ''}>
                        </div>
                        <div class="small text-muted mb-2">Sehr schnelle Generierung und sehr gute Sprache (<code>edge-tts</code>).</div>
                        <div class="tts-privacy-hover mt-auto" onclick="event.stopPropagation(); this.classList.toggle('open');">
                            <span class="tts-privacy-trigger"><i class="fa-solid fa-circle-info me-1"></i>Datenschutz &amp; Haftung (Info)</span>
                            <div class="tts-privacy-popover" style="display:none;">
                                <div class="fw-bold mb-1">Hinweis zur Datenverarbeitung (Extern)</div>
                                <p class="mb-2">
                                    Die Textdaten werden zur Echtzeit-Umwandlung verschlüsselt an Server von Microsoft gesendet
                                    (Ziel-URL: <code>wss://speech.platform.bing.com/consumer/speech/synthesize/readaloud/edge/v1</code>).
                                    Es werden Daten an Drittanbieter weitergegeben.
                                    <strong>Hinweis:</strong> Telefonnummern aus den Einsatzdetails werden vom System vorab automatisch herausgeschnitten und nicht an Microsoft übertragen.
                                </p>
                                <p class="mb-2">
                                    Laut Microsoft-Dokumentation zu den Prebuilt Neural Voices werden weder eingegebener Text noch generiertes Audio dauerhaft in Microsoft-Logs gespeichert:
                                    <a href="https://learn.microsoft.com/en-us/azure/foundry/responsible-ai/speech-service/text-to-speech/data-privacy-security#how-do-text-to-speech-services-process-data" target="_blank" rel="noopener noreferrer">Microsoft Speech Data Privacy</a>,
                                    <a href="https://learn.microsoft.com/en-us/legal/microsoft-edge/privacy#read-aloud" target="_blank" rel="noopener noreferrer">Edge Privacy Whitepaper (Read Aloud)</a>,
                                    <a href="https://privacy.microsoft.com/de-de/privacystatement#mainpersonaldataweprocessmodule" target="_blank" rel="noopener noreferrer">Microsoft-Datenschutzerklärung</a>.
                                </p>
                                <p class="mb-0 text-danger fw-semibold">
                                    Du bist zu 100 % selbst für die Datenverarbeitung verantwortlich. Es wird absolut keine Haftung übernommen.
                                </p>
                            </div>
                        </div>
                    </div>
                </div>
                <div class="col-md-6">
                    <div class="tts-mode-card h-100 ${activeTtsMode === 'local' ? 'selected' : ''}" data-config-tts-mode="local" onclick="onConfigTtsModeChange('local')">
                        <div class="d-flex justify-content-between align-items-start mb-1">
                            <span class="fw-bold text-dark"><i class="fa-solid fa-shield-halved text-success me-2"></i>Lokal (Offline / Piper)</span>
                            <input class="form-check-input mt-1" type="radio" name="config_tts_mode" data-path="audio.tts_mode" value="local" ${activeTtsMode === 'local' ? 'checked' : ''}>
                        </div>
                        <div class="small text-muted">Keine Daten wandern nach draußen. Die Aussprache ist bei vielen Wörtern nicht gut und oftmals nicht ganz verständlich.</div>
                    </div>
                </div>
            </div>
        </div>

        <div id="tts-voice-external-box" class="mb-3" style="display:${activeTtsMode === 'external' ? 'block' : 'none'};">
            <label class="form-label fw-bold">Microsoft TTS Stimme</label>
            <select class="form-select mb-2" id="select-external-voice" onchange="onExternalVoiceSelectChange(this)">
                ${extVoiceOptionsHtml}
            </select>
            <input type="text" class="form-control" id="input-external-voice" value="${extVoice}" placeholder="z.B. de-DE-KillianNeural" style="display:${isPresetExtVoice ? 'none' : 'block'};">
            <div class="form-text">
                Standardmäßig <code>de-DE-KillianNeural</code> (sehr deutliche deutsche männliche Stimme). Du kannst auch „Eigene Stimme“ wählen und einen beliebigen Modellnamen eingeben.
                <a href="https://learn.microsoft.com/de-de/azure/ai-services/speech-service/language-support?tabs=tts" target="_blank" class="ms-1 fw-bold text-decoration-none"><i class="fa-solid fa-link me-1"></i>Liste aller Stimmen ansehen</a>
            </div>
        </div>

        <div id="tts-voice-local-box" class="mb-3" style="display:${activeTtsMode === 'local' ? 'block' : 'none'};">
            <label class="form-label fw-bold">Offline TTS Stimme (Piper)</label>
            <select class="form-select" id="input-local-voice">
                ${voiceOptionsHtml}
            </select>
            <div class="form-text">Wähle die Stimme für die Offline-Sprachausgabe aus. Beim Speichern wird das ca. 60 MB große Sprachmodell automatisch im Hintergrund heruntergeladen.</div>
            <div class="form-text mt-2 mb-3">
                <i class="fa-solid fa-circle-info text-primary"></i> <b>Hinweis zur Qualität:</b>
                "Schnell" (Low) bzw. "Langsam" (High) im Namen der Stimme bezieht sich <b>nicht</b> auf die Sprechgeschwindigkeit, sondern auf die Audio-Qualität und Rechenzeit.
                Für schwache Hardware (z.B. Raspberry Pi) werden "Low"- oder "Medium"-Modelle empfohlen.
            </div>
            <div class="p-3 rounded border bg-light">
                <div class="d-flex justify-content-between align-items-center flex-wrap gap-2 mb-2">
                    <div class="fw-bold text-dark"><i class="fa-solid fa-sliders me-2 text-primary"></i>Feineinstellungen für lokale Sprachausgabe</div>
                    <button type="button" class="btn btn-sm btn-outline-secondary" onclick="resetLocalTtsDefaults()"><i class="fa-solid fa-rotate-left me-1"></i>Standardwerte wiederherstellen</button>
                </div>
                <div class="row g-3">
                    <div class="col-md-4">
                        <label class="form-label">Pause zwischen Sätzen (Sek.)</label>
                        <input type="number" class="form-control" id="input-local-sentence-silence" data-path="audio.local_sentence_silence" value="${locSentenceSilence}" step="0.1" min="0" max="5">
                        <div class="form-text">Fügt eine kurze Stille zwischen Sätzen (Stichwort, Adresse, Gemeinde, Info) für deutlich bessere Verständlichkeit ein. (Standard: 0.4)</div>
                    </div>
                    <div class="col-md-4">
                        <label class="form-label">Stimmvariation (noise_scale)</label>
                        <input type="number" class="form-control" id="input-local-noise-scale" data-path="audio.local_noise_scale" value="${locNoiseScale}" step="0.05" min="0" max="1">
                        <div class="form-text">Niedriger = ruhiger &amp; gleichmäßiger, höher = ausdrucksstärker. (Bereich: 0–1, Standard: 0.667)</div>
                    </div>
                    <div class="col-md-4">
                        <label class="form-label">Rhythmus-Variation (noise_w_scale)</label>
                        <input type="number" class="form-control" id="input-local-noise-w-scale" data-path="audio.local_noise_w_scale" value="${locNoiseWScale}" step="0.05" min="0" max="1">
                        <div class="form-text">Niedriger = gleichmäßigeres Silbentempo &amp; klarere Aussprache. (Bereich: 0–1, Standard: 0.8)</div>
                    </div>
                    <div class="col-12">
                        <div class="form-check">
                            <input class="form-check-input" type="checkbox" id="input-local-normalize-audio" data-path="audio.local_normalize_audio" ${locNormalizeAudio ? 'checked' : ''}>
                            <label class="form-check-label fw-semibold" for="input-local-normalize-audio">Satz-Lautstärke normalisieren</label>
                            <div class="form-text">Sorgt für eine gleichmäßige Lautstärke zwischen den einzelnen Sätzen der Durchsage. (Standard: aktiviert)</div>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    `;
    html += `<input type="hidden" id="input-active-voice" data-path="audio.voice" value="${activeTtsMode === 'external' ? extVoice : locVoice}">`;
    html += createInput('Sprech-Geschwindigkeit', 'audio.rate', activeTtsMode === 'external' ? extRate : locRate, 'text', 'Wie schnell soll gesprochen werden? Verwende Prozentwerte mit Plus/Minus (Standard: "-10%" bei Extern, "-30%" bei Lokal). Z.B. "-30%" bedeutet 30% langsamer als normal (besser verständlich). "+10%" wäre schneller.');
    html += createInput('Lautstärkeanhebung (dB)', 'audio.gain_db', audioCfg.gain_db, 'number', 'Um wie viel Dezibel (dB) soll die berechnete Sprachausgabe lauter gemacht werden? "9" bedeutet deutlich lauter. Wenn es übersteuert (krächzt), setze den Wert tiefer (z.B. 4).');
    html += createInput('Pause nach Gong (Sekunden)', 'audio.gong_pause_sec', audioCfg.gong_pause_sec, 'number', 'Wie viele Sekunden Stille sollen zwischen dem Ende des Gongs und dem Start der Sprachansage vergehen? (Empfohlen: 1 oder 1.5)', false, '', 'step="0.1" min="0"');
    html += createSelect('Audio Ausgabe-Gerät', 'audio.output_device', audioCfg.output_device || '', availableAudioDevices, 'Wähle den System-Lautsprecherausgang. Empfehlung: Am Raspberry Pi den nativen Aux-Ausgang (oft "bcm2835 ALSA" oder "Headphones") verwenden. Je nach Anlage wird hierfür oft ein "AUX auf Cinch" Kabeladapter benötigt. ACHTUNG: Bei Änderung muss das Programm neu gestartet werden!');
    html += '<button type="button" class="btn btn-outline-danger px-4" onclick="triggerTestAlarm()" title="Löst einen Einsatz inklusive geplanten Wiederholungen aus"><i class="fa-solid fa-bell me-2"></i>Test-Einsatz simulieren</button>';
    html += '<div class="text-muted small mt-2">Hinweis: Der Alarm startet nach dem Klick zufällig innerhalb der nächsten 15 bis 30 Sekunden, um einen echten Einsatzaufbau zu simulieren.</div>';
    html += `<div id="tts-privacy-summary" class="alert alert-secondary mt-3 mb-0 border-0" style="font-size: 0.85rem;">` +
        (activeTtsMode === 'external'
            ? '<i class="fa-solid fa-cloud me-2"></i><strong>Aktiver Sprachmodus: Extern (Bing / <code>edge-tts</code>).</strong> Bibliotheken werden automatisch verwaltet und bei Bedarf selbstständig aktualisiert. Details zum Datenschutz siehe Info-Hinweis oben.'
            : '<i class="fa-solid fa-shield-halved me-2"></i><strong>Aktiver Sprachmodus: Lokal (Offline / <code>piper-tts</code>).</strong> Die Audio-Generierung erfolgt vollständig <strong>lokal und offline</strong>. Es werden keine Audiodaten oder Texte in die Cloud gesendet.') +
        `</div>`;
    html += '</div>';

    window.onExternalVoiceSelectChange = function (selectEl) {
        const customInput = document.getElementById('input-external-voice');
        const activeVoiceEl = document.getElementById('input-active-voice');
        if (!selectEl || !customInput) return;
        if (selectEl.value === 'custom') {
            if (EDGE_TTS_GERMAN_VOICES.some(v => v.val === customInput.value.trim())) {
                customInput.value = '';
            }
            customInput.style.display = 'block';
            customInput.focus();
        } else {
            customInput.style.display = 'none';
            customInput.value = selectEl.value;
            if (activeVoiceEl) activeVoiceEl.value = selectEl.value;
        }
    };

    window.resetLocalTtsDefaults = function () {
        const rateInput = document.querySelector('#form-config input[data-path="audio.rate"]');
        const modeRadio = document.querySelector('#form-config input[type="radio"][data-path="audio.tts_mode"]:checked');
        const activeMode = modeRadio ? modeRadio.value : 'local';
        if (activeMode === 'local' && rateInput) {
            rateInput.value = '-30%';
        }
        if (currentConfig && currentConfig.audio) {
            currentConfig.audio.local_rate = '-30%';
        }
        const silenceEl = document.getElementById('input-local-sentence-silence');
        const noiseEl = document.getElementById('input-local-noise-scale');
        const noiseWEl = document.getElementById('input-local-noise-w-scale');
        const normEl = document.getElementById('input-local-normalize-audio');
        if (silenceEl) silenceEl.value = 0.4;
        if (noiseEl) noiseEl.value = 0.667;
        if (noiseWEl) noiseWEl.value = 0.8;
        if (normEl) normEl.checked = true;
    };

    window.onConfigTtsModeChange = function (mode) {
        if (!currentConfig.audio) currentConfig.audio = {};
        const prevMode = currentConfig.audio.tts_mode || 'local';
        const rateInput = document.querySelector('#form-config input[data-path="audio.rate"]');
        const extVoiceSelect = document.getElementById('select-external-voice');
        const extVoiceEl = document.getElementById('input-external-voice');
        const locVoiceEl = document.getElementById('input-local-voice');
        const activeVoiceEl = document.getElementById('input-active-voice');

        if (prevMode === 'external') {
            if (extVoiceSelect && extVoiceSelect.value !== 'custom') {
                currentConfig.audio.external_voice = extVoiceSelect.value;
            } else if (extVoiceEl && extVoiceEl.value.trim()) {
                currentConfig.audio.external_voice = extVoiceEl.value.trim();
            }
            if (rateInput) currentConfig.audio.external_rate = rateInput.value.trim();
        } else {
            if (locVoiceEl) currentConfig.audio.local_voice = locVoiceEl.value;
            if (rateInput) currentConfig.audio.local_rate = rateInput.value.trim();
        }

        currentConfig.audio.tts_mode = mode;
        document.querySelectorAll('#form-config .tts-mode-card').forEach(card => {
            const isMatch = card.getAttribute('data-config-tts-mode') === mode;
            card.classList.toggle('selected', isMatch);
            const radio = card.querySelector('input[type="radio"]');
            if (radio) radio.checked = isMatch;
        });

        const extBox = document.getElementById('tts-voice-external-box');
        const locBox = document.getElementById('tts-voice-local-box');
        if (extBox) extBox.style.display = mode === 'external' ? 'block' : 'none';
        if (locBox) locBox.style.display = mode === 'local' ? 'block' : 'none';

        if (mode === 'external') {
            const v = currentConfig.audio.external_voice || 'de-DE-KillianNeural';
            const isPreset = EDGE_TTS_GERMAN_VOICES.some(item => item.val === v);
            if (extVoiceSelect) extVoiceSelect.value = isPreset ? v : 'custom';
            if (extVoiceEl) {
                extVoiceEl.value = v;
                extVoiceEl.style.display = isPreset ? 'none' : 'block';
            }
            if (activeVoiceEl) activeVoiceEl.value = v;
            if (rateInput) rateInput.value = currentConfig.audio.external_rate || '-10%';
        } else {
            const v = currentConfig.audio.local_voice || 'de_DE-thorsten-medium';
            if (locVoiceEl) locVoiceEl.value = v;
            if (activeVoiceEl) activeVoiceEl.value = v;
            if (rateInput) rateInput.value = currentConfig.audio.local_rate || '-30%';
        }

        const summary = document.getElementById('tts-privacy-summary');
        if (summary) {
            summary.innerHTML = mode === 'external'
                ? '<i class="fa-solid fa-cloud me-2"></i><strong>Aktiver Sprachmodus: Extern (Bing / <code>edge-tts</code>).</strong> Bibliotheken werden automatisch verwaltet und bei Bedarf selbstständig aktualisiert. Details zum Datenschutz siehe Info-Hinweis oben.'
                : '<i class="fa-solid fa-shield-halved me-2"></i><strong>Aktiver Sprachmodus: Lokal (Offline / <code>piper-tts</code>).</strong> Die Audio-Generierung erfolgt vollständig <strong>lokal und offline</strong>. Es werden keine Audiodaten oder Texte in die Cloud gesendet.';
        }
    };

    // Repeat Alert
    html += '<div class="config-group"><h5 class="text-primary mb-3">🔁 Alarm Wiederholungen</h5>';
    html += `<div class="form-text mb-2 text-warning fw-bold">Nach wie vielen Minuten soll ein laufender realer Einsatz erneut durchgesagt werden? (Kommagetrennte Zahlen!)</div>`;
    html += `<div class="form-text mb-2">Beispiel: Wenn hier "1.5, 3, 4.5" steht, wird die Durchsage nach 1,5 Minuten, dann nochmal nach 3 Minuten und nochmal nach 4,5 Minuten wiederholt!<br>Hat den Sinn, da nicht alle Kameraden bei der Alarmierung im Feuerwehrhaus sind sondern erst nach und nach einrücken.<br><b>Wenn keine Wiederholungen gewünscht sind, lasse dieses Feld einfach komplett leer!</b></div>`;
    html += `<input type="text" class="form-control" data-path="repeatAlert" value="${currentConfig.repeatAlert.join(', ')}">`;
    html += '</div>';

    // Text Processing
    html += '<div class="config-group"><h5 class="text-primary mb-3">📝 Text- & Sprachkorrekturen</h5>';
    html += '<p class="text-muted small">Die Computerstimme liest genau das vor, was sie bekommt. Hier kannst du einstellen, dass Abkürzungen oder Stichworte aus dem System schöner und vor allem richtig ausgesprochen werden.</p>';

    html += createDictEditor('Stichwort Mapping (Alarmarten übersetzen)', 'text_processing.keyword_mapping', currentConfig.text_processing.keyword_mapping, 'Links steht das Stichwort wie es von der Leitstelle kommt (z.B. "T VU"). Rechts steht der Satz, der vorgelesen werden soll (z.B. "Verkehrsunfall").');

    html += createDictEditor('Abkürzungen ersetzen', 'text_processing.abbreviations', currentConfig.text_processing.abbreviations, 'Wenn im Zusatztext der Leitstelle Dinge wie "BMA" oder "verm." stehen, liest die Computerstimme das oft komisch vor. Links die Abkürzung eintragen, Rechts das vollständige Wort (z.B. "Brandmeldeanlage", "vermutlich").');

    html += createDictEditor('Adress-Sonderfälle bereinigen', 'text_processing.address_replacements', currentConfig.text_processing.address_replacements, 'Ähnlich wie Abkürzungen, greift aber NUR bei der Adresse! Z.B. "AS" durch "Anschlussstelle" oder ein Pfeil ">" durch "Fahrtrichtung".');
    html += '</div>';

    // API & Webhook
    html += '<div class="config-group"><h5 class="text-primary mb-3">🔗 API & Webhook</h5>';
    html += '<p class="text-muted small">Die API-URL kann aufgerufen werden, um zu prüfen ob aktuell ein Einsatz läuft ("true" oder "false").</p>';
    html += `<div class="mb-3"><label class="form-label">API-Status Link</label><div class="input-group"><input type="text" class="form-control" readonly value="${window.location.origin}/api/is_active"><button class="btn btn-outline-secondary" type="button" onclick="window.open('${window.location.origin}/api/is_active', '_blank')"><i class="fa-solid fa-arrow-up-right-from-square"></i></button></div></div>`;
    html += createInput('Webhook URL', 'webhook.url', currentConfig.webhook?.url || '', 'url', 'Diese URL wird 1x aufgerufen (GET), sobald eine Alarmierung (Einsatz oder Probe) stattfindet. Nützlich für Smart-Home Anbindungen.');
    html += '</div>';

    // Anonyme Nutzungsstatistiken (Opt-Out)
    const telemetryEnabled = currentConfig.telemetry?.enabled !== false;
    html += '<div class="config-group"><h5 class="text-primary mb-3">📊 Anonyme Nutzungsstatistiken</h5>';
    html += '<p class="text-muted small">Alle 15 Minuten werden ausschließlich anonyme technische Angaben an <strong>ff-spittal.at</strong> gesendet (Programmversion, Betriebssystem, Installationsart, gewählte Sprach-Engine und Stimme, Alarmmodus sowie anonyme Kennzahlen wie Anzahl der Gongs/Wiederholungen und ob Webhook oder Wake on LAN aktiv sind). Das hilft bei der Weiterentwicklung und Fehlersuche.</p>';
    html += `
        <div class="form-check form-switch mb-2">
            <input class="form-check-input" type="checkbox" role="switch" id="telemetry-enabled" data-path="telemetry.enabled" ${telemetryEnabled ? 'checked' : ''}>
            <label class="form-check-label fw-semibold" for="telemetry-enabled">Anonyme Nutzungsstatistiken senden</label>
        </div>
        <div class="form-text text-muted">Es werden <strong>niemals</strong> Zugangsdaten, Einsatztexte, Adressen, Namen, Webhook-URLs, MAC-Adressen oder IP-Adressen übertragen oder gespeichert. Du kannst diese Funktion hier jederzeit deaktivieren.</div>
    `;
    html += '</div>';

    // Wake on LAN (eigene Überschrift ganz unten)
    html += '<div class="config-group"><h5 class="text-primary mb-3">⚡ Wake on LAN</h5>';
    html += '<p class="text-muted small">Weckt konfigurierte Computer im lokalen Netzwerk (z. B. Einsatz-Monitor oder PC in der Funkfixstation) bei einem Alarm automatisch per Magic Packet auf.</p>';
    html += createInput('Wake on LAN MAC-Adressen', 'wake_on_lan.macs', currentConfig.wake_on_lan?.macs || '', 'text', 'Kommagetrennte Liste von MAC-Adressen (z.B. AA:BB:CC:DD:EE:FF,AB:CD:EF:12:34:56), die bei einem Alarm geweckt werden sollen. Was ist Wake on LAN und wie richte ich es am PC ein? <a href="https://www.heise.de/tipps-tricks/Wake-on-LAN-was-ist-das-4585127.html" target="_blank">Hier klicken für eine Anleitung</a>.');
    html += `
        <div class="mb-3">
            <label class="form-label">Wake on LAN Port</label>
            <select class="form-select" data-path="wake_on_lan.port">
                <option value="9" ${currentConfig.wake_on_lan?.port == 9 ? 'selected' : ''}>Port 9 (Standard)</option>
                <option value="7" ${currentConfig.wake_on_lan?.port == 7 ? 'selected' : ''}>Port 7</option>
            </select>
            <div class="form-text">Der UDP-Port für das Magic Packet.</div>
        </div>
    `;
    html += '</div>';

    container.innerHTML = html;
}

window.addDictRow = function (containerId, path) {
    const div = document.createElement('div');
    div.className = 'd-flex mb-2 gap-2 dict-row';
    div.setAttribute('data-path', path);
    div.innerHTML = `
        <input type="text" class="form-control dict-key" placeholder="Schlüssel">
        <input type="text" class="form-control dict-val" placeholder="Wert">
        <button type="button" class="btn btn-outline-danger" onclick="this.parentElement.remove()"><i class="fa-solid fa-trash"></i></button>
    `;
    document.getElementById(containerId).appendChild(div);
};

async function saveConfig() {
    if (!currentConfig) return;

    const setPath = (obj, path, val) => {
        const parts = path.split('.');
        let curr = obj;
        for (let i = 0; i < parts.length - 1; i++) {
            if (!curr[parts[i]]) curr[parts[i]] = {};
            curr = curr[parts[i]];
        }
        curr[parts[parts.length - 1]] = val;
    };

    // Form Data erzeugen
    const data = JSON.parse(JSON.stringify(currentConfig));

    document.querySelectorAll('#form-config input[data-path], #form-config select[data-path]').forEach(el => {
        if (el.type === 'radio' && !el.checked) return;
        const path = el.getAttribute('data-path');
        let val = el.value;
        if (el.type === 'checkbox') {
            val = el.checked;
        } else if (el.type === 'number') {
            val = Number(val);
        }

        if (path === 'repeatAlert') {
            val = val.split(',').filter(s => s.trim() !== '').map(s => Number(s.trim())).filter(n => !isNaN(n) && n > 0);
        }

        if (path === 'ui.password' || path === 'credentials.password') {
            if (val === '***' || val === '') return;
        }

        if (path !== 'repeatAlert' && !el.classList.contains('dict-key') && !el.classList.contains('dict-val')) {
            setPath(currentConfig, path, val);
        } else if (path === 'repeatAlert') {
            currentConfig.repeatAlert = val;
        }
    });

    // Aktive Stimme & Rate passend zum gewählten Sprachmodus übernehmen
    if (currentConfig.audio) {
        const modeRadio = document.querySelector('#form-config input[type="radio"][data-path="audio.tts_mode"]:checked');
        const mode = modeRadio ? modeRadio.value : (currentConfig.audio.tts_mode || 'local');
        currentConfig.audio.tts_mode = mode;
        const extVoiceSelect = document.getElementById('select-external-voice');
        const extVoiceEl = document.getElementById('input-external-voice');
        const locVoiceEl = document.getElementById('input-local-voice');
        let chosenExtVoice = '';
        if (extVoiceSelect && extVoiceSelect.value !== 'custom') {
            chosenExtVoice = extVoiceSelect.value;
        } else if (extVoiceEl) {
            chosenExtVoice = extVoiceEl.value.trim();
        }
        if (chosenExtVoice) {
            currentConfig.audio.external_voice = chosenExtVoice;
        } else if (mode === 'external') {
            currentConfig.audio.external_voice = 'de-DE-KillianNeural';
        }
        if (locVoiceEl && locVoiceEl.value) currentConfig.audio.local_voice = locVoiceEl.value;
        if (mode === 'external') {
            currentConfig.audio.voice = currentConfig.audio.external_voice || 'de-DE-KillianNeural';
            currentConfig.audio.external_rate = currentConfig.audio.rate || '-10%';
        } else {
            currentConfig.audio.voice = currentConfig.audio.local_voice || 'de_DE-thorsten-medium';
            currentConfig.audio.local_rate = currentConfig.audio.rate || '-30%';
        }
    }

    ['keyword_mapping', 'abbreviations', 'address_replacements'].forEach(dictName => {
        const newDict = {};
        document.querySelectorAll(`.dict-row[data-path="text_processing.${dictName}"]`).forEach(row => {
            const key = row.querySelector('.dict-key').value.trim();
            const val = row.querySelector('.dict-val').value.trim();
            if (key) newDict[key] = val;
        });
        currentConfig.text_processing[dictName] = newDict;
    });

    let toast = document.getElementById("dl-toast");
    const voiceChanged = originalVoice && currentConfig.audio && (originalVoice !== currentConfig.audio.voice);
    const modeChanged = originalTtsMode && currentConfig.audio && (originalTtsMode !== currentConfig.audio.tts_mode);

    if (voiceChanged || modeChanged) {
        if (!toast) {
            toast = document.createElement("div");
            toast.id = "dl-toast";
            toast.style.position = "fixed";
            toast.style.bottom = "20px";
            toast.style.right = "20px";
            toast.style.backgroundColor = "#0d6efd";
            toast.style.color = "white";
            toast.style.padding = "15px 20px";
            toast.style.borderRadius = "8px";
            toast.style.boxShadow = "0 4px 6px rgba(0,0,0,0.1)";
            toast.style.zIndex = "9999";
            toast.innerHTML = '<i class="fa-solid fa-spinner fa-spin me-2"></i> Konfiguration wird gespeichert... (Bibliothek-/Modell-Download kann einige Sekunden dauern)';
            document.body.appendChild(toast);
        }
        toast.style.display = "block";
    }

    try {
        const res = await fetch('/api/config', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(currentConfig)
        });
        if (toast) toast.style.display = "none";
        if (res.ok) {
            originalVoice = currentConfig.audio ? currentConfig.audio.voice : null;
            originalTtsMode = currentConfig.audio ? currentConfig.audio.tts_mode : null;
            // alert('Konfiguration gespeichert!'); // Remove alert if we are going to restart anyway, or keep it? The alert might block the restart. Let's keep it but they have to click ok. Actually, let's keep it.
            alert('Konfiguration gespeichert!');
            return true;
        }
        else {
            const errData = await res.json();
            alert('Fehler beim Speichern: ' + (errData.detail || 'Unbekannter Fehler'));
            return false;
        }
    } catch (e) {
        if (toast) toast.style.display = "none";
        alert('Netzwerkfehler.');
        return false;
    }
}

async function saveConfigAndRestart() {
    const success = await saveConfig();
    if (success) {
        restartSystem();
    }
}

async function testConnection() {
    const success = await saveConfig();
    if (!success) return;
    try {
        const res = await fetch('/api/reconnect', { method: 'POST' });
        if (res.ok) {
            const data = await res.json();
            if (data.success) {
                alert("Erfolgreich verbunden!");
                checkSystemStatus();
            } else {
                alert("Verbindung fehlgeschlagen: " + (data.error || "Falsche Zugangsdaten?"));
                checkSystemStatus();
            }
        } else {
            alert("Fehler beim Serveraufruf.");
        }
    } catch (e) {
        alert("Netzwerkfehler beim Testen der Verbindung.");
    }
}

// --- Logs ---
async function loadLogs() {
    try {
        const res = await fetch('/api/history');
        if (res.ok) {
            const logs = await res.json();
            renderLogs(logs);
        }
    } catch (e) { }
}

function renderLogs(logs) {
    const tbody = document.querySelector('#logs-table tbody');
    tbody.innerHTML = '';

    logs.sort((a, b) => new Date(b.detectionTime || 0) - new Date(a.detectionTime || 0));

    logs.forEach(log => {
        const dt = new Date(log.detectionTime);
        const timeStr = isNaN(dt) ? 'Unbekannt' : dt.toLocaleString('de-DE');

        // Find if it was an alarm or manual
        const isAlarm = log.id ? true : false;
        const rowClass = isAlarm ? 'alarm-row' : '';
        const gongVal = log.gong || log.gong_used || 0;

        let gongText = gongVal;
        if (gongVal == 0) {
            gongText = 'Kein';
        } else if (currentConfig && currentConfig.gongs) {
            const gInfo = currentConfig.gongs.find(g => g.id == gongVal);
            if (gInfo) gongText = gInfo.name;
        } else {
            if (gongVal == 1) gongText = 'Einsatz';
            else if (gongVal == 2) gongText = 'Folgeeinsatz';
            else if (gongVal == 3) gongText = 'Jugend';
            else if (gongVal == 4) gongText = 'Durchsage';
            else if (gongVal == 5) gongText = 'ÖBB';
        }

        let detailsHtml = '';
        if (log.durchsage_text || log.final_text) {
            detailsHtml += `<strong>Gesprochen:</strong> ${log.durchsage_text || log.final_text}<br>`;
        }
        if (log.description) {
            detailsHtml += `<strong>Zusatzinfo:</strong> ${log.description}<br>`;
        }
        if (log.type) {
            detailsHtml += `<strong>Typ:</strong> ${log.type}`;
        }
        if (!detailsHtml) detailsHtml = '-';

        tbody.innerHTML += `
            <tr class="${rowClass}">
                <td class="text-nowrap">${timeStr}</td>
                <td><strong>${gongText}</strong></td>
                <td>${log.placeLAWZ ? log.placeLAWZ + ' ' : ''}${log.additionalAddressInfo || '-'}</td>
                <td>
                    ${detailsHtml}
                </td>
            </tr>
        `;
    });
}

// --- Gongs Management ---
window.currentGongs = [];
let draggedGongId = null;

function _escapeHtml(str) {
    return String(str ?? '').replace(/[&<>"']/g, ch => ({
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#39;'
    }[ch]));
}

async function loadGongs() {
    try {
        const res = await fetch('/api/gongs', { cache: 'no-store' });
        if (res.ok) {
            const gongs = await res.json();
            window.currentGongs = gongs;
            if (currentConfig) {
                currentConfig.gongs = gongs;
                populateGongsSelect();
                if (typeof updateFormFields === 'function') updateFormFields();
            }

            const hintEl = document.getElementById('gongs-admin-hint');
            if (hintEl) {
                hintEl.style.display = window.currentRole === 'admin' ? 'block' : 'none';
            }

            const tbody = document.querySelector('#gongs-table tbody');
            tbody.innerHTML = '';
            const isAdmin = window.currentRole === 'admin';

            gongs.forEach((g, idx) => {
                const isProtected = (g.id === 1 || g.id === 2);
                const isAlarmText = g.is_alarm ? '<span class="badge bg-danger">Alarm</span>' : '<span class="badge bg-secondary">Durchsage</span>';
                const stdBadge = isProtected ? ' <span class="badge bg-light text-dark border ms-1" style="font-size: 0.7rem;">Standard</span>' : '';

                let orderCell = `<span class="fw-semibold">${idx + 1}</span>`;
                if (isAdmin) {
                    if (isProtected) {
                        orderCell = `<span class="fw-semibold">${idx + 1}</span> <i class="fa-solid fa-lock text-muted ms-1" title="Feste Position"></i>`;
                    } else {
                        orderCell = `
                            <div class="d-flex align-items-center gap-2">
                                <span class="text-muted" style="cursor: grab;" title="Zum Umsortieren ziehen"><i class="fa-solid fa-grip-vertical"></i></span>
                                <span class="fw-semibold">${idx + 1}</span>
                            </div>
                        `;
                    }
                }

                let adminActions = '';
                if (isAdmin) {
                    let editBtn = '';
                    let resetBtn = '';
                    let deleteBtn = '';

                    if (isProtected) {
                        resetBtn = `<button type="button" class="btn btn-sm btn-outline-info" onclick="resetGong(${g.id})" title="Auf Standard zurücksetzen"><i class="fa-solid fa-rotate-left"></i></button>`;
                        deleteBtn = `<button type="button" class="btn btn-sm btn-outline-secondary" disabled title="Standard-Gong (geschützt)"><i class="fa-solid fa-lock"></i></button>`;
                    } else {
                        editBtn = `<button type="button" class="btn btn-sm btn-outline-secondary" onclick="openEditGongModal(${g.id})" title="Bearbeiten (Name, Kategorie, Audio)"><i class="fa-solid fa-pen"></i></button>`;
                        deleteBtn = `<button type="button" class="btn btn-sm btn-outline-danger" onclick="deleteGong(${g.id})" title="Löschen"><i class="fa-solid fa-trash"></i></button>`;
                    }

                    const replaceInput = `<input type="file" id="replace-file-${g.id}" style="display:none" accept=".mp3" onchange="replaceGong(${g.id}, this)">
                                          <button type="button" class="btn btn-sm btn-outline-warning" onclick="document.getElementById('replace-file-${g.id}').click()" title="Audio-Datei ersetzen"><i class="fa-solid fa-upload"></i></button>`;
                    adminActions = [editBtn, replaceInput, resetBtn, deleteBtn].filter(Boolean).join(' ');
                }

                const dragAttrs = (isAdmin && !isProtected)
                    ? `draggable="true" data-gong-id="${g.id}" ondragstart="onGongDragStart(event, ${g.id})" ondragover="onGongDragOver(event)" ondragleave="onGongDragLeave(event)" ondrop="onGongDrop(event, ${g.id})" ondragend="onGongDragEnd(event)"`
                    : `data-gong-id="${g.id}"`;

                tbody.innerHTML += `
                    <tr ${dragAttrs}>
                        <td>${orderCell}</td>
                        <td>${_escapeHtml(g.name)}${stdBadge}</td>
                        <td>${isAlarmText}</td>
                        <td class="text-nowrap">
                            <button type="button" class="btn btn-sm btn-outline-primary" onclick="previewGongId(${g.id})" title="Vorhören"><i class="fa-solid fa-play"></i></button>
                            ${adminActions}
                        </td>
                    </tr>
                `;
            });
        }
    } catch (e) {
        alert("Fehler beim Laden der Gongs");
    }
}

function openEditGongModal(id) {
    if (id === 1 || id === 2) return;
    const gong = (window.currentGongs || []).find(g => g.id === id);
    if (!gong) return;

    document.getElementById('edit-gong-id').value = String(gong.id);
    document.getElementById('edit-gong-name').value = gong.name || '';
    document.getElementById('edit-gong-alarm').value = gong.is_alarm ? 'true' : 'false';
    const fileInput = document.getElementById('edit-gong-file');
    if (fileInput) fileInput.value = '';

    const modalEl = document.getElementById('editGongModal');
    const modal = bootstrap.Modal.getOrCreateInstance(modalEl);
    modal.show();
}

async function saveGongEdit(event) {
    event.preventDefault();
    const id = parseInt(document.getElementById('edit-gong-id').value);
    const name = document.getElementById('edit-gong-name').value.trim();
    const isAlarm = document.getElementById('edit-gong-alarm').value === 'true';
    const fileInput = document.getElementById('edit-gong-file');
    const saveBtn = document.getElementById('btn-save-edit-gong');

    if (!name) {
        alert("Bitte einen Gong-Namen eingeben.");
        return;
    }

    saveBtn.disabled = true;
    try {
        const res = await fetch(`/api/gongs/${id}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name: name, is_alarm: isAlarm })
        });
        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            alert("Fehler beim Speichern: " + (err.detail || "Unbekannt"));
            return;
        }

        if (fileInput && fileInput.files.length > 0) {
            const formData = new FormData();
            formData.append('file', fileInput.files[0]);
            const upRes = await fetch(`/api/gongs/${id}/audio`, { method: 'POST', body: formData });
            if (!upRes.ok) {
                const err = await upRes.json().catch(() => ({}));
                alert("Name/Kategorie gespeichert, aber Audio-Upload fehlgeschlagen: " + (err.detail || "Unbekannt"));
            }
        }

        const modalEl = document.getElementById('editGongModal');
        const modal = bootstrap.Modal.getInstance(modalEl);
        if (modal) modal.hide();

        await loadGongs();
    } catch (e) {
        alert("Netzwerkfehler beim Speichern.");
    } finally {
        saveBtn.disabled = false;
    }
}

function onGongDragStart(event, id) {
    if (id === 1 || id === 2) {
        event.preventDefault();
        return;
    }
    draggedGongId = id;
    event.dataTransfer.effectAllowed = 'move';
    event.dataTransfer.setData('text/plain', String(id));
    event.currentTarget.classList.add('opacity-50');
}

function onGongDragOver(event) {
    if (draggedGongId === null) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = 'move';
    event.currentTarget.classList.add('table-active');
}

function onGongDragLeave(event) {
    event.currentTarget.classList.remove('table-active');
}

async function onGongDrop(event, targetId) {
    event.preventDefault();
    event.currentTarget.classList.remove('table-active');
    const sourceId = draggedGongId;
    draggedGongId = null;
    if (sourceId === null || sourceId === targetId || targetId === 1 || targetId === 2) return;

    const gongs = [...(window.currentGongs || [])];
    const fixed = gongs.filter(g => g.id === 1 || g.id === 2);
    const others = gongs.filter(g => g.id !== 1 && g.id !== 2);
    const fromIdx = others.findIndex(g => g.id === sourceId);
    const toIdx = others.findIndex(g => g.id === targetId);
    if (fromIdx === -1 || toIdx === -1) return;

    const [moved] = others.splice(fromIdx, 1);
    others.splice(toIdx, 0, moved);
    await saveGongOrder([...fixed, ...others].map(g => g.id));
}

function onGongDragEnd(event) {
    draggedGongId = null;
    event.currentTarget.classList.remove('opacity-50');
    document.querySelectorAll('#gongs-table tbody tr').forEach(tr => tr.classList.remove('table-active'));
}

async function saveGongOrder(orderIds) {
    try {
        const res = await fetch('/api/gongs/reorder', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ order: orderIds })
        });
        if (res.ok) {
            await loadGongs();
        } else {
            const err = await res.json().catch(() => ({}));
            alert("Fehler beim Umsortieren: " + (err.detail || "Unbekannt"));
        }
    } catch (e) {
        alert("Netzwerkfehler beim Umsortieren.");
    }
}

async function deleteGong(id) {
    if (!confirm("Diesen Gong wirklich löschen?")) return;
    try {
        const res = await fetch(`/api/gongs/${id}`, { method: 'DELETE' });
        if (res.ok) {
            loadGongs();
            loadConfig(); // Refresh config and dropdown
        } else {
            alert("Fehler beim Löschen.");
        }
    } catch (e) {
        alert("Netzwerkfehler.");
    }
}

async function replaceGong(id, inputElement) {
    if (inputElement.files.length === 0) return;
    if (!confirm("Diesen Gong wirklich überschreiben?")) {
        inputElement.value = '';
        return;
    }
    const formData = new FormData();
    formData.append('file', inputElement.files[0]);
    try {
        const res = await fetch(`/api/gongs/${id}/audio`, { method: 'POST', body: formData });
        if (res.ok) {
            alert("Gong erfolgreich ersetzt!");
        } else {
            alert("Fehler beim Ersetzen.");
        }
    } catch (e) {
        alert("Netzwerkfehler.");
    }
    inputElement.value = '';
}

async function resetGong(id) {
    if (!confirm("Soll dieser Gong wirklich auf den Standard-Gong zurückgesetzt werden?")) return;
    try {
        const res = await fetch(`/api/gongs/${id}/reset`, { method: 'POST' });
        if (res.ok) {
            alert("Gong auf Standard zurückgesetzt!");
        } else {
            const err = await res.json();
            alert("Fehler: " + (err.detail || "Unbekannt"));
        }
    } catch (e) {
        alert("Netzwerkfehler.");
    }
}

function populateGongsSelect() {
    const select = document.getElementById('announce-gong');
    if (!select || !currentConfig || !currentConfig.gongs) return;

    const currentVal = select.value;
    
    // Generiere neues HTML
    let newHtml = '<option value="0">Keinen</option>';
    currentConfig.gongs.forEach(g => {
        newHtml += `<option value="${g.id}">${g.name}</option>`;
    });
    
    // Prüfe, ob sich die Optionen überhaupt geändert haben (vermeidet UI-Glitches / DOM-Trashing)
    const temp = document.createElement('select');
    temp.innerHTML = newHtml;
    
    let changed = false;
    if (select.options.length !== temp.options.length) {
        changed = true;
    } else {
        for (let i = 0; i < select.options.length; i++) {
            if (select.options[i].value !== temp.options[i].value || select.options[i].text !== temp.options[i].text) {
                changed = true;
                break;
            }
        }
    }
    
    if (!changed) return; // Nichts zu tun!

    select.innerHTML = newHtml;

    if (Array.from(select.options).some(o => o.value === currentVal)) {
        select.value = currentVal;
    } else {
        select.value = "0";
    }
    
    if (typeof window.updateFormFields === 'function') {
        window.updateFormFields();
    }
}

async function triggerTestAlarm() {
    if (!confirm("Achtung: Dies löst einen Test-Alarm aus, der WIE EIN ECHTER EINSATZ verarbeitet wird (inklusive Gong, Durchsage und geplanten Wiederholungen). Der Einsatz wird nach einer zufälligen Verzögerung (15-30 Sekunden) starten. Fortfahren?")) return;
    try {
        const res = await fetch('/api/test_alarm', { method: 'POST' });
        if (res.ok) {
            alert("Test-Einsatz wurde in die Warteschlange eingereiht und startet zufällig in 15 bis 30 Sekunden!");
            loadLogs(); // Update history
        } else {
            alert("Fehler beim Starten des Test-Einsatzes.");
        }
    } catch (e) {
        alert("Netzwerkfehler.");
    }
}

// --- System & Wartung ---
async function downloadSyslog() {
    window.open('/api/syslog', '_blank');
}

async function restartSystem() {
    if (confirm("⚠️ Bist du sicher, dass du das gesamte Alarmdurchsage Server System neu starten möchtest? (Die Verbindung wird kurz unterbrochen)")) {
        try {
            const res = await fetch('/api/restart', { method: 'POST' });
            if (res.ok) {
                alert("System startet neu! Seite lädt gleich automatisch neu!");
            } else {
                alert("Fehler beim Neustart.");
            }
        } catch (e) {
            alert("System startet neu! Die Verbindung wurde getrennt.");
        }
    }
}

async function uninstallSystem() {
    if (confirm("⚠️ ACHTUNG: Willst du die Alarmdurchsage wirklich DEINSTALLIEREN?\n\nDer Server wird gestoppt und aus dem Autostart bzw. als Container/Systemdienst entfernt.")) {
        const deleteFiles = confirm("Sollen auch alle Dateien und der Installationsordner (inkl. config.json, Historie und eigene Gongs) unwiderruflich gelöscht werden?\n\n• OK = Programm UND alle Dateien komplett löschen\n• Abbrechen = Nur Programm/Container/Autostart entfernen, Dateien behalten");
        if (confirm("⚠️ LETZTE WARNUNG: Bist du absolut sicher? Die Deinstallation wird jetzt gestartet!")) {
            try {
                const res = await fetch(`/api/uninstall?delete_files=${deleteFiles ? 'true' : 'false'}`, { method: 'DELETE' });
                if (res.ok) {
                    alert("Deinstallation erfolgreich gestartet. Das System wird nun beendet. Auf Wiedersehen!");
                    document.body.innerHTML = "<h1 style='text-align:center; margin-top:20vh; color:#dc3545;'>System wurde deinstalliert.</h1><p style='text-align:center;'>Du kannst dieses Fenster nun schließen.</p>";
                } else {
                    alert("Fehler bei der Deinstallation. Prüfe die Logs.");
                }
            } catch (e) {
                alert("Deinstallation gestartet. Die Verbindung wurde getrennt.");
                document.body.innerHTML = "<h1 style='text-align:center; margin-top:20vh; color:#dc3545;'>System wird deinstalliert...</h1><p style='text-align:center;'>Du kannst dieses Fenster nun schließen.</p>";
            }
        }
    }
}

window.scanWifi = async function () {
    const select = document.getElementById('wifi-ssid');
    const prevValue = select.value;
    select.innerHTML = '<option value="">Suche Netzwerke...</option>';
    select.disabled = true;

    try {
        const res = await fetch('/api/network/wifi');
        if (res.ok) {
            const data = await res.json();
            select.innerHTML = '';
            let optionExists = false;
            if (data.networks && data.networks.length > 0) {
                data.networks.forEach(n => {
                    select.innerHTML += `<option value="${n}">${n}</option>`;
                    if (n === prevValue) optionExists = true;
                });

                // Restore previous selection if it's still available or was custom set
                if (prevValue && !optionExists) {
                    select.innerHTML += `<option value="${prevValue}">${prevValue}</option>`;
                }
                if (prevValue) {
                    select.value = prevValue;
                }
                select.disabled = false;
            } else {
                select.innerHTML = '<option value="">Keine Netzwerke gefunden</option>';
            }
        } else {
            select.innerHTML = '<option value="">Fehler beim Suchen</option>';
        }
    } catch (e) {
        select.innerHTML = '<option value="">Netzwerkfehler</option>';
    }
};

window.loadNetworkStatus = async function () {
    try {
        const res = await fetch('/api/network/status');
        if (res.ok) {
            const data = await res.json();

            if (data.mode === 'disabled' || data.os === 'Windows') {
                const navItem = document.querySelector('a[onclick="switchTab(\'internet\')"]');
                if (navItem) {
                    navItem.parentElement.style.display = 'none';
                }
                // Also hide the tab content itself if it was somehow active
                const tabContent = document.getElementById('tab-internet');
                if (tabContent) {
                    tabContent.style.display = 'none';
                }
                return;
            }

            if (data.mode === 'wlan' && data.ssid) {
                const wlanRadio = document.querySelector('input[name="internet_mode"][value="wlan"]');
                if (wlanRadio) {
                    wlanRadio.checked = true;
                    $(wlanRadio).trigger('change');
                }

                const select = document.getElementById('wifi-ssid');
                select.innerHTML = `<option value="${data.ssid}">${data.ssid}</option>`;
                select.value = data.ssid;

                await scanWifi();

                let badge = document.getElementById('current-wifi-badge');
                if (!badge) {
                    badge = document.createElement('span');
                    badge.id = 'current-wifi-badge';
                    badge.className = 'badge bg-success ms-2';
                    badge.innerHTML = 'Aktuell verbunden';
                    document.querySelector('label[for="wifi-ssid"]')?.appendChild(badge) || document.getElementById('wifi-ssid').parentElement.querySelector('label').appendChild(badge);
                }

                // Set password placeholder and remove required
                const pwdInput = document.getElementById('wifi-password');
                pwdInput.placeholder = '(Gespeichert - nur eingeben, um zu ändern)';
                pwdInput.required = false;
            } else {
                const lanRadio = document.querySelector('input[name="internet_mode"][value="lan"]');
                if (lanRadio) {
                    lanRadio.checked = true;
                    $(lanRadio).trigger('change');
                }
                let badge = document.getElementById('current-wifi-badge');
                if (badge) badge.remove();

                const pwdInput = document.getElementById('wifi-password');
                pwdInput.placeholder = 'Passwort für das gewählte Netzwerk';
                pwdInput.required = true;
            }
        }
    } catch (e) {
        console.error("Fehler beim Laden des Netzwerkstatus", e);
    }
};

// --- Updates ---
let updatePollTimer = null;
let updateElapsedTimer = null;

function _formatElapsed(sec) {
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

function _renderUpdateProgress(st) {
    const box = document.getElementById('update-progress-box');
    const bar = document.getElementById('update-progress-bar');
    const stepEl = document.getElementById('update-progress-step');
    const pctEl = document.getElementById('update-progress-pct');
    const logEl = document.getElementById('update-progress-log');
    const errEl = document.getElementById('update-progress-error');
    if (!box || !bar || !stepEl || !pctEl) return;

    box.style.display = 'block';
    const pct = Math.max(0, Math.min(100, Number(st.percent || 0)));
    bar.style.width = `${pct}%`;
    bar.setAttribute('aria-valuenow', String(pct));
    pctEl.textContent = `${pct}%`;
    stepEl.textContent = st.step || 'Update läuft...';

    bar.classList.remove('bg-info', 'bg-success', 'bg-danger', 'progress-bar-animated', 'progress-bar-striped');
    if (st.state === 'error') {
        bar.classList.add('bg-danger');
        if (errEl) {
            errEl.textContent = st.error || st.step || 'Unbekannter Fehler beim Update.';
            errEl.style.display = 'block';
        }
    } else if (st.state === 'done') {
        bar.classList.add('bg-success');
        if (errEl) errEl.style.display = 'none';
    } else {
        bar.classList.add('bg-info', 'progress-bar-striped', 'progress-bar-animated');
        if (errEl) errEl.style.display = 'none';
    }

    if (logEl) {
        const logs = Array.isArray(st.logs) ? st.logs : [];
        if (logs.length > 0) {
            logEl.textContent = logs.join('\n');
            logEl.style.display = 'block';
            logEl.scrollTop = logEl.scrollHeight;
        } else {
            logEl.style.display = 'none';
        }
    }
}

function _stopUpdateTimers() {
    if (updatePollTimer) {
        clearInterval(updatePollTimer);
        updatePollTimer = null;
    }
    if (updateElapsedTimer) {
        clearInterval(updateElapsedTimer);
        updateElapsedTimer = null;
    }
}

function _startUpdatePolling(initialBootId, startedAtMs) {
    _stopUpdateTimers();
    const btn = document.getElementById('btn-run-update');
    const elapsedEl = document.getElementById('update-progress-elapsed');
    const alertEl = document.getElementById('update-alert');
    if (alertEl) alertEl.style.display = 'block';
    if (btn) {
        btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin me-2"></i>Update läuft...';
        btn.disabled = true;
    }

    const startMs = startedAtMs || Date.now();
    if (elapsedEl) {
        elapsedEl.textContent = _formatElapsed(Math.max(0, Math.floor((Date.now() - startMs) / 1000)));
    }
    updateElapsedTimer = setInterval(() => {
        if (elapsedEl) {
            elapsedEl.textContent = _formatElapsed(Math.max(0, Math.floor((Date.now() - startMs) / 1000)));
        }
    }, 1000);

    let wentDown = false;

    const finishSuccess = (msg) => {
        _stopUpdateTimers();
        _renderUpdateProgress({
            state: 'done',
            percent: 100,
            step: msg || 'Update abgeschlossen! Seite wird neu geladen...'
        });
        setTimeout(() => window.location.reload(), 1500);
    };

    updatePollTimer = setInterval(async () => {
        try {
            const res = await fetch('/api/update_status', { cache: 'no-store' });
            if (res.status === 401) {
                try {
                    const authRes = await fetch('/api/auth_status', { cache: 'no-store' });
                    if (authRes.ok) {
                        const authData = await authRes.json();
                        if ((authData.boot_id && initialBootId && authData.boot_id !== initialBootId) || (!initialBootId && wentDown)) {
                            finishSuccess('Neuer Server gestartet! Seite wird neu geladen...');
                            return;
                        }
                    }
                } catch (e2) {}
                return;
            }
            if (res.ok) {
                const st = await res.json();
                _renderUpdateProgress(st);

                if (st.state === 'error') {
                    _stopUpdateTimers();
                    if (btn) {
                        btn.innerHTML = '<i class="fa-solid fa-arrows-rotate me-2"></i>Erneut versuchen';
                        btn.disabled = false;
                    }
                    return;
                }

                if (st.boot_id && initialBootId && st.boot_id !== initialBootId) {
                    finishSuccess('Update abgeschlossen! Neuer Server ist aktiv – lade Seite neu...');
                    return;
                }

                if (!initialBootId && wentDown && (st.state === 'done' || st.state === 'idle')) {
                    finishSuccess('Update abgeschlossen! Seite wird neu geladen...');
                    return;
                }
            }
        } catch (e) {
            wentDown = true;
            _renderUpdateProgress({
                state: 'restarting',
                percent: 90,
                step: 'Server startet neu – warte auf Verbindung...'
            });
        }

        if (Date.now() - startMs > 15 * 60 * 1000) {
            _stopUpdateTimers();
            _renderUpdateProgress({
                state: 'error',
                percent: 90,
                step: 'Zeitüberschreitung beim Warten auf den Neustart.',
                error: 'Das Update dauert ungewöhnlich lange (über 15 Minuten). Bitte prüfe das Programmlog oder lade die Seite manuell neu.'
            });
            if (btn) {
                btn.innerHTML = '<i class="fa-solid fa-arrows-rotate me-2"></i>Jetzt aktualisieren';
                btn.disabled = false;
            }
        }
    }, 2000);
}

async function checkUpdate() {
    try {
        const res = await fetch('/api/update_check', { cache: 'no-store' });
        if (res.ok) {
            const data = await res.json();
            if (data.update_available) {
                document.getElementById('update-current-version').innerText = data.current;
                document.getElementById('update-latest-version').innerText = data.latest;
                const notesEl = document.getElementById('update-notes-container');
                if (notesEl) {
                    const notesText = (data.notes || '').trim();
                    if (notesText) {
                        notesEl.textContent = notesText;
                        notesEl.style.display = 'block';
                    } else {
                        notesEl.textContent = '';
                        notesEl.style.display = 'none';
                    }
                }
                document.getElementById('update-alert').style.display = 'block';
            }
        }

        // Laufendes oder fehlgeschlagenes Update beim Öffnen/Neuladen weiter anzeigen
        const stRes = await fetch('/api/update_status', { cache: 'no-store' });
        if (stRes.ok) {
            const st = await stRes.json();
            const ageSec = st.updated_at ? (Date.now() / 1000 - st.updated_at) : 9999;
            if ((st.state === 'running' || st.state === 'restarting') && ageSec < 600) {
                _renderUpdateProgress(st);
                _startUpdatePolling(st.boot_id || '', st.started_at ? st.started_at * 1000 : Date.now());
            } else if (st.state === 'error' && ageSec < 3600) {
                document.getElementById('update-alert').style.display = 'block';
                _renderUpdateProgress(st);
            }
        }
    } catch (e) {
        console.error("Fehler beim Update Check", e);
    }
}

async function runUpdate() {
    if (!confirm("Möchtest du das Update jetzt installieren? Der Server wird dabei neu gestartet.")) return;

    const btn = document.getElementById('btn-run-update');
    btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin me-2"></i>Update läuft...';
    btn.disabled = true;

    let initialBootId = '';
    try {
        const preRes = await fetch('/api/update_status', { cache: 'no-store' });
        if (preRes.ok) {
            const pre = await preRes.json();
            initialBootId = pre.boot_id || '';
        }
    } catch (e) {}

    _renderUpdateProgress({
        state: 'running',
        percent: 5,
        step: 'Starte Update-Prozess...',
        logs: []
    });

    try {
        const runRes = await fetch('/api/update_run', { method: 'POST' });
        if (!runRes.ok) {
            throw new Error(`HTTP ${runRes.status}`);
        }
        const runData = await runRes.json();
        if (runData.boot_id) initialBootId = runData.boot_id;
        _startUpdatePolling(initialBootId, Date.now());
    } catch (e) {
        _renderUpdateProgress({
            state: 'error',
            percent: 0,
            step: 'Fehler beim Starten des Updates.',
            error: String(e)
        });
        btn.innerHTML = '<i class="fa-solid fa-arrows-rotate me-2"></i>Jetzt aktualisieren';
        btn.disabled = false;
    }
}
