// 모듈 통합 및 초기화
// 모든 모듈을 import하여 전역(window)으로 노출

import * as Config from './config.js';
import * as State from './state.js';
import * as Utils from './utils.js';
import * as Storage from './storage.js';

// 전역으로 노출 (기존 main.js와의 호환성 유지)
window.AppConfig = Config;
window.AppState = State;
window.AppUtils = Utils;
window.AppStorage = Storage;

// State 변수들을 전역으로 노출 (main.js에서 let 선언 없이 사용 가능하도록)
Object.assign(window, {
    currentSessionId: State.currentSessionId,
    currentUser: State.currentUser,
    isSignup: State.isSignup,
    isLoggedIn: State.isLoggedIn,
    currentServiceMode: State.currentServiceMode,
    isSending: State.isSending,
    activeAbortController: State.activeAbortController,
    lastSubmittedMessage: State.lastSubmittedMessage,
    lastSubmittedImageDataUrl: State.lastSubmittedImageDataUrl,
    currentPendingMessage: State.currentPendingMessage,
    selectedImageFile: State.selectedImageFile,
    cardWorkflowImageFile: State.cardWorkflowImageFile,
    uploadedImageBackup: State.uploadedImageBackup,
    oldestMessageId: State.oldestMessageId,
    nextCursor: State.nextCursor,
    isLoadingHistory: State.isLoadingHistory,
    historyLoadToken: State.historyLoadToken,
    startFreshOnNextModeSelection: State.startFreshOnNextModeSelection,
    hasUnreadMessages: State.hasUnreadMessages,
    toastTimer: State.toastTimer,
    authModalReturnToOnboarding: State.authModalReturnToOnboarding,
    recentWorkCollapseTimer: State.recentWorkCollapseTimer,
    isRecentWorkCollapsed: State.isRecentWorkCollapsed,
    isRecentWorkDismissed: State.isRecentWorkDismissed,
    pendingDeleteConversationId: State.pendingDeleteConversationId,
    pendingRenameConversationId: State.pendingRenameConversationId,
    pendingDownloadData: State.pendingDownloadData,
    currentGalleryDetailItem: State.currentGalleryDetailItem,
    currentSidebarPanelModalTab: State.currentSidebarPanelModalTab,
    galleryData: State.galleryData,
    currentGalleryFilter: State.currentGalleryFilter,
    retryContext: State.retryContext,
});

// 개별 함수/변수들도 전역으로 노출 (기존 코드가 직접 접근할 수 있도록)
// Config
Object.assign(window, {
    API_BASE: Config.API_BASE,
    SCROLL_BOTTOM_THRESHOLD: Config.SCROLL_BOTTOM_THRESHOLD,
    IMAGE_GUIDE_STORAGE_KEY: Config.IMAGE_GUIDE_STORAGE_KEY,
    ONBOARDING_DONE_KEY: Config.ONBOARDING_DONE_KEY,
    SERVICE_MODE_KEY: Config.SERVICE_MODE_KEY,
    RECENT_WORK_KEY: Config.RECENT_WORK_KEY,
    GALLERY_STORAGE_KEY: Config.GALLERY_STORAGE_KEY,
    IMAGE_SIZE: Config.IMAGE_SIZE,
    SERVICE_MODE_CONFIG: Config.SERVICE_MODE_CONFIG,
    MODE_PENDING_MESSAGES: Config.MODE_PENDING_MESSAGES,
});

// Utils
Object.assign(window, {
    escapeHtml: Utils.escapeHtml,
    decodeHtmlEntities: Utils.decodeHtmlEntities,
    fetchWithTimeout: Utils.fetchWithTimeout,
    getFriendlyErrorMessage: Utils.getFriendlyErrorMessage,
    formatDate: Utils.formatDate,
    debounce: Utils.debounce,
    safeJson: Utils.safeJson,
    fileToDataUrl: Utils.fileToDataUrl,
    urlToFile: Utils.urlToFile,
    shouldAutoScroll: Utils.shouldAutoScroll,
    scrollToBottom: Utils.scrollToBottom,
});

// Storage
Object.assign(window, {
    isGuestMode: Storage.isGuestMode,
    readJsonStorage: Storage.readJsonStorage,
    writeJsonStorage: Storage.writeJsonStorage,
    getRecentWork: Storage.getRecentWork,
    saveRecentWork: Storage.saveRecentWork,
    getGalleryStorage: Storage.getGalleryStorage,
    saveGalleryStorage: Storage.saveGalleryStorage,
    getModeSessionStorageKey: Storage.getModeSessionStorageKey,
    getStoredSessionId: Storage.getStoredSessionId,
    setStoredSessionId: Storage.setStoredSessionId,
    clearStoredSessionIds: Storage.clearStoredSessionIds,
    isModeScopedSessionId: Storage.isModeScopedSessionId,
    buildClientModeSessionId: Storage.buildClientModeSessionId,
});

console.log('✅ 모듈 초기화 완료');
console.log('📦 사용 가능한 모듈:', { Config, State, Utils, Storage });
