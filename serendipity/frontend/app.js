// ============================================================
// Serendipity — Test Frontend Application
// ============================================================

const API_BASE = window.location.origin;

// --- State ---
let currentUser = null;
let currentRoom = null;
let sessionToken = null;
let realtimeChannel = null;

// --- Initialization ---
document.addEventListener('DOMContentLoaded', () => {
  // Check for token in URL (from OAuth callback redirect)
  const params = new URLSearchParams(window.location.search);
  const token = params.get('token');
  if (token) {
    sessionToken = token;
    localStorage.setItem('serendipity_token', token);
    // Clean URL
    window.history.replaceState({}, '', '/');
    loadUser();
  } else {
    // Check for stored token
    const storedToken = localStorage.getItem('serendipity_token');
    if (storedToken) {
      sessionToken = storedToken;
      loadUser();
    }
  }
});

// --- Auth ---
function loginWithGoogle() {
  window.location.href = `${API_BASE}/auth/google`;
}

async function loadUser() {
  try {
    const res = await apiFetch('/auth/me');
    if (res.success && res.data) {
      currentUser = res.data;
      document.getElementById('user-name').textContent = currentUser.displayName || currentUser.email;
      const avatar = document.getElementById('user-avatar');
      if (currentUser.avatarUrl) {
        avatar.src = currentUser.avatarUrl;
        avatar.style.display = 'block';
      }
      showScreen('screen-room');
      loadExistingRooms();
    } else {
      logout();
    }
  } catch (err) {
    console.error('Failed to load user:', err);
    logout();
  }
}

function logout() {
  sessionToken = null;
  currentUser = null;
  currentRoom = null;
  localStorage.removeItem('serendipity_token');
  showScreen('screen-auth');
}

// --- Room Management ---
async function createRoom() {
  const dateInput = document.getElementById('first-met-date');
  const firstMetDate = dateInput.value;

  if (!firstMetDate) {
    showToast('Please select the date you first met', 'error');
    return;
  }

  try {
    const res = await apiFetch('/rooms', {
      method: 'POST',
      body: JSON.stringify({ firstMetDate }),
    });

    if (res.success) {
      currentRoom = res.data;
      document.getElementById('room-code-display').textContent = currentRoom.code;
      document.querySelector('.room-cards').classList.add('hidden');
      document.getElementById('room-created').classList.remove('hidden');
      showToast('Room created! Share the code with your partner.', 'success');
      startRealtimeListening(currentRoom.id);
    } else {
      showToast(res.error || 'Failed to create room', 'error');
    }
  } catch (err) {
    showToast('Failed to create room: ' + err.message, 'error');
  }
}

async function joinRoom() {
  const codeInput = document.getElementById('room-code-input');
  const code = codeInput.value.trim().toUpperCase();

  if (!code || code.length !== 6) {
    showToast('Enter a valid 6-character room code', 'error');
    return;
  }

  try {
    const res = await apiFetch('/rooms/join', {
      method: 'POST',
      body: JSON.stringify({ code }),
    });

    if (res.success) {
      currentRoom = res.data;
      showToast('Joined room successfully!', 'success');
      goToUpload();
      startRealtimeListening(currentRoom.id);
    } else {
      showToast(res.error || 'Failed to join room', 'error');
    }
  } catch (err) {
    showToast('Failed to join room: ' + err.message, 'error');
  }
}

async function loadExistingRooms() {
  try {
    const res = await apiFetch('/rooms');
    if (res.success && res.data && res.data.length > 0) {
      // Auto-load the most recent room
      const latestRoom = res.data[0];
      currentRoom = latestRoom;
      if (latestRoom.status === 'complete') {
        showScreen('screen-results');
        loadCrossings(latestRoom.id);
      } else if (latestRoom.status !== 'waiting' || latestRoom.partnerId) {
        startRealtimeListening(latestRoom.id);
      }
    }
  } catch (err) {
    // Ignore — user has no rooms yet
  }
}

function copyCode() {
  const code = document.getElementById('room-code-display').textContent;
  navigator.clipboard.writeText(code).then(() => {
    showToast('Code copied!', 'success');
  });
}

function goToUpload() {
  showScreen('screen-upload');
}

// --- Upload ---
let activeTab = 'uber';

function switchTab(tab) {
  activeTab = tab;
  document.querySelectorAll('.tab').forEach((t) => t.classList.remove('active'));
  document.querySelectorAll('.tab-content').forEach((c) => c.classList.remove('active'));
  document.querySelector(`[data-tab="${tab}"]`).classList.add('active');
  document.getElementById(`tab-${tab}`).classList.add('active');
}

function handleDragOver(e) {
  e.preventDefault();
  e.currentTarget.classList.add('dragover');
}

function handleDragLeave(e) {
  e.currentTarget.classList.remove('dragover');
}

function handleDrop(e, type) {
  e.preventDefault();
  e.currentTarget.classList.remove('dragover');
  const files = e.dataTransfer.files;
  if (files.length > 0) {
    processUpload(files, type);
  }
}

function handleFileSelect(e, type) {
  const files = e.target.files;
  if (files.length > 0) {
    processUpload(files, type);
  }
}

async function processUpload(files, type) {
  if (!currentRoom) {
    showToast('Please create or join a room first', 'error');
    return;
  }

  const progressContainer = document.getElementById('upload-progress');
  const progressFill = document.getElementById('progress-fill');
  const progressText = document.getElementById('progress-text');
  const progressStats = document.getElementById('progress-stats');

  progressContainer.classList.remove('hidden');
  progressFill.style.width = '10%';
  progressText.textContent = 'Uploading...';

  try {
    const formData = new FormData();

    if (type === 'takeout') {
      formData.append('file', files[0]);
      const res = await uploadFetch(`/upload/takeout?roomId=${currentRoom.id}`, formData);
      handleUploadResponse(res, progressFill, progressText, progressStats);
    } else if (type === 'photos') {
      for (const file of files) {
        formData.append('photos', file);
      }
      const res = await uploadFetch(`/upload/photos?roomId=${currentRoom.id}`, formData);
      handleUploadResponse(res, progressFill, progressText, progressStats);
    } else if (type === 'uber' || type === 'csv') {
      // For Uber/CSV, we parse client-side and send as JSON
      progressText.textContent = 'Parsing data file...';
      const file = files[0];
      const content = await readFileContent(file);
      const points = parseDataFile(content, file.name, type);

      if (points.length === 0) {
        progressFill.style.width = '100%';
        progressFill.style.background = 'var(--danger)';
        progressText.textContent = 'No location data found in file';
        return;
      }

      progressText.textContent = `Found ${points.length} location points. Uploading...`;
      progressFill.style.width = '50%';

      // Send parsed points as photos (they'll be processed server-side)
      // For MVP, we send them as a JSON payload to a generic endpoint
      const res = await apiFetch(`/upload/points?roomId=${currentRoom.id}`, {
        method: 'POST',
        body: JSON.stringify({ points, source: type }),
      });

      if (res.success) {
        progressFill.style.width = '100%';
        progressText.textContent = `✅ ${points.length} location points uploaded`;
        checkBothUploaded();
      } else {
        progressText.textContent = '❌ ' + (res.error || 'Upload failed');
      }
    }
  } catch (err) {
    progressText.textContent = '❌ Upload failed: ' + err.message;
    console.error('Upload error:', err);
  }
}

function handleUploadResponse(res, progressFill, progressText, progressStats) {
  if (res.success) {
    progressFill.style.width = '100%';
    progressText.textContent = '✅ Upload complete!';
    progressStats.innerHTML = `
      Total photos: ${res.data.totalPhotos || 0}<br>
      With GPS: ${res.data.photosWithGps || 0}<br>
      Points stored: ${res.data.pointsStored || 0}
    `;
    if (res.data.roomStatus === 'processing') {
      progressText.textContent = '✅ Both uploads received! Processing crossings...';
    }
    checkBothUploaded();
  } else {
    progressFill.style.background = 'var(--danger)';
    progressText.textContent = '❌ ' + (res.error || 'Upload failed');
  }
}

async function checkBothUploaded() {
  if (!currentRoom) return;
  try {
    const res = await apiFetch(`/rooms/${currentRoom.id}`);
    if (res.success) {
      currentRoom = res.data;
      if (currentRoom.status === 'complete') {
        showToast('Processing complete! Loading results...', 'success');
        showScreen('screen-results');
        loadCrossings(currentRoom.id);
      }
    }
  } catch(err) {
    // retry later
  }
}

function findCrossings() {
  if (currentRoom) {
    showScreen('screen-results');
    loadCrossings(currentRoom.id);
  }
}

// --- Data Parsers (Client-Side) ---

function readFileContent(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = reject;
    reader.readAsText(file);
  });
}

function parseDataFile(content, fileName, type) {
  const ext = fileName.toLowerCase().split('.').pop();

  if (ext === 'json') {
    return parseJsonData(JSON.parse(content), type);
  } else if (ext === 'csv') {
    return parseCsvData(content, type);
  }
  return [];
}

function parseJsonData(data, type) {
  const points = [];

  // Handle Uber trip data format
  if (type === 'uber') {
    const trips = Array.isArray(data) ? data : (data.trips || data.data || []);
    for (const trip of trips) {
      // Uber export formats vary; handle the common fields
      const lat = trip.beginTripLat || trip.start_lat || trip.pickup_lat;
      const lng = trip.beginTripLng || trip.start_lng || trip.pickup_lng;
      const date = trip.requestTime || trip.request_time || trip.date;
      const dropLat = trip.dropoffLat || trip.end_lat || trip.dropoff_lat;
      const dropLng = trip.dropoffLng || trip.end_lng || trip.dropoff_lng;

      if (lat && lng && date) {
        const dateObj = new Date(date);
        points.push({
          latitude: parseFloat(lat),
          longitude: parseFloat(lng),
          timestamp: Math.floor(dateObj.getTime() / 1000),
          date: dateObj.toISOString().split('T')[0],
          source: 'manual',
          photoId: `uber_pickup_${points.length}`,
        });
      }

      if (dropLat && dropLng && date) {
        const dateObj = new Date(date);
        points.push({
          latitude: parseFloat(dropLat),
          longitude: parseFloat(dropLng),
          timestamp: Math.floor(dateObj.getTime() / 1000),
          date: dateObj.toISOString().split('T')[0],
          source: 'manual',
          photoId: `uber_dropoff_${points.length}`,
        });
      }
    }
  }

  // Handle Zomato/generic JSON
  if (type === 'csv' || !type) {
    const items = Array.isArray(data) ? data : (data.orders || data.items || data.bookings || []);
    for (const item of items) {
      const lat = item.latitude || item.lat || item.restaurant_lat;
      const lng = item.longitude || item.lng || item.restaurant_lng;
      const date = item.date || item.order_date || item.booking_date || item.timestamp;

      if (lat && lng && date) {
        const dateObj = new Date(date);
        points.push({
          latitude: parseFloat(lat),
          longitude: parseFloat(lng),
          timestamp: Math.floor(dateObj.getTime() / 1000),
          date: dateObj.toISOString().split('T')[0],
          source: 'manual',
          photoId: item.name || item.restaurant_name || `item_${points.length}`,
          metadata: {
            restaurantName: item.restaurant_name || item.venue_name || item.name,
          },
        });
      }
    }
  }

  return points;
}

function parseCsvData(content, type) {
  const lines = content.trim().split('\n');
  if (lines.length < 2) return [];

  const headers = lines[0].split(',').map((h) => h.trim().toLowerCase().replace(/"/g, ''));
  const points = [];

  // Find column indices
  const latIdx = headers.findIndex((h) => ['latitude', 'lat', 'start_lat', 'pickup_lat', 'begintriplate'].includes(h));
  const lngIdx = headers.findIndex((h) => ['longitude', 'lng', 'lon', 'start_lng', 'pickup_lng', 'begintriplong'].includes(h));
  const dateIdx = headers.findIndex((h) => ['date', 'datetime', 'timestamp', 'request_time', 'requesttime', 'order_date'].includes(h));

  if (latIdx === -1 || lngIdx === -1) {
    console.warn('CSV missing latitude/longitude columns. Headers:', headers);
    return [];
  }

  for (let i = 1; i < lines.length; i++) {
    const cols = lines[i].split(',').map((c) => c.trim().replace(/"/g, ''));
    const lat = parseFloat(cols[latIdx]);
    const lng = parseFloat(cols[lngIdx]);

    if (isNaN(lat) || isNaN(lng) || (lat === 0 && lng === 0)) continue;

    let dateStr = cols[dateIdx] || '';
    let dateObj;
    try {
      dateObj = new Date(dateStr);
      if (isNaN(dateObj.getTime())) continue;
    } catch {
      continue;
    }

    points.push({
      latitude: lat,
      longitude: lng,
      timestamp: Math.floor(dateObj.getTime() / 1000),
      date: dateObj.toISOString().split('T')[0],
      source: 'manual',
      photoId: `csv_${i}`,
    });
  }

  return points;
}

// --- Results ---
let map = null;

async function loadCrossings(roomId) {
  try {
    const res = await apiFetch(`/crossings/${roomId}`);
    if (!res.success) {
      showToast(res.error || 'Failed to load crossings', 'error');
      return;
    }

    const { crossings, lockedCrossings, totalCount, isPremium } = res.data;

    document.getElementById('crossing-count').textContent = totalCount;

    // Render map
    if (!map) {
      map = L.map('results-map').setView([20.5937, 78.9629], 5); // India center
      L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png', {
        attribution: '© OpenStreetMap contributors © CARTO',
        maxZoom: 19,
      }).addTo(map);
    }

    // Add crossing markers
    const bounds = [];
    if (crossings) {
      for (const crossing of crossings) {
        const marker = L.circleMarker([crossing.latitude, crossing.longitude], {
          radius: 10 + (crossing.score / 10),
          fillColor: '#7c5cfc',
          color: '#9b80ff',
          weight: 2,
          fillOpacity: 0.7,
        }).addTo(map);

        marker.bindPopup(`
          <strong>${crossing.placeName || 'Unknown location'}</strong><br>
          ${formatDate(crossing.crossingDate)}<br>
          Distance: ${crossing.distanceMeters}m<br>
          Score: ${crossing.score}/100
        `);

        bounds.push([crossing.latitude, crossing.longitude]);
      }
    }

    if (bounds.length > 0) {
      map.fitBounds(bounds, { padding: [50, 50] });
    }

    // Render crossing cards
    const listEl = document.getElementById('crossings-list');
    listEl.innerHTML = '';

    if (crossings) {
      crossings.forEach((crossing, idx) => {
        listEl.innerHTML += `
          <div class="crossing-card">
            <div class="crossing-rank">${idx + 1}</div>
            <div class="crossing-info">
              <div class="crossing-place">${crossing.placeName || `${crossing.latitude.toFixed(4)}, ${crossing.longitude.toFixed(4)}`}</div>
              <div class="crossing-date">${formatDate(crossing.crossingDate)}</div>
              <div class="crossing-distance">${crossing.distanceMeters}m apart · ${crossing.overlapCount} overlap${crossing.overlapCount > 1 ? 's' : ''}</div>
            </div>
            <div class="crossing-score">
              <span class="score-value">${crossing.score}</span>
              <span class="score-label">Score</span>
            </div>
          </div>
        `;
      });
    }

    // Show locked section
    if (lockedCrossings && lockedCrossings.length > 0) {
      document.getElementById('locked-section').classList.remove('hidden');
      document.getElementById('locked-count').textContent = lockedCrossings.length;
    }
  } catch (err) {
    showToast('Failed to load results: ' + err.message, 'error');
  }
}

function formatDate(dateStr) {
  const date = new Date(dateStr);
  return date.toLocaleDateString('en-IN', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  });
}

// --- Realtime ---
function startRealtimeListening(roomId) {
  // For the test frontend, we poll instead of using Supabase Realtime
  // (which would need the anon key in the browser)
  setInterval(async () => {
    if (!currentRoom) return;
    try {
      const res = await apiFetch(`/rooms/${roomId}`);
      if (res.success) {
        const room = res.data;
        updatePartnerStatus(room);

        if (room.status === 'complete' && currentRoom.status !== 'complete') {
          currentRoom = room;
          showToast('✨ Processing complete! Loading results...', 'success');
          setTimeout(() => {
            showScreen('screen-results');
            loadCrossings(room.id);
          }, 1500);
        }

        if (room.partnerId && !currentRoom.partnerId) {
          currentRoom = room;
          document.getElementById('btn-proceed-upload').style.display = '';
          showToast('Partner joined the room!', 'success');
        }

        currentRoom = room;
      }
    } catch(err) {
      // Silently retry
    }
  }, 3000);
}

function updatePartnerStatus(room) {
  const statusText = document.getElementById('partner-status-text');
  const statusDot = document.querySelector('.status-dot');

  if (!room.partnerId && room.creatorId === currentUser?.id) {
    statusText.textContent = 'Waiting for partner to join...';
  } else if (!room.partnerId) {
    statusText.textContent = 'Partner hasn\'t joined yet';
  } else if (room.status === 'processing') {
    statusText.textContent = 'Processing crossings...';
    statusDot.classList.add('active');
  } else if (room.status === 'complete') {
    statusText.textContent = '✅ Processing complete!';
    statusDot.className = 'status-dot done';
  } else {
    const isCreator = room.creatorId === currentUser?.id;
    const partnerDone = isCreator ? room.partnerUploadDone : room.creatorUploadDone;
    if (partnerDone) {
      statusText.textContent = `✅ Partner has uploaded (${isCreator ? room.partnerPointCount : room.creatorPointCount} points)`;
      statusDot.className = 'status-dot done';
      document.getElementById('btn-find-crossings').classList.remove('hidden');
    } else {
      statusText.textContent = 'Partner hasn\'t uploaded yet';
      statusDot.classList.add('active');
    }
  }
}

// --- Screen Management ---
function showScreen(screenId) {
  document.querySelectorAll('.screen').forEach((s) => s.classList.remove('active'));
  document.getElementById(screenId).classList.add('active');
}

// --- Toast Notifications ---
function showToast(message, type = 'info') {
  const toast = document.createElement('div');
  toast.className = `toast ${type}`;
  toast.textContent = message;
  document.body.appendChild(toast);
  setTimeout(() => toast.remove(), 4000);
}

// --- API Helpers ---
async function apiFetch(path, options = {}) {
  const headers = {
    'Content-Type': 'application/json',
    ...(options.headers || {}),
  };

  if (sessionToken) {
    headers['Authorization'] = `Bearer ${sessionToken}`;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
    credentials: 'include',
  });

  return res.json();
}

async function uploadFetch(path, formData) {
  const headers = {};
  if (sessionToken) {
    headers['Authorization'] = `Bearer ${sessionToken}`;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    method: 'POST',
    headers,
    body: formData,
    credentials: 'include',
  });

  return res.json();
}
