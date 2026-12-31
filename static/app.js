// App State
const state = {
    apiKey: '',
    reqFile: null,
    assignmentFile: null,
    checklist: [],
    results: null,
    activeFilter: 'all'
};

// DOM Elements
const elements = {
    apiKeyInput: document.getElementById('api-key-input'),
    toggleApiKeyBtn: document.getElementById('toggle-api-key-btn'),
    apiKeyHint: document.getElementById('api-key-hint'),
    apiKeyWrapper: document.querySelector('.api-key-input-wrapper'),
    statusBanner: document.getElementById('status-banner'),
    statusBannerTitle: document.getElementById('status-banner-title'),
    statusBannerMessage: document.getElementById('status-banner-message'),
    statusBannerClose: document.getElementById('status-banner-close'),
    
    // Stages
    stageUploadReq: document.getElementById('stage-upload-requirements'),
    stageChecklist: document.getElementById('stage-checklist'),
    stageUploadAssignment: document.getElementById('stage-upload-assignment'),
    stageDashboard: document.getElementById('stage-dashboard'),
    
    // Upload Requirements
    reqDropZone: document.getElementById('req-drop-zone'),
    reqFileInput: document.getElementById('req-file-input'),
    reqFileDetails: document.getElementById('req-file-details'),
    reqFileName: document.getElementById('req-file-name'),
    reqFileSize: document.getElementById('req-file-size'),
    removeReqFileBtn: document.getElementById('remove-req-file-btn'),
    generateChecklistBtn: document.getElementById('generate-checklist-btn'),
    
    // Checklist
    checklistContainer: document.getElementById('checklist-items-container'),
    checklistTotalMarks: document.getElementById('checklist-total-marks'),
    addReqBtn: document.getElementById('add-req-btn'),
    backToUploadReqBtn: document.getElementById('back-to-upload-req-btn'),
    proceedToAssignmentBtn: document.getElementById('proceed-to-assignment-btn'),
    
    // Upload Assignment
    assignmentDropZone: document.getElementById('assignment-drop-zone'),
    assignmentFileInput: document.getElementById('assignment-file-input'),
    assignmentFileDetails: document.getElementById('assignment-file-details'),
    assignmentFileName: document.getElementById('assignment-file-name'),
    assignmentFileSize: document.getElementById('assignment-file-size'),
    removeAssignmentFileBtn: document.getElementById('remove-assignment-file-btn'),
    backToChecklistBtn: document.getElementById('back-to-checklist-btn'),
    gradeAssignmentBtn: document.getElementById('grade-assignment-btn'),
    
    // Dashboard
    scoreRing: document.getElementById('score-ring'),
    dashboardScore: document.getElementById('dashboard-score'),
    dashboardTotalPossible: document.getElementById('dashboard-total-possible'),
    dashboardGrade: document.getElementById('dashboard-grade'),
    countFulfilled: document.getElementById('count-fulfilled'),
    countPartial: document.getElementById('count-partial'),
    countMissing: document.getElementById('count-missing'),
    dashboardOverallFeedback: document.getElementById('dashboard-overall-feedback'),
    dashboardSuggestions: document.getElementById('dashboard-suggestions'),
    complianceCardsContainer: document.getElementById('compliance-cards-container'),
    restartBtn: document.getElementById('restart-btn'),
    exportReportBtn: document.getElementById('export-report-btn'),
    
    // Filter Tabs
    btnCountAll: document.getElementById('btn-count-all'),
    btnCountFulfilled: document.getElementById('btn-count-fulfilled'),
    btnCountPartial: document.getElementById('btn-count-partial'),
    btnCountMissing: document.getElementById('btn-count-missing'),
    filterTabs: document.querySelectorAll('.tab-btn'),
    
    // Modal
    reqModal: document.getElementById('req-modal'),
    modalTitle: document.getElementById('modal-title'),
    editItemId: document.getElementById('edit-item-id'),
    modalReqTitle: document.getElementById('modal-req-title'),
    modalReqDesc: document.getElementById('modal-req-desc'),
    modalReqCategory: document.getElementById('modal-req-category'),
    modalReqMarks: document.getElementById('modal-req-marks'),
    closeModalBtn: document.getElementById('close-modal-btn'),
    cancelModalBtn: document.getElementById('cancel-modal-btn'),
    saveReqBtn: document.getElementById('save-req-btn'),
    
    // Loader Overlay
    loaderOverlay: document.getElementById('loader-overlay'),
    loaderTitle: document.getElementById('loader-title'),
    loaderMessage: document.getElementById('loader-message'),
    loaderProgress: document.getElementById('loader-progress')
};

// Initialize App
document.addEventListener('DOMContentLoaded', async () => {
    // Load Saved API Key
    const savedKey = localStorage.getItem('gemini_api_key');
    if (savedKey && savedKey !== 'configured_on_server') {
        state.apiKey = savedKey;
        elements.apiKeyInput.value = savedKey;
    } else if (savedKey === 'configured_on_server') {
        localStorage.removeItem('gemini_api_key');
    }
    
    // Check whether a limited shared server key is available
    try {
        const response = await fetch('/api/config');
        if (response.ok) {
            const data = await response.json();
            if (data.has_api_key) {
                elements.apiKeyInput.placeholder = "Optional: paste a key, or use the limited demo";
                if (elements.apiKeyHint) {
                    elements.apiKeyHint.textContent = "A limited shared demo key is enabled. Paste your own key for uninterrupted use.";
                }
                if (!state.apiKey) {
                    state.apiKey = "configured_on_server";
                }
            } else if (elements.apiKeyHint) {
                elements.apiKeyHint.textContent = "Paste your own Gemini API key. This public app does not spend a shared server key by default.";
            }
        }
    } catch (e) {
        console.error("Failed to check server config:", e);
    }
    
    setupEventListeners();
});

// Event Listeners Setup
function setupEventListeners() {
    // API Key toggle
    elements.toggleApiKeyBtn.addEventListener('click', () => {
        const type = elements.apiKeyInput.type === 'password' ? 'text' : 'password';
        elements.apiKeyInput.type = type;
        const icon = elements.toggleApiKeyBtn.querySelector('i');
        icon.className = type === 'password' ? 'fa-solid fa-eye' : 'fa-solid fa-eye-slash';
    });
    
    elements.apiKeyInput.addEventListener('input', (e) => {
        state.apiKey = e.target.value.trim();
        localStorage.setItem('gemini_api_key', state.apiKey);
        if (elements.apiKeyWrapper) {
            elements.apiKeyWrapper.classList.remove('needs-key');
        }
        hideStatusBanner();
    });

    if (elements.statusBannerClose) {
        elements.statusBannerClose.addEventListener('click', hideStatusBanner);
    }

    // --- STAGE 1: REQUIREMENTS UPLOAD ---
    setupDragAndDrop(elements.reqDropZone, elements.reqFileInput, (file) => {
        state.reqFile = file;
        showFileDetails(elements.reqFileDetails, elements.reqFileName, elements.reqFileSize, file);
        elements.generateChecklistBtn.disabled = false;
        elements.reqDropZone.style.display = 'none';
    });
    
    elements.removeReqFileBtn.addEventListener('click', () => {
        state.reqFile = null;
        elements.reqFileInput.value = '';
        elements.reqFileDetails.style.display = 'none';
        elements.reqDropZone.style.display = 'flex';
        elements.generateChecklistBtn.disabled = true;
    });
    
    elements.generateChecklistBtn.addEventListener('click', extractRequirements);

    // --- STAGE 2: CHECKLIST ACTIONS ---
    elements.backToUploadReqBtn.addEventListener('click', () => {
        switchStage(elements.stageChecklist, elements.stageUploadReq);
    });
    
    elements.addReqBtn.addEventListener('click', () => {
        openModal(null); // Open blank for adding
    });
    
    elements.proceedToAssignmentBtn.addEventListener('click', () => {
        if (state.checklist.length === 0) {
            alert("Checklist cannot be empty. Please extract or add at least one requirement.");
            return;
        }
        switchStage(elements.stageChecklist, elements.stageUploadAssignment);
    });

    // --- STAGE 3: ASSIGNMENT UPLOAD ---
    setupDragAndDrop(elements.assignmentDropZone, elements.assignmentFileInput, (file) => {
        state.assignmentFile = file;
        showFileDetails(elements.assignmentFileDetails, elements.assignmentFileName, elements.assignmentFileSize, file);
        elements.gradeAssignmentBtn.disabled = false;
        elements.assignmentDropZone.style.display = 'none';
    });
    
    elements.removeAssignmentFileBtn.addEventListener('click', () => {
        state.assignmentFile = null;
        elements.assignmentFileInput.value = '';
        elements.assignmentFileDetails.style.display = 'none';
        elements.assignmentDropZone.style.display = 'flex';
        elements.gradeAssignmentBtn.disabled = true;
    });
    
    elements.backToChecklistBtn.addEventListener('click', () => {
        switchStage(elements.stageUploadAssignment, elements.stageChecklist);
    });
    
    elements.gradeAssignmentBtn.addEventListener('click', gradeAssignment);

    // --- STAGE 4: DASHBOARD ACTIONS ---
    elements.restartBtn.addEventListener('click', restartProcess);
    elements.exportReportBtn.addEventListener('click', () => window.print());
    
    // Filter tabs click
    elements.filterTabs.forEach(tab => {
        tab.addEventListener('click', (e) => {
            elements.filterTabs.forEach(t => t.classList.remove('active'));
            e.currentTarget.classList.add('active');
            state.activeFilter = e.currentTarget.getAttribute('data-filter');
            renderEvaluationCards();
        });
    });

    // --- MODAL ACTIONS ---
    elements.closeModalBtn.addEventListener('click', closeModal);
    elements.cancelModalBtn.addEventListener('click', closeModal);
    elements.saveReqBtn.addEventListener('click', saveChecklistItem);
    elements.reqModal.addEventListener('click', (e) => {
        if (e.target === elements.reqModal) closeModal();
    });
}

// Drag & Drop helper functions
function setupDragAndDrop(zone, input, onFileSelect) {
    // Click to browse
    zone.addEventListener('click', () => input.click());
    
    input.addEventListener('change', (e) => {
        if (e.target.files.length > 0) {
            onFileSelect(e.target.files[0]);
        }
    });
    
    zone.addEventListener('dragover', (e) => {
        e.preventDefault();
        zone.classList.add('drag-over');
    });
    
    zone.addEventListener('dragleave', () => {
        zone.classList.remove('drag-over');
    });
    
    zone.addEventListener('drop', (e) => {
        e.preventDefault();
        zone.classList.remove('drag-over');
        if (e.dataTransfer.files.length > 0) {
            onFileSelect(e.dataTransfer.files[0]);
        }
    });
}

function showFileDetails(container, nameElem, sizeElem, file) {
    nameElem.textContent = file.name;
    // Format file size
    const size = file.size;
    if (size < 1024) sizeElem.textContent = `${size} B`;
    else if (size < 1024 * 1024) sizeElem.textContent = `${(size / 1024).toFixed(1)} KB`;
    else sizeElem.textContent = `${(size / (1024 * 1024)).toFixed(1)} MB`;
    
    container.style.display = 'flex';
}

// Stage switcher animation helper
function switchStage(fromStage, toStage) {
    fromStage.style.display = 'none';
    fromStage.classList.remove('active-stage');
    
    toStage.style.display = 'block';
    setTimeout(() => {
        toStage.classList.add('active-stage');
    }, 10);
}

// Loader helper functions
function showLoader(title, message, progress = 20) {
    elements.loaderTitle.textContent = title;
    elements.loaderMessage.textContent = message;
    elements.loaderProgress.style.width = `${progress}%`;
    elements.loaderOverlay.style.display = 'flex';
}

function updateLoader(message, progress) {
    elements.loaderMessage.textContent = message;
    elements.loaderProgress.style.width = `${progress}%`;
}

function hideLoader() {
    elements.loaderOverlay.style.display = 'none';
}

function hideStatusBanner() {
    if (!elements.statusBanner) return;
    elements.statusBanner.hidden = true;
    elements.statusBanner.className = 'status-banner';
}

function showStatusBanner(title, message, tone = 'error') {
    if (!elements.statusBanner) {
        alert(`${title}: ${message}`);
        return;
    }
    elements.statusBanner.hidden = false;
    elements.statusBanner.className = `status-banner ${tone}`;
    elements.statusBannerTitle.textContent = title;
    elements.statusBannerMessage.textContent = message;
}

function formatApiDetail(detail, fallback) {
    if (!detail) return fallback;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) {
        return detail.map((item) => item.msg || item.detail || JSON.stringify(item)).join(' ');
    }
    if (typeof detail === 'object' && detail.message) return detail.message;
    return fallback;
}

async function readApiError(response, fallback) {
    let detail = fallback;
    try {
        const payload = await response.json();
        detail = formatApiDetail(payload.detail, fallback);
    } catch (e) {
        detail = fallback;
    }

    if (response.status === 401) {
        return {
            title: 'API key required',
            message: detail || 'Paste your own Gemini API key in the header to continue.',
            tone: 'warning',
            needsKey: true
        };
    }
    if (response.status === 403) {
        return {
            title: 'Shared server key disabled',
            message: detail || 'This demo does not use a shared server key. Paste your own Gemini API key to continue.',
            tone: 'warning',
            needsKey: true
        };
    }
    if (response.status === 429) {
        const retryAfter = response.headers.get('Retry-After');
        const waitHint = retryAfter ? ` Try again in about ${retryAfter} seconds.` : '';
        return {
            title: 'Usage limit reached',
            message: `${detail || 'Too many requests. Please wait and try again.'}${waitHint}`,
            tone: 'warning',
            needsKey: false
        };
    }
    if (response.status === 413) {
        return {
            title: 'File too large',
            message: detail || 'The uploaded file exceeds the size limit.',
            tone: 'error',
            needsKey: false
        };
    }
    return {
        title: 'Request failed',
        message: detail,
        tone: 'error',
        needsKey: false
    };
}

function presentApiError(errorInfo) {
    showStatusBanner(errorInfo.title, errorInfo.message, errorInfo.tone);
    if (errorInfo.needsKey && elements.apiKeyWrapper) {
        elements.apiKeyWrapper.classList.add('needs-key');
        elements.apiKeyInput.focus();
    }
}

// --- API ACTIONS ---

// Extract requirements
async function extractRequirements() {
    if (!state.reqFile) return;

    hideStatusBanner();
    showLoader("Analyzing Guidelines", "Uploading file to server...", 15);
    
    const formData = new FormData();
    formData.append("file", state.reqFile);
    
    try {
        updateLoader("Extracting text from document...", 40);
        
        const headers = {};
        if (state.apiKey && state.apiKey !== 'configured_on_server') {
            headers['x-api-key'] = state.apiKey;
        }

        const response = await fetch('/api/extract-requirements', {
            method: 'POST',
            headers: headers,
            body: formData
        });
        
        if (!response.ok) {
            hideLoader();
            presentApiError(await readApiError(response, "Server error while processing guidelines."));
            return;
        }
        
        updateLoader("Constructing interactive requirement checklist...", 80);
        const data = await response.json();
        
        state.checklist = data.checklist || [];
        renderChecklist();
        
        hideLoader();
        switchStage(elements.stageUploadReq, elements.stageChecklist);
        
    } catch (error) {
        hideLoader();
        console.error(error);
        showStatusBanner('Extraction failed', error.message || 'The guidelines could not be processed.', 'error');
    }
}

// Grade Assignment
async function gradeAssignment() {
    if (!state.assignmentFile) return;

    hideStatusBanner();
    showLoader("Evaluating Assignment", "Uploading assignment file...", 15);
    
    const formData = new FormData();
    formData.append("file", state.assignmentFile);
    formData.append("requirements", JSON.stringify(state.checklist));
    
    try {
        updateLoader("Extracting assignment content...", 40);
        
        const headers = {};
        if (state.apiKey && state.apiKey !== 'configured_on_server') {
            headers['x-api-key'] = state.apiKey;
        }

        const response = await fetch('/api/grade-assignment', {
            method: 'POST',
            headers: headers,
            body: formData
        });
        
        if (!response.ok) {
            hideLoader();
            presentApiError(await readApiError(response, "Server error during evaluation."));
            return;
        }
        
        updateLoader("Assessing checklist compliance and scoring content...", 80);
        const data = await response.json();
        
        state.results = data;
        renderDashboard();
        
        hideLoader();
        switchStage(elements.stageUploadAssignment, elements.stageDashboard);
        
    } catch (error) {
        hideLoader();
        console.error(error);
        showStatusBanner('Evaluation failed', error.message || 'The assignment could not be graded.', 'error');
    }
}

// --- CHECKLIST EDITING ---
function renderChecklist() {
    elements.checklistContainer.innerHTML = '';
    let totalMarks = 0;
    
    state.checklist.forEach(item => {
        totalMarks += Number(item.max_marks) || 0;
        
        const cat = item.category || 'Other';
        const row = document.createElement('tr');
        row.innerHTML = `
            <td><span class="category-badge ${cat.toLowerCase()}">${cat}</span></td>
            <td>
                <h4>${item.requirement}</h4>
                <p class="desc">${item.description}</p>
            </td>
            <td style="text-align: right;"><span class="marks-value">${item.max_marks}</span> Marks</td>
            <td>
                <div class="card-actions">
                    <button class="card-action-btn edit" onclick="openModal(${item.id})" title="Edit"><i class="fa-solid fa-pen-to-square"></i></button>
                    <button class="card-action-btn delete" onclick="deleteChecklistItem(${item.id})" title="Delete"><i class="fa-solid fa-trash"></i></button>
                </div>
            </td>
        `;
        elements.checklistContainer.appendChild(row);
    });
    
    elements.checklistTotalMarks.textContent = totalMarks;
}

function deleteChecklistItem(id) {
    if (confirm("Are you sure you want to remove this requirement?")) {
        state.checklist = state.checklist.filter(item => item.id !== id);
        renderChecklist();
    }
}

// Modal handling
function openModal(id = null) {
    if (id !== null) {
        // Edit Mode
        const item = state.checklist.find(x => x.id === id);
        if (!item) return;
        
        elements.modalTitle.textContent = "Edit Checklist Requirement";
        elements.editItemId.value = id;
        elements.modalReqTitle.value = item.requirement;
        elements.modalReqDesc.value = item.description;
        elements.modalReqCategory.value = item.category;
        elements.modalReqMarks.value = item.max_marks;
    } else {
        // Add Mode
        elements.modalTitle.textContent = "Add Checklist Requirement";
        elements.editItemId.value = '';
        elements.modalReqTitle.value = '';
        elements.modalReqDesc.value = '';
        elements.modalReqCategory.value = 'Content';
        elements.modalReqMarks.value = '10';
    }
    elements.reqModal.style.display = 'flex';
}

function closeModal() {
    elements.reqModal.style.display = 'none';
}

function saveChecklistItem() {
    const title = elements.modalReqTitle.value.trim();
    const desc = elements.modalReqDesc.value.trim();
    const category = elements.modalReqCategory.value;
    const marks = Number(elements.modalReqMarks.value) || 0;
    const editId = elements.editItemId.value;
    
    if (!title || !desc) {
        alert("Please fill in both the Requirement Title and Description.");
        return;
    }
    
    if (editId) {
        // Update item
        const index = state.checklist.findIndex(x => x.id === Number(editId));
        if (index !== -1) {
            state.checklist[index] = {
                ...state.checklist[index],
                requirement: title,
                description: desc,
                category: category,
                max_marks: marks
            };
        }
    } else {
        // Add new item
        const newId = state.checklist.length > 0 ? Math.max(...state.checklist.map(x => x.id)) + 1 : 1;
        state.checklist.push({
            id: newId,
            requirement: title,
            description: desc,
            category: category,
            max_marks: marks
        });
    }
    
    renderChecklist();
    closeModal();
}

// --- EVALUATION DASHBOARD ---
function renderDashboard() {
    const results = state.results;
    if (!results) return;
    
    // 1. Set Score & Radial Progress Circle
    const score = Number(results.overall_score) || 0;
    const possible = Number(results.total_possible_score) || 100;
    elements.dashboardScore.textContent = score;
    elements.dashboardTotalPossible.textContent = `/${possible}`;
    elements.dashboardGrade.textContent = results.grade || 'N/A';
    
    // Set circle progress ring percentage
    const percent = Math.min(100, Math.max(0, (score / possible) * 100));
    const radius = 70;
    const circumference = 2 * Math.PI * radius; // ~439.82
    const strokeOffset = circumference - (percent / 100) * circumference;
    
    elements.scoreRing.style.strokeDasharray = `${circumference} ${circumference}`;
    // Animate ring filling
    elements.scoreRing.animate([
        { strokeDashoffset: circumference },
        { strokeDashoffset: strokeOffset }
    ], {
        duration: 1000,
        easing: 'ease-out',
        fill: 'forwards'
    });

    // 2. Count Status types
    let countFulfilled = 0;
    let countPartial = 0;
    let countMissing = 0;
    
    results.results.forEach(res => {
        if (res.status === 'fulfilled') countFulfilled++;
        else if (res.status === 'partially_fulfilled') countPartial++;
        else if (res.status === 'missing') countMissing++;
    });
    
    elements.countFulfilled.textContent = countFulfilled;
    elements.countPartial.textContent = countPartial;
    elements.countMissing.textContent = countMissing;
    
    elements.btnCountAll.textContent = results.results.length;
    elements.btnCountFulfilled.textContent = countFulfilled;
    elements.btnCountPartial.textContent = countPartial;
    elements.btnCountMissing.textContent = countMissing;
    
    // 3. Overall Feedback and Recommendations
    elements.dashboardOverallFeedback.textContent = results.overall_feedback || "No general feedback was provided.";
    
    elements.dashboardSuggestions.innerHTML = '';
    const suggestions = results.suggestions || [];
    if (suggestions.length === 0) {
        elements.dashboardSuggestions.innerHTML = `<li>No recommendations needed - excellent work!</li>`;
    } else {
        suggestions.forEach(sug => {
            const li = document.createElement('li');
            li.textContent = sug;
            elements.dashboardSuggestions.appendChild(li);
        });
    }
    
    // 4. Render compliance cards
    state.activeFilter = 'all';
    // Reset filters visual
    elements.filterTabs.forEach(t => t.classList.remove('active'));
    document.querySelector('.tab-btn[data-filter="all"]').classList.add('active');
    
    renderEvaluationCards();
}

function renderEvaluationCards() {
    elements.complianceCardsContainer.innerHTML = '';
    const results = state.results;
    if (!results || !results.results) return;
    
    const filteredResults = results.results.filter(item => {
        if (state.activeFilter === 'all') return true;
        return item.status === state.activeFilter;
    });
    
    if (filteredResults.length === 0) {
        elements.complianceCardsContainer.innerHTML = `
            <div class="glass-card" style="text-align: center; padding: 2rem; border-style: dashed;">
                <p style="color: var(--text-secondary);">No requirements matched the selected filter.</p>
            </div>
        `;
        return;
    }
    
    filteredResults.forEach(item => {
        const card = document.createElement('div');
        card.className = 'compliance-card';
        card.id = `comp-card-${item.id}`;
        
        let statusLabel = 'Fulfilled';
        let statusClass = 'fulfilled';
        let statusIcon = '<i class="fa-solid fa-circle-check"></i>';
        
        if (item.status === 'partially_fulfilled') {
            statusLabel = 'Partial';
            statusClass = 'partially_fulfilled';
            statusIcon = '<i class="fa-solid fa-circle-half-stroke"></i>';
        } else if (item.status === 'missing') {
            statusLabel = 'Missing';
            statusClass = 'missing';
            statusIcon = '<i class="fa-solid fa-circle-xmark"></i>';
        }
        
        card.innerHTML = `
            <div class="compliance-card-header" onclick="toggleComplianceCard(${item.id})">
                <div class="compliance-card-info">
                    <span class="compliance-status-badge ${statusClass}">
                        ${statusIcon} ${statusLabel}
                    </span>
                    <h4>${item.requirement}</h4>
                </div>
                <div class="compliance-card-marks">
                    <span class="score ${item.status !== 'missing' ? 'highlight' : ''}">
                        <strong>${item.marks_obtained}</strong> / ${item.max_marks}
                    </span>
                    <i class="fa-solid fa-chevron-down chevron-icon"></i>
                </div>
            </div>
            <div class="compliance-card-body">
                <div class="detail-row">
                    <h5>Feedback & Critique</h5>
                    <p>${item.feedback || 'No detailed feedback.'}</p>
                </div>
                ${item.evidence ? `
                <div class="detail-row">
                    <h5>Submission Evidence / Reference</h5>
                    <p class="evidence-quote">"${item.evidence}"</p>
                </div>
                ` : ''}
            </div>
        `;
        
        elements.complianceCardsContainer.appendChild(card);
    });
}

function toggleComplianceCard(id) {
    const card = document.getElementById(`comp-card-${id}`);
    if (card) {
        card.classList.toggle('expanded');
    }
}

// Reset/restart grading another file
function restartProcess() {
    if (confirm("Are you sure you want to grade another assignment? This will clear the current evaluation results, but keep your extracted checklist.")) {
        // Clear assignment state
        state.assignmentFile = null;
        state.results = null;
        elements.assignmentFileInput.value = '';
        elements.assignmentFileDetails.style.display = 'none';
        elements.assignmentDropZone.style.display = 'flex';
        elements.gradeAssignmentBtn.disabled = true;
        
        // Go back to Step 2: Checklist
        switchStage(elements.stageDashboard, elements.stageChecklist);
    }
}
