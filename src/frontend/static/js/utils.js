// 유틸리티 함수들
import { SCROLL_BOTTOM_THRESHOLD } from './config.js';

// HTML 이스케이프
export function escapeHtml(value) {
    return String(value ?? "")
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

// HTML 엔티티 디코드
export function decodeHtmlEntities(value) {
    const textarea = document.createElement('textarea');
    textarea.innerHTML = value || '';
    return textarea.value;
}

// 타임아웃이 있는 fetch
export function fetchWithTimeout(url, options = {}, timeout = 180000) {
    return new Promise((resolve, reject) => {
        const timer = setTimeout(() => {
            reject(new Error('Request timeout'));
        }, timeout);

        fetch(url, options)
            .then(response => {
                clearTimeout(timer);
                resolve(response);
            })
            .catch(err => {
                clearTimeout(timer);
                reject(err);
            });
    });
}

// 에러 메시지를 사용자 친화적으로 변환
export function getFriendlyErrorMessage(error) {
    const raw = String(error?.message || "").trim();
    if (!raw) return "요청 처리 중 오류가 발생했습니다.";

    // 타임아웃
    if (raw.toLowerCase().includes('timeout')) {
        return "요청 시간이 초과되었습니다. 네트워크 상태를 확인하고 다시 시도해주세요.";
    }

    // 취소
    if (raw.toLowerCase().includes('abort')) {
        return "생성을 취소했습니다.";
    }

    // 인증
    if (raw.includes('401') || raw.includes('유효하지 않은 사용자')) {
        return "로그인이 만료되었습니다. 다시 로그인해주세요.";
    }

    // 이미지 업로드
    if (raw.includes('이미지를 먼저 업로드')) {
        return "이미지를 먼저 업로드한 뒤 다시 요청해주세요.";
    }

    // 파일 크기
    if (raw.includes('파일 크기') || raw.includes('10MB')) {
        return "이미지 파일이 너무 큽니다. 10MB 이하의 파일을 업로드해주세요.";
    }

    // 스트림 실패
    if (raw.includes('stream failed')) {
        return "응답을 받아오는 중 문제가 발생했습니다. 다시 시도해주세요.";
    }

    // 네트워크
    if (raw.includes('Failed to fetch') || raw.includes('NetworkError')) {
        return "서버 연결이 불안정합니다. 인터넷 연결을 확인하고 다시 시도해주세요.";
    }

    // 기타
    return raw;
}

// 날짜 포맷팅
export function formatDate(dateString) {
    const date = new Date(dateString);
    const now = new Date();
    const diff = now - date;
    const days = Math.floor(diff / (1000 * 60 * 60 * 24));

    if (days === 0) return '오늘';
    if (days === 1) return '어제';
    if (days < 7) return `${days}일 전`;

    return date.toLocaleDateString('ko-KR', { month: 'short', day: 'numeric' });
}

// Debounce 함수
export function debounce(func, wait) {
    let timeout;
    return function executedFunction(...args) {
        const later = () => {
            clearTimeout(timeout);
            func(...args);
        };
        clearTimeout(timeout);
        timeout = setTimeout(later, wait);
    };
}

// 안전한 JSON 파싱
export async function safeJson(res) {
    try {
        return await res.json();
    } catch {
        return {};
    }
}

// 파일을 Data URL로 변환
export function fileToDataUrl(file) {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = reject;
        reader.readAsDataURL(file);
    });
}

// URL을 File 객체로 변환
export async function urlToFile(url, filename = 'image.png') {
    const response = await fetch(url, { credentials: 'include' });
    const blob = await response.blob();
    return new File([blob], filename, { type: blob.type || 'image/png', lastModified: Date.now() });
}

// 스크롤 관련 유틸리티
export function shouldAutoScroll(box, threshold = SCROLL_BOTTOM_THRESHOLD) {
    if (!box) return false;
    const distance = box.scrollHeight - box.scrollTop - box.clientHeight;
    return distance <= threshold;
}

export function scrollToBottom(box) {
    if (box) box.scrollTop = box.scrollHeight;
}
