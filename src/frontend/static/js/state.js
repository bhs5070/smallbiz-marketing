// 전역 상태 관리
import { SERVICE_MODE_KEY } from './config.js';

// 세션 및 사용자 상태
export let currentSessionId = null;
export let currentUser = null;
export let isSignup = false;
export let isLoggedIn = false;
export let currentServiceMode = sessionStorage.getItem(SERVICE_MODE_KEY) || null;

// 메시지 전송 상태
export let isSending = false;
export let activeAbortController = null;
export let lastSubmittedMessage = "";
export let lastSubmittedImageDataUrl = null;
export let currentPendingMessage = null;

// 이미지 관련 상태
export let selectedImageFile = null;
export let cardWorkflowImageFile = null;
export let uploadedImageBackup = null;

// 히스토리 관련 상태
export let oldestMessageId = null;
export let nextCursor = null;
export let isLoadingHistory = false;
export let historyLoadToken = 0;
export let startFreshOnNextModeSelection = false;
export let hasUnreadMessages = false;

// UI 상태
export let toastTimer = null;
export let authModalReturnToOnboarding = false;
export let recentWorkCollapseTimer = null;
export let isRecentWorkCollapsed = false;
export let isRecentWorkDismissed = true;

// 대화 관련 상태
export let pendingDeleteConversationId = null;
export let pendingRenameConversationId = null;

// 다운로드 및 모달 상태
export let pendingDownloadData = null;
export let currentGalleryDetailItem = null;
export let currentSidebarPanelModalTab = null;

// 갤러리 상태
export let galleryData = [];
export let currentGalleryFilter = 'all';

// 재시도 컨텍스트
export let retryContext = null;

// State setters (모듈 외부에서 상태를 변경할 수 있도록)
export function setCurrentSessionId(value) { currentSessionId = value; }
export function setCurrentUser(value) { currentUser = value; }
export function setIsSignup(value) { isSignup = value; }
export function setIsLoggedIn(value) { isLoggedIn = value; }
export function setCurrentServiceMode(value) { currentServiceMode = value; }
export function setIsSending(value) { isSending = value; }
export function setActiveAbortController(value) { activeAbortController = value; }
export function setLastSubmittedMessage(value) { lastSubmittedMessage = value; }
export function setLastSubmittedImageDataUrl(value) { lastSubmittedImageDataUrl = value; }
export function setCurrentPendingMessage(value) { currentPendingMessage = value; }
export function setSelectedImageFile(value) { selectedImageFile = value; }
export function setCardWorkflowImageFile(value) { cardWorkflowImageFile = value; }
export function setUploadedImageBackup(value) { uploadedImageBackup = value; }
export function setOldestMessageId(value) { oldestMessageId = value; }
export function setNextCursor(value) { nextCursor = value; }
export function setIsLoadingHistory(value) { isLoadingHistory = value; }
export function setHistoryLoadToken(value) { historyLoadToken = value; }
export function setStartFreshOnNextModeSelection(value) { startFreshOnNextModeSelection = value; }
export function setHasUnreadMessages(value) { hasUnreadMessages = value; }
export function setToastTimer(value) { toastTimer = value; }
export function setAuthModalReturnToOnboarding(value) { authModalReturnToOnboarding = value; }
export function setRecentWorkCollapseTimer(value) { recentWorkCollapseTimer = value; }
export function setIsRecentWorkCollapsed(value) { isRecentWorkCollapsed = value; }
export function setIsRecentWorkDismissed(value) { isRecentWorkDismissed = value; }
export function setPendingDeleteConversationId(value) { pendingDeleteConversationId = value; }
export function setPendingRenameConversationId(value) { pendingRenameConversationId = value; }
export function setPendingDownloadData(value) { pendingDownloadData = value; }
export function setCurrentGalleryDetailItem(value) { currentGalleryDetailItem = value; }
export function setCurrentSidebarPanelModalTab(value) { currentSidebarPanelModalTab = value; }
export function setGalleryData(value) { galleryData = value; }
export function setCurrentGalleryFilter(value) { currentGalleryFilter = value; }
export function setRetryContext(value) { retryContext = value; }
