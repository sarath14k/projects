// Web Remote Pro - Client App

document.addEventListener('DOMContentLoaded', () => {
    // DOM Elements
    const tabBtns = document.querySelectorAll('.tab-btn');
    const tabPanes = document.querySelectorAll('.tab-pane');
    const trackpad = document.getElementById('trackpad');
    const ipDisplay = document.getElementById('ip-display');
    const statusText = document.getElementById('status-text');
    const statusDot = document.getElementById('status-dot');
    const volumeLabel = document.getElementById('volume-label');
    const keyboardInput = document.getElementById('keyboard-input');
    const keyboardArea = keyboardInput.parentElement;

    // Display host IP
    ipDisplay.textContent = `Host: ${window.location.hostname || 'localhost'}:${window.location.port || '5000'}`;

    // Haptic Feedback Helper
    const vibrate = (ms = 15) => {
        if ('vibrate' in navigator) {
            navigator.vibrate(ms);
        }
    };

    // Toast Notification Helper
    function showToast(message, type = 'info') {
        let toastContainer = document.getElementById('toast-container');
        if (!toastContainer) {
            toastContainer = document.createElement('div');
            toastContainer.id = 'toast-container';
            toastContainer.style.cssText = `
                position: fixed;
                bottom: 80px;
                left: 50%;
                transform: translateX(-50%);
                z-index: 1000;
                display: flex;
                flex-direction: column;
                gap: 8px;
                pointer-events: none;
                width: calc(100% - 32px);
                max-width: 400px;
            `;
            document.body.appendChild(toastContainer);
        }
        
        const toast = document.createElement('div');
        toast.style.cssText = `
            background: rgba(15, 17, 33, 0.9);
            backdrop-filter: blur(12px);
            -webkit-backdrop-filter: blur(12px);
            border: 1px solid rgba(255, 255, 255, 0.08);
            border-radius: 12px;
            padding: 12px 16px;
            color: #f0f2ff;
            font-size: 0.85rem;
            font-weight: 500;
            display: flex;
            align-items: center;
            gap: 10px;
            box-shadow: 0 8px 32px rgba(0, 0, 0, 0.4);
            animation: toastIn 0.35s cubic-bezier(0.34, 1.56, 0.64, 1) forwards;
            transition: all 0.3s ease;
        `;
        
        let icon = 'info';
        if (type === 'success') {
            icon = 'check_circle';
            toast.style.borderLeft = '3px solid #10b981';
        } else if (type === 'error') {
            icon = 'error';
            toast.style.borderLeft = '3px solid #ef4444';
        } else {
            toast.style.borderLeft = '3px solid #3b82f6';
        }
        
        toast.innerHTML = `
            <span class="material-symbols-outlined" style="color: ${type === 'success' ? '#10b981' : type === 'error' ? '#ef4444' : '#3b82f6'}">${icon}</span>
            <span>${message}</span>
        `;
        
        toastContainer.appendChild(toast);
        
        setTimeout(() => {
            toast.style.opacity = '0';
            toast.style.transform = 'translate(-50%, 10px)';
            setTimeout(() => {
                toast.remove();
            }, 300);
        }, 3000);
    }

    // Tab Navigation
    tabBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            vibrate(10);
            tabBtns.forEach(b => b.classList.remove('active'));
            tabPanes.forEach(p => p.classList.remove('active'));

            btn.classList.add('active');
            const tabId = btn.getAttribute('data-tab');
            document.getElementById(tabId).classList.add('active');
        });
    });

    // API Request Wrapper
    async function sendCommand(endpoint, data = {}) {
        try {
            const response = await fetch(endpoint, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify(data)
            });
            if (!response.ok) throw new Error('Network response not ok');
            
            // Mark online
            statusDot.className = 'status-dot online';
            statusText.textContent = 'Online';
            
            return await response.json();
        } catch (error) {
            console.error('API Error:', error);
            statusDot.className = 'status-dot offline';
            statusText.textContent = 'Offline';
            return { status: 'error', message: error.message };
        }
    }

    // --- Trackpad Input Handling ---
    let lastX = 0;
    let lastY = 0;
    let isMoving = false;
    let touchStartTime = 0;
    let lastTapTime = 0;
    const scrollThreshold = 10; // Scroll detection start
    
    // Smooth touchpad delta scaling
    const sensitivity = 1.3;

    trackpad.addEventListener('touchstart', (e) => {
        vibrate(8);
        const touch = e.touches[0];
        lastX = touch.clientX;
        lastY = touch.clientY;
        isMoving = true;
        touchStartTime = Date.now();
        trackpad.classList.add('active');
    });

    // Request throttling variables
    let animationFrameId = null;
    let pendingX = 0;
    let pendingY = 0;

    trackpad.addEventListener('touchmove', (e) => {
        if (!isMoving) return;
        e.preventDefault();

        const touch = e.touches[0];
        const dx = (touch.clientX - lastX) * sensitivity;
        const dy = (touch.clientY - lastY) * sensitivity;

        lastX = touch.clientX;
        lastY = touch.clientY;

        // Check if touch is within scroll zone (right 15% of trackpad)
        const rect = trackpad.getBoundingClientRect();
        const touchXRelative = touch.clientX - rect.left;
        const inScrollZone = touchXRelative > (rect.width * 0.82);

        if (inScrollZone) {
            // Scroll action
            // Send scroll every few pixels
            if (Math.abs(dy) > 1) {
                // Negative is scroll down, positive is scroll up
                sendCommand('/api/mouse/scroll', { y: Math.round(-dy * 0.5) });
            }
        } else {
            // Mouse move action
            pendingX += dx;
            pendingY += dy;

            if (!animationFrameId) {
                animationFrameId = requestAnimationFrame(() => {
                    if (Math.round(pendingX) !== 0 || Math.round(pendingY) !== 0) {
                        sendCommand('/api/mouse/move', { 
                            x: Math.round(pendingX), 
                            y: Math.round(pendingY) 
                        });
                    }
                    pendingX = 0;
                    pendingY = 0;
                    animationFrameId = null;
                });
            }
        }
    }, { passive: false });

    trackpad.addEventListener('touchend', (e) => {
        isMoving = false;
        trackpad.classList.remove('active');
        
        const duration = Date.now() - touchStartTime;
        if (duration < 250) {
            // It's a tap!
            const now = Date.now();
            if (now - lastTapTime < 250) {
                // Double tap
                vibrate(25);
                sendCommand('/api/mouse/click', { button: 'left' });
                setTimeout(() => sendCommand('/api/mouse/click', { button: 'left' }), 50);
            } else {
                // Single tap
                vibrate(15);
                sendCommand('/api/mouse/click', { button: 'left' });
            }
            lastTapTime = now;
        }
    });

    // Mouse buttons
    document.getElementById('btn-left-click').addEventListener('click', () => {
        vibrate(12);
        sendCommand('/api/mouse/click', { button: 'left' });
    });
    document.getElementById('btn-middle-click').addEventListener('click', () => {
        vibrate(12);
        sendCommand('/api/mouse/click', { button: 'middle' });
    });
    document.getElementById('btn-right-click').addEventListener('click', () => {
        vibrate(12);
        sendCommand('/api/mouse/click', { button: 'right' });
    });


    // --- Media Controls ---
    const mediaActions = {
        'btn-vol-down': 'volume_down',
        'btn-vol-up': 'volume_up',
        'btn-mute': 'mute',
        'btn-prev': 'prev',
        'btn-next': 'next',
        'btn-play-pause': 'play_pause'
    };

    Object.entries(mediaActions).forEach(([btnId, action]) => {
        document.getElementById(btnId).addEventListener('click', () => {
            vibrate(15);
            sendCommand('/api/media/control', { action });
            if (action.startsWith('volume') || action === 'mute') {
                setTimeout(updateStatus, 300);
            }
        });
    });

    // --- Keyboard Controls ---
    const keys = {
        'btn-key-esc': 'esc',
        'btn-key-tab': 'tab',
        'btn-key-super': 'super',
        'btn-key-space': 'space',
        'btn-key-backspace': 'backspace',
        'btn-key-enter': 'enter',
        'btn-key-up': 'up',
        'btn-key-down': 'down',
        'btn-key-left': 'left',
        'btn-key-right': 'right'
    };

    Object.entries(keys).forEach(([btnId, key]) => {
        document.getElementById(btnId).addEventListener('click', () => {
            vibrate(12);
            sendCommand('/api/keyboard/key', { key });
        });
    });

    // Real-time Keyboard Handling
    const initValue = "  "; // two spaces
    keyboardInput.value = initValue;

    keyboardInput.addEventListener('focus', () => {
        keyboardArea.classList.add('focused');
        keyboardInput.placeholder = "Keyboard Active - Type here...";
    });
    keyboardInput.addEventListener('blur', () => {
        keyboardArea.classList.remove('focused');
        keyboardInput.placeholder = "Tap to open keyboard...";
    });

    keyboardArea.addEventListener('click', () => {
        keyboardInput.focus();
    });

    keyboardInput.addEventListener('input', (e) => {
        const val = keyboardInput.value;
        const len = val.length;

        if (len > initValue.length) {
            const addedText = val.substring(initValue.length);
            sendCommand('/api/keyboard/type', { text: addedText });
        } else if (len < initValue.length) {
            const diff = initValue.length - len;
            for (let i = 0; i < diff; i++) {
                sendCommand('/api/keyboard/key', { key: 'backspace' });
            }
        }
        keyboardInput.value = initValue;
    });

    keyboardInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
            vibrate(10);
            sendCommand('/api/keyboard/key', { key: 'enter' });
            e.preventDefault();
        } else if (e.key === 'Tab') {
            vibrate(10);
            sendCommand('/api/keyboard/key', { key: 'tab' });
            e.preventDefault();
        } else if (e.key === 'Escape') {
            vibrate(10);
            sendCommand('/api/keyboard/key', { key: 'esc' });
            e.preventDefault();
        }
        keyboardInput.value = initValue;
    });

    // --- System Controls ---
    document.getElementById('btn-sys-lock').addEventListener('click', () => {
        vibrate(25);
        sendCommand('/api/system/control', { action: 'lock' });
    });

    document.getElementById('btn-sys-suspend').addEventListener('click', () => {
        vibrate(30);
        if (confirm('Suspend System?')) {
            sendCommand('/api/system/control', { action: 'suspend' });
        }
    });

    document.getElementById('btn-sys-reboot').addEventListener('click', () => {
        vibrate(35);
        if (confirm('Reboot System?')) {
            sendCommand('/api/system/control', { action: 'reboot' });
        }
    });

    document.getElementById('btn-sys-poweroff').addEventListener('click', () => {
        vibrate(40);
        if (confirm('Shut down System?')) {
            sendCommand('/api/system/control', { action: 'poweroff' });
        }
    });

    // --- Desktop Shortcuts ---
    const desktopShortcuts = {
        'btn-shortcut-quit': ['super', 'q'],
        'btn-shortcut-search': ['super', 'd'],
        'btn-shortcut-terminal': ['super', 'return'],
        'btn-shortcut-files': ['super', 'e'],
        'btn-shortcut-browser': ['super', 'b'],
        'btn-shortcut-float': ['super', 's']
    };

    Object.entries(desktopShortcuts).forEach(([btnId, keys]) => {
        const btn = document.getElementById(btnId);
        if (btn) {
            btn.addEventListener('click', () => {
                vibrate(15);
                sendCommand('/api/keyboard/shortcut', { keys });
            });
        }
    });

    // --- File Manager / Sharing ---
    let currentFilesPath = 'Downloads';
    const selectedPaths = new Set();
    const filesBreadcrumbs = document.getElementById('files-breadcrumbs');
    const fileList = document.getElementById('file-list');
    const fileListEmpty = document.getElementById('file-list-empty');
    const btnFilesRefresh = document.getElementById('btn-files-refresh');
    const fileUploadInput = document.getElementById('file-upload-input');
    const fileDropZone = document.getElementById('file-drop-zone');
    const uploadProgressContainer = document.getElementById('upload-progress-container');
    const uploadProgressText = document.getElementById('upload-progress-text');
    const uploadProgressPercent = document.getElementById('upload-progress-percent');
    const uploadProgressFill = document.getElementById('upload-progress-fill');
    
    // Selection Actions DOM Elements
    const selectionActionsPanel = document.getElementById('selection-actions-panel');
    const selectionCount = document.getElementById('selection-count');
    const btnDownloadSelected = document.getElementById('btn-download-selected');
    const btnDeleteSelected = document.getElementById('btn-delete-selected');
    const btnClearSelection = document.getElementById('btn-clear-selection');

    function formatBytes(bytes) {
        if (bytes === 0) return '0 Bytes';
        const k = 1024;
        const sizes = ['Bytes', 'KB', 'MB', 'GB'];
        const i = Math.floor(Math.log(bytes) / Math.log(k));
        return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
    }

    function getFileIcon(item) {
        if (item.is_dir) return 'folder';
        const ext = item.name.split('.').pop().toLowerCase();
        if (['jpg', 'jpeg', 'png', 'gif', 'webp', 'svg', 'bmp'].includes(ext)) return 'image';
        if (['mp4', 'mkv', 'avi', 'mov', 'webm', 'flv'].includes(ext)) return 'video_file';
        if (['mp3', 'wav', 'flac', 'ogg', 'm4a'].includes(ext)) return 'audio_file';
        if (['pdf', 'epub'].includes(ext)) return 'picture_as_pdf';
        if (['txt', 'md', 'json', 'xml', 'html', 'css', 'js', 'py', 'sh'].includes(ext)) return 'description';
        if (['zip', 'tar', 'gz', 'rar', '7z'].includes(ext)) return 'folder_zip';
        return 'insert_drive_file';
    }

    async function loadFiles(path) {
        currentFilesPath = path;
        selectedPaths.clear();
        updateSelectionPanel();
        updateBreadcrumbs(path);
        
        const res = await sendCommand('/api/files/list', { path });
        if (res && res.status === 'ok') {
            fileList.innerHTML = '';
            const items = res.items || [];
            
            if (items.length === 0) {
                fileListEmpty.style.display = 'flex';
            } else {
                fileListEmpty.style.display = 'none';
                items.forEach(item => {
                    const li = document.createElement('li');
                    li.className = 'file-item';
                    
                    const iconName = getFileIcon(item);
                    const iconClass = item.is_dir ? 'dir' : 'file';
                    const sizeStr = item.is_dir ? 'Folder' : formatBytes(item.size);
                    const dateStr = new Date(item.modified * 1000).toLocaleDateString(undefined, {
                        month: 'short',
                        day: 'numeric',
                        hour: '2-digit',
                        minute: '2-digit'
                    });

                    li.innerHTML = `
                        <input type="checkbox" class="file-checkbox">
                        <div class="file-info-col">
                            <span class="material-symbols-outlined file-icon ${iconClass}">${iconName}</span>
                            <div class="file-details">
                                <span class="file-name">${item.name}</span>
                                <span class="file-meta"><span>${sizeStr}</span> • <span>${dateStr}</span></span>
                            </div>
                        </div>
                        <div class="file-actions-col">
                            <button class="btn btn-file-action download" title="Download">
                                <span class="material-symbols-outlined">download</span>
                            </button>
                            <button class="btn btn-file-action delete" title="Delete">
                                <span class="material-symbols-outlined">delete</span>
                            </button>
                        </div>
                    `;

                    // Bind checkbox click
                    const checkbox = li.querySelector('.file-checkbox');
                    checkbox.addEventListener('click', (e) => {
                        e.stopPropagation();
                        vibrate(8);
                        if (checkbox.checked) {
                            selectedPaths.add(item.path);
                        } else {
                            selectedPaths.delete(item.path);
                        }
                        updateSelectionPanel();
                    });

                    // Bind item click
                    const infoCol = li.querySelector('.file-info-col');
                    infoCol.addEventListener('click', () => {
                        vibrate(10);
                        if (item.is_dir) {
                            loadFiles(item.path);
                        } else {
                            downloadFile(item.path);
                        }
                    });

                    // Bind download action
                    li.querySelector('.download').addEventListener('click', (e) => {
                        e.stopPropagation();
                        vibrate(12);
                        downloadFile(item.path, item.is_dir);
                    });

                    // Bind delete action
                    li.querySelector('.delete').addEventListener('click', (e) => {
                        e.stopPropagation();
                        vibrate(25);
                        if (confirm(`Are you sure you want to delete ${item.name}?`)) {
                            deleteItem(item.path);
                        }
                    });

                    fileList.appendChild(li);
                });
            }
        } else {
            console.error('Failed to load files:', res ? res.message : 'No response');
        }
    }

    function updateBreadcrumbs(path) {
        filesBreadcrumbs.innerHTML = '';
        
        const homeSpan = document.createElement('span');
        homeSpan.className = 'breadcrumb-item';
        homeSpan.textContent = 'Home';
        homeSpan.addEventListener('click', () => {
            vibrate(8);
            loadFiles('');
        });
        filesBreadcrumbs.appendChild(homeSpan);
        
        if (!path || path === '.' || path === '') {
            homeSpan.className = 'breadcrumb-item active';
            return;
        }

        const parts = path.split('/');
        let accumulatedPath = '';
        
        parts.forEach((part, index) => {
            if (!part) return;
            
            const separator = document.createElement('span');
            separator.className = 'breadcrumb-separator';
            separator.textContent = ' > ';
            filesBreadcrumbs.appendChild(separator);
            
            accumulatedPath = accumulatedPath ? `${accumulatedPath}/${part}` : part;
            const itemSpan = document.createElement('span');
            itemSpan.className = 'breadcrumb-item';
            itemSpan.textContent = part;
            
            if (index === parts.length - 1) {
                itemSpan.className = 'breadcrumb-item active';
            } else {
                const targetPath = accumulatedPath;
                itemSpan.addEventListener('click', () => {
                    vibrate(8);
                    loadFiles(targetPath);
                });
            }
            filesBreadcrumbs.appendChild(itemSpan);
        });
    }

    function downloadFile(filePath, isDir = false) {
        const fileName = filePath.split('/').pop();
        const dlName = isDir ? `${fileName}.zip` : fileName;
        
        uploadProgressContainer.style.display = 'flex';
        uploadProgressText.textContent = `Downloading ${dlName}...`;
        uploadProgressPercent.textContent = '0%';
        uploadProgressFill.style.width = '0%';
        showToast(`Starting download of ${dlName}`, 'info');

        const xhr = new XMLHttpRequest();
        xhr.open('GET', `/api/files/download?file=${encodeURIComponent(filePath)}`, true);
        xhr.responseType = 'blob';

        xhr.onprogress = (e) => {
            if (e.lengthComputable) {
                const percentComplete = Math.round((e.loaded / e.total) * 100);
                uploadProgressPercent.textContent = `${percentComplete}%`;
                uploadProgressFill.style.width = `${percentComplete}%`;
            }
        };

        xhr.onload = () => {
            uploadProgressContainer.style.display = 'none';
            if (xhr.status === 200) {
                const blob = xhr.response;
                const link = document.createElement('a');
                link.href = window.URL.createObjectURL(blob);
                link.download = dlName;
                document.body.appendChild(link);
                link.click();
                document.body.removeChild(link);
                window.URL.revokeObjectURL(link.href);
                showToast(`Downloaded ${dlName} successfully`, 'success');
            } else {
                showToast(`Download failed: HTTP ${xhr.status}`, 'error');
            }
        };

        xhr.onerror = () => {
            uploadProgressContainer.style.display = 'none';
            showToast('Error downloading file.', 'error');
        };

        xhr.send();
    }

    async function deleteItem(filePath) {
        const fileName = filePath.split('/').pop();
        const res = await sendCommand('/api/files/delete', { path: filePath });
        if (res && res.status === 'ok') {
            showToast(`Deleted ${fileName}`, 'success');
            loadFiles(currentFilesPath);
        } else {
            showToast('Failed to delete: ' + (res ? res.message : 'Unknown error'), 'error');
        }
    }

    function uploadFiles(files) {
        if (files.length === 0) return;
        
        const formData = new FormData();
        for (let i = 0; i < files.length; i++) {
            formData.append('files', files[i]);
        }

        uploadProgressContainer.style.display = 'flex';
        uploadProgressText.textContent = `Uploading ${files.length} file(s)...`;
        uploadProgressPercent.textContent = '0%';
        uploadProgressFill.style.width = '0%';
        showToast(`Starting upload of ${files.length} file(s)`, 'info');

        const xhr = new XMLHttpRequest();
        xhr.open('POST', `/api/files/upload?dir=${encodeURIComponent(currentFilesPath)}`, true);

        xhr.upload.onprogress = (e) => {
            if (e.lengthComputable) {
                const percentComplete = Math.round((e.loaded / e.total) * 100);
                uploadProgressPercent.textContent = `${percentComplete}%`;
                uploadProgressFill.style.width = `${percentComplete}%`;
            }
        };

        xhr.onload = () => {
            uploadProgressContainer.style.display = 'none';
            if (xhr.status === 200) {
                const res = JSON.parse(xhr.responseText);
                if (res.status === 'ok') {
                    showToast('Upload completed successfully!', 'success');
                    loadFiles(currentFilesPath);
                } else {
                    showToast('Upload failed: ' + res.message, 'error');
                }
            } else {
                showToast('Upload failed with server error.', 'error');
            }
        };

        xhr.onerror = () => {
            uploadProgressContainer.style.display = 'none';
            showToast('Error making upload request.', 'error');
        };

        xhr.send(formData);
    }

    function updateSelectionPanel() {
        if (selectedPaths.size > 0) {
            selectionActionsPanel.style.display = 'flex';
            selectionCount.textContent = `${selectedPaths.size} item(s) selected`;
        } else {
            selectionActionsPanel.style.display = 'none';
        }
    }

    function downloadMultiple(paths) {
        showToast(`Starting zip download of ${paths.length} items`, 'info');
        
        uploadProgressContainer.style.display = 'flex';
        uploadProgressText.textContent = `Downloading ${paths.length} items...`;
        uploadProgressPercent.textContent = '0%';
        uploadProgressFill.style.width = '0%';

        const queryPaths = paths.map(p => encodeURIComponent(p)).join(',');
        const xhr = new XMLHttpRequest();
        xhr.open('GET', `/api/files/download?files=${queryPaths}`, true);
        xhr.responseType = 'blob';

        xhr.onprogress = (e) => {
            if (e.lengthComputable) {
                const percentComplete = Math.round((e.loaded / e.total) * 100);
                uploadProgressPercent.textContent = `${percentComplete}%`;
                uploadProgressFill.style.width = `${percentComplete}%`;
            }
        };

        xhr.onload = () => {
            uploadProgressContainer.style.display = 'none';
            if (xhr.status === 200) {
                const blob = xhr.response;
                const link = document.createElement('a');
                link.href = window.URL.createObjectURL(blob);
                link.download = "selected_files.zip";
                document.body.appendChild(link);
                link.click();
                document.body.removeChild(link);
                window.URL.revokeObjectURL(link.href);
                showToast(`Downloaded archive successfully`, 'success');
                
                selectedPaths.clear();
                document.querySelectorAll('.file-checkbox').forEach(cb => cb.checked = false);
                updateSelectionPanel();
            } else {
                showToast(`Download failed: HTTP ${xhr.status}`, 'error');
            }
        };

        xhr.onerror = () => {
            uploadProgressContainer.style.display = 'none';
            showToast('Error downloading files.', 'error');
        };

        xhr.send();
    }

    btnClearSelection.addEventListener('click', () => {
        vibrate(8);
        selectedPaths.clear();
        document.querySelectorAll('.file-checkbox').forEach(cb => cb.checked = false);
        updateSelectionPanel();
    });

    btnDownloadSelected.addEventListener('click', () => {
        vibrate(12);
        if (selectedPaths.size === 0) return;
        downloadMultiple(Array.from(selectedPaths));
    });

    btnDeleteSelected.addEventListener('click', async () => {
        vibrate(25);
        if (selectedPaths.size === 0) return;
        if (confirm(`Are you sure you want to delete the ${selectedPaths.size} selected items?`)) {
            const pathsArr = Array.from(selectedPaths);
            selectedPaths.clear();
            updateSelectionPanel();
            
            showToast(`Deleting ${pathsArr.length} item(s)...`, 'info');
            let successCount = 0;
            for (const path of pathsArr) {
                const res = await sendCommand('/api/files/delete', { path });
                if (res && res.status === 'ok') {
                    successCount++;
                }
            }
            showToast(`Deleted ${successCount} item(s)`, 'success');
            loadFiles(currentFilesPath);
        }
    });

    btnFilesRefresh.addEventListener('click', () => {
        vibrate(10);
        loadFiles(currentFilesPath);
    });

    fileUploadInput.addEventListener('change', (e) => {
        uploadFiles(e.target.files);
    });

    ['dragenter', 'dragover'].forEach(eventName => {
        fileDropZone.addEventListener(eventName, (e) => {
            e.preventDefault();
            e.stopPropagation();
            fileDropZone.classList.add('file-drop-zone-active');
        }, false);
    });

    ['dragleave', 'drop'].forEach(eventName => {
        fileDropZone.addEventListener(eventName, (e) => {
            e.preventDefault();
            e.stopPropagation();
            fileDropZone.classList.remove('file-drop-zone-active');
        }, false);
    });

    fileDropZone.addEventListener('drop', (e) => {
        const dt = e.dataTransfer;
        const files = dt.files;
        uploadFiles(files);
    }, false);

    tabBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            const tabId = btn.getAttribute('data-tab');
            if (tabId === 'files-tab') {
                loadFiles(currentFilesPath);
            }
        });
    });

    async function updateStatus() {
        try {
            const res = await sendCommand('/api/status');
            if (res && res.volume) {
                let vol = res.volume.replace('Volume:', '').trim();
                volumeLabel.textContent = `Volume: ${vol}`;
                
                const muteBtn = document.getElementById('btn-mute');
                if (vol.toLowerCase().includes('mute')) {
                    muteBtn.classList.add('active');
                } else {
                    muteBtn.classList.remove('active');
                }
            }
        } catch (e) {
            console.error('Failed to get status update', e);
        }
    }

    setInterval(updateStatus, 5000);
    updateStatus();
});
