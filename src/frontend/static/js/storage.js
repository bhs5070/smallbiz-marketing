// 스토리지 관리 (localStorage, sessionStorage)
import { RECENT_WORK_KEY, GALLERY_STORAGE_KEY, SERVICE_MODE_CONFIG } from './config.js';
import { currentServiceMode } from './state.js';

// Guest Mode 체크
export function isGuestMode() {
    return sessionStorage.getItem('guest_mode') === 'true';
}

// JSON 스토리지 읽기
export function readJsonStorage(key, fallback = []) {
    try {
        const raw = sessionStorage.getItem(key);
        if (!raw) return fallback;
        const parsed = JSON.parse(raw);
        return Array.isArray(parsed) ? parsed : fallback;
    } catch {
        return fallback;
    }
}

// JSON 스토리지 쓰기
export function writeJsonStorage(key, value) {
    sessionStorage.setItem(key, JSON.stringify(value || []));
}

// Recent Work 관련
export function getRecentWork() {
    return readJsonStorage(RECENT_WORK_KEY, []);
}

export function saveRecentWork(items) {
    writeJsonStorage(RECENT_WORK_KEY, items);
}

// Gallery Storage 관련
export function getGalleryStorage() {
    return readJsonStorage(GALLERY_STORAGE_KEY, []);
}

export function saveGalleryStorage(items) {
    writeJsonStorage(GALLERY_STORAGE_KEY, items);
}

// Session ID Storage 관련
export function getModeSessionStorageKey(mode = currentServiceMode) {
    return mode ? `session_id_${mode}` : "session_id";
}

export function getStoredSessionId(mode = currentServiceMode) {
    if (!mode) return null;
    return sessionStorage.getItem(getModeSessionStorageKey(mode));
}

export function setStoredSessionId(sessionId, mode = currentServiceMode) {
    if (!mode || !sessionId) return;
    sessionStorage.setItem(getModeSessionStorageKey(mode), sessionId);
}

export function clearStoredSessionIds() {
    Object.keys(SERVICE_MODE_CONFIG).forEach((mode) => {
        sessionStorage.removeItem(getModeSessionStorageKey(mode));
        localStorage.removeItem(getModeSessionStorageKey(mode));
    });
    sessionStorage.removeItem("session_id");
}

export function isModeScopedSessionId(sessionId, mode) {
    return Boolean(sessionId && mode && sessionId.startsWith(`${mode}:`));
}

export function buildClientModeSessionId(mode) {
    const uuid = window.crypto?.randomUUID?.();
    return uuid ? `${mode}:${uuid}` : null;
}
