
        // 상수 및 상태 변수는 init.js(ES Module)에서 window.*로 노출됩니다.
        // config.js → API_BASE, SERVICE_MODE_CONFIG, IMAGE_SIZE, STORAGE_KEYS 등
        // state.js  → currentSessionId, isLoggedIn, isSending 등 모든 상태 변수

        // isGuestMode, readJsonStorage, writeJsonStorage, getRecentWork, saveRecentWork,
        // getGalleryStorage, saveGalleryStorage → storage.js (window.* via init.js)

        // ====== 온보딩 함수 ======
        function checkOnboardingState() {
            // 로그인 상태 확인 (캐시된 사용자 정보)
            const cachedName = localStorage.getItem("display_name");
            const hasModeSession = Object.keys(SERVICE_MODE_CONFIG).some((mode) => {
                return Boolean(sessionStorage.getItem(getModeSessionStorageKey(mode)));
            });
            const onboardingDone = localStorage.getItem(ONBOARDING_DONE_KEY);
            const guestMode = sessionStorage.getItem('guest_mode');

            console.log("🔍 온보딩 체크:", { cachedName, hasModeSession, onboardingDone, guestMode });

            // 로그인 상태이면 온보딩 건너뛰기
            if (cachedName && hasModeSession) {
                console.log("✅ 로그인 상태 -> 온보딩 건너뜀");
                skipOnboarding();
                return true; // 온보딩 건너뜀
            }

            // 온보딩 완료 플래그가 있으면 건너뛰기 (로그인 성공 후)
            if (onboardingDone === "true") {
                console.log("✅ 온보딩 완료 플래그 존재 -> 건너뜀");
                skipOnboarding();
                return true; // 온보딩 건너뜀
            }

            // 게스트 모드면 건너뛰기 (세션 동안만 유효)
            if (guestMode === 'true') {
                console.log("✅ 게스트 모드 -> 온보딩 건너뜀");
                skipOnboarding();
                return true; // 온보딩 건너뜀
            }

            // 온보딩 화면 표시 (기본 상태)
            console.log("🎯 온보딩 화면 표시");
            return false; // 온보딩 화면 표시
        }

        function skipOnboarding() {
            console.log("⏭️ skipOnboarding() 실행");
            const onboardingScreen = document.getElementById("onboarding-screen");
            const mainHeader = document.getElementById("main-header");
            const mainContainer = document.getElementById("main-container");

            if (onboardingScreen) onboardingScreen.classList.add("hidden");
            if (mainHeader) mainHeader.classList.remove("hidden");
            if (mainContainer) mainContainer.classList.remove("hidden");
            updateModeSwitchUI();
        }

        function showOnboarding() {
            console.log("🔙 showOnboarding() 실행");
            const onboardingScreen = document.getElementById("onboarding-screen");
            const mainHeader = document.getElementById("main-header");
            const mainContainer = document.getElementById("main-container");
            const authModal = document.getElementById("auth-modal");
            const guestNudge = document.getElementById("guest-nudge");
            const choices = document.querySelector(".onboarding-choices");

            // 모달 닫기
            if (authModal) authModal.classList.add("hidden");

            // 온보딩 화면 표시
            if (onboardingScreen) {
                onboardingScreen.classList.remove("hidden");
                onboardingScreen.classList.remove("fade-out");
            }
            if (mainHeader) mainHeader.classList.add("hidden");
            if (mainContainer) mainContainer.classList.add("hidden");

            // 게스트 재유도 숨기기 및 초기화
            if (guestNudge) guestNudge.classList.add("hidden");
            if (choices) choices.style.opacity = "1";

            // 게스트 모드 제거
            sessionStorage.removeItem('guest_mode');
        }

        function goToHome() {
            console.log("🏠 홈으로 이동");

            if (isLoggedIn) {
                openGoHomeModal();
                return;
            }

            confirmGoHome();
        }

        // ====== 사이드바 관련 함수들 ======

        function switchSidebarTab(tabName) {
            // 탭 버튼 활성화 상태 변경
            const tabs = document.querySelectorAll('.sidebar-tab');
            tabs.forEach(tab => {
                if (tab.getAttribute('data-tab') === tabName) {
                    tab.classList.add('active');
                } else {
                    tab.classList.remove('active');
                }
            });

            // 패널 표시 상태 변경
            const panels = document.querySelectorAll('.sidebar-panel');
            panels.forEach(panel => {
                if (panel.getAttribute('data-panel') === tabName) {
                    panel.classList.add('active');
                } else {
                    panel.classList.remove('active');
                }
            });

            const searchWrap = document.querySelector('.sidebar-search-wrap');
            if (searchWrap) {
                searchWrap.classList.toggle('hidden', tabName !== 'conversations');
            }

            if (tabName === 'gallery') {
                loadGalleryData();
            }

            // 모바일에서 사이드바 열기
            if (window.innerWidth <= 767) {
                openMobileSidebar();
            }
        }

        function openMobileSidebar() {
            const sidebar = document.getElementById('sidebar');
            const overlay = document.getElementById('sidebarOverlay');
            if (sidebar) sidebar.classList.add('open');
            if (overlay) overlay.classList.add('active');
        }

        function closeMobileSidebar() {
            const sidebar = document.getElementById('sidebar');
            const overlay = document.getElementById('sidebarOverlay');
            if (sidebar) sidebar.classList.remove('open');
            if (overlay) overlay.classList.remove('active');
        }

        function toggleMobileSidebar() {
            const sidebar = document.getElementById('sidebar');
            if (sidebar && sidebar.classList.contains('open')) {
                closeMobileSidebar();
            } else {
                openMobileSidebar();
            }
        }

        function renderExpandedConversationCards(conversations, type = 'history') {
            if (!Array.isArray(conversations) || conversations.length === 0) {
                return getConversationEmptyState(type);
            }

            return conversations.map((conv) => {
                const isFavorite = conv.is_favorite || false;
                const title = escapeHtml(conv.title || '제목 없음');
                const preview = escapeHtml(conv.preview || '대화 내용이 없습니다');
                const sessionId = encodeURIComponent(conv.id);

                return `
                    <div class="conversation-item" data-id="${escapeHtml(conv.id)}" data-session-id="${conv.session_id}" data-mode="${conv.mode || ''}" data-action="select-conversation" data-conv-id="${escapeHtml(conv.id)}" data-close-modal="true">
                        <div class="conversation-header">
                            <div class="conversation-title">${title}</div>
                            <div class="conversation-actions">
                                <button class="conversation-action-btn" title="제목 변경" aria-label="대화 제목 변경" data-action="rename-conversation" data-conv-id="${escapeHtml(conv.id)}">
                                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                                        <path d="M12 20h9"></path>
                                        <path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4 12.5-12.5z"></path>
                                    </svg>
                                </button>
                                <button class="conversation-action-btn ${isFavorite ? 'favorited' : ''}" title="즐겨찾기" aria-label="즐겨찾기" data-action="toggle-favorite" data-conv-id="${escapeHtml(conv.id)}">
                                    <svg viewBox="0 0 24 24" fill="${isFavorite ? 'currentColor' : 'none'}" stroke="currentColor" stroke-width="2">
                                        <path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/>
                                    </svg>
                                </button>
                                <button class="conversation-action-btn delete" title="삭제" aria-label="대화 삭제" data-action="delete-conversation" data-conv-id="${escapeHtml(conv.id)}">
                                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                                        <path d="M18 6L6 18"></path>
                                        <path d="M6 6l12 12"></path>
                                    </svg>
                                </button>
                            </div>
                        </div>
                        <div class="conversation-preview">${preview}</div>
                        <div class="conversation-meta">
                            <span class="conversation-date">${formatDate(conv.updated_at)}</span>
                            ${conv.mode ? `<span class="conversation-badge">${conv.mode === 'generate' ? '광고 만들기' : '같이 고민하기'}</span>` : ''}
                        </div>
                    </div>
                `;
            }).join('');
        }

        function getFilteredGalleryItems() {
            return galleryData.filter((item) => {
                if (currentGalleryFilter === 'all') return true;
                return item.type === currentGalleryFilter;
            }).sort((a, b) => {
                const pinnedDelta = Number(Boolean(b.isPinned)) - Number(Boolean(a.isPinned));
                if (pinnedDelta !== 0) return pinnedDelta;
                return new Date(b.createdAt) - new Date(a.createdAt);
            });
        }

        function renderExpandedGalleryCards(items) {
            if (!Array.isArray(items) || items.length === 0) {
                return `
                    <div class="empty-state">
                        <div class="empty-state-icon">📦</div>
                        <p>아직 저장된 생성물이 없어요</p>
                        <span>광고 만들기 결과물이 생기면 여기에서 더 크게 볼 수 있어요.</span>
                    </div>
                `;
            }

            return items.map((item) => {
                const typeLabel = item.type === 'image' ? '이미지' : '텍스트';
                const imageHTML = item.type === 'image' && item.imageUrl
                    ? `<img src="${item.imageUrl}" class="gallery-card-image" alt="생성된 이미지" loading="lazy">`
                    : '';
                const itemId = escapeHtml(item.id || '');
                const rawText = (item.text || '').trim();
                const previewTitle = escapeHtml(rawText ? rawText.slice(0, 22) : '미리보기 없음');
                const previewBody = escapeHtml(rawText ? rawText.slice(0, 90) : '저장된 내용이 없습니다.');

                return `
                    <div class="gallery-card" data-action="open-gallery" data-item-id="${itemId}">
                        <div class="gallery-card-actions">
                            <button type="button" class="gallery-card-action-btn ${item.isPinned ? 'pinned' : ''}" title="고정" aria-label="생성물 고정" data-action="toggle-gallery-pin" data-item-id="${itemId}">
                                <svg viewBox="0 0 24 24" fill="${item.isPinned ? 'currentColor' : 'none'}" stroke="currentColor" stroke-width="2">
                                    <path d="M12 17v5"></path>
                                    <path d="M8 3h8l-1 6 3 3H6l3-3-1-6z"></path>
                                </svg>
                            </button>
                            <button type="button" class="gallery-card-action-btn delete" title="삭제" aria-label="생성물 삭제" data-action="delete-gallery-item" data-item-id="${itemId}">
                                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                                    <path d="M18 6L6 18"></path>
                                    <path d="M6 6l12 12"></path>
                                </svg>
                            </button>
                        </div>
                        ${imageHTML}
                        <div class="gallery-card-content">
                            <span class="gallery-card-type">${typeLabel}</span>
                            <div class="gallery-card-preview-title">${previewTitle}</div>
                            <div class="gallery-card-text">${previewBody}</div>
                            <div class="gallery-card-date">${formatDate(item.createdAt)}</div>
                        </div>
                    </div>
                `;
            }).join('');
        }

        function openSidebarPanelModal(tabName) {
            currentSidebarPanelModalTab = tabName;
            const modal = document.getElementById('sidebar-panel-modal');
            const title = document.getElementById('sidebarPanelModalTitle');
            const body = document.getElementById('sidebarPanelModalBody');
            if (!modal || !title || !body) return;

            if (tabName === 'conversations') {
                title.textContent = '대화 목록';
                body.innerHTML = `<div class="sidebar-panel-modal-list">${renderExpandedConversationCards(conversationData.history, 'history')}</div>`;
            } else if (tabName === 'favorites') {
                title.textContent = '즐겨찾기';
                body.innerHTML = `<div class="sidebar-panel-modal-list">${renderExpandedConversationCards(conversationData.favorites, 'favorites')}</div>`;
            } else {
                title.textContent = '생성물';
                body.innerHTML = `<div class="sidebar-panel-modal-gallery">${renderExpandedGalleryCards(getFilteredGalleryItems())}</div>`;
            }

            modal.classList.remove('hidden');
        }

        function closeSidebarPanelModal() {
            currentSidebarPanelModalTab = null;
            const modal = document.getElementById('sidebar-panel-modal');
            if (modal) modal.classList.add('hidden');
        }

        function startNewChat() {
            console.log("💬 새 채팅 시작");

            if (!isLoggedIn && !isGuestMode()) {
                showToast("로그인 또는 비회원 시작 후 이용 가능합니다.", "info");
                return;
            }

            openNewChatModal();
        }

        function openNewChatModal() {
            const modal = document.getElementById('new-chat-modal');
            if (modal) modal.classList.remove('hidden');
        }

        function closeNewChatModal() {
            const modal = document.getElementById('new-chat-modal');
            if (modal) modal.classList.add('hidden');
        }

        function openDeleteConversationModal(conversationId) {
            pendingDeleteConversationId = conversationId;
            const modal = document.getElementById('delete-conversation-modal');
            if (modal) modal.classList.remove('hidden');
        }

        function closeDeleteConversationModal() {
            pendingDeleteConversationId = null;
            const modal = document.getElementById('delete-conversation-modal');
            if (modal) modal.classList.add('hidden');
        }

        function openRenameConversationModal(conversationId) {
            pendingRenameConversationId = conversationId;
            const modal = document.getElementById('rename-conversation-modal');
            const input = document.getElementById('renameConversationInput');
            const item = document.querySelector(`.conversation-item[data-id="${conversationId}"]`);
            const currentTitle = item?.querySelector('.conversation-title')?.textContent?.trim() || '';
            if (input) input.value = decodeHtmlEntities(currentTitle || '');
            if (modal) modal.classList.remove('hidden');
            if (input) {
                setTimeout(() => {
                    input.focus();
                    input.select();
                }, 30);
            }
        }

        function closeRenameConversationModal() {
            pendingRenameConversationId = null;
            const modal = document.getElementById('rename-conversation-modal');
            if (modal) modal.classList.add('hidden');
        }

        function openGoHomeModal() {
            const modal = document.getElementById('go-home-modal');
            if (modal) modal.classList.remove('hidden');
        }

        function closeGoHomeModal() {
            const modal = document.getElementById('go-home-modal');
            if (modal) modal.classList.add('hidden');
        }

        function confirmGoHome() {
            closeGoHomeModal();
            window.history.pushState({ page: 'onboarding' }, '', '');
            showOnboarding();
        }

        function confirmStartNewChat() {
            closeNewChatModal();
            resetCurrentChatEntry();
            clearChatBox();
            setChatLoading(false);
            updateModeSwitchUI();
            switchSidebarTab('conversations');
            const searchInput = document.getElementById('sidebarSearch');
            if (searchInput) searchInput.value = '';
            if (isLoggedIn) {
                loadConversationHistory();
            }
        }

        // debounce → utils.js (window.debounce via init.js)

        // ====== 검색 기능 (Debounce 적용) ======
        const debouncedSearch = debounce((query) => {
            const conversationItems = document.querySelectorAll('.conversation-item');

            conversationItems.forEach(item => {
                const title = item.querySelector('.conversation-title')?.textContent.toLowerCase() || '';
                const preview = item.querySelector('.conversation-preview')?.textContent.toLowerCase() || '';

                if (title.includes(query) || preview.includes(query)) {
                    item.style.display = 'flex';
                } else {
                    item.style.display = 'none';
                }
            });
        }, 300);

        function searchConversations(event) {
            const query = event.target.value.toLowerCase().trim();
            debouncedSearch(query);
        }

        function loadUserProfile() {
            // 사이드바 프로필 정보 업데이트
            const nameElement = document.getElementById('sidebarUserName');
            const storeNameElement = document.getElementById('sidebarStoreName');
            const regionElement = document.getElementById('sidebarRegion');
            const industryElement = document.getElementById('sidebarIndustry');

            if (!isLoggedIn || !currentUser) {
                if (nameElement) nameElement.textContent = '게스트';
                if (storeNameElement) storeNameElement.textContent = '-';
                if (regionElement) regionElement.textContent = '-';
                if (industryElement) industryElement.textContent = '-';
                return;
            }

            if (nameElement) nameElement.textContent = currentUser.name || '사용자';
            if (storeNameElement) storeNameElement.textContent = currentUser.store_name || '-';
            if (regionElement) regionElement.textContent = currentUser.region || '-';
            if (industryElement) {
                const industryMap = {
                    'cafe': '카페',
                    'bakery': '베이커리',
                    'restaurant': '음식점'
                };
                industryElement.textContent = industryMap[currentUser.industry] || '-';
            }
            renderMyPageSummary();
        }

        function getDisplayIndustry(industry) {
            const industryMap = {
                'cafe': '카페',
                'bakery': '베이커리',
                'restaurant': '음식점'
            };
            return industryMap[industry] || '-';
        }

        function renderMyPageSummary() {
            const avatar = document.getElementById('myPageAvatar');
            const name = document.getElementById('myPageName');
            const store = document.getElementById('myPageStore');
            const loginId = document.getElementById('myPageLoginId');
            const region = document.getElementById('myPageRegion');
            const industry = document.getElementById('myPageIndustry');
            const phone = document.getElementById('myPagePhone');
            const conversationCount = document.getElementById('myPageConversationCount');
            const favoriteCount = document.getElementById('myPageFavoriteCount');
            const galleryCount = document.getElementById('myPageGalleryCount');

            if (!name || !store) return;

            const user = currentUser || {};
            const galleryItems = getGalleryStorage();
            const historyItems = conversationData.history || [];
            const favoriteItems = conversationData.favorites || [];

            if (avatar) avatar.textContent = (user.name || 'S').slice(0, 1).toUpperCase();
            name.textContent = user.name || '사용자';
            store.textContent = user.store_name ? `${user.store_name} 운영 중` : '매장 정보를 아직 입력하지 않았어요.';
            if (loginId) loginId.textContent = user.login_id || '-';
            if (region) region.textContent = user.region || '-';
            if (industry) industry.textContent = getDisplayIndustry(user.industry);
            if (phone) phone.textContent = user.phone || '-';
            if (conversationCount) conversationCount.textContent = String(historyItems.length || 0);
            if (favoriteCount) favoriteCount.textContent = String(favoriteItems.length || 0);
            if (galleryCount) galleryCount.textContent = String(galleryItems.length || 0);
        }

        function openMyPageModal() {
            if (!isLoggedIn) {
                showToast("로그인 후 이용할 수 있어요.", "info");
                return;
            }
            renderMyPageSummary();
            const modal = document.getElementById('my-page-modal');
            if (modal) modal.classList.remove('hidden');
        }

        function closeMyPageModal() {
            const modal = document.getElementById('my-page-modal');
            if (modal) modal.classList.add('hidden');
        }

        function openProfileEditFromMyPage() {
            closeMyPageModal();
            openProfileEditModal();
        }

        function openFavoritesFromMyPage() {
            closeMyPageModal();
            switchSidebarTab('favorites');
        }

        function openGalleryFromMyPage() {
            closeMyPageModal();
            switchSidebarTab('gallery');
        }

        function getConversationEmptyState(type = 'history') {
            if (type === 'favorites') {
                return `
                    <div class="empty-state">
                        <svg viewBox="0 0 64 64" fill="none">
                            <path d="M32 15l4 12h13l-10 8 4 12-11-8-11 8 4-12-10-8h13z" fill="var(--gold-accent)" opacity="0.3"/>
                        </svg>
                        <p>아직 저장한 즐겨찾기가 없어요</p>
                        <span>중요한 대화에 별표를 눌러두면 여기서 다시 보기 쉬워져요.</span>
                    </div>
                `;
            }

            return `
                <div class="empty-state">
                    <svg viewBox="0 0 64 64" fill="none">
                        <circle cx="32" cy="32" r="28" stroke="var(--brown-2)" stroke-width="2" opacity="0.3"/>
                        <path d="M20 35 Q20 25 32 25 Q44 25 44 35 L44 42 Q44 45 41 45 L23 45 Q20 45 20 42 Z" fill="var(--brown-2)" opacity="0.2"/>
                            <circle cx="27" cy="33" r="2" fill="var(--color-primary)"/>
                            <circle cx="37" cy="33" r="2" fill="var(--color-primary)"/>
                        </svg>
                    <p>아직 대화가 없어요</p>
                    <span>왼쪽 위 새 채팅을 누르거나, 아래 예시 문장으로 가볍게 시작해보세요.</span>
                </div>
            `;
        }

        // ====== 스켈레톤 UI 생성 ======
        function createSkeletonConversation() {
            return `
                <div class="skeleton-conversation">
                    <div class="skeleton skeleton-title"></div>
                    <div class="skeleton skeleton-preview"></div>
                    <div class="skeleton skeleton-date"></div>
                </div>
            `;
        }

        function showConversationSkeleton(listId, count = 3) {
            const list = document.getElementById(listId);
            if (!list) return;

            let skeletonHTML = '';
            for (let i = 0; i < count; i++) {
                skeletonHTML += createSkeletonConversation();
            }
            list.innerHTML = skeletonHTML;
        }

        async function loadConversationHistory() {
            if (!isLoggedIn) return;

            // 스켈레톤 UI 표시
            showConversationSkeleton('conversationList', 3);
            showConversationSkeleton('favoritesList', 2);

            try {
                const response = await fetch(`${API_BASE}/chat/sessions`, {
                    method: 'GET',
                    credentials: 'include',
                });
                if (!response.ok) {
                    renderConversationPanels([]);
                    renderMyPageSummary();
                    return;
                }
                const data = await safeJson(response);
                renderConversationPanels(Array.isArray(data.items) ? data.items : []);
                renderMyPageSummary();
            } catch (error) {
                console.error("대화 목록 로드 에러:", error);
                renderConversationPanels([]);
                renderMyPageSummary();
            }
        }

        // ====== 무한 스크롤 관련 변수 ======
        const conversationData = {
            history: [],
            favorites: [],
            historyRendered: 0,
            favoritesRendered: 0,
            itemsPerPage: 10,
            observers: {}
        };

        function renderConversationPanels(conversations) {
            const favorites = conversations.filter((conv) => conv.is_favorite);

            // 데이터 저장
            conversationData.history = conversations;
            conversationData.favorites = favorites;
            conversationData.historyRendered = 0;
            conversationData.favoritesRendered = 0;

            // 초기 렌더링
            renderConversationList('conversationList', conversations, 'history', true);
            renderConversationList('favoritesList', favorites, 'favorites', true);

            // 무한 스크롤 설정
            setupInfiniteScroll('conversationList', 'history');
            setupInfiniteScroll('favoritesList', 'favorites');

            const searchInput = document.getElementById('sidebarSearch');
            if (searchInput && searchInput.value.trim()) {
                searchConversations({ target: searchInput });
            }
        }

        function renderConversationList(listId, conversations, type = 'history', isInitial = false) {
            const conversationList = document.getElementById(listId);
            if (!conversationList) return;

            if (conversations.length === 0) {
                conversationList.innerHTML = getConversationEmptyState(type);
                return;
            }

            const dataKey = type;
            const renderedKey = type === 'history' ? 'historyRendered' : 'favoritesRendered';

            if (isInitial) {
                conversationData[renderedKey] = 0;
                conversationList.innerHTML = '';
            }

            const start = conversationData[renderedKey];
            const end = Math.min(start + conversationData.itemsPerPage, conversations.length);
            const itemsToRender = conversations.slice(start, end);

            if (itemsToRender.length === 0) return;

            const listHTML = itemsToRender.map(conv => {
                const isFavorite = conv.is_favorite || false;
                const isActive = conv.session_id === currentSessionId;
                const title = escapeHtml(conv.title || '제목 없음');
                const preview = escapeHtml(conv.preview || '대화 내용이 없습니다');
                const sessionId = encodeURIComponent(conv.id);

                return `
                    <div class="conversation-item ${isActive ? 'active' : ''}" data-id="${escapeHtml(conv.id)}" data-session-id="${conv.session_id}" data-mode="${conv.mode || ''}" data-action="select-conversation" data-conv-id="${escapeHtml(conv.id)}">
                        <div class="conversation-header">
                            <div class="conversation-title">${title}</div>
                            <div class="conversation-actions">
                                <button class="conversation-action-btn" title="제목 변경" aria-label="대화 제목 변경" data-action="rename-conversation" data-conv-id="${escapeHtml(conv.id)}">
                                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                                        <path d="M12 20h9"></path>
                                        <path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4 12.5-12.5z"></path>
                                    </svg>
                                </button>
                                <button class="conversation-action-btn ${isFavorite ? 'favorited' : ''}" title="즐겨찾기" aria-label="즐겨찾기" data-action="toggle-favorite" data-conv-id="${escapeHtml(conv.id)}">
                                    <svg viewBox="0 0 24 24" fill="${isFavorite ? 'currentColor' : 'none'}" stroke="currentColor" stroke-width="2">
                                        <path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/>
                                    </svg>
                                </button>
                                <button class="conversation-action-btn delete" title="삭제" aria-label="대화 삭제" data-action="delete-conversation" data-conv-id="${escapeHtml(conv.id)}">
                                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                                        <path d="M18 6L6 18"></path>
                                        <path d="M6 6l12 12"></path>
                                    </svg>
                                </button>
                            </div>
                        </div>
                        <div class="conversation-preview">${preview}</div>
                        <div class="conversation-meta">
                            <span class="conversation-date">${formatDate(conv.updated_at)}</span>
                            ${conv.mode ? `<span class="conversation-badge">${conv.mode === 'generate' ? '광고 만들기' : '같이 고민하기'}</span>` : ''}
                        </div>
                    </div>
                `;
            }).join('');

            if (isInitial) {
                conversationList.innerHTML = listHTML;
            } else {
                // 기존 로딩 인디케이터 제거
                const loadingIndicator = conversationList.querySelector('.scroll-loading');
                if (loadingIndicator) {
                    loadingIndicator.remove();
                }
                conversationList.insertAdjacentHTML('beforeend', listHTML);
            }

            conversationData[renderedKey] = end;

            // 더 로드할 항목이 있으면 로딩 인디케이터 추가
            if (end < conversations.length) {
                const loadingHTML = `<div class="scroll-loading" id="scroll-loading-${listId}"><div class="spinner"></div><span>더 불러오는 중...</span></div>`;
                conversationList.insertAdjacentHTML('beforeend', loadingHTML);
            }
        }

        // ====== 무한 스크롤 설정 ======
        function setupInfiniteScroll(listId, type) {
            // 기존 observer 정리
            if (conversationData.observers[listId]) {
                conversationData.observers[listId].disconnect();
            }

            const conversationList = document.getElementById(listId);
            if (!conversationList) return;

            const observer = new IntersectionObserver((entries) => {
                entries.forEach(entry => {
                    if (entry.isIntersecting) {
                        const loadingIndicator = entry.target;
                        const dataKey = type;
                        const conversations = conversationData[dataKey];

                        // 더 렌더링할 항목이 있는지 확인
                        const renderedKey = type === 'history' ? 'historyRendered' : 'favoritesRendered';
                        if (conversationData[renderedKey] < conversations.length) {
                            renderConversationList(listId, conversations, type, false);
                        }
                    }
                });
            }, {
                root: conversationList,
                threshold: 0.1
            });

            // observer 저장
            conversationData.observers[listId] = observer;

            // 로딩 인디케이터 관찰 시작
            const observeLoadingIndicator = () => {
                const loadingIndicator = document.getElementById(`scroll-loading-${listId}`);
                if (loadingIndicator) {
                    observer.observe(loadingIndicator);
                }
            };

            // MutationObserver로 로딩 인디케이터가 추가될 때마다 관찰
            const mutationObserver = new MutationObserver(() => {
                observeLoadingIndicator();
            });

            mutationObserver.observe(conversationList, {
                childList: true,
                subtree: true
            });

            observeLoadingIndicator();
        }

        // formatDate, escapeHtml, decodeHtmlEntities, fetchWithTimeout, getFriendlyErrorMessage
        // → utils.js (window.* via init.js)

        function getModePendingMessage(mode = currentServiceMode) {
            if (currentPendingMessage) return currentPendingMessage;
            const candidates = MODE_PENDING_MESSAGES[mode] || ["조금만 기다려주세요"];
            currentPendingMessage = candidates[Math.floor(Math.random() * candidates.length)];
            return currentPendingMessage;
        }

        function cancelCurrentRequest() {
            if (!activeAbortController) return;
            activeAbortController.abort();
        }

        async function retryLastRequest() {
            if (!retryContext) return;

            const { message, imageFile, mode } = retryContext;

            // 상태 복원
            currentServiceMode = mode;
            if (imageFile) {
                selectedImageFile = imageFile;
                uploadedImageBackup = imageFile;
                renderPreviews();
            }

            const input = document.getElementById('userMsg');
            if (input) {
                input.value = message;
                resizeChatInput(input);
            }

            // 재시도
            await sendChat();
        }

        async function toggleFavorite(conversationId) {
            try {
                const response = await fetch(`${API_BASE}/chat/sessions/${conversationId}/favorite`, {
                    method: 'POST',
                    credentials: 'include'
                });

                if (!response.ok) {
                    showToast("즐겨찾기 변경에 실패했습니다.", "error");
                    return;
                }
                const data = await safeJson(response);

                // 대화 목록 새로고침
                await loadConversationHistory();
                showToast(data.is_favorite ? "즐겨찾기에 추가했습니다." : "즐겨찾기를 해제했습니다.", "success");
            } catch (error) {
                console.error("즐겨찾기 토글 에러:", error);
                showToast("즐겨찾기 변경 중 오류가 발생했습니다.", "error");
            }
        }

        async function deleteConversation(conversationId) {
            openDeleteConversationModal(conversationId);
        }

        async function confirmDeleteConversation() {
            const conversationId = pendingDeleteConversationId;
            closeDeleteConversationModal();
            if (!conversationId) return;

            try {
                const response = await fetch(`${API_BASE}/chat/sessions/${conversationId}`, {
                    method: 'DELETE',
                    credentials: 'include',
                });

                if (!response.ok) {
                    console.warn("대화 삭제 실패");
                    return;
                }

                const deletedSessionId = decodeURIComponent(conversationId);
                if (currentSessionId === deletedSessionId) {
                    const deletedMode = currentServiceMode;
                    if (deletedMode) {
                        sessionStorage.removeItem(getModeSessionStorageKey(deletedMode));
                    }
                    currentSessionId = null;
                    clearChatBox();
                    ensureModeGreeting(true);
                }

                await loadConversationHistory();
                showToast("대화를 삭제했습니다.", "success");
            } catch (error) {
                console.error("대화 삭제 에러:", error);
                showToast("대화 삭제 중 오류가 발생했습니다.", "error");
            }
        }

        async function confirmRenameConversation() {
            const conversationId = pendingRenameConversationId;
            const input = document.getElementById('renameConversationInput');
            const title = (input?.value || '').trim();
            if (!conversationId || !title) {
                showToast("새 제목을 입력해주세요.", "warning");
                return;
            }

            try {
                const response = await fetch(`${API_BASE}/chat/sessions/${conversationId}/title`, {
                    method: 'PATCH',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    credentials: 'include',
                    body: JSON.stringify({ title }),
                });

                const data = await safeJson(response);
                if (!response.ok) {
                    showToast(data.detail || "제목 변경에 실패했습니다.", "error");
                    return;
                }

                closeRenameConversationModal();
                const item = document.querySelector(`.conversation-item[data-id="${conversationId}"] .conversation-title`);
                if (item) item.textContent = title;
                await loadConversationHistory();
                showToast("대화 제목이 변경되었습니다.", "success");
            } catch (error) {
                console.error("대화 제목 변경 에러:", error);
                showToast("대화 제목 변경 중 오류가 발생했습니다.", "error");
            }
        }

        async function selectConversation(conversationId) {
            const item = document.querySelector(`.conversation-item[data-id="${conversationId}"]`);
            if (!item) return;

            const mode = item.dataset.mode || null;
            const sessionId = item.dataset.sessionId || conversationId;
            if (!mode || !sessionId) return;

            setStoredSessionId(sessionId, mode);
            currentSessionId = sessionId;
            currentServiceMode = mode;
            sessionStorage.setItem(SERVICE_MODE_KEY, mode);
            startFreshOnNextModeSelection = false;
            historyLoadToken += 1;
            resetHistoryState();
            updateModeSwitchUI();
            await loadInitialHistory();
            await loadConversationHistory();

            // 모바일에서 사이드바 닫기
            if (window.innerWidth <= 767) {
                closeMobileSidebar();
            }
        }

        function onboardingSelectMember() {
            // 회원 선택 - 온보딩 완료 플래그는 설정하지 않음 (로그인 후 자동 설정)
            const onboardingScreen = document.getElementById("onboarding-screen");
            if (onboardingScreen) {
                onboardingScreen.classList.add("fade-out");
                setTimeout(() => {
                    // 히스토리에 채팅 상태 추가 (뒤로 가기 가능하도록)
                    window.history.pushState({ page: 'chat' }, '', '');

                    skipOnboarding();
                    initAuth(); // 채팅 화면 초기화
                    authModalReturnToOnboarding = true;
                    openModal(); // 로그인/회원가입 모달 열기
                }, 500);
            }
        }

        function onboardingSelectGuest() {
            // 비회원 선택 시 재유도 표시
            const nudge = document.getElementById("guest-nudge");
            const choices = document.querySelector(".onboarding-choices");

            if (nudge) nudge.classList.remove("hidden");
            if (choices) choices.style.opacity = "0.5";
        }

        function onboardingContinueGuest() {
            // 비회원으로 계속 진행 - 세션 플래그만 설정 (localStorage는 로그인 시에만)
            sessionStorage.setItem('guest_mode', 'true');

            const onboardingScreen = document.getElementById("onboarding-screen");
            if (onboardingScreen) {
                onboardingScreen.classList.add("fade-out");
                setTimeout(() => {
                    // 히스토리에 채팅 상태 추가 (뒤로 가기 가능하도록)
                    window.history.pushState({ page: 'chat' }, '', '');

                    skipOnboarding();
                    resetCurrentChatEntry();
                    initAuth(); // 채팅 화면 초기화
                }, 500);
            }
        }

        // safeJson, shouldAutoScroll, scrollToBottom → utils.js (window.* via init.js)

        function updateScrollButtonState() {
            const box = document.getElementById('chatBox');
            const button = document.getElementById('scrollToBottomBtn');
            const badge = document.getElementById('scrollToBottomBadge');
            if (!box || !button) return;
            const isNearBottom = shouldAutoScroll(box);
            button.classList.toggle('hidden', isNearBottom);
            if (isNearBottom) {
                hasUnreadMessages = false;
            }
            if (badge) {
                badge.classList.toggle('hidden', isNearBottom || !hasUnreadMessages);
            }
        }

        function updateScrollButtonOffset() {
            const container = document.querySelector('.chat-container');
            const inputArea = document.querySelector('.input-area');
            if (!container || !inputArea) return;
            const height = inputArea.getBoundingClientRect().height;
            container.style.setProperty('--input-area-height', `${height}px`);
        }

        function markUnreadMessage() {
            hasUnreadMessages = true;
            updateScrollButtonState();
        }

        function scrollToLatest() {
            const box = document.getElementById('chatBox');
            if (!box) return;
            hasUnreadMessages = false;
            box.scrollTo({ top: box.scrollHeight, behavior: 'smooth' });
            updateScrollButtonState();
        }

        function getServiceModeConfig(mode = currentServiceMode) {
            return SERVICE_MODE_CONFIG[mode] || null;
        }

        function getModeSessionStorageKey(mode = currentServiceMode) {
            return mode ? `session_id_${mode}` : "session_id";
        }

        function getStoredSessionId(mode = currentServiceMode) {
            if (!mode) return null;
            return sessionStorage.getItem(getModeSessionStorageKey(mode));
        }

        function isModeScopedSessionId(sessionId, mode) {
            return Boolean(sessionId && mode && sessionId.startsWith(`${mode}:`));
        }

        function buildClientModeSessionId(mode) {
            const uuid = window.crypto?.randomUUID?.();
            if (uuid) return `${mode}:${uuid}`;
            return `${mode}:${Date.now()}-${Math.random().toString(16).slice(2)}`;
        }

        function setStoredSessionId(sessionId, mode = currentServiceMode) {
            if (!mode || !sessionId) return;
            sessionStorage.setItem(getModeSessionStorageKey(mode), sessionId);
        }

        function clearStoredSessionIds() {
            Object.keys(SERVICE_MODE_CONFIG).forEach((mode) => {
                sessionStorage.removeItem(getModeSessionStorageKey(mode));
                localStorage.removeItem(getModeSessionStorageKey(mode));
            });
            sessionStorage.removeItem("session_id");
            localStorage.removeItem("session_id");
        }

        function resetCurrentChatEntry() {
            clearStoredSessionIds();
            currentSessionId = null;
            currentServiceMode = null;
            sessionStorage.removeItem(SERVICE_MODE_KEY);
            historyLoadToken += 1;
            startFreshOnNextModeSelection = true;
            resetHistoryState();
            clearChatBox();
            setChatLoading(false);
            updateModeSwitchUI();
            updateScrollButtonState();
        }

        function sanitizeModeSessionStorage() {
            const modeSessionIds = {};

            Object.keys(SERVICE_MODE_CONFIG).forEach((mode) => {
                const storedSessionId = sessionStorage.getItem(getModeSessionStorageKey(mode))
                    || localStorage.getItem(getModeSessionStorageKey(mode));
                if (!storedSessionId) return;

                if (!isModeScopedSessionId(storedSessionId, mode)) {
                    sessionStorage.removeItem(getModeSessionStorageKey(mode));
                    localStorage.removeItem(getModeSessionStorageKey(mode));
                    return;
                }

                modeSessionIds[mode] = storedSessionId;
                sessionStorage.setItem(getModeSessionStorageKey(mode), storedSessionId);
                localStorage.removeItem(getModeSessionStorageKey(mode));
            });

            const generateSessionId = modeSessionIds.generate;
            const consultSessionId = modeSessionIds.consult;
            if (generateSessionId && consultSessionId && generateSessionId === consultSessionId) {
                sessionStorage.removeItem(getModeSessionStorageKey('generate'));
                sessionStorage.removeItem(getModeSessionStorageKey('consult'));
                localStorage.removeItem(getModeSessionStorageKey('generate'));
                localStorage.removeItem(getModeSessionStorageKey('consult'));
            }

            sessionStorage.removeItem("session_id");
            localStorage.removeItem("session_id");
        }

        async function ensureSessionForMode(mode = currentServiceMode) {
            if (!mode) return null;
            const storedSessionId = getStoredSessionId(mode);
            if (storedSessionId) return storedSessionId;
            if (!isLoggedIn) return null;

            const sessionRes = await fetch(`${API_BASE}/chat/session`, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                },
                credentials: "include",
                body: JSON.stringify({
                    session_id: storedSessionId,
                    mode,
                }),
            });
            if (!sessionRes.ok) return null;
            const sessionData = await safeJson(sessionRes);
            const resolvedSessionId = sessionData.session_id ?? null;
            if (resolvedSessionId) setStoredSessionId(resolvedSessionId, mode);
            return resolvedSessionId;
        }

        function setComposerPlaceholder() {
            const input = document.getElementById('userMsg');
            if (!input) return;
            const config = getServiceModeConfig();
            input.placeholder = config
                ? config.inputPlaceholder
                : "먼저 이용할 서비스를 선택해주세요.";
        }

        function updateModeSwitchUI() {
            const switchWrap = document.getElementById('mode-switch');
            const generateBtn = document.getElementById('generateModeBtn');
            const consultBtn = document.getElementById('consultModeBtn');
            const panel = document.getElementById('service-mode-panel');
            const contextBar = document.getElementById('mode-context-bar');
            const title = document.getElementById('modeContextTitle');
            const description = document.getElementById('modeContextDescription');
            const quickActionBtn = document.getElementById('modeQuickActionBtn');
            const config = getServiceModeConfig();

            if (switchWrap) switchWrap.classList.toggle('hidden', !config);
            if (generateBtn) generateBtn.classList.toggle('active', currentServiceMode === 'generate');
            if (consultBtn) consultBtn.classList.toggle('active', currentServiceMode === 'consult');
            if (panel) panel.classList.toggle('hidden', Boolean(config));
            if (contextBar) contextBar.classList.toggle('hidden', !config);
            document.body.dataset.serviceMode = currentServiceMode || '';
            const mainContainer = document.getElementById('main-container');
            if (mainContainer) {
                if (currentServiceMode) {
                    mainContainer.setAttribute('data-service-mode', currentServiceMode);
                } else {
                    mainContainer.removeAttribute('data-service-mode');
                }
            }

            if (config) {
                if (title) title.textContent = config.title;
                if (description) description.textContent = config.description;
                if (quickActionBtn) {
                    quickActionBtn.textContent = config.quickActionLabel;
                    quickActionBtn.onclick = () => switchServiceMode(config.quickActionTarget, { prefill: config.quickActionPrefill });
                }
            }

            setComposerPlaceholder();
            updateSendButton();
            updateScrollButtonOffset();
        }

        function ensureModeGreeting(force = false) {
            if (!currentServiceMode) return;
            const content = document.getElementById('chatContent');
            const config = getServiceModeConfig();
            if (!content || !config) return;
            const hasMessages = Array.from(content.children).some((child) => child.id !== 'chatLoading');
            if (hasMessages && !force) return;
            clearChatBox();
            setChatLoading(false);
            const greetId = appendAssistantPlaceholder("");
            if (greetId) streamAssistantText(greetId, config.greeting);
            updateScrollButtonState();
        }

        async function selectServiceMode(mode, options = {}) {
            const config = getServiceModeConfig(mode);
            if (!config) return;
            const shouldStartFreshSession = startFreshOnNextModeSelection;
            currentServiceMode = mode;
            sessionStorage.setItem(SERVICE_MODE_KEY, mode);
            currentSessionId = shouldStartFreshSession ? null : getStoredSessionId(mode);
            if (!currentSessionId) {
                currentSessionId = buildClientModeSessionId(mode);
                setStoredSessionId(currentSessionId, mode);
            }
            historyLoadToken += 1;
            oldestMessageId = null;
            nextCursor = null;
            isLoadingHistory = false;
            clearChatBox();
            setChatLoading(Boolean(isLoggedIn));
            updateModeSwitchUI();
            toggleUIForMode(mode);

            const { prefill = "", forceGreeting = false } = options;
            if (prefill) {
                const input = document.getElementById('userMsg');
                if (input && !input.value.trim()) {
                    input.value = prefill;
                    resizeChatInput(input);
                }
            }
            if (shouldStartFreshSession) {
                startFreshOnNextModeSelection = false;
                if (isLoggedIn) {
                    await ensureSessionForMode(mode);
                }
                ensureModeGreeting(true);
                return;
            }
            if (isLoggedIn || isGuestMode()) {
                loadInitialHistory();
            } else {
                ensureModeGreeting(true);
            }
        }

        async function switchServiceMode(mode, options = {}) {
            if (mode === currentServiceMode) return;
            await selectServiceMode(mode, options);
        }

        function handleChatScroll() {
            const box = document.getElementById('chatBox');
            if (!box) return;
            if (box.scrollTop === 0) loadOlderHistory();
            updateScrollButtonState();
        }

        // ====== 채팅 렌더 유틸 ======
        function clearChatBox() {
            const content = document.getElementById('chatContent');
            const loading = document.getElementById('chatLoading');
            if (!content) return;
            content.innerHTML = '';
            if (loading) content.appendChild(loading);
            updateTemplateVisibility();
        }

        function resetHistoryState() {
            oldestMessageId = null;
            nextCursor = null;
            isLoadingHistory = false;
        }

        function setChatLoading(isLoading) {
            const loading = document.getElementById('chatLoading');
            if (!loading) return;
            loading.classList.toggle('hidden', !isLoading);
        }

        async function fetchHistoryPage(limit, cursor, options = {}) {
            const mode = options.mode || currentServiceMode;
            const sessionId = options.sessionId || currentSessionId;
            const params = new URLSearchParams();
            params.set("limit", String(limit));
            if (cursor) params.set("cursor", String(cursor));
            if (sessionId) params.set("session_id", sessionId);
            if (mode) params.set("mode", mode);

            const res = await fetch(`${API_BASE}/chat/history?${params.toString()}`, {
                method: "GET",
                headers: {
                    "Content-Type": "application/json",
                },
                credentials: "include",
            });

            if (!res.ok) return { items: [], next_cursor: null };
            return await safeJson(res);
        }

        function resolveImageValue(image) {
            if (!image) return null;
            if (typeof image === 'string') return image;
            if (image.image_hash) return image.image_hash;
            if (image.file_hash) return image.file_hash;
            if (image.file_directory) return image.file_directory;
            return null;
        }

        function buildSizedImageUrl(imageValue, size) {
            if (!imageValue) return null;
            if (imageValue.startsWith('data:image/')) return imageValue;
            if (!imageValue.includes('/') && !imageValue.includes(':')) {
                return `${API_BASE}/images/${encodeURIComponent(imageValue)}?size=${size}`;
            }
            if (imageValue.startsWith('http')) {
                try {
                    const url = new URL(imageValue);
                    if (url.pathname.startsWith('/images/')) {
                        url.searchParams.set('size', size);
                    }
                    return url.toString();
                } catch {
                    return imageValue;
                }
            }
            if (imageValue.startsWith('/images/')) {
                const url = new URL(`${API_BASE}${imageValue}`);
                url.searchParams.set('size', size);
                return url.toString();
            }
            if (imageValue.startsWith('/')) {
                return `${API_BASE}${imageValue}`;
            }
            return `${API_BASE}/images/${encodeURIComponent(imageValue)}?size=${size}`;
        }

        function toFullImageUrl(imageUrl) {
            if (!imageUrl) return imageUrl;
            if (imageUrl.startsWith('data:image/')) return imageUrl;
            try {
                const url = new URL(imageUrl, window.location.origin);
                if (url.pathname.startsWith('/images/')) {
                    url.searchParams.set('size', IMAGE_SIZE.full);
                    return url.toString();
                }
            } catch {
                // ignore
            }
            if (imageUrl.includes('size=thumb')) {
                return imageUrl.replace('size=thumb', 'size=full');
            }
            return imageUrl;
        }

        function normalizeImageUrls(imageUrls) {
            const entries = Array.isArray(imageUrls)
                ? imageUrls
                : imageUrls
                    ? [imageUrls]
                    : [];
            return entries.map((item) => {
                if (!item) return null;
                if (typeof item === 'object' && (item.thumbUrl || item.fullUrl)) {
                    const sourceUrl = item.thumbUrl || item.fullUrl;
                    if (!sourceUrl) return null;
                    const thumbUrl = buildSizedImageUrl(sourceUrl, IMAGE_SIZE.thumb);
                    return { thumbUrl };
                }
                const resolved = resolveImageValue(item);
                if (!resolved) return null;
                const thumbUrl = buildSizedImageUrl(resolved, IMAGE_SIZE.thumb);
                return {
                    fullUrl: null,
                    thumbUrl: thumbUrl,
                };
            }).filter(Boolean);
        }

        function getMessageContentContainer(container) {
            if (!container) return null;
            let content = container.querySelector('.msg-content');
            if (!content) {
                content = document.createElement('div');
                content.className = 'msg-content';
                if (container.firstChild) {
                    container.insertBefore(content, container.firstChild);
                } else {
                    container.appendChild(content);
                }
            }
            return content;
        }

        function setMessageRawText(container, text) {
            if (!container) return;
            container.dataset.rawText = text || "";
        }

        function setMessageImageUrls(container, imageUrls) {
            if (!container) return;
            container.dataset.imageUrls = JSON.stringify(imageUrls || []);
        }

        function getMessageImageUrls(container) {
            if (!container) return [];
            const raw = container.dataset.imageUrls;
            if (!raw) return [];
            try {
                const parsed = JSON.parse(raw);
                return Array.isArray(parsed) ? parsed.filter(Boolean) : [];
            } catch {
                return [];
            }
        }

        function syncMessageMediaLayout(container) {
            if (!container) return;
            const rawText = (container.dataset.rawText || "").trim();
            const hasImage = Boolean(container.querySelector('.image-wrapper img'));
            container.classList.toggle('has-media', Boolean(rawText) && hasImage);
        }

        function getMessageRole(container) {
            if (!container) return null;
            if (container.classList.contains('assistant')) return 'assistant';
            if (container.classList.contains('user')) return 'user';
            return null;
        }

        function getMessageWrapper(container) {
            if (!container) return null;
            return container.closest('.msg-wrap');
        }

        function getMessageStack(container) {
            if (!container) return null;
            const stack = container.closest('.msg-stack');
            if (stack) return stack;
            const wrapper = getMessageWrapper(container);
            return wrapper ? wrapper.querySelector('.msg-stack') : null;
        }

        function clearMessageProgress(container) {
            if (!container) return;
            container.querySelectorAll('.assistant-progress').forEach((node) => node.remove());
        }

        function clearMessageImages(container) {
            if (!container) return;
            container.querySelectorAll('.image-wrapper').forEach((node) => node.remove());
            Array.from(container.children).forEach((child) => {
                if (child.tagName === 'IMG') child.remove();
            });
            syncMessageMediaLayout(container);
        }

        function clearMessageActions(container) {
            if (!container) return;
            const wrapper = getMessageWrapper(container) || container;
            const stack = getMessageStack(container) || wrapper;
            stack.querySelectorAll('.msg-actions').forEach((node) => node.remove());
        }

        function showToast(message) {
            const toast = document.getElementById('toast');
            if (!toast) return;
            toast.textContent = message;
            toast.classList.add('show');
            if (toastTimer) clearTimeout(toastTimer);
            toastTimer = setTimeout(() => {
                toast.classList.remove('show');
            }, 2000);
        }

        async function copyToClipboard(text) {
            if (!text) return;
            try {
                if (navigator.clipboard && window.isSecureContext) {
                    await navigator.clipboard.writeText(text);
                } else {
                    const textarea = document.createElement('textarea');
                    textarea.value = text;
                    textarea.style.position = 'fixed';
                    textarea.style.opacity = '0';
                    document.body.appendChild(textarea);
                    textarea.focus();
                    textarea.select();
                    const succeeded = document.execCommand('copy');
                    textarea.remove();
                    if (!succeeded) throw new Error('copy failed');
                }
                showToast('복사 완료');
            } catch (err) {
                console.error(err);
                showToast('복사 실패');
            }
        }

        function getImageFilename(url, index = 0) {
            const fallback = `image_${Date.now()}_${index + 1}.png`;
            if (!url) return fallback;
            if (url.startsWith('data:')) return fallback;
            try {
                const parsed = new URL(url, window.location.origin);
                const name = parsed.pathname.split('/').pop();
                if (!name) return fallback;
                if (name.includes('.')) return name;
                return `${name}.png`;
            } catch {
                return fallback;
            }
        }

        function downloadImage(url, filename) {
            if (!url) return;
            const anchor = document.createElement('a');
            anchor.href = url;
            anchor.download = filename || 'image.png';
            anchor.rel = 'noopener';
            document.body.appendChild(anchor);
            anchor.click();
            anchor.remove();
        }

        function downloadTextFile(text, filename = 'generated_text.txt') {
            const blob = new Blob([text || ''], { type: 'text/plain;charset=utf-8' });
            const url = URL.createObjectURL(blob);
            const anchor = document.createElement('a');
            anchor.href = url;
            anchor.download = filename;
            document.body.appendChild(anchor);
            anchor.click();
            anchor.remove();
            URL.revokeObjectURL(url);
        }

        function prefillComposer(text) {
            if (currentServiceMode === 'generate') {
                const workflowInput = document.getElementById('cardWorkflowTextarea');
                if (workflowInput) {
                    workflowInput.value = text || '';
                    workflowInput.focus();
                    updateCardWorkflowGenerateButton();
                    return;
                }
            }
            const input = document.getElementById('userMsg');
            if (!input) return;
            input.value = text || '';
            resizeChatInput(input);
            input.focus();
            updateSendButton();
        }

        async function restoreGenerateContext(item) {
            if (currentServiceMode !== 'generate') {
                await selectServiceMode('generate');
            }
            if (!item?.sessionId) return;
            if (currentSessionId !== item.sessionId) {
                await selectConversation(item.sessionId);
            } else {
                currentSessionId = item.sessionId;
                setStoredSessionId(item.sessionId, 'generate');
            }
        }

        function appendTextActions(container) {
            if (!container || getMessageRole(container) !== 'assistant') return;
            const rawText = (container.dataset.rawText || "").trim();
            const imageUrls = getMessageImageUrls(container);
            const hasImage = imageUrls.length > 0;
            const wrapper = getMessageWrapper(container) || container;
            const stack = getMessageStack(container) || wrapper;

            clearMessageActions(container);
            if (!rawText && !hasImage) return;

            const actions = document.createElement('div');
            actions.className = 'msg-actions';

            if (rawText) {
                const copyBtn = document.createElement('button');
                copyBtn.type = 'button';
                copyBtn.className = 'msg-action-btn';
                copyBtn.setAttribute('data-tooltip', '복사');
                copyBtn.setAttribute('aria-label', '광고문구 복사');
                copyBtn.innerHTML = `
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
                        stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                        <rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect>
                        <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path>
                    </svg>
                `;
                copyBtn.addEventListener('click', () => {
                    const latestText = (container.dataset.rawText || "").trim();
                    if (!latestText) return;
                    copyToClipboard(latestText);
                });
                actions.appendChild(copyBtn);

                const reuseTextBtn = document.createElement('button');
                reuseTextBtn.type = 'button';
                reuseTextBtn.className = 'msg-action-btn';
                reuseTextBtn.setAttribute('data-tooltip', currentServiceMode === 'consult' ? '광고에 적용' : '다시 수정');
                reuseTextBtn.setAttribute('aria-label', currentServiceMode === 'consult' ? '상담 내용을 광고 생성에 적용' : '이 문구 다시 수정');
                reuseTextBtn.innerHTML = `
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
                        stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                        <path d="M3 12h18"></path>
                        <path d="M12 3l9 9-9 9"></path>
                    </svg>
                `;
                reuseTextBtn.addEventListener('click', () => {
                    const latestText = (container.dataset.rawText || "").trim();
                    if (!latestText) return;
                    if (currentServiceMode === 'consult') {
                        const summary = summarizeConsultText(latestText);
                        addRecentWorkEntry({
                            type: 'consult',
                            text: summary,
                            prefill: `${summary}\n\n이 상담 내용을 반영해서 광고 문구와 이미지를 만들어줘.`,
                            sessionId: currentSessionId,
                        });
                        switchServiceMode('generate', {
                            prefill: `${summary}\n\n이 상담 내용을 반영해서 광고 문구와 이미지를 만들어줘.`,
                        });
                        return;
                    }
                    prefillComposer(`${latestText}\n\n이 문구를 조금 더 다듬어줘.`);
                });
                actions.appendChild(reuseTextBtn);
            }

            if (hasImage) {
                const downloadBtn = document.createElement('button');
                downloadBtn.type = 'button';
                downloadBtn.className = 'msg-action-btn';
                downloadBtn.setAttribute('data-tooltip', '다운로드');
                downloadBtn.setAttribute('aria-label', '이미지 다운로드');
                downloadBtn.innerHTML = `
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
                        stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                        <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path>
                        <polyline points="7 10 12 15 17 10"></polyline>
                        <line x1="12" y1="15" x2="12" y2="3"></line>
                    </svg>
                `;
                downloadBtn.addEventListener('click', () => {
                    const urls = getMessageImageUrls(container);
                    if (!urls.length) return;
                    const downloadUrl = toFullImageUrl(urls[0]);
                    openDownloadModal('image', downloadUrl, null);
                });
                actions.appendChild(downloadBtn);

                const reuseImageBtn = document.createElement('button');
                reuseImageBtn.type = 'button';
                reuseImageBtn.className = 'msg-action-btn';
                reuseImageBtn.setAttribute('data-tooltip', '이 이미지 기반으로');
                reuseImageBtn.setAttribute('aria-label', '이 이미지를 바탕으로 다시 생성');
                reuseImageBtn.innerHTML = `
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
                        stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                        <path d="M21 3v6h-6"></path>
                        <path d="M3 21v-6h6"></path>
                        <path d="M21 9a9 9 0 0 0-15-6.7L3 5"></path>
                        <path d="M3 15a9 9 0 0 0 15 6.7L21 19"></path>
                    </svg>
                `;
                reuseImageBtn.addEventListener('click', async () => {
                    const urls = getMessageImageUrls(container);
                    if (!urls.length) return;
                    try {
                        const file = await urlToFile(toFullImageUrl(urls[0]), `generated_${Date.now()}.png`);
                        selectedImageFile = file;
                        renderPreviews();
                        showToast("최근 생성 이미지를 수정용 입력으로 불러왔습니다.", "success");
                        prefillComposer("이 이미지를 바탕으로 조금 더 돋보이게 수정해줘.");
                    } catch (error) {
                        console.error(error);
                        showToast("이미지를 다시 불러오지 못했습니다.", "error");
                    }
                });
                actions.appendChild(reuseImageBtn);
            }

            stack.appendChild(actions);
        }

        function appendMessageImages(container, imageUrls) {
            const entries = normalizeImageUrls(imageUrls);
            clearMessageImages(container);
            const fullUrls = [];
            entries.forEach((entry) => {
                const thumbUrl = entry.thumbUrl || entry.fullUrl;
                if (!thumbUrl) return;
                const fullUrl = toFullImageUrl(thumbUrl);
                const wrapper = document.createElement('div');
                wrapper.className = 'image-wrapper';

                const img = document.createElement('img');
                img.src = thumbUrl;
                img.alt = '첨부 이미지';
                img.loading = 'lazy';
                img.onclick = () => openImageModal(fullUrl);

                // 다운로드 버튼 추가
                const downloadBtn = document.createElement('button');
                downloadBtn.className = 'image-download-btn';
                downloadBtn.type = 'button';
                downloadBtn.title = '다운로드';
                downloadBtn.innerHTML = `
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path>
                        <polyline points="7 10 12 15 17 10"></polyline>
                        <line x1="12" y1="15" x2="12" y2="3"></line>
                    </svg>
                `;
                downloadBtn.onclick = (e) => {
                    e.stopPropagation();
                    openDownloadModal('image', fullUrl, null);
                };

                wrapper.appendChild(img);
                wrapper.appendChild(downloadBtn);
                container.appendChild(wrapper);
                fullUrls.push(thumbUrl);
            });
            setMessageImageUrls(container, fullUrls);
            syncMessageMediaLayout(container);
            return fullUrls;
        }

        function shouldShowImageGuide() {
            return !localStorage.getItem(IMAGE_GUIDE_STORAGE_KEY);
        }

        function dismissImageGuide(guide, { persist = false } = {}) {
            if (!guide) return;
            if (persist) localStorage.setItem(IMAGE_GUIDE_STORAGE_KEY, "1");
            guide.classList.add('hidden');
            setTimeout(() => guide.remove(), 150);
        }

        function showImageGuide(container) {
            if (!container || !shouldShowImageGuide()) return;
            if (container.querySelector('.image-guide')) return;
            const guide = document.createElement('div');
            guide.className = 'image-guide';

            const text = document.createElement('span');
            text.className = 'image-guide-text';
            text.textContent = '💡 이미지를 클릭하면 크게 볼 수 있어요!';

            const dismissBtn = document.createElement('button');
            dismissBtn.type = 'button';
            dismissBtn.className = 'image-guide-dismiss';
            dismissBtn.textContent = '×';
            dismissBtn.setAttribute('aria-label', '다시 보지 않기');
            dismissBtn.title = '다시 보지 않기';
            dismissBtn.addEventListener('click', () => dismissImageGuide(guide, { persist: true }));

            guide.appendChild(text);
            guide.appendChild(dismissBtn);
            container.appendChild(guide);
        }

        function createMessageElement(role, text, imageUrls, messageId) {
            const wrapper = document.createElement('div');
            wrapper.className = `msg-wrap ${role}`;

            const stack = document.createElement('div');
            stack.className = 'msg-stack';

            const div = document.createElement('div');
            div.className = `msg ${role}`;
            if (messageId) div.dataset.messageId = String(messageId);

            renderMessageInto(div, text);
            appendMessageImages(div, imageUrls);
            stack.appendChild(div);
            wrapper.appendChild(stack);
            appendTextActions(div);
            return wrapper;
        }

        function renderMessages(items, { prepend = false } = {}) {
            const content = document.getElementById('chatContent');
            if (!content) return;

            const fragment = document.createDocumentFragment();
            let lastGuideTarget = null;
            (items || []).forEach((m) => {
                const role = (m.role === "assistant") ? "assistant" : "user";
                const imageUrls = m.image ? [m.image] : [];

                const wrapper = createMessageElement(role, m.content, imageUrls, m.id);
                if (!prepend && role === 'assistant' && imageUrls.length) {
                    const msg = wrapper.querySelector('.msg');
                    lastGuideTarget = msg || lastGuideTarget;
                }
                fragment.appendChild(wrapper);
            });

            if (prepend) {
                content.insertBefore(fragment, content.firstChild);
            } else {
                content.appendChild(fragment);
            }

            if (!prepend && lastGuideTarget) {
                showImageGuide(lastGuideTarget);
            }
            updateTemplateVisibility();
        }

        async function loadInitialHistory() {
            if (!currentServiceMode) {
                clearChatBox();
                setChatLoading(false);
                resetHistoryState();
                updateModeSwitchUI();
                updateScrollButtonState();
                return;
            }
            const requestToken = ++historyLoadToken;
            const requestedMode = currentServiceMode;
            let requestedSessionId = getStoredSessionId(requestedMode);
            if (!requestedSessionId) {
                requestedSessionId = await ensureSessionForMode(requestedMode);
            }
            currentSessionId = requestedSessionId;
            setChatLoading(true);
            const data = await fetchHistoryPage(15, null, {
                mode: requestedMode,
                sessionId: requestedSessionId,
            });
            const items = Array.isArray(data.items) ? data.items : [];

            if (
                requestToken !== historyLoadToken ||
                requestedMode !== currentServiceMode ||
                requestedSessionId !== currentSessionId
            ) {
                return;
            }

            clearChatBox();
            setChatLoading(false);
            if (items.length === 0) {
                ensureModeGreeting(true);
                resetHistoryState();
                updateScrollButtonState();
                return;
            }

            renderMessages(items);
            oldestMessageId = items[0].id ?? null;
            nextCursor = data.next_cursor ?? null;

            const box = document.getElementById('chatBox');
            if (box) box.scrollTop = box.scrollHeight;
            updateScrollButtonState();
        }

        async function loadOlderHistory() {
            if (isLoadingHistory || !nextCursor || !oldestMessageId) return;
            isLoadingHistory = true;

            const box = document.getElementById('chatBox');
            const prevHeight = box ? box.scrollHeight : 0;

            const data = await fetchHistoryPage(10, oldestMessageId, {
                mode: currentServiceMode,
                sessionId: currentSessionId,
            });
            const items = Array.isArray(data.items) ? data.items : [];

            if (items.length > 0) {
                renderMessages(items, { prepend: true });
                oldestMessageId = items[0].id ?? oldestMessageId;
                nextCursor = data.next_cursor ?? null;

                if (box) {
                    const newHeight = box.scrollHeight;
                    box.scrollTop = newHeight - prevHeight;
                }
            } else {
                nextCursor = null;
            }

            isLoadingHistory = false;
            updateScrollButtonState();
        }


    async function initAuth() {
        const hasCachedUser = applyCachedAuthUI();
        setAuthChecking(true, hasCachedUser);
        if (!hasCachedUser) {
          setChatLoading(false);
          clearChatBox();
          resetHistoryState();
          updateModeSwitchUI();
          if (isGuestMode() && currentServiceMode && getStoredSessionId(currentServiceMode)) {
              await loadInitialHistory();
          } else if (currentServiceMode) {
              ensureModeGreeting(true);
          }
          showLoggedOutUI();
          setAuthChecking(false);
          return;
        }
        try {
          const res = await fetch(`${API_BASE}/auth/me`, {
              method: "GET",
              headers: {
              "Content-Type": "application/json",
                    },
                    credentials: "include",
                });

                if (!res.ok) {
                    setChatLoading(false);
                    clearChatBox();
                    resetHistoryState();
                    updateModeSwitchUI();
                    if (currentServiceMode) ensureModeGreeting(true);
                    showLoggedOutUI();
                    return;
                }

                const data = await safeJson(res);
                if (data.is_admin) {
                    window.location.href = "/admin";
                    return;
                }

                // 사용자 정보 저장
                currentUser = data;

                onLoginSuccess(data.name);
                if (currentServiceMode && getStoredSessionId(currentServiceMode)) {
                    await loadInitialHistory();
                } else {
                    updateModeSwitchUI();
                }

            } catch (e) {
                console.error(e);
                showLoggedOutUI();
            } finally {
                setAuthChecking(false);
            }
        }

        // 뒤로 가기 이벤트 처리
        window.addEventListener('popstate', (event) => {
            console.log("🔙 뒤로 가기 감지", event.state);

            // 로그인된 사용자는 뒤로 가기 무시
            if (isLoggedIn) {
                return;
            }

            // 온보딩 화면으로 복귀
            showOnboarding();
        });

        // 페이지 로드되면 자동 복구
        window.addEventListener("DOMContentLoaded", () => {
            // 초기 히스토리 상태 설정 (온보딩 화면)
            window.history.replaceState({ page: 'onboarding' }, '', '');
            sanitizeModeSessionStorage();

            // 저장된 모드 복원
            const savedMode = sessionStorage.getItem(SERVICE_MODE_KEY);
            if (savedMode && SERVICE_MODE_CONFIG[savedMode]) {
                console.log('[Init] 저장된 모드 복원:', savedMode);
                toggleUIForMode(savedMode);
            }

            updateModeSwitchUI();

            // 온보딩 상태 체크 (true = 온보딩 건너뜀, false = 온보딩 표시)
            const onboardingSkipped = checkOnboardingState();

            // 온보딩을 건너뛴 경우에만 로그인 복구 실행
            if (onboardingSkipped) {
                initAuth();
            }

            updateScrollButtonOffset();
            window.addEventListener('resize', updateScrollButtonOffset);
            renderRecentWork();
            loadGalleryData();

            // 사이드바 오버레이 클릭 시 사이드바 닫기
            const sidebarOverlay = document.getElementById('sidebarOverlay');
            if (sidebarOverlay) {
                sidebarOverlay.addEventListener('click', closeMobileSidebar);
            }

            const box = document.getElementById('chatBox');
            if (box) {
                box.addEventListener('scroll', handleChatScroll);
                updateScrollButtonState();
            }
            bindAuthFieldValidationReset();
            const renameInput = document.getElementById('renameConversationInput');
            if (renameInput) {
                renameInput.addEventListener('keydown', (event) => {
                    if (event.key === 'Enter') {
                        event.preventDefault();
                        confirmRenameConversation();
                    }
                });
            }

            // 카드 워크플로우 이벤트 리스너
            const dropzone = document.getElementById('cardWorkflowDropzone');
            if (dropzone) {
                dropzone.addEventListener('click', () => {
                    document.getElementById('cardWorkflowImageUpload')?.click();
                });

                // 드래그 앤 드롭 이벤트
                dropzone.addEventListener('dragover', (e) => {
                    e.preventDefault();
                    e.stopPropagation();
                    dropzone.style.borderColor = '#4F46E5';
                    dropzone.style.background = '#faf5ff';
                });

                dropzone.addEventListener('dragleave', (e) => {
                    e.preventDefault();
                    e.stopPropagation();
                    dropzone.style.borderColor = '';
                    dropzone.style.background = '';
                });

                dropzone.addEventListener('drop', (e) => {
                    e.preventDefault();
                    e.stopPropagation();
                    dropzone.style.borderColor = '';
                    dropzone.style.background = '';

                    const files = e.dataTransfer?.files;
                    if (files && files.length > 0) {
                        const file = files[0];
                        if (file.type.startsWith('image/')) {
                            // 파일 input에 설정
                            const dataTransfer = new DataTransfer();
                            dataTransfer.items.add(file);
                            const fileInput = document.getElementById('cardWorkflowImageUpload');
                            if (fileInput) {
                                fileInput.files = dataTransfer.files;
                                // 수동으로 change 이벤트 트리거
                                handleCardWorkflowImageUpload({ target: { files: [file] } });
                            }
                        } else {
                            showToast('이미지 파일만 업로드 가능합니다.', 'error');
                        }
                    }
                });
            }

            const cardWorkflowTextarea = document.getElementById('cardWorkflowTextarea');
            if (cardWorkflowTextarea) {
                cardWorkflowTextarea.addEventListener('input', updateCardWorkflowGenerateButton);
            }

            // 피드백 입력 이벤트 리스너
            const feedbackInput = document.getElementById('cardWorkflowFeedbackInput');
            const feedbackBtn = document.getElementById('cardWorkflowFeedbackBtn');
            if (feedbackInput && feedbackBtn) {
                feedbackInput.addEventListener('input', () => {
                    feedbackBtn.disabled = !feedbackInput.value.trim();
                });

                // Enter 키 전송 (Shift+Enter는 줄바꿈)
                feedbackInput.addEventListener('keydown', (e) => {
                    if (e.key === 'Enter' && !e.shiftKey) {
                        e.preventDefault();
                        if (feedbackInput.value.trim()) {
                            sendCardWorkflowFeedback();
                        }
                    }
                });
            }

            // 최소화된 입력 섹션 클릭 시 펼치기
            const inputSection = document.getElementById('cardWorkflowInputSection');
            if (inputSection) {
                inputSection.addEventListener('click', (e) => {
                    // 최소화 상태일 때만
                    if (inputSection.classList.contains('minimized')) {
                        // 최소화 버튼 클릭은 toggleCardWorkflowInputSection이 처리
                        if (!e.target.closest('.card-workflow-minimize-btn')) {
                            toggleCardWorkflowInputSection();
                        }
                    }
                });
            }
        });

        // ====== 모달 제어 ======
        function openModal() {
            if (isSignup) toggleAuth();
            document.getElementById('auth-modal').classList.remove('hidden');
        }

        function clearAuthFieldErrors() {
            document.querySelectorAll('.auth-input-error').forEach((element) => {
                element.classList.remove('auth-input-error');
            });
            document.querySelectorAll('.auth-group-error').forEach((element) => {
                element.classList.remove('auth-group-error');
            });
            document.querySelectorAll('#auth-modal .auth-error-message').forEach((element) => {
                element.remove();
            });
        }

        function setAuthFieldError(targetId, message) {
            const field = document.getElementById(targetId);
            if (!field) return;

            field.classList.add('auth-input-error');
            const error = document.createElement('div');
            error.className = 'auth-error-message';
            error.textContent = message;
            field.insertAdjacentElement('afterend', error);
            field.focus();
            field.scrollIntoView({ block: 'center', behavior: 'smooth' });
        }

        function bindAuthFieldValidationReset() {
            const fieldIds = ['loginId', 'password', 'nickname', 'passwordConfirm', 'region', 'storeName', 'phone'];
            fieldIds.forEach((fieldId) => {
                const field = document.getElementById(fieldId);
                if (!field) return;
                field.addEventListener('input', () => {
                    field.classList.remove('auth-input-error');
                    const next = field.nextElementSibling;
                    if (next && next.classList.contains('auth-error-message')) {
                        next.remove();
                    }
                });
            });
        }

        function resetAuthForm() {
            clearAuthFieldErrors();
            document.getElementById('loginId').value = '';
            document.getElementById('password').value = '';
            document.getElementById('nickname').value = '';
            document.getElementById('passwordConfirm').value = '';
            document.getElementById('region').value = '';
            document.getElementById('storeName').value = '';
            document.getElementById('phone').value = '';
            const cafeRadio = document.querySelector('input[name="industry"][value="cafe"]');
            if (cafeRadio) cafeRadio.checked = true;
        }

        function closeModal() {
            document.getElementById('auth-modal').classList.add('hidden');
            if (isSignup) toggleAuth();
            resetAuthForm();

            if (authModalReturnToOnboarding && !isLoggedIn) {
                authModalReturnToOnboarding = false;
                showOnboarding();
                return;
            }

            authModalReturnToOnboarding = false;
        }

        function openSignupSuccessModal() {
            const modal = document.getElementById('signup-success-modal');
            if (modal) modal.classList.remove('hidden');
        }

        function closeSignupSuccessModal() {
            const modal = document.getElementById('signup-success-modal');
            if (modal) modal.classList.add('hidden');
        }

        function toggleAuth() {
            isSignup = !isSignup;
            document.getElementById('auth-title').innerText = isSignup ? "회원가입" : "로그인";
            document.getElementById('main-btn').innerText = isSignup ? "가입하기" : "로그인";
            document.getElementById('signup-fields-top').classList.toggle('hidden');
            document.getElementById('signup-fields-bottom').classList.toggle('hidden');
            document.getElementById('toggle-question').innerText = isSignup ? "이미 계정이 있으신가요?" : "계정이 없으신가요?";
            document.getElementById('toggle-link').innerText = isSignup ? "로그인하기" : "회원가입하기";
        }

        async function handleAuth() {
            clearAuthFieldErrors();
            const loginId = document.getElementById('loginId').value.trim();
            const loginPw = document.getElementById('password').value;

            if (isSignup) {
                const passwordConfirm = document.getElementById('passwordConfirm').value;
                const name = document.getElementById('nickname').value.trim();
                const industry = document.querySelector('input[name="industry"]:checked')?.value || 'cafe';
                const region = document.getElementById('region').value.trim();
                const storeName = document.getElementById('storeName').value.trim() || null;
                const phone = document.getElementById('phone').value.trim() || null;
                const passwordPattern = /^(?=.*[A-Za-z])(?=.*\d).{8,30}$/;

                // 클라이언트 유효성 검사
                if (!loginId || loginId.length < 3) {
                    setAuthFieldError('loginId', !loginId ? "이 칸을 입력해주세요." : "아이디는 3자 이상이어야 합니다.");
                    return;
                }
                if (!passwordPattern.test(loginPw)) {
                    setAuthFieldError('password', !loginPw ? "이 칸을 입력해주세요." : "비밀번호는 영어, 숫자를 섞어서 8자 이상 입력해주세요.");
                    return;
                }
                if (!passwordConfirm) {
                    setAuthFieldError('passwordConfirm', "이 칸을 입력해주세요.");
                    return;
                }
                if (loginPw !== passwordConfirm) {
                    setAuthFieldError('passwordConfirm', "비밀번호가 일치하지 않습니다.");
                    return;
                }
                if (!name) {
                    setAuthFieldError('nickname', "이 칸을 입력해주세요.");
                    return;
                }
                if (!region) {
                    setAuthFieldError('region', "이 칸을 입력해주세요.");
                    return;
                }

                const res = await fetch(`${API_BASE}/auth/signup`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    credentials: "include",
                    body: JSON.stringify({
                        login_id: loginId,
                        login_pw: loginPw,
                        login_pw_confirm: passwordConfirm,
                        name: name,
                        industry: industry,
                        region: region,
                        store_name: storeName,
                        phone: phone
                    })
                });
                const data = await safeJson(res);
                if (res.ok) {
                    toggleAuth();
                    document.getElementById('password').value = '';
                    document.getElementById('passwordConfirm').value = '';
                    openSignupSuccessModal();
                } else {
                    showToast(data.detail ?? "회원가입 실패", "error");
                }
                return;
            }

            // 로그인
            const loginForm = new URLSearchParams();
            if (!loginId) {
                setAuthFieldError('loginId', "이 칸을 입력해주세요.");
                return;
            }
            if (!loginPw) {
                setAuthFieldError('password', "이 칸을 입력해주세요.");
                return;
            }
            loginForm.set("username", loginId);
            loginForm.set("password", loginPw);
            const res = await fetch(`${API_BASE}/auth/login`, {
                method: "POST",
                headers: { "Content-Type": "application/x-www-form-urlencoded" },
                credentials: "include",
                body: loginForm.toString(),
            });

            const data = await safeJson(res);
            if (!res.ok) {
                showToast(data.detail ?? "로그인 실패", "error");
                return;
            }

            resetCurrentChatEntry();

            let displayName = "사용자";
            let isAdmin = false;
            const meRes = await fetch(`${API_BASE}/auth/me`, {
                method: "GET",
                headers: {
                    "Content-Type": "application/json",
                },
                credentials: "include",
            });
            if (meRes.ok) {
                const me = await safeJson(meRes);
                displayName = me.name ?? displayName;
                isAdmin = Boolean(me.is_admin);

                // 사용자 정보 저장
                currentUser = me;
            }
            if (isAdmin) {
                localStorage.setItem("display_name", displayName);
                window.location.href = "/admin";
                return;
            }

            onLoginSuccess(displayName);
            updateModeSwitchUI();

            // 로그인 성공 시 온보딩 완료 처리
            localStorage.setItem(ONBOARDING_DONE_KEY, "true");

            closeModal();
        }

        function onLoginSuccess(name) {
            isLoggedIn = true;
            localStorage.setItem("display_name", name);
            document.getElementById('loginTabBtn').classList.add('hidden');
            document.getElementById('myPageBtn').classList.remove('hidden');
            document.getElementById('profileEditBtn').classList.remove('hidden');
            document.getElementById('logoutBtn').classList.remove('hidden');
            document.getElementById('userInfo').innerText = `${name}님 환영합니다!`;
            document.getElementById('userInfo').classList.remove('hidden');

            // body에 logged-in 클래스 추가 (사이드바 표시용)
            document.body.classList.add('logged-in');

            // 사이드바 프로필 정보 로드
            loadUserProfile();
            loadConversationHistory();
        }

        function showLoggedOutUI() {
            isLoggedIn = false;
            currentUser = null;
            localStorage.removeItem("display_name");
            closeMyPageModal();
            document.getElementById('myPageBtn').classList.add('hidden');
            document.getElementById('profileEditBtn').classList.add('hidden');
            document.getElementById('logoutBtn').classList.add('hidden');
            document.getElementById('loginTabBtn').classList.remove('hidden');
            document.getElementById('userInfo').classList.add('hidden');

            // body에서 logged-in 클래스 제거 (사이드바 숨김용)
            document.body.classList.remove('logged-in');
            loadUserProfile();
        }

        function setAuthChecking(isChecking, hasCachedUser) {
            const userInfo = document.getElementById('userInfo');
            if (isChecking) {
                if (!hasCachedUser) {
                    userInfo.innerText = "로그인 확인 중...";
                    userInfo.classList.remove('hidden');
                    document.getElementById('loginTabBtn').classList.add('hidden');
                    document.getElementById('myPageBtn').classList.add('hidden');
                    document.getElementById('profileEditBtn').classList.add('hidden');
                    document.getElementById('logoutBtn').classList.add('hidden');
                }
            } else if (!isLoggedIn) {
                userInfo.classList.add('hidden');
                document.getElementById('loginTabBtn').classList.remove('hidden');
                document.getElementById('myPageBtn').classList.add('hidden');
            }
        }

        function applyCachedAuthUI() {
            const cachedName = localStorage.getItem("display_name");
            if (!cachedName) return false;

            document.getElementById('loginTabBtn').classList.add('hidden');
            document.getElementById('myPageBtn').classList.remove('hidden');
            document.getElementById('profileEditBtn').classList.remove('hidden');
            document.getElementById('logoutBtn').classList.remove('hidden');
            document.getElementById('userInfo').innerText = `${cachedName}님 환영합니다!`;
            document.getElementById('userInfo').classList.remove('hidden');
            return true;
        }

        async function handleLogout() {
            try {
                await fetch(`${API_BASE}/auth/logout`, {
                    method: "POST",
                    credentials: "include",
                });
            } catch (e) {
                console.error(e);
            }
            clearStoredSessionIds();
            localStorage.removeItem("display_name");
            localStorage.removeItem(ONBOARDING_DONE_KEY);
            sessionStorage.removeItem(SERVICE_MODE_KEY);
            currentSessionId = null;
            currentServiceMode = null;
            showLoggedOutUI();
            location.reload();
        }

        // ====== 회원정보 수정 모달 ======
        async function openProfileEditModal() {
            try {
                const res = await fetch(`${API_BASE}/auth/me`, {
                    method: "GET",
                    headers: {
                        "Content-Type": "application/json",
                    },
                    credentials: "include",
                });

                if (!res.ok) {
                    showToast("로그인이 필요합니다.", "info");
                    return;
                }

                const data = await safeJson(res);

                // 기본 정보
                document.getElementById('editName').value = data.name || '';

                // 사업장 정보
                document.getElementById('editIndustry').value = data.industry || '';
                document.getElementById('editRegion').value = data.region || '';
                document.getElementById('editStoreName').value = data.store_name || '';
                document.getElementById('editPhone').value = data.phone || '';

                // 비밀번호 초기화
                document.getElementById('editCurrentPassword').value = '';
                document.getElementById('editNewPassword').value = '';

                document.getElementById('profile-edit-modal').classList.remove('hidden');
            } catch (e) {
                console.error(e);
                showToast("오류가 발생했습니다.", "error");
            }
        }

        function closeProfileEditModal() {
            document.getElementById('profile-edit-modal').classList.add('hidden');
            document.getElementById('editName').value = '';
            document.getElementById('editIndustry').value = '';
            document.getElementById('editRegion').value = '';
            document.getElementById('editStoreName').value = '';
            document.getElementById('editPhone').value = '';
            document.getElementById('editCurrentPassword').value = '';
            document.getElementById('editNewPassword').value = '';
        }

        async function handleProfileUpdate() {
            const name = document.getElementById('editName').value;
            const industry = document.getElementById('editIndustry').value;
            const region = document.getElementById('editRegion').value;
            const storeName = document.getElementById('editStoreName').value;
            const phone = document.getElementById('editPhone').value;
            const currentPassword = document.getElementById('editCurrentPassword').value;
            const newPassword = document.getElementById('editNewPassword').value;

            // 현재 비밀번호는 필수
            if (!currentPassword.trim()) {
                showToast("현재 비밀번호를 입력해주세요.", "warning");
                return;
            }

            const body = {
                current_password: currentPassword.trim()
            };

            // 기본 정보
            if (name.trim()) body.name = name.trim();

            // 사업장 정보 (선택)
            if (industry) body.industry = industry;
            if (region.trim()) body.region = region.trim();
            if (storeName.trim()) body.store_name = storeName.trim();
            if (phone.trim()) body.phone = phone.trim();

            // 비밀번호 변경 (선택)
            if (newPassword.trim()) body.new_password = newPassword.trim();

            try {
                const res = await fetch(`${API_BASE}/auth/user`, {
                    method: "PUT",
                    headers: {
                        "Content-Type": "application/json",
                    },
                    credentials: "include",
                    body: JSON.stringify(body),
                });

                const data = await safeJson(res);

                if (!res.ok) {
                    showToast(data.detail || "수정에 실패했습니다.", "error");
                    return;
                }

                showToast("회원정보가 수정되었습니다.", "success");

                // 이름이 변경되었으면 헤더 업데이트
                if (body.name) {
                    document.getElementById('userInfo').innerText = `${body.name}님 환영합니다!`;
                    localStorage.setItem("display_name", body.name);
                }

                // 사이드바 프로필 정보도 업데이트
                if (currentUser) {
                    if (body.name) currentUser.name = body.name;
                    if (body.industry) currentUser.industry = body.industry;
                    if (body.region) currentUser.region = body.region;
                    if (body.store_name) currentUser.store_name = body.store_name;
                    if (body.phone) currentUser.phone = body.phone;
                    loadUserProfile();
                    renderMyPageSummary();
                }

                closeProfileEditModal();
            } catch (e) {
                console.error(e);
                showToast("오류가 발생했습니다.", "error");
            }
        }

        // ====== 이미지 업로드 (단일 파일) ======
        async function handleImageUpload(event) {
            const files = Array.from(event.target.files || []);
            if (!files.length) return;

            // 첫 번째 파일만 선택 (기존 파일 교체)
            const file = files[0];

            // 이미지 최적화 적용
            const optimizedFile = await optimizeImage(file);
            selectedImageFile = optimizedFile;
            renderPreviews();
            showImagePreview(optimizedFile);
            updateSendButton();

            event.target.value = '';
        }

        function renderPreviews() {
            const strip = document.getElementById('previewStrip');
            strip.innerHTML = '';

            if (!selectedImageFile) {
                strip.classList.add('hidden');
                setImageUploadEnabled(true);
                updateScrollButtonOffset();
                return;
            }

            strip.classList.remove('hidden');
            setImageUploadEnabled(false);

            const item = document.createElement('div');
            item.className = 'preview-item';

            const img = document.createElement('img');
            img.alt = selectedImageFile.name;

            const reader = new FileReader();
            reader.onload = () => { img.src = reader.result; };
            reader.readAsDataURL(selectedImageFile);

            const removeBtn = document.createElement('div');
            removeBtn.className = 'preview-remove';
            removeBtn.innerText = '×';
            removeBtn.onclick = () => removePreview();

            item.appendChild(img);
            item.appendChild(removeBtn);
            strip.appendChild(item);
            updateScrollButtonOffset();
        }

        function addRecentWorkEntry(entry) {
            const items = getRecentWork();
            const nextItems = [{ ...entry, id: `${Date.now()}_${Math.random().toString(16).slice(2)}` }, ...items].slice(0, 6);
            saveRecentWork(nextItems);
            isRecentWorkDismissed = false;
            // 자동으로 펼쳐지지 않도록 아래 두 줄 제거
            // setRecentWorkCollapsed(false);
            // queueRecentWorkAutoCollapse();
            renderRecentWork();
            // 최근 작업 아이콘에 뱃지 표시
            updateRecentWorkBadge();
        }

        function queueRecentWorkAutoCollapse() {
            if (recentWorkCollapseTimer) {
                clearTimeout(recentWorkCollapseTimer);
            }
            recentWorkCollapseTimer = setTimeout(() => {
                setRecentWorkCollapsed(true);
            }, 3000);
        }

        function setRecentWorkCollapsed(collapsed) {
            isRecentWorkCollapsed = collapsed;
            const panel = document.getElementById('recentWorkPanel');
            const toggle = panel?.querySelector('.workspace-panel-toggle');
            panel?.classList.toggle('minimized', collapsed);
            if (toggle) {
                toggle.textContent = collapsed ? '펼치기' : '접기';
            }
            updateScrollButtonOffset();
        }

        function toggleRecentWorkPanel() {
            const panel = document.getElementById('recentWorkPanel');
            const isCurrentlyHidden = panel?.classList.contains('hidden');

            if (isCurrentlyHidden) {
                // 패널 보이기
                panel?.classList.remove('hidden');
                isRecentWorkDismissed = false;
                setRecentWorkCollapsed(false);
                updateRecentWorkBadge();
            } else {
                // 패널 숨기기
                panel?.classList.add('hidden');
                isRecentWorkDismissed = true;
            }
        }

        function dismissRecentWorkPanel() {
            isRecentWorkDismissed = true;
            setRecentWorkCollapsed(true);
            const panel = document.getElementById('recentWorkPanel');
            panel?.classList.add('hidden');
            updateScrollButtonOffset();
        }

        function renderRecentWork() {
            const panel = document.getElementById('recentWorkPanel');
            const content = document.getElementById('recentWorkContent');
            if (!panel || !content) return;

            const items = getRecentWork();
            // 항상 숨김 상태로 유지 (플로팅 버튼 클릭 시에만 표시)
            panel.classList.add('hidden');
            panel.classList.toggle('minimized', isRecentWorkCollapsed);
            content.innerHTML = '';

            items.forEach((item) => {
                const card = document.createElement('div');
                card.className = 'workspace-card';

                const title = item.type === 'image' ? '최근 생성 이미지' : item.type === 'consult' ? '상담 요약' : '최근 생성 문구';
                const thumb = item.imageUrl
                    ? `<img class="workspace-card-thumb" src="${item.imageUrl}" alt="최근 작업 썸네일">`
                    : '';

                const cardContent = document.createElement('div');
                cardContent.className = 'workspace-card-content';
                cardContent.style.cursor = 'pointer';
                cardContent.innerHTML = `
                    ${thumb}
                    <div class="workspace-card-copy">
                        <div class="workspace-card-title">${title}</div>
                        <div class="workspace-card-text">${escapeHtml((item.text || '').slice(0, 120) || '최근 결과를 다시 활용할 수 있습니다.')}</div>
                    </div>
                `;

                // 카드 클릭 시 확대
                cardContent.addEventListener('click', () => {
                    openRecentWorkDetail(item);
                });

                card.appendChild(cardContent);

                const actions = document.createElement('div');
                actions.className = 'workspace-card-actions';

                const reuseBtn = document.createElement('button');
                reuseBtn.type = 'button';
                reuseBtn.className = 'workspace-card-btn primary';
                reuseBtn.textContent = item.type === 'consult' ? '광고 생성에 적용' : '다시 활용';
                reuseBtn.addEventListener('click', async (e) => {
                    e.stopPropagation();
                    if (item.type === 'consult') {
                        switchServiceMode('generate', { prefill: `${item.text}\n\n이 상담 내용을 반영해서 광고 문구와 이미지를 만들어줘.` });
                        return;
                    }
                    dismissRecentWorkPanel();
                    try {
                        await restoreGenerateContext(item);
                    } catch (error) {
                        console.error(error);
                    }
                    prefillComposer(item.prefill || item.text || '');
                });
                actions.appendChild(reuseBtn);

                if (item.sessionId) {
                    const moveBtn = document.createElement('button');
                    moveBtn.type = 'button';
                    moveBtn.className = 'workspace-card-btn';
                    moveBtn.textContent = '대화로 돌아가기';
                    moveBtn.addEventListener('click', async (e) => {
                        e.stopPropagation();
                        dismissRecentWorkPanel();
                        await selectConversation(item.sessionId);
                    });
                    actions.appendChild(moveBtn);
                }

                card.appendChild(actions);
                content.appendChild(card);
            });
            updateScrollButtonOffset();
            updateRecentWorkBadge();
        }

        function updateRecentWorkBadge() {
            const items = getRecentWork();
            const badge = document.getElementById('recentWorkBadge');
            const button = document.getElementById('recentWorkFloatingBtn');

            if (!badge || !button) return;

            const panel = document.getElementById('recentWorkPanel');
            const isPanelVisible = panel && !panel.classList.contains('hidden');

            // 항목이 있으면 버튼 표시, 없으면 숨김
            if (items.length > 0) {
                button.classList.remove('hidden');
                if (!isPanelVisible) {
                    badge.textContent = items.length;
                    badge.classList.remove('hidden');
                } else {
                    badge.classList.add('hidden');
                }
            } else {
                button.classList.add('hidden');
            }
        }

        function openRecentWorkDetail(item) {
            const modal = document.getElementById('gallery-detail-modal');
            const media = document.getElementById('galleryDetailMedia');
            const typeEl = document.getElementById('galleryDetailType');
            const text = document.getElementById('galleryDetailText');
            if (!modal || !media || !typeEl || !text) return;

            currentGalleryDetailItem = {
                ...item,
                id: item.id,
                imageUrl: item.imageUrl,
                text: item.text,
                type: item.type,
                sessionId: item.sessionId
            };

            const title = item.type === 'image' ? '이미지 생성물' : item.type === 'consult' ? '상담 요약' : '텍스트 생성물';

            media.innerHTML = item.imageUrl
                ? `<img src="${item.imageUrl}" alt="최근 작업 상세 이미지" onclick="openImageModal('${item.imageUrl}')">`
                : `<div class="gallery-detail-placeholder">텍스트 생성물</div>`;
            typeEl.textContent = title;
            text.textContent = item.text || '저장된 문구가 없습니다.';
            modal.classList.remove('hidden');
        }

        function clearRecentWork() {
            saveRecentWork([]);
            isRecentWorkDismissed = false;
            if (recentWorkCollapseTimer) {
                clearTimeout(recentWorkCollapseTimer);
                recentWorkCollapseTimer = null;
            }
            renderRecentWork();
            updateRecentWorkBadge();
        }

        // ====== 카드 워크플로우 관련 함수 ======
        function toggleUIForMode(mode) {
            const chatBox = document.getElementById('chatBox');
            const cardWorkflowContainer = document.getElementById('cardWorkflowContainer');
            const cardWorkflowInput = document.getElementById('cardWorkflowInput');
            const normalInput = document.getElementById('userMsg')?.closest('.input-row');
            const quickTemplates = document.getElementById('quickTemplates');

            if (mode === 'generate') {
                // 광고 만들기 모드: 카드 워크플로우 표시
                chatBox?.classList.add('hidden');
                cardWorkflowContainer?.classList.remove('hidden');
                cardWorkflowContainer?.classList.add('mode-fade-in');
                cardWorkflowInput?.classList.remove('hidden');
                normalInput?.classList.add('hidden');
                quickTemplates?.classList.add('hidden');
                setTimeout(() => cardWorkflowContainer?.classList.remove('mode-fade-in'), 300);
            } else {
                // 같이 고민하기 모드: 채팅 표시
                chatBox?.classList.remove('hidden');
                chatBox?.classList.add('mode-fade-in');
                cardWorkflowContainer?.classList.add('hidden');
                cardWorkflowInput?.classList.add('hidden');
                normalInput?.classList.remove('hidden');
                quickTemplates?.classList.remove('hidden');
                setTimeout(() => chatBox?.classList.remove('mode-fade-in'), 300);
            }
        }

        function handleCardWorkflowImageUpload(event) {
            const file = event.target.files?.[0];
            if (!file) return;

            if (!file.type.startsWith('image/')) {
                showToast('이미지 파일만 업로드 가능합니다.', 'error');
                return;
            }

            if (file.size > 10 * 1024 * 1024) {
                showToast('파일 크기는 10MB 이하여야 합니다.', 'error');
                return;
            }

            cardWorkflowImageFile = file;

            const reader = new FileReader();
            reader.onload = (e) => {
                const thumbnails = document.getElementById('cardWorkflowImageThumbnails');
                const img = document.getElementById('cardWorkflowPreviewImg');

                if (img && thumbnails) {
                    img.src = e.target.result;
                    thumbnails.classList.remove('hidden');
                }
                updateCardWorkflowGenerateButton();
            };
            reader.readAsDataURL(file);
        }

        function removeCardWorkflowImage() {
            cardWorkflowImageFile = null;
            const thumbnails = document.getElementById('cardWorkflowImageThumbnails');
            const img = document.getElementById('cardWorkflowPreviewImg');
            const fileInput = document.getElementById('cardWorkflowImageUpload');

            if (img) img.src = '';
            thumbnails?.classList.add('hidden');
            if (fileInput) fileInput.value = '';
            updateCardWorkflowGenerateButton();
        }

        function clearCardWorkflowInput() {
            removeCardWorkflowImage();
            const textarea = document.getElementById('cardWorkflowTextarea');
            if (textarea) textarea.value = '';
            updateCardWorkflowGenerateButton();
        }

        function expandCardWorkflowInput() {
            const inputCard = document.getElementById('cardWorkflowInput');
            if (inputCard) {
                inputCard.classList.remove('minimized');
            }
        }

        // minimized 상태의 입력 카드를 클릭하면 펼치기
        document.addEventListener('click', (e) => {
            const inputCard = document.getElementById('cardWorkflowInput');
            if (inputCard && inputCard.classList.contains('minimized') && inputCard.contains(e.target)) {
                expandCardWorkflowInput();
            }
        });

        // 대화/갤러리 카드 이벤트 위임 (F2: onclick 인라인 보간 대체)
        document.addEventListener('click', (e) => {
            const target = e.target.closest('[data-action]');
            if (!target) return;

            const action = target.dataset.action;

            switch (action) {
                case 'select-conversation': {
                    const convId = target.dataset.convId;
                    if (target.dataset.closeModal === 'true') {
                        closeSidebarPanelModal();
                    }
                    selectConversation(convId);
                    break;
                }
                case 'rename-conversation':
                    e.stopPropagation();
                    openRenameConversationModal(target.dataset.convId);
                    break;
                case 'toggle-favorite':
                    e.stopPropagation();
                    toggleFavorite(target.dataset.convId);
                    break;
                case 'delete-conversation':
                    e.stopPropagation();
                    deleteConversation(target.dataset.convId);
                    break;
                case 'open-gallery':
                    openGalleryDetailModal(target.dataset.itemId);
                    break;
                case 'toggle-gallery-pin':
                    e.stopPropagation();
                    toggleGalleryPin(target.dataset.itemId);
                    break;
                case 'delete-gallery-item':
                    e.stopPropagation();
                    deleteGalleryItem(target.dataset.itemId);
                    break;
                case 'download-gallery-item':
                    e.stopPropagation();
                    downloadGalleryItemDirect(target.dataset.itemId);
                    break;
            }
        });

        function updateCardWorkflowGenerateButton() {
            const btn = document.getElementById('cardWorkflowGenerateBtn');
            const textarea = document.getElementById('cardWorkflowTextarea');
            if (!btn) return;

            const hasImage = cardWorkflowImageFile !== null;
            const hasText = textarea && textarea.value.trim().length > 0;

            btn.disabled = !hasImage && !hasText;
        }

        function handleCardWorkflowKeyDown(event) {
            if (event.key !== 'Enter') return;
            if (event.isComposing) return;
            if (event.shiftKey) return;

            const btn = document.getElementById('cardWorkflowGenerateBtn');
            if (btn && !btn.disabled) {
                event.preventDefault();
                generateFromCardWorkflow();
            }
        }

        function handleWorkModeChange() {
            const workMode = document.querySelector('input[name="workMode"]:checked')?.value;
            const backgroundSection = document.getElementById('backgroundSection');
            const textOverlaySection = document.getElementById('textOverlaySection');

            if (workMode === 'enhance') {
                // 이미지 보정 모드: 배경/텍스트 옵션 숨기기
                backgroundSection?.classList.add('hidden');
                textOverlaySection?.classList.add('hidden');
            } else {
                // 광고 생성 모드: 모든 옵션 표시
                backgroundSection?.classList.remove('hidden');
                textOverlaySection?.classList.remove('hidden');
            }
        }

        async function generateFromCardWorkflow() {
            const textarea = document.getElementById('cardWorkflowTextarea');
            const message = textarea?.value.trim() || '';
            const hasImage = cardWorkflowImageFile !== null;

            if (!hasImage && !message) {
                showToast('이미지 또는 텍스트를 입력해주세요.', 'error');
                return;
            }

            isSending = true;
            const btn = document.getElementById('cardWorkflowGenerateBtn');
            if (btn) btn.disabled = true;

            // 입력 섹션 최소화
            const inputSection = document.getElementById('cardWorkflowInputSection');
            if (inputSection && !inputSection.classList.contains('minimized')) {
                inputSection.classList.add('minimized');
            }

            // 로딩 애니메이션 표시
            showGenerationLoadingOverlay('generate');

            // 결과 영역 준비
            const resultDisplay = document.getElementById('cardWorkflowResultDisplay');
            if (resultDisplay) {
                const emptyMsg = resultDisplay.querySelector('.card-workflow-empty');
                if (emptyMsg) emptyMsg.remove();
            }

            try {
                let imageDataUrl = null;
                if (cardWorkflowImageFile) {
                    const optimized = await optimizeImage(cardWorkflowImageFile);
                    imageDataUrl = await new Promise((resolve) => {
                        const reader = new FileReader();
                        reader.onload = (e) => resolve(e.target.result);
                        reader.readAsDataURL(optimized);
                    });
                }

                // 서버로 전송
                const form = new FormData();
                if (currentSessionId) {
                    form.append("session_id", currentSessionId);
                }
                form.append("message", message || "이미지를 보정해줘");
                form.append("mode", 'generate');

                if (imageDataUrl) {
                    const blob = await (await fetch(imageDataUrl)).blob();
                    form.append("image", blob, 'upload.jpg');
                }

                // UI 선택값 추가 (배경/텍스트는 자동 감지)
                const workMode = document.querySelector('input[name="workMode"]:checked')?.value || 'ad';
                const aspectRatio = document.querySelector('input[name="aspectRatio"]:checked')?.value || '1:1';

                console.log('[CardWorkflow] UI values:', { workMode, aspectRatio });

                form.append("work_mode", workMode);
                form.append("aspect_ratio", aspectRatio);
                // background_mode와 text_overlay는 서버에서 자동 감지

                // 스트리밍 응답 받기
                const response = await fetch(`${API_BASE}/chat/message/stream`, {
                    method: 'POST',
                    body: form
                });

                if (!response.ok) throw new Error('서버 응답 오류');

                const reader = response.body.getReader();
                const decoder = new TextDecoder();
                let buffer = '';
                let accumulatedText = '';
                let latestImageUrl = null;

                while (true) {
                    const { done, value } = await reader.read();
                    if (done) break;

                    buffer += decoder.decode(value, { stream: true });
                    const lines = buffer.split('\n');
                    buffer = lines.pop() || '';

                    for (const line of lines) {
                        if (line.startsWith('data: ')) {
                            const data = line.slice(6);
                            if (data === '[DONE]') continue;

                            try {
                                const parsed = JSON.parse(data);
                                console.log('[Workflow] 응답 데이터:', parsed);

                                if (parsed.type === 'chunk' && parsed.content) {
                                    accumulatedText += parsed.content;
                                    console.log('[Workflow] 텍스트 청크:', parsed.content);
                                } else if (parsed.type === 'done') {
                                    if (parsed.session_id) {
                                        currentSessionId = parsed.session_id;
                                    }

                                    // output에서 텍스트와 이미지 추출
                                    const output = parsed.output || null;
                                    if (output) {
                                        if (output.output_text) {
                                            accumulatedText = output.output_text;
                                            console.log('[Workflow] 최종 텍스트:', accumulatedText);
                                        }
                                        if (output.image) {
                                            // image는 배열 또는 단일 값일 수 있음
                                            const imageUrls = normalizeImageUrls(output.image);
                                            if (imageUrls.length > 0 && imageUrls[0]?.thumbUrl) {
                                                latestImageUrl = toFullImageUrl(imageUrls[0].thumbUrl);
                                            }
                                            console.log('[Workflow] 이미지 URL:', latestImageUrl);
                                        }
                                    }
                                }
                            } catch (e) {
                                console.error('JSON 파싱 오류:', e);
                            }
                        }
                    }
                }

                // 최종 결과 표시
                console.log('[Workflow] 최종 결과 - 텍스트:', accumulatedText, '이미지:', latestImageUrl);
                updateCardWorkflowResult(accumulatedText, latestImageUrl);

                // 입력 초기화
                clearCardWorkflowInput();

                // 최근 작업에 추가
                if (accumulatedText || latestImageUrl) {
                    addRecentWorkEntry({
                        type: latestImageUrl ? 'image' : 'text',
                        imageUrl: latestImageUrl,
                        text: accumulatedText,
                        timestamp: new Date().toISOString(),
                        sessionId: currentSessionId
                    });
                }

            } catch (error) {
                console.error('Generation error:', error);
                showToast('생성 중 오류가 발생했습니다.', 'error');

                // 오류 시 결과 영역 초기화
                if (resultDisplay) {
                    resultDisplay.innerHTML = `
                        <div class="card-workflow-empty">
                            <div class="card-workflow-empty-icon">⚠️</div>
                            <div class="card-workflow-empty-title">오류가 발생했습니다</div>
                        </div>
                    `;
                }
            } finally {
                // 로딩 애니메이션 숨김
                hideGenerationLoadingOverlay();

                isSending = false;
                updateCardWorkflowGenerateButton();
            }
        }

        function addCardWorkflowLoadingCard() {
            const results = document.getElementById('cardWorkflowResults');
            if (!results) return;

            const loadingCard = document.createElement('div');
            loadingCard.className = 'card-workflow-result-card';
            loadingCard.id = 'cardWorkflowLoading';
            loadingCard.innerHTML = `
                <div class="card-workflow-result-header">
                    <div class="card-workflow-result-title">생성 중...</div>
                </div>
                <div class="card-workflow-result-content">
                    <div class="assistant-progress">
                        <div class="progress-bar">
                            <div class="progress-fill"></div>
                        </div>
                        <div class="progress-text">AI가 광고를 생성하고 있습니다...</div>
                    </div>
                </div>
            `;
            results.insertBefore(loadingCard, results.firstChild);
        }

        function addCardWorkflowResultCard(text, imageUrl) {
            // 새로운 수평 워크플로우에서는 updateCardWorkflowResult 사용
            console.log('[addCardWorkflowResultCard] 호출됨, updateCardWorkflowResult로 리다이렉트');
            updateCardWorkflowResult(text, imageUrl);
            return;

            // 아래는 구버전 코드 (사용 안 함)
            const results = document.getElementById('cardWorkflowResults');
            if (!results) return;

            // 로딩 카드 제거
            const loading = document.getElementById('cardWorkflowLoading');
            if (loading) loading.remove();

            const now = new Date();
            const timeStr = now.toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit' });

            const card = document.createElement('div');
            card.className = 'card-workflow-result-card';

            let content = '<div class="card-workflow-result-content">';
            if (text) {
                content += `<div class="card-workflow-result-text">${escapeHtml(text)}</div>`;
            }
            if (imageUrl) {
                content += `
                    <div class="card-workflow-result-image">
                        <img src="${imageUrl}" alt="생성된 이미지" onclick="openImageModal('${imageUrl}')">
                    </div>
                `;
            }
            content += '</div>';

            card.innerHTML = `
                <div class="card-workflow-result-header">
                    <div class="card-workflow-result-title">생성 완료</div>
                    <div class="card-workflow-result-time">${timeStr}</div>
                </div>
                ${content}
                <div class="card-workflow-result-actions">
                    <button type="button" class="card-workflow-result-btn" onclick="regenerateCardWorkflow('${escapeHtml(text || '')}', '${imageUrl || ''}')">재생성</button>
                    <button type="button" class="card-workflow-result-btn" onclick="downloadCardWorkflowResult('${imageUrl || ''}', '${escapeHtml(text || '')}')">다운로드</button>
                    <button type="button" class="card-workflow-result-btn primary" onclick="useCardWorkflowResult('${escapeHtml(text || '')}')">수정하기</button>
                </div>
            `;

            results.insertBefore(card, results.firstChild);
        }

        function regenerateCardWorkflow(text, imageUrl) {
            const textarea = document.getElementById('cardWorkflowTextarea');
            if (textarea && text) {
                textarea.value = text;
            }
            generateFromCardWorkflow();
        }

        function downloadCardWorkflowResult(imageUrl, text) {
            if (imageUrl) {
                openDownloadModal('image', imageUrl, null);
            } else if (text) {
                openDownloadModal('text', null, text);
            }
        }

        function useCardWorkflowResult(text) {
            const textarea = document.getElementById('cardWorkflowTextarea');
            if (textarea && text) {
                textarea.value = text;
                textarea.focus();
            }
        }

        // ====== 새로운 수평 워크플로우 함수들 ======
        let currentWorkflowResult = { text: null, imageUrl: null };

        function toggleCardWorkflowInputSection() {
            const section = document.getElementById('cardWorkflowInputSection');
            if (section) {
                section.classList.toggle('minimized');
            }
        }

        async function copyWorkflowResult(text) {
            if (!text) return;

            try {
                await navigator.clipboard.writeText(text);
                showToast('텍스트가 클립보드에 복사되었습니다.', 'success');
            } catch (error) {
                console.error('복사 실패:', error);
                showToast('복사에 실패했습니다.', 'error');
            }
        }

        async function sendCardWorkflowFeedback() {
            const feedbackInput = document.getElementById('cardWorkflowFeedbackInput');
            const feedbackText = feedbackInput?.value.trim();

            if (!feedbackText) return;

            const chatMessages = document.getElementById('cardWorkflowChatMessages');
            if (!chatMessages) return;

            // 사용자 메시지 표시
            const userMsg = document.createElement('div');
            userMsg.className = 'card-workflow-chat-message user';
            userMsg.textContent = feedbackText;
            chatMessages.appendChild(userMsg);

            // 입력 초기화 및 버튼 비활성화
            feedbackInput.value = '';
            const feedbackBtn = document.getElementById('cardWorkflowFeedbackBtn');
            if (feedbackBtn) feedbackBtn.disabled = true;

            // 스크롤 하단으로
            chatMessages.scrollTop = chatMessages.scrollHeight;

            // AI 응답 표시 준비
            const assistantMsg = document.createElement('div');
            assistantMsg.className = 'card-workflow-chat-message assistant';
            assistantMsg.innerHTML = '<div class="assistant-progress"><div class="progress-bar"><div class="progress-fill"></div></div></div>';
            chatMessages.appendChild(assistantMsg);
            chatMessages.scrollTop = chatMessages.scrollHeight;

            try {
                showGenerationLoadingOverlay('refine');

                // 서버로 피드백 전송 (기존 결과 컨텍스트 포함)
                const form = new FormData();
                if (currentSessionId) {
                    form.append("session_id", currentSessionId);
                }

                // 이전 결과와 피드백을 결합한 메시지 생성
                let contextMessage = feedbackText;
                if (currentWorkflowResult.text) {
                    contextMessage = `이전 생성물: "${currentWorkflowResult.text}"\n\n수정 요청: ${feedbackText}`;
                }

                form.append("message", contextMessage);
                form.append("mode", 'generate');
                form.append("work_mode", "ad");
                form.append("aspect_ratio", "1:1");
                form.append("background_mode", "ai");
                form.append("text_overlay", "false");

                // 스트리밍 응답 받기
                const response = await fetch(`${API_BASE}/chat/message/stream`, {
                    method: 'POST',
                    body: form
                });

                if (!response.ok) throw new Error('서버 응답 오류');

                const reader = response.body.getReader();
                const decoder = new TextDecoder();
                let buffer = '';
                let accumulatedText = '';
                let latestImageUrl = null;

                while (true) {
                    const { done, value } = await reader.read();
                    if (done) break;

                    buffer += decoder.decode(value, { stream: true });
                    const lines = buffer.split('\n');
                    buffer = lines.pop() || '';

                    for (const line of lines) {
                        if (line.startsWith('data: ')) {
                            const data = line.slice(6);
                            if (data === '[DONE]') continue;

                            try {
                                const parsed = JSON.parse(data);

                                if (parsed.type === 'chunk' && parsed.content) {
                                    accumulatedText += parsed.content;
                                    assistantMsg.textContent = accumulatedText;
                                } else if (parsed.type === 'done') {
                                    if (parsed.session_id) {
                                        currentSessionId = parsed.session_id;
                                    }

                                    // output에서 텍스트와 이미지 추출
                                    const output = parsed.output || null;
                                    if (output) {
                                        if (output.output_text) {
                                            accumulatedText = output.output_text;
                                        }
                                        if (output.image) {
                                            const imageUrls = normalizeImageUrls(output.image);
                                            if (imageUrls.length > 0 && imageUrls[0]?.thumbUrl) {
                                                latestImageUrl = toFullImageUrl(imageUrls[0].thumbUrl);
                                            }
                                        }
                                    }
                                }
                            } catch (e) {
                                console.error('JSON 파싱 오류:', e);
                            }
                        }
                    }
                }

                // 최종 응답 표시
                if (accumulatedText || latestImageUrl) {
                    // 결과 섹션 업데이트
                    updateCardWorkflowResult(accumulatedText, latestImageUrl);

                    // 채팅 메시지 최종 업데이트
                    assistantMsg.innerHTML = '';
                    if (accumulatedText) {
                        const textDiv = document.createElement('div');
                        textDiv.textContent = accumulatedText;
                        assistantMsg.appendChild(textDiv);
                    }
                    if (latestImageUrl) {
                        const imgDiv = document.createElement('div');
                        imgDiv.style.marginTop = '8px';
                        imgDiv.innerHTML = `<img src="${latestImageUrl}" style="max-width: 100%; border-radius: 8px; cursor: pointer;" onclick="openImageModal('${latestImageUrl}')">`;
                        assistantMsg.appendChild(imgDiv);
                    }
                } else {
                    assistantMsg.textContent = '응답을 생성하지 못했습니다.';
                }

                chatMessages.scrollTop = chatMessages.scrollHeight;

            } catch (error) {
                console.error('Feedback error:', error);
                assistantMsg.textContent = '오류가 발생했습니다. 다시 시도해주세요.';
                showToast('피드백 전송 중 오류가 발생했습니다.', 'error');
            } finally {
                hideGenerationLoadingOverlay();
            }
        }

        function updateCardWorkflowResult(text, imageUrl) {
            console.log('[updateCardWorkflowResult] 호출됨 - 텍스트:', text, '이미지:', imageUrl);
            const resultDisplay = document.getElementById('cardWorkflowResultDisplay');
            if (!resultDisplay) {
                console.error('[updateCardWorkflowResult] resultDisplay를 찾을 수 없음');
                return;
            }

            // 현재 결과 저장
            currentWorkflowResult = { text, imageUrl };

            // empty 메시지 제거
            const emptyMsg = resultDisplay.querySelector('.card-workflow-empty');
            if (emptyMsg) {
                console.log('[updateCardWorkflowResult] empty 메시지 제거');
                emptyMsg.remove();
            }

            // 결과 표시
            resultDisplay.innerHTML = '';
            console.log('[updateCardWorkflowResult] 결과 표시 시작');

            const resultCard = document.createElement('div');
            resultCard.className = 'card-workflow-result-item';

            if (imageUrl) {
                console.log('[updateCardWorkflowResult] 이미지 추가:', imageUrl);
                const imgWrapper = document.createElement('div');
                imgWrapper.className = 'card-workflow-result-image-wrapper';
                imgWrapper.innerHTML = `
                    <img src="${imageUrl}" alt="생성된 이미지" onclick="openImageModal('${imageUrl}')" style="cursor: pointer;">
                    <button class="image-download-btn" onclick="openDownloadModal('image', '${imageUrl}', null)">
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path>
                            <polyline points="7 10 12 15 17 10"></polyline>
                            <line x1="12" y1="15" x2="12" y2="3"></line>
                        </svg>
                    </button>
                `;
                resultCard.appendChild(imgWrapper);
            }

            if (text) {
                console.log('[updateCardWorkflowResult] 텍스트 추가:', text);
                const textDiv = document.createElement('div');
                textDiv.className = 'card-workflow-result-text';
                textDiv.textContent = text;
                resultCard.appendChild(textDiv);
            }

            // 액션 버튼 추가
            const actionsDiv = document.createElement('div');
            actionsDiv.className = 'card-workflow-result-actions';

            if (text) {
                const copyBtn = document.createElement('button');
                copyBtn.className = 'card-workflow-action-btn';
                copyBtn.innerHTML = `
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect>
                        <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path>
                    </svg>
                    <span>복사</span>
                `;
                copyBtn.onclick = () => copyWorkflowResult(text);
                actionsDiv.appendChild(copyBtn);
            }

            const downloadBtn = document.createElement('button');
            downloadBtn.className = 'card-workflow-action-btn primary';
            downloadBtn.innerHTML = `
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path>
                    <polyline points="7 10 12 15 17 10"></polyline>
                    <line x1="12" y1="15" x2="12" y2="3"></line>
                </svg>
                <span>다운로드</span>
            `;
            downloadBtn.onclick = () => {
                if (imageUrl) {
                    openDownloadModal('image', imageUrl, text);
                } else if (text) {
                    openDownloadModal('text', null, text);
                }
            };
            actionsDiv.appendChild(downloadBtn);

            resultCard.appendChild(actionsDiv);

            // 채널 프리셋 재생성 버튼 (이미지가 있을 때만)
            if (imageUrl) {
                const presetSection = document.createElement('div');
                presetSection.className = 'channel-preset-section';
                presetSection.innerHTML = `
                    <div class="channel-preset-label">다른 채널용으로 재생성</div>
                    <div class="channel-preset-buttons">
                        <button class="channel-preset-btn" data-ratio="1:1" title="1024×1024">
                            <span class="preset-ratio">1:1</span>
                            <span class="preset-name">인스타 피드</span>
                        </button>
                        <button class="channel-preset-btn" data-ratio="9:16" title="768×1344">
                            <span class="preset-ratio">9:16</span>
                            <span class="preset-name">인스타 스토리</span>
                        </button>
                        <button class="channel-preset-btn" data-ratio="3:4" title="896×1152">
                            <span class="preset-ratio">3:4</span>
                            <span class="preset-name">배민</span>
                        </button>
                        <button class="channel-preset-btn" data-ratio="4:3" title="1152×896">
                            <span class="preset-ratio">4:3</span>
                            <span class="preset-name">블로그</span>
                        </button>
                        <button class="channel-preset-btn" data-ratio="16:9" title="1344×768">
                            <span class="preset-ratio">16:9</span>
                            <span class="preset-name">유튜브</span>
                        </button>
                    </div>
                `;
                // 현재 선택된 비율 하이라이트
                const currentRatio = document.querySelector('input[name="aspectRatio"]:checked')?.value || '1:1';
                const activeBtn = presetSection.querySelector(`[data-ratio="${currentRatio}"]`);
                if (activeBtn) activeBtn.classList.add('active');

                // 프리셋 버튼 클릭 이벤트
                presetSection.querySelectorAll('.channel-preset-btn').forEach(btn => {
                    btn.addEventListener('click', () => {
                        const ratio = btn.dataset.ratio;
                        // 입력 섹션의 비율 라디오 업데이트
                        const radioInput = document.querySelector(`input[name="aspectRatio"][value="${ratio}"]`);
                        if (radioInput) radioInput.checked = true;
                        // 재생성 실행
                        generateFromCardWorkflow();
                    });
                });

                resultCard.appendChild(presetSection);
            }

            resultDisplay.appendChild(resultCard);
            console.log('[updateCardWorkflowResult] 결과 표시 완료');

            // 채팅 섹션 표시 (처음 결과가 생성되었을 때)
            const chatSection = document.getElementById('cardWorkflowChatSection');
            if (chatSection?.classList.contains('hidden')) {
                console.log('[updateCardWorkflowResult] 채팅 섹션 표시');
                chatSection.classList.remove('hidden');
            }
        }

        function removePreview() {
            selectedImageFile = null;
            renderPreviews();
            updateSendButton();
        }

        // ====== 이미지 최적화 함수 ======
        async function optimizeImage(file, maxWidth = 1200, maxHeight = 1200, quality = 0.85) {
            return new Promise((resolve) => {
                const reader = new FileReader();
                reader.onload = (e) => {
                    const img = new Image();
                    img.onload = () => {
                        const canvas = document.createElement('canvas');
                        let { width, height } = img;

                        // 비율 유지하며 크기 조정
                        if (width > maxWidth || height > maxHeight) {
                            const ratio = Math.min(maxWidth / width, maxHeight / height);
                            width = width * ratio;
                            height = height * ratio;
                        }

                        canvas.width = width;
                        canvas.height = height;

                        const ctx = canvas.getContext('2d');
                        ctx.drawImage(img, 0, 0, width, height);

                        canvas.toBlob(
                            (blob) => {
                                if (blob) {
                                    // 원본 파일명 유지
                                    const optimizedFile = new File([blob], file.name, {
                                        type: 'image/jpeg',
                                        lastModified: Date.now(),
                                    });
                                    resolve(optimizedFile);
                                } else {
                                    resolve(file); // 최적화 실패 시 원본 반환
                                }
                            },
                            'image/jpeg',
                            quality
                        );
                    };
                    img.src = e.target.result;
                };
                reader.readAsDataURL(file);
            });
        }

        // ====== 이미지 미리보기 (새로운 UI) ======
        function showImagePreview(file) {
            const previewContainer = document.getElementById('imagePreviewContainer');
            const previewImg = document.getElementById('imagePreview');

            if (!previewContainer || !previewImg) return;

            const reader = new FileReader();
            reader.onload = (e) => {
                previewImg.src = e.target.result;
                previewImg.loading = 'lazy'; // Lazy loading 추가
                previewContainer.classList.remove('hidden');
            };
            reader.readAsDataURL(file);
        }

        function removeImagePreview() {
            const previewContainer = document.getElementById('imagePreviewContainer');
            const previewImg = document.getElementById('imagePreview');

            if (previewContainer) previewContainer.classList.add('hidden');
            if (previewImg) previewImg.src = '';

            selectedImageFile = null;
            renderPreviews();
            updateSendButton();
        }

        // ====== 드래그 앤 드롭 핸들러 ======
        function handleDragOver(event) {
            event.preventDefault();
            event.stopPropagation();
            const inputContainer = document.getElementById('inputContainer');
            if (inputContainer) {
                inputContainer.classList.add('drag-over');
            }
        }

        function handleDragLeave(event) {
            event.preventDefault();
            event.stopPropagation();
            const inputContainer = document.getElementById('inputContainer');
            if (inputContainer) {
                inputContainer.classList.remove('drag-over');
            }
        }

        async function handleDrop(event) {
            event.preventDefault();
            event.stopPropagation();

            const inputContainer = document.getElementById('inputContainer');
            if (inputContainer) {
                inputContainer.classList.remove('drag-over');
            }

            const files = event.dataTransfer.files;
            if (files.length > 0) {
                const file = files[0];
                if (file.type.startsWith('image/')) {
                    // 이미지 최적화 적용
                    const optimizedFile = await optimizeImage(file);
                    selectedImageFile = optimizedFile;
                    renderPreviews();
                    showImagePreview(optimizedFile);
                    updateSendButton();
                } else {
                    showToast('이미지 파일만 업로드 가능합니다.', 'warning');
                }
            }
        }

        function setImageUploadEnabled(isEnabled) {
            const label = document.getElementById('imageUploadLabel');
            const input = document.getElementById('imageUpload');
            if (!label || !input) return;
            label.classList.toggle('disabled', !isEnabled);
            input.disabled = !isEnabled;
            if (!isEnabled) {
                label.setAttribute('aria-disabled', 'true');
            } else {
                label.removeAttribute('aria-disabled');
            }
        }

        function resizeChatInput(input) {
            if (!input) return;
            const style = window.getComputedStyle(input);
            const maxHeight = parseFloat(style.maxHeight) || 140;
            const minHeight = parseFloat(style.minHeight) || 0;
            const padding = parseFloat(style.paddingTop) + parseFloat(style.paddingBottom);
            const border = parseFloat(style.borderTopWidth) + parseFloat(style.borderBottomWidth);
            const isBorderBox = style.boxSizing === 'border-box';

            if (input.value.trim().length === 0) {
                input.style.height = '';
                updateScrollButtonOffset();
                return;
            }

            input.style.height = 'auto';
            let nextHeight = input.scrollHeight;

            if (isBorderBox) {
                nextHeight += border;
            } else {
                nextHeight -= padding;
            }

            nextHeight = Math.max(minHeight, Math.min(nextHeight, maxHeight));
            input.style.height = `${nextHeight}px`;
            updateScrollButtonOffset();
        }

        function handleInputChange(event) {
            updateSendButton();
            resizeChatInput(event.target);
        }

        function handleInputKeyDown(event) {
            if (event.key !== 'Enter') return;
            if (event.isComposing) return;
            if (event.shiftKey) return;
            event.preventDefault();
            sendChat();
        }

        function updateSendButton() {
            const msgInput = document.getElementById('userMsg');
            const sendBtn = document.getElementById('sendBtn');
            const cancelBtn = document.getElementById('cancelBtn');
            if (!msgInput || !sendBtn) return;
            const msg = msgInput.value;
            sendBtn.disabled = isSending || !currentServiceMode || (msg.trim().length === 0);
            if (cancelBtn) cancelBtn.classList.toggle('hidden', !isSending);
        }

        function setSendingState(isActive) {
            isSending = isActive;
            updateSendButton();
        }

        // ====== (추가) assistant placeholder / update ======
        function appendAssistantPlaceholder(text) {
            const content = document.getElementById('chatContent');
            const box = document.getElementById('chatBox');
            if (!content || !box) return null;
            const shouldScroll = shouldAutoScroll(box);
            const wrapper = document.createElement('div');
            const stack = document.createElement('div');
            const div = document.createElement('div');
            const id = `a_${Date.now()}_${Math.random().toString(16).slice(2)}`;
            div.id = id;
            div.className = `msg assistant`;

            // 타이핑 인디케이터 표시
            if (!text || text.trim() === '') {
                div.innerHTML = '<div class="typing-indicator"><div class="typing-dot"></div><div class="typing-dot"></div><div class="typing-dot"></div></div>';
            } else {
                renderMessageInto(div, text);
            }

            wrapper.className = 'msg-wrap assistant';
            stack.className = 'msg-stack';
            stack.appendChild(div);
            wrapper.appendChild(stack);
            appendTextActions(div);
            content.appendChild(wrapper);
            if (shouldScroll) {
                scrollToBottom(box);
                updateScrollButtonState();
            } else {
                markUnreadMessage();
            }
            updateTemplateVisibility();
            return id;
        }

        function clearStreamTimer(id) {
            const timers = streamAssistantText._timers;
            if (timers && timers.has(id)) {
                clearInterval(timers.get(id));
                timers.delete(id);
            }
        }

        function updateAssistantPlaceholder(id, text, imageUrls, options = {}) {
            const div = document.getElementById(id);
            if (!div) return;
            const box = document.getElementById('chatBox');
            const shouldScroll = shouldAutoScroll(box);
            const { showCursor = false } = options || {};
            clearStreamTimer(id);
            stopProgress(id);
            renderMessageInto(div, text, { showCursor });
            const images = appendMessageImages(div, imageUrls);
            appendTextActions(div);
            if (images.length) {
                showImageGuide(div);
            }
            if (shouldScroll) {
                scrollToBottom(box);
                updateScrollButtonState();
            } else {
                markUnreadMessage();
            }
        }

        async function streamAssistantText(id, text, { speed = 28, chunkSize = 1 } = {}) {
            const div = document.getElementById(id);
            const box = document.getElementById('chatBox');
            if (!div || !box) return;
            stopProgress(id);
            clearMessageActions(div);
            if (!text) {
                updateAssistantPlaceholder(id, "");
                return;
            }

            if (!streamAssistantText._timers) {
                streamAssistantText._timers = new Map();
            }
            const timers = streamAssistantText._timers;
            const prevTimer = timers.get(id);
            if (prevTimer) clearInterval(prevTimer);

            let index = 0;
            await new Promise((resolve) => {
                const timer = setInterval(() => {
                    if (!document.getElementById(id)) {
                        clearInterval(timer);
                        timers.delete(id);
                        resolve();
                        return;
                    }
                    const shouldScroll = shouldAutoScroll(box);
                    index = Math.min(text.length, index + chunkSize);
                    renderMessageInto(div, text.slice(0, index), {
                        showCursor: index < text.length,
                    });
                    if (shouldScroll) {
                        scrollToBottom(box);
                        updateScrollButtonState();
                    } else {
                        markUnreadMessage();
                    }
                    if (index >= text.length) {
                        clearInterval(timer);
                        timers.delete(id);
                        appendTextActions(div);
                        resolve();
                    }
                }, speed);
                timers.set(id, timer);
            });
        }

        function renderMessageContent(text) {
            if (!text) return "";
            if (window.marked && window.DOMPurify) {
                const rawHtml = marked.parse(text, { breaks: true });
                return DOMPurify.sanitize(rawHtml);
            }
            return `<p style="margin:0;">${escapeHtml(text)}</p>`;
        }

        function renderMessageInto(container, text, { showCursor = false } = {}) {
            if (!container) return;
            clearMessageProgress(container);
            setMessageRawText(container, text);
            const content = getMessageContentContainer(container);
            content.innerHTML = renderMessageContent(text);
            syncMessageMediaLayout(container);
            if (!showCursor) return;
            const cursor = document.createElement('span');
            cursor.className = 'typing-cursor';
            const walker = document.createTreeWalker(
                content,
                NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT,
                {
                    acceptNode: (node) => {
                        if (node.nodeType === Node.TEXT_NODE) {
                            return node.nodeValue && node.nodeValue.trim()
                                ? NodeFilter.FILTER_ACCEPT
                                : NodeFilter.FILTER_SKIP;
                        }
                        if (node.nodeType === Node.ELEMENT_NODE && node.tagName === "BR") {
                            return NodeFilter.FILTER_ACCEPT;
                        }
                        return NodeFilter.FILTER_SKIP;
                    },
                }
            );

            let lastNode = null;
            while (walker.nextNode()) {
                lastNode = walker.currentNode;
            }

            if (!lastNode) {
                content.appendChild(cursor);
                return;
            }

            if (lastNode.nodeType === Node.TEXT_NODE) {
                const parent = lastNode.parentNode || content;
                parent.insertBefore(cursor, lastNode.nextSibling);
                return;
            }

            if (lastNode.nodeType === Node.ELEMENT_NODE && lastNode.tagName === "BR") {
                const parent = lastNode.parentNode || content;
                parent.insertBefore(cursor, lastNode);
                return;
            }

            content.appendChild(cursor);
        }

        // ====== 진행 상태 UI ======
        const progressState = new Map();
        const imageProgressSteps = [
            { percent: 0, message: "이미지 프롬프트를 준비중입니다." },
            { percent: 55, message: "이미지를 생성중입니다." },
            { percent: 78, message: "텍스트 배치를 분석중입니다." },
            { percent: 88, message: "텍스트 오버레이를 적용중입니다." },
            { percent: 95, message: "최종 이미지를 저장중입니다." },
        ];
        const textProgressSteps = [
            { percent: 18, message: "응답 톤을 설정중입니다." },
            { percent: 38, message: "핵심 문구를 구성중입니다." },
            { percent: 62, message: "문장을 다듬고 있습니다." },
            { percent: 82, message: "최종 문구를 생성중입니다." },
        ];

        function renderProgressMarkup({ message, percent = 0, showSpinner = false, showBar = false } = {}) {
            const safeMessage = escapeHtml(message || "");
            const spinner = showSpinner ? `<div class="progress-spinner"></div>` : "";
            const label = showBar ? `<div class="progress-label">Shoppie가 결과물을 만들고 있어요</div>` : `<div class="progress-label">Shoppie가 답변을 준비하고 있어요</div>`;
            const bar = showBar ? `
                <div class="progress-bar">
                    <div class="progress-fill" style="width: ${Math.max(0, Math.min(100, percent))}%;"></div>
                </div>
                <div class="progress-meta">
                    <span>진행률</span>
                    <span>${Math.round(Math.max(0, Math.min(100, percent)))}%</span>
                </div>
            ` : "";

            return `
                <div class="assistant-progress">
                    ${label}
                    <div class="progress-header">
                        <div class="progress-message">${safeMessage}</div>
                        ${spinner}
                    </div>
                    ${bar}
                </div>
            `;
        }

        function setProgressView(id, { message, percent = 0, showSpinner = false, showBar = false } = {}) {
            const div = document.getElementById(id);
            if (!div) return;
            const box = document.getElementById('chatBox');
            const shouldScroll = shouldAutoScroll(box);
            clearStreamTimer(id);
            let state = progressState.get(id);
            if (!state) {
                state = {};
                progressState.set(id, state);
            }
            state.mode = showBar ? "generation" : "analysis";
            state.currentPercent = percent;
            state.percent = percent;
            div.innerHTML = renderProgressMarkup({ message, percent, showSpinner, showBar });
            if (shouldScroll) scrollToBottom(box);
        }

        function stopProgress(id) {
            const state = progressState.get(id);
            if (!state) return;
            if (state.timer) clearInterval(state.timer);
            if (state.rafId) cancelAnimationFrame(state.rafId);
            if (state.autoTimer) clearInterval(state.autoTimer);
            progressState.delete(id);
        }

        function startAnalysisIndicator(id, { message } = {}) {
            if (!id) return;
            stopProgress(id);
            const initialMessage = message || getModePendingMessage();
            setProgressView(id, { message: initialMessage, showSpinner: true, showBar: false });
        }

        function completeProgress(id, { message, delayMs = 250, onComplete } = {}) {
            const state = progressState.get(id);
            if (!state) {
                if (typeof onComplete === "function") onComplete();
                return;
            }
            if (state.timer) clearInterval(state.timer);
            if (state.rafId) cancelAnimationFrame(state.rafId);
            if (state.autoTimer) clearInterval(state.autoTimer);
            const showBar = state.mode === "generation";
            const currentPercent = Number.isFinite(state.currentPercent)
                ? state.currentPercent
                : (Number.isFinite(state.percent) ? state.percent : 0);
            const finalize = () => {
                stopProgress(id);
                if (typeof onComplete === "function") onComplete();
            };
            if (showBar && currentPercent < 90) {
                const stagedPercent = Math.min(state.maxPercent || 98, Math.max(currentPercent + 10, 88));
                setProgressView(id, {
                    message: message || "완료되었습니다.",
                    percent: stagedPercent,
                    showSpinner: false,
                    showBar: true,
                });
                setTimeout(() => {
                    setProgressView(id, {
                        message: message || "완료되었습니다.",
                        percent: 100,
                        showSpinner: false,
                        showBar: true,
                    });
                    if (delayMs > 0) {
                        setTimeout(finalize, Math.max(120, Math.floor(delayMs / 2)));
                    } else {
                        finalize();
                    }
                }, Math.max(150, delayMs));
                return;
            }
            if (showBar) {
                setProgressTarget(id, {
                    message: message || "완료되었습니다.",
                    percent: 100,
                    showSpinner: false,
                    showBar: true,
                });
                const settleMs = Math.max(600, delayMs || 0);
                setTimeout(finalize, settleMs);
                return;
            }
            setProgressView(id, {
                message: message || "완료되었습니다.",
                percent: 100,
                showSpinner: false,
                showBar: false,
            });
            if (delayMs > 0) {
                setTimeout(finalize, delayMs);
            } else {
                finalize();
            }
        }

        function setProgressTarget(id, { message, percent = 0, showSpinner = false, showBar = false } = {}) {
            const div = document.getElementById(id);
            if (!div) return;
            const box = document.getElementById('chatBox');
            const shouldScroll = shouldAutoScroll(box);
            let state = progressState.get(id);
            if (!state) {
                state = { currentPercent: 0, targetPercent: 0, mode: showBar ? "generation" : "analysis" };
                progressState.set(id, state);
            }
            state.mode = showBar ? "generation" : "analysis";
            state.message = message || state.message || "";
            if (!showBar) {
                setProgressView(id, { message: state.message, showSpinner: true, showBar: false });
                if (shouldScroll) scrollToBottom(box);
                return;
            }
            const safeTarget = Math.max(0, Math.min(100, Number.isFinite(percent) ? percent : 0));
            state.targetPercent = Math.max(state.targetPercent || 0, safeTarget);
            state.lastUpdate = Date.now();
            if (!state.autoTimer) {
                state.autoTimer = setInterval(() => {
                    const now = Date.now();
                    const elapsed = now - (state.lastUpdate || now);
                    const maxAuto = state.maxAutoPercent || 90;
                    if (elapsed < 1200) return;
                    if (state.targetPercent >= maxAuto) return;
                    state.targetPercent = Math.min(maxAuto, state.targetPercent + 0.6);
                    if (!state.rafId) {
                        state.rafId = requestAnimationFrame(animate);
                    }
                }, 700);
            }
            if (state.rafId) cancelAnimationFrame(state.rafId);
            const animate = () => {
                const delta = state.targetPercent - (state.currentPercent || 0);
                if (delta <= 0.1) {
                    state.currentPercent = state.targetPercent;
                } else {
                    const step = Math.max(0.6, Math.min(4, delta * 0.18));
                    state.currentPercent = Math.min(state.targetPercent, (state.currentPercent || 0) + step);
                }
                setProgressView(id, {
                    message: state.message,
                    percent: state.currentPercent,
                    showSpinner,
                    showBar: true,
                });
                if (shouldScroll) scrollToBottom(box);
                if (state.currentPercent + 0.1 < state.targetPercent) {
                    state.rafId = requestAnimationFrame(animate);
                } else {
                    state.rafId = null;
                }
            };
            state.rafId = requestAnimationFrame(animate);
        }

        function maybeAddConsultSummaryCard(loadingId, text) {
            if (currentServiceMode !== 'consult' || !text) return;
            const summary = summarizeConsultText(text);
            addRecentWorkEntry({
                type: 'consult',
                text: summary,
                prefill: `${summary}\n\n이 상담 내용을 반영해서 광고 문구와 이미지를 만들어줘.`,
                sessionId: currentSessionId,
            });
            const div = document.getElementById(loadingId);
            if (!div) return;
            const stack = getMessageStack(div);
            if (!stack || stack.querySelector('.consult-summary-card')) return;
            const card = document.createElement('div');
            card.className = 'consult-summary-card';
            card.innerHTML = `
                <div class="consult-summary-label">상담 요약</div>
                <div class="consult-summary-text">${escapeHtml(summary)}</div>
                <div class="consult-summary-actions">
                    <button type="button" class="consult-summary-btn primary">광고 생성에 적용</button>
                    <button type="button" class="consult-summary-btn">입력창에 담기</button>
                </div>
            `;
            const [applyBtn, prefillBtn] = card.querySelectorAll('button');
            applyBtn?.addEventListener('click', () => {
                switchServiceMode('generate', {
                    prefill: `${summary}\n\n이 상담 내용을 반영해서 광고 문구와 이미지를 만들어줘.`,
                });
            });
            prefillBtn?.addEventListener('click', () => {
                prefillComposer(summary);
            });
            stack.appendChild(card);
        }

        function syncGalleryItem(entry) {
            const items = getGalleryStorage();
            const deduped = [entry, ...items.filter((item) => item.id !== entry.id)].slice(0, 40);
            saveGalleryStorage(deduped);
            galleryData = deduped;
            renderGallery();
        }


        // ====== sendChat ======
        async function sendChat() {
            const input = document.getElementById('userMsg');
            const msg = input.value;

            if (!currentServiceMode) {
                updateModeSwitchUI();
                return;
            }
            if (msg.trim().length === 0) return;
            if (isSending) return;

            setSendingState(true);
            let loadingId = null;
            currentPendingMessage = null;

            try {
                // 재시도를 위한 컨텍스트 저장
                const imageFileBackup = selectedImageFile;
                uploadedImageBackup = selectedImageFile;
                retryContext = {
                    message: msg,
                    imageFile: imageFileBackup,
                    mode: currentServiceMode,
                };

                const previewUrls = selectedImageFile ? [await fileToDataUrl(selectedImageFile)] : [];
                lastSubmittedMessage = msg;
                lastSubmittedImageDataUrl = previewUrls[0] || null;

                appendMsg('user', msg, previewUrls);

                input.value = '';
                resizeChatInput(input);
                updateSendButton();

                const form = new FormData();
                if (currentSessionId) {
                    form.append("session_id", currentSessionId);
                }
                form.append("message", msg);
                form.append("mode", currentServiceMode);

                if (selectedImageFile) {
                    form.append("image", selectedImageFile);
                }

                // 기본 옵션 추가 (광고 생성 모드용)
                form.append("work_mode", "ad");
                form.append("aspect_ratio", "1:1");
                form.append("background_mode", "solid");
                form.append("text_overlay", "true");

                selectedImageFile = null;
                renderPreviews();

                if (currentServiceMode === 'generate') {
                    const overlayMode = imageFileBackup ? 'generate' : 'refine';
                    showGenerationLoadingOverlay(overlayMode);
                }

                loadingId = appendAssistantPlaceholder("");
                // progress는 백엔드 이벤트 기준으로만 표시

                await sendChatStream(form, loadingId, currentServiceMode);
            } catch (e) {
                console.error(e);
                const friendlyError = getFriendlyErrorMessage(e);
                showToast(friendlyError, "error");

                // 이미지 및 메시지 복원
                if (uploadedImageBackup) {
                    selectedImageFile = uploadedImageBackup;
                    renderPreviews();
                }
                if (lastSubmittedMessage) {
                    input.value = lastSubmittedMessage;
                    resizeChatInput(input);
                }

                if (loadingId) {
                    stopProgress(loadingId);
                    const errorMsg = friendlyError || e.message || "요청 처리 중 오류가 발생했습니다.";
                    const retryHtml = `
                        <div style="color: rgba(255, 107, 107, 0.9); margin-bottom: 12px;">
                            ${errorMsg}
                        </div>
                        <button class="btn-primary btn-round" onclick="retryLastRequest()" style="padding: 10px 20px; font-size: 13px;">
                            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="width: 16px; height: 16px; margin-right: 6px; display: inline-block; vertical-align: middle;">
                                <path stroke-linecap="round" stroke-linejoin="round" d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
                            </svg>
                            다시 시도
                        </button>
                    `;
                    await streamAssistantText(loadingId, retryHtml);
                }
            } finally {
                if (currentServiceMode === 'generate') {
                    hideGenerationLoadingOverlay();
                }
                activeAbortController = null;
                currentPendingMessage = null;
                setSendingState(false);
            }
        }

        async function sendChatStream(form, loadingId, requestMode) {
            if (!loadingId) return;
            activeAbortController = new AbortController();

            const res = await fetchWithTimeout(`${API_BASE}/chat/message/stream`, {
                method: 'POST',
                body: form,
                credentials: "include",
                signal: activeAbortController.signal,
            }, 180000); // 3분 타임아웃

            if (!res.ok || !res.body) {
                const err = await safeJson(res);
                throw new Error(err.detail || "stream failed");
            }

            const reader = res.body.getReader();
            const decoder = new TextDecoder();
            let buffer = "";
            let assistantText = "";
            let hasChunks = false;
            let streamMeta = {
                intent: null,
                generationType: null,
            };

            const applySessionId = (sessionId) => {
                if (!sessionId) return;
                if (requestMode === currentServiceMode) {
                    currentSessionId = sessionId;
                }
                setStoredSessionId(sessionId, requestMode);
            };

            const handleStreamProgress = (payload) => {
                const stage = payload.stage || "";
                const generationType = payload.generation_type || streamMeta.generationType;
                if (stage === "analyzing") {
                    setProgressView(loadingId, {
                        message: payload.message || getModePendingMessage(requestMode),
                        showSpinner: true,
                        showBar: false,
                    });
                    return;
                }
                if (stage === "preloading") {
                    stopProgress(loadingId);
                    setProgressView(loadingId, {
                        message: payload.message || "모델을 로드 중입니다.",
                        showSpinner: true,
                        showBar: false,
                    });
                    return;
                }
                if (stage === "generation_update") {
                    const percent = Number.isFinite(payload.percent) ? payload.percent : 0;
                    const generationType = payload.generation_type || streamMeta.generationType;
                    const isImage = generationType === "image";
                    if (!isImage) {
                        setProgressView(loadingId, {
                            message: payload.message || getModePendingMessage(requestMode),
                            showSpinner: true,
                            showBar: false,
                        });
                    } else {
                        setProgressTarget(loadingId, {
                            message: payload.message || "생성 중입니다.",
                            percent,
                            showSpinner: false,
                            showBar: true,
                        });
                    }
                    return;
                }
                if (stage === "generating") {
                    setProgressView(loadingId, {
                        message: payload.message || getModePendingMessage(requestMode),
                        showSpinner: true,
                        showBar: false,
                    });
                    return;
                }
                setProgressView(loadingId, {
                    message: payload.message || getModePendingMessage(requestMode),
                    showSpinner: true,
                    showBar: false,
                });
            };

            const handlePayload = (payload) => {
                if (!payload) return;
                if (payload.session_id) applySessionId(payload.session_id);

                if (payload.type === "meta") {
                    if (payload.intent) streamMeta.intent = payload.intent;
                    if (payload.generation_type) streamMeta.generationType = payload.generation_type;
                    return;
                }

                if (payload.type === "chunk") {
                    assistantText += payload.content || "";
                    hasChunks = true;
                    updateAssistantPlaceholder(loadingId, assistantText, null, { showCursor: true });
                    return;
                }

                if (payload.type === "progress") {
                    handleStreamProgress(payload);
                    return;
                }

                if (payload.type === "done") {
                    const output = payload.output || null;
                    const outputText = payload.assistant_message
                        || (output ? output.output_text : "")
                        || assistantText;
                    const imageUrls = normalizeImageUrls(output ? output.image : null);
                    const outputImageUrl = imageUrls[0]?.thumbUrl ? toFullImageUrl(imageUrls[0].thumbUrl) : null;

                    const finalizeOutput = () => {
                        if (outputText) {
                            if (hasChunks) {
                                updateAssistantPlaceholder(loadingId, outputText, imageUrls);
                            } else {
                                streamAssistantText(loadingId, outputText);
                                updateAssistantPlaceholder(loadingId, outputText, imageUrls);
                            }
                        } else if (imageUrls.length) {
                            updateAssistantPlaceholder(loadingId, "", imageUrls);
                        }
                        if (requestMode === 'consult') {
                            maybeAddConsultSummaryCard(loadingId, outputText);
                        }
                    };

                    if (output) {
                        const contentType = output.content_type || streamMeta.generationType;
                        const doneMessage = contentType === "text"
                            ? "텍스트 생성 완료!"
                            : "이미지 생성 완료!";
                        completeProgress(loadingId, {
                            message: doneMessage,
                            delayMs: 250,
                            onComplete: finalizeOutput,
                        });
                    } else {
                        stopProgress(loadingId);
                        finalizeOutput();
                    }
                    if (requestMode === 'generate') {
                        // 카드 워크플로우 결과 카드 추가
                        const cardWorkflowContainer = document.getElementById('cardWorkflowContainer');
                        const isCardWorkflowMode = cardWorkflowContainer && !cardWorkflowContainer.classList.contains('hidden');

                        if (isCardWorkflowMode) {
                            addCardWorkflowResultCard(outputText, outputImageUrl);
                        }

                        if (outputText) {
                            addRecentWorkEntry({
                                type: outputImageUrl ? 'image' : 'text',
                                text: outputText,
                                imageUrl: outputImageUrl,
                                prefill: `${outputText}\n\n이 결과를 바탕으로 다시 다듬어줘.`,
                                sessionId: currentSessionId,
                            });
                        } else if (outputImageUrl) {
                            addRecentWorkEntry({
                                type: 'image',
                                text: '최근 생성 이미지',
                                imageUrl: outputImageUrl,
                                prefill: "이 이미지를 바탕으로 광고용으로 한 번 더 다듬어줘.",
                                sessionId: currentSessionId,
                            });
                        }
                    }
                    if (requestMode === 'generate' && (outputImageUrl || outputText)) {
                        syncGalleryItem({
                            id: `${currentSessionId || 'session'}_${Date.now()}`,
                            sessionId: currentSessionId,
                            type: outputImageUrl ? 'image' : 'text',
                            imageUrl: outputImageUrl,
                            text: outputText,
                            createdAt: new Date().toISOString(),
                        });
                    }
                    if (isLoggedIn) {
                        loadConversationHistory();
                    }
                    return;
                }

                if (payload.type === "error") {
                    stopProgress(loadingId);
                    streamAssistantText(loadingId, payload.message || "요청 실패");
                }
            };

            const handleEventBlock = (block) => {
                const lines = block.split("\n");
                const dataLines = lines.filter((line) => line.startsWith("data:"));
                if (dataLines.length === 0) return;
                const dataText = dataLines.map((line) => line.replace(/^data:\s?/, "")).join("");
                try {
                    handlePayload(JSON.parse(dataText));
                } catch (e) {
                    console.error(e);
                }
            };

            while (true) {
                const { value, done } = await reader.read();
                if (done) break;
                buffer += decoder.decode(value, { stream: true });
                const parts = buffer.split("\n\n");
                buffer = parts.pop();
                parts.forEach(handleEventBlock);
            }

            if (buffer.trim()) {
                handleEventBlock(buffer);
            }
            activeAbortController = null;
        }

        // fileToDataUrl, urlToFile → utils.js (window.* via init.js)

        function summarizeConsultText(text) {
            if (!text) return '';
            const normalized = text.replace(/\s+/g, ' ').trim();
            return normalized.length > 140 ? `${normalized.slice(0, 140)}...` : normalized;
        }

        function appendMsg(role, text, imageUrls, messageId) {
            const content = document.getElementById('chatContent');
            const box = document.getElementById('chatBox');
            if (!content || !box) return;

            const shouldScroll = shouldAutoScroll(box);
            const wrapper = createMessageElement(role, text, imageUrls, messageId);
            content.appendChild(wrapper);
            if (shouldScroll) {
                scrollToBottom(box);
                updateScrollButtonState();
            } else {
                if (role === 'assistant') {
                    markUnreadMessage();
                } else {
                    updateScrollButtonState();
                }
            }
        }



        // ====== 이미지 모달 제어 ======
        function openImageModal(imageUrl) {
            const modal = document.getElementById('image-modal');
            const modalImg = document.getElementById('modal-image');
            modalImg.src = imageUrl;
            modal.classList.remove('hidden');
        }

        function closeImageModal() {
            const modal = document.getElementById('image-modal');
            modal.classList.add('hidden');
        }

        // ====== 토스트 알림 시스템 ======
        function showToast(message, type = 'info', duration = 4000) {
            const container = document.getElementById('toastContainer');
            if (!container) return;

            const toast = document.createElement('div');
            toast.className = `toast toast-${type}`;

            const icons = {
                success: '<svg fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M5 13l4 4L19 7"></path></svg>',
                error: '<svg fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M6 18L18 6M6 6l12 12"></path></svg>',
                warning: '<svg fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"></path></svg>',
                info: '<svg fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"></path></svg>'
            };

            toast.innerHTML = `
                <div class="toast-icon">${icons[type] || icons.info}</div>
                <div class="toast-content">
                    <div class="toast-message">${message}</div>
                </div>
                <button class="toast-close" onclick="this.parentElement.remove()">×</button>
            `;

            container.appendChild(toast);

            if (duration > 0) {
                setTimeout(() => {
                    toast.classList.add('toast-hiding');
                    setTimeout(() => toast.remove(), 300);
                }, duration);
            }
        }

        // ====== 다운로드 설정 모달 ======
        function openDownloadModal(type, url, text) {
            const modal = document.getElementById('download-modal');
            const filenameInput = document.getElementById('downloadFilename');
            const formatGroup = document.getElementById('downloadFormatGroup');
            const customLocationOption = document.getElementById('downloadLocationCustomOption');

            if (!modal || !filenameInput || !formatGroup) return;

            // 다운로드 데이터 저장
            pendingDownloadData = { type, url, text };

            // 기본 파일명 설정
            let defaultFilename = '';
            if (type === 'image') {
                defaultFilename = `shoppie_image_${Date.now()}`;
            } else {
                defaultFilename = `shoppie_text_${Date.now()}`;
            }
            filenameInput.value = defaultFilename;

            // 파일 형식 옵션 생성
            let formatOptions = '';
            if (type === 'image') {
                formatOptions = `
                    <label class="download-format-option">
                        <input type="radio" name="downloadFormat" value="png" checked>
                        <div class="download-format-label">
                            <div class="download-format-name">PNG</div>
                            <div class="download-format-ext">.png</div>
                        </div>
                    </label>
                    <label class="download-format-option">
                        <input type="radio" name="downloadFormat" value="jpg">
                        <div class="download-format-label">
                            <div class="download-format-name">JPEG</div>
                            <div class="download-format-ext">.jpg</div>
                        </div>
                    </label>
                    <label class="download-format-option">
                        <input type="radio" name="downloadFormat" value="webp">
                        <div class="download-format-label">
                            <div class="download-format-name">WebP</div>
                            <div class="download-format-ext">.webp</div>
                        </div>
                    </label>
                `;
            } else {
                formatOptions = `
                    <label class="download-format-option">
                        <input type="radio" name="downloadFormat" value="txt" checked>
                        <div class="download-format-label">
                            <div class="download-format-name">텍스트</div>
                            <div class="download-format-ext">.txt</div>
                        </div>
                    </label>
                `;
            }
            formatGroup.innerHTML = formatOptions;

            // File System Access API 지원 확인
            if ('showSaveFilePicker' in window) {
                customLocationOption?.classList.remove('disabled');
            } else {
                customLocationOption?.classList.add('disabled');
                // 기본 위치로 선택
                const defaultLocationRadio = document.querySelector('input[name="downloadLocation"][value="default"]');
                if (defaultLocationRadio) defaultLocationRadio.checked = true;
            }

            // 저장 위치 라디오 버튼 이벤트 리스너
            const locationRadios = document.querySelectorAll('input[name="downloadLocation"]');
            locationRadios.forEach(radio => {
                radio.addEventListener('change', updateDownloadInfo);
            });

            updateDownloadInfo();
            modal.classList.remove('hidden');
        }

        function updateDownloadInfo() {
            const selectedLocation = document.querySelector('input[name="downloadLocation"]:checked')?.value;
            const infoText = document.getElementById('downloadInfoText');

            if (infoText) {
                if (selectedLocation === 'custom') {
                    infoText.textContent = '저장 시 폴더 선택 창이 열립니다.';
                } else {
                    infoText.textContent = '파일은 브라우저 기본 다운로드 폴더에 저장됩니다.';
                }
            }
        }

        function closeDownloadModal() {
            const modal = document.getElementById('download-modal');
            if (modal) modal.classList.add('hidden');
            pendingDownloadData = null;
        }

        async function confirmDownload() {
            if (!pendingDownloadData) return;

            const filenameInput = document.getElementById('downloadFilename');
            const selectedFormat = document.querySelector('input[name="downloadFormat"]:checked');
            const selectedLocation = document.querySelector('input[name="downloadLocation"]:checked');

            if (!filenameInput || !selectedFormat || !selectedLocation) return;

            let filename = filenameInput.value.trim();
            if (!filename) {
                showToast('파일명을 입력해주세요.', 'error');
                return;
            }

            const format = selectedFormat.value;
            const fullFilename = `${filename}.${format}`;

            const { type, url, text } = pendingDownloadData;

            // 폴더 선택 옵션 사용
            if (selectedLocation.value === 'custom' && 'showSaveFilePicker' in window) {
                try {
                    await downloadWithFilePicker(type, url, text, fullFilename, format);
                } catch (error) {
                    if (error.name !== 'AbortError') {
                        console.error('File picker error:', error);
                        showToast('파일 저장 중 오류가 발생했습니다.', 'error');
                    }
                    return;
                }
            } else {
                // 기본 다운로드 방식
                if (type === 'image') {
                    if ((format === 'jpg' || format === 'webp') && !url.endsWith(`.${format}`)) {
                        const mimeType = format === 'jpg' ? 'image/jpeg' : 'image/webp';
                        convertAndDownloadImage(url, fullFilename, mimeType);
                    } else {
                        downloadImage(url, fullFilename);
                    }
                } else {
                    downloadTextFile(text, fullFilename);
                }
            }

            closeDownloadModal();
            showToast('파일을 다운로드했습니다.', 'success');
        }

        async function downloadWithFilePicker(type, url, text, filename, format) {
            const mimeTypes = {
                png: 'image/png',
                jpg: 'image/jpeg',
                webp: 'image/webp',
                txt: 'text/plain'
            };

            const extensions = {
                png: '.png',
                jpg: '.jpg',
                webp: '.webp',
                txt: '.txt'
            };

            try {
                const handle = await window.showSaveFilePicker({
                    suggestedName: filename,
                    types: [{
                        description: type === 'image' ? '이미지 파일' : '텍스트 파일',
                        accept: {
                            [mimeTypes[format]]: [extensions[format]]
                        }
                    }]
                });

                const writable = await handle.createWritable();

                if (type === 'image') {
                    // 이미지를 blob으로 변환
                    if ((format === 'jpg' || format === 'webp') && !url.endsWith(`.${format}`)) {
                        const mimeType = format === 'jpg' ? 'image/jpeg' : 'image/webp';
                        const blob = await convertImageToBlob(url, mimeType);
                        await writable.write(blob);
                    } else {
                        const response = await fetch(url);
                        const blob = await response.blob();
                        await writable.write(blob);
                    }
                } else {
                    // 텍스트를 blob으로 변환
                    const blob = new Blob([text || ''], { type: 'text/plain;charset=utf-8' });
                    await writable.write(blob);
                }

                await writable.close();
            } catch (error) {
                throw error;
            }
        }

        function convertImageToBlob(url, mimeType) {
            return new Promise((resolve, reject) => {
                const img = new Image();
                img.crossOrigin = 'anonymous';
                img.onload = function() {
                    const canvas = document.createElement('canvas');
                    canvas.width = img.width;
                    canvas.height = img.height;
                    const ctx = canvas.getContext('2d');

                    if (mimeType === 'image/jpeg') {
                        ctx.fillStyle = '#FFFFFF';
                        ctx.fillRect(0, 0, canvas.width, canvas.height);
                    }

                    ctx.drawImage(img, 0, 0);
                    canvas.toBlob(resolve, mimeType, 0.95);
                };
                img.onerror = reject;
                img.src = url;
            });
        }

        function convertAndDownloadImage(url, filename, mimeType) {
            const img = new Image();
            img.crossOrigin = 'anonymous';
            img.onload = function() {
                const canvas = document.createElement('canvas');
                canvas.width = img.width;
                canvas.height = img.height;
                const ctx = canvas.getContext('2d');

                // JPG의 경우 흰 배경 추가 (투명도 제거)
                if (mimeType === 'image/jpeg') {
                    ctx.fillStyle = '#FFFFFF';
                    ctx.fillRect(0, 0, canvas.width, canvas.height);
                }

                ctx.drawImage(img, 0, 0);
                canvas.toBlob(function(blob) {
                    const blobUrl = URL.createObjectURL(blob);
                    const anchor = document.createElement('a');
                    anchor.href = blobUrl;
                    anchor.download = filename;
                    document.body.appendChild(anchor);
                    anchor.click();
                    anchor.remove();
                    URL.revokeObjectURL(blobUrl);
                }, mimeType, 0.95);
            };
            img.onerror = function() {
                // 변환 실패 시 원본 다운로드
                downloadImage(url, filename);
            };
            img.src = url;
        }

        // ====== 전역 스코프 노출 (onclick 핸들러용) ======
        window.showToast = showToast;
        window.goToHome = goToHome;
        window.switchSidebarTab = switchSidebarTab;
        window.startNewChat = startNewChat;
        window.closeDeleteConversationModal = closeDeleteConversationModal;
        window.confirmDeleteConversation = confirmDeleteConversation;
        window.openRenameConversationModal = openRenameConversationModal;
        window.closeRenameConversationModal = closeRenameConversationModal;
        window.confirmRenameConversation = confirmRenameConversation;
        window.closeGoHomeModal = closeGoHomeModal;
        window.confirmGoHome = confirmGoHome;
        window.searchConversations = searchConversations;
        window.toggleFavorite = toggleFavorite;
        window.deleteConversation = deleteConversation;
        window.selectConversation = selectConversation;
        window.onboardingSelectMember = onboardingSelectMember;
        window.onboardingSelectGuest = onboardingSelectGuest;
        window.onboardingContinueGuest = onboardingContinueGuest;
        window.selectServiceMode = selectServiceMode;
        window.switchServiceMode = switchServiceMode;
        window.openModal = openModal;
        window.closeModal = closeModal;
        window.closeSignupSuccessModal = closeSignupSuccessModal;
        window.closeNewChatModal = closeNewChatModal;
        window.confirmStartNewChat = confirmStartNewChat;
        window.toggleAuth = toggleAuth;
        window.handleAuth = handleAuth;
        window.handleLogout = handleLogout;
        window.openProfileEditModal = openProfileEditModal;
        window.closeProfileEditModal = closeProfileEditModal;
        window.handleProfileUpdate = handleProfileUpdate;
        window.sendChat = sendChat;
        window.handleImageUpload = handleImageUpload;
        window.handleInputChange = handleInputChange;
        window.handleInputKeyDown = handleInputKeyDown;
        window.scrollToLatest = scrollToLatest;
        window.cancelCurrentRequest = cancelCurrentRequest;
        window.clearRecentWork = clearRecentWork;
        window.toggleRecentWorkPanel = toggleRecentWorkPanel;
        window.toggleGalleryPin = toggleGalleryPin;
        window.deleteGalleryItem = deleteGalleryItem;
        window.downloadGalleryItemDirect = downloadGalleryItemDirect;
        window.filterGallery = filterGallery;
        window.openGalleryDetailModal = openGalleryDetailModal;
        window.closeGalleryDetailModal = closeGalleryDetailModal;
        window.downloadCurrentGalleryItem = downloadCurrentGalleryItem;
        window.goToCurrentGalleryConversation = goToCurrentGalleryConversation;
        window.openRecentWorkDetail = openRecentWorkDetail;
        window.openSidebarPanelModal = openSidebarPanelModal;
        window.closeSidebarPanelModal = closeSidebarPanelModal;
        window.openImageModal = openImageModal;
        window.closeImageModal = closeImageModal;
        window.removeImagePreview = removeImagePreview;
        window.handleDragOver = handleDragOver;
        window.handleDragLeave = handleDragLeave;
        window.handleDrop = handleDrop;
        window.openDownloadModal = openDownloadModal;
        window.closeDownloadModal = closeDownloadModal;
        window.confirmDownload = confirmDownload;
        window.handleCardWorkflowImageUpload = handleCardWorkflowImageUpload;
        window.removeCardWorkflowImage = removeCardWorkflowImage;
        window.clearCardWorkflowInput = clearCardWorkflowInput;
        window.handleCardWorkflowKeyDown = handleCardWorkflowKeyDown;
        window.handleWorkModeChange = handleWorkModeChange;
        window.generateFromCardWorkflow = generateFromCardWorkflow;
        window.regenerateCardWorkflow = regenerateCardWorkflow;
        window.downloadCardWorkflowResult = downloadCardWorkflowResult;
        window.useCardWorkflowResult = useCardWorkflowResult;
        window.expandCardWorkflowInput = expandCardWorkflowInput;
        window.toggleCardWorkflowInputSection = toggleCardWorkflowInputSection;
        window.sendCardWorkflowFeedback = sendCardWorkflowFeedback;
        window.copyWorkflowResult = copyWorkflowResult;

        // ====== 헤더 스크롤 효과 ======
        const chatBox = document.getElementById('chatContent');
        const header = document.getElementById('main-header');

        if (chatBox && header) {
            chatBox.addEventListener('scroll', () => {
                if (chatBox.scrollTop > 50) {
                    header.classList.add('scrolled');
                } else {
                    header.classList.remove('scrolled');
                }
            });
        }

        // ====== 전역 드래그 앤 드롭 방지 ======
        // 브라우저가 이미지를 새 창에서 여는 기본 동작 방지
        window.addEventListener('dragover', (e) => {
            e.preventDefault();
        }, false);

        window.addEventListener('drop', (e) => {
            e.preventDefault();
        }, false);

        // ====== 입력 영역 드래그 앤 드롭 설정 ======
        const inputArea = document.querySelector('.input-area');
        const inputContainer = document.getElementById('inputContainer');

        if (inputArea) {
            inputArea.addEventListener('dragover', (e) => {
                e.preventDefault();
                e.stopPropagation();
                if (inputContainer) {
                    inputContainer.classList.add('drag-over');
                }
            });

            inputArea.addEventListener('dragleave', (e) => {
                e.preventDefault();
                e.stopPropagation();
                // 실제로 영역을 벗어났을 때만 제거
                if (!inputArea.contains(e.relatedTarget)) {
                    if (inputContainer) {
                        inputContainer.classList.remove('drag-over');
                    }
                }
            });

            inputArea.addEventListener('drop', (e) => {
                e.preventDefault();
                e.stopPropagation();

                if (inputContainer) {
                    inputContainer.classList.remove('drag-over');
                }

                const files = e.dataTransfer.files;
                if (files.length > 0) {
                    const file = files[0];
                    if (file.type.startsWith('image/')) {
                        selectedImageFile = file;
                        renderPreviews();
                        showImagePreview(file);
                        updateSendButton();
                    } else {
                        showToast('이미지 파일만 업로드 가능합니다.', 'warning');
                    }
                }
            });
        }

        // ====== 접근성: 키보드 단축키 ======
        document.addEventListener('keydown', (e) => {
            // Esc: 모달 닫기
            if (e.key === 'Escape') {
                const authModal = document.getElementById('auth-modal');
                const signupSuccessModal = document.getElementById('signup-success-modal');
                const newChatModal = document.getElementById('new-chat-modal');
                const deleteConversationModal = document.getElementById('delete-conversation-modal');
                const renameConversationModal = document.getElementById('rename-conversation-modal');
                const goHomeModal = document.getElementById('go-home-modal');
                const downloadModal = document.getElementById('download-modal');
                const galleryDetailModal = document.getElementById('gallery-detail-modal');
                const sidebarPanelModal = document.getElementById('sidebar-panel-modal');
                const profileModal = document.getElementById('profile-edit-modal');
                const myPageModal = document.getElementById('my-page-modal');
                const imageModal = document.getElementById('image-modal');

                if (authModal && !authModal.classList.contains('hidden')) {
                    closeModal();
                } else if (signupSuccessModal && !signupSuccessModal.classList.contains('hidden')) {
                    closeSignupSuccessModal();
                } else if (newChatModal && !newChatModal.classList.contains('hidden')) {
                    closeNewChatModal();
                } else if (deleteConversationModal && !deleteConversationModal.classList.contains('hidden')) {
                    closeDeleteConversationModal();
                } else if (renameConversationModal && !renameConversationModal.classList.contains('hidden')) {
                    closeRenameConversationModal();
                } else if (goHomeModal && !goHomeModal.classList.contains('hidden')) {
                    closeGoHomeModal();
                } else if (downloadModal && !downloadModal.classList.contains('hidden')) {
                    closeDownloadModal();
                } else if (galleryDetailModal && !galleryDetailModal.classList.contains('hidden')) {
                    closeGalleryDetailModal();
                } else if (sidebarPanelModal && !sidebarPanelModal.classList.contains('hidden')) {
                    closeSidebarPanelModal();
                } else if (profileModal && !profileModal.classList.contains('hidden')) {
                    closeProfileEditModal();
                } else if (myPageModal && !myPageModal.classList.contains('hidden')) {
                    closeMyPageModal();
                } else if (imageModal && !imageModal.classList.contains('hidden')) {
                    closeImageModal();
                }
            }

            // Ctrl/Cmd + K: 검색 포커스
            if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
                e.preventDefault();
                const searchInput = document.getElementById('sidebarSearch');
                if (searchInput) searchInput.focus();
            }

            // Ctrl/Cmd + N: 새 채팅
            if ((e.ctrlKey || e.metaKey) && e.key === 'n') {
                e.preventDefault();
                if (isLoggedIn) startNewChat();
            }

        });

        // ====== 빠른 시작 템플릿 ======
        function useTemplate(button) {
            const template = button.getAttribute('data-template');
            const mode = button.getAttribute('data-mode');
            const input = document.getElementById('userMsg');

            if (!input) return;

            // 모드가 다르면 먼저 전환
            if (mode && mode !== currentServiceMode) {
                switchServiceMode(mode);
                // 모드 전환 후 약간의 딜레이를 줘서 UI가 업데이트되도록 함
                setTimeout(() => {
                    const updatedInput = document.getElementById('userMsg');
                    if (updatedInput) {
                        updatedInput.value = template;
                        resizeChatInput(updatedInput);
                        updatedInput.focus();
                        updateSendButton();
                    }
                }, 100);
            } else {
                input.value = template;
                resizeChatInput(input);
                input.focus();
                updateSendButton();
            }
        }

        // 채팅 상태에 따라 템플릿 표시/숨김
        function updateTemplateVisibility() {
            const templates = document.getElementById('quickTemplates');
            const chatContent = document.getElementById('chatContent');

            if (!templates || !chatContent) return;

            // 채팅 메시지가 있는지 확인 (chatLoading 제외)
            const hasMessages = Array.from(chatContent.children).some(
                child => child.id !== 'chatLoading' && !child.classList.contains('chat-loading')
            );

            // 메시지가 없으면 템플릿 표시, 있으면 숨김
            if (hasMessages) {
                templates.classList.add('hidden');
            } else {
                templates.classList.remove('hidden');
            }
        }

        async function loadGalleryData() {
            try {
                galleryData = getGalleryStorage();
                renderGallery();
                renderMyPageSummary();
            } catch (error) {
                console.error('생성물 로드 에러:', error);
            }
        }

        function renderGallery() {
            const grid = document.getElementById('galleryGrid');
            if (!grid) return;

            // 필터 적용
            const filtered = getFilteredGalleryItems();

            if (filtered.length === 0) {
                grid.innerHTML = `
                    <div class="empty-state" style="grid-column: 1 / -1;">
                        <svg viewBox="0 0 64 64" fill="none">
                            <rect x="16" y="16" width="12" height="12" stroke="var(--gold-accent)" stroke-width="2" opacity="0.3"/>
                            <rect x="36" y="16" width="12" height="12" stroke="var(--gold-accent)" stroke-width="2" opacity="0.3"/>
                            <rect x="16" y="36" width="12" height="12" stroke="var(--gold-accent)" stroke-width="2" opacity="0.3"/>
                            <rect x="36" y="36" width="12" height="12" stroke="var(--gold-accent)" stroke-width="2" opacity="0.3"/>
                        </svg>
                        <p>아직 저장된 생성물이 없어요</p>
                        <span>광고 만들기에서 문구를 만들거나 이미지를 생성하면 여기 모여요.</span>
                    </div>
                `;
                return;
            }

            const cardsHTML = filtered.map(item => {
                const typeLabel = item.type === 'image' ? '이미지' : '텍스트';
                const imageHTML = item.type === 'image' && item.imageUrl
                    ? `<img src="${item.imageUrl}" class="gallery-card-image" alt="생성된 이미지" loading="lazy">`
                    : '';
                const itemId = escapeHtml(item.id || '');
                const rawText = (item.text || '').trim();
                const previewTitle = escapeHtml(rawText ? rawText.slice(0, 22) : '미리보기 없음');
                const previewBody = escapeHtml(rawText ? rawText.slice(0, 90) : '저장된 내용이 없습니다.');

                return `
                    <div class="gallery-card" data-action="open-gallery" data-item-id="${itemId}">
                        <div class="gallery-card-actions">
                            <button type="button" class="gallery-card-action-btn ${item.isPinned ? 'pinned' : ''}" title="고정" aria-label="생성물 고정" data-action="toggle-gallery-pin" data-item-id="${itemId}">
                                <svg viewBox="0 0 24 24" fill="${item.isPinned ? 'currentColor' : 'none'}" stroke="currentColor" stroke-width="2">
                                    <path d="M12 17v5"></path>
                                    <path d="M8 3h8l-1 6 3 3H6l3-3-1-6z"></path>
                                </svg>
                            </button>
                            <button type="button" class="gallery-card-action-btn delete" title="삭제" aria-label="생성물 삭제" data-action="delete-gallery-item" data-item-id="${itemId}">
                                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                                    <path d="M18 6L6 18"></path>
                                    <path d="M6 6l12 12"></path>
                                </svg>
                            </button>
                        </div>
                        ${imageHTML}
                        <div class="gallery-card-content">
                            <span class="gallery-card-type">${typeLabel}</span>
                            <div class="gallery-card-preview-title">${previewTitle}</div>
                            <div class="gallery-card-text">${previewBody}</div>
                            <div class="gallery-card-footer">
                                <div class="gallery-card-date">${formatDate(item.createdAt)}</div>
                                <button class="gallery-card-download-btn" data-action="download-gallery-item" data-item-id="${itemId}" title="다운로드">
                                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                                        <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path>
                                        <polyline points="7 10 12 15 17 10"></polyline>
                                        <line x1="12" y1="15" x2="12" y2="3"></line>
                                    </svg>
                                </button>
                            </div>
                        </div>
                    </div>
                `;
            }).join('');

            grid.innerHTML = cardsHTML;
        }

        function filterGallery(filter) {
            currentGalleryFilter = filter;

            // 필터 버튼 active 상태 업데이트
            const filterButtons = document.querySelectorAll('.gallery-filter-btn');
            filterButtons.forEach(btn => {
                if (btn.getAttribute('data-filter') === filter) {
                    btn.classList.add('active');
                } else {
                    btn.classList.remove('active');
                }
            });

            renderGallery();
        }

        function goToGeneration(sessionId, messageId) {
            switchSidebarTab('conversations');
            selectConversation(sessionId);
            showToast("이 생성물이 만들어진 대화로 이동했어요.", "info");
        }

        function openGalleryDetailModal(itemId) {
            const item = getGalleryStorage().find((entry) => entry.id === itemId);
            const modal = document.getElementById('gallery-detail-modal');
            const media = document.getElementById('galleryDetailMedia');
            const type = document.getElementById('galleryDetailType');
            const text = document.getElementById('galleryDetailText');
            if (!item || !modal || !media || !type || !text) return;

            currentGalleryDetailItem = item;
            media.innerHTML = item.imageUrl
                ? `<img src="${item.imageUrl}" alt="생성물 상세 이미지" onclick="openImageModal('${item.imageUrl}')">`
                : `<div class="gallery-detail-placeholder">텍스트 생성물</div>`;
            type.textContent = item.type === 'image' ? '이미지 생성물' : '텍스트 생성물';
            text.textContent = item.text || '저장된 문구가 없습니다.';
            modal.classList.remove('hidden');
        }

        function closeGalleryDetailModal() {
            currentGalleryDetailItem = null;
            const modal = document.getElementById('gallery-detail-modal');
            if (modal) modal.classList.add('hidden');
        }

        function downloadCurrentGalleryItem() {
            if (!currentGalleryDetailItem) return;
            if (currentGalleryDetailItem.imageUrl) {
                openDownloadModal('image', currentGalleryDetailItem.imageUrl, null);
                return;
            }
            openDownloadModal('text', null, currentGalleryDetailItem.text || '');
        }

        function goToCurrentGalleryConversation() {
            if (!currentGalleryDetailItem?.sessionId) return;
            closeGalleryDetailModal();
            goToGeneration(currentGalleryDetailItem.sessionId, currentGalleryDetailItem.messageId);
        }

        function toggleGalleryPin(itemId) {
            const items = getGalleryStorage();
            const nextItems = items.map((item) => item.id === itemId ? { ...item, isPinned: !item.isPinned } : item);
            saveGalleryStorage(nextItems);
            galleryData = nextItems;
            renderGallery();
            const target = nextItems.find((item) => item.id === itemId);
            showToast(target?.isPinned ? "생성물을 상단에 고정했습니다." : "생성물 고정을 해제했습니다.", "success");
        }

        function deleteGalleryItem(itemId) {
            const nextItems = getGalleryStorage().filter((item) => item.id !== itemId);
            saveGalleryStorage(nextItems);
            galleryData = nextItems;
            renderGallery();
            showToast("생성물을 삭제했습니다.", "success");
        }

        function downloadGalleryItemDirect(itemId) {
            const item = getGalleryStorage().find((entry) => entry.id === itemId);
            if (!item) return;

            if (item.imageUrl) {
                openDownloadModal('image', item.imageUrl, null);
            } else {
                openDownloadModal('text', null, item.text || '');
            }
        }

        // 초기화 시 갤러리 데이터 로드
        // loadGalleryData()는 로그인 완료 후 호출되어야 함
        const MODE_PENDING_MESSAGES = {
            generate: [
                "우리 가게에 어울리게 다듬고 있어요",
                "홍보용으로 더 돋보이게 만들고 있어요",
                "문구와 이미지를 예쁘게 정리하고 있어요",
            ],
            consult: [
                "어떤 답이 좋을지 생각해보고 있어요",
                "가게에 맞는 방향을 차근차근 정리하고 있어요",
                "도움이 될 만한 내용을 살펴보고 있어요",
            ],
        };

// ===========================
// 로딩 애니메이션
// ===========================

let loadingAnimationInterval = null;
let loadingProgressInterval = null;
let currentLoadingMessageSet = "generate";

const loadingMessagesByMode = {
    generate: [
        "이미지를 분석하고 있어요...",
        "AI가 배경을 생성하고 있어요...",
        "텍스트를 배치하고 있어요...",
        "색감을 조정하고 있어요...",
        "거의 완성되었어요..."
    ],
    refine: [
        "기존 결과를 분석하고 있어요...",
        "장면을 더 자연스럽게 다듬고 있어요...",
        "배경 디테일을 정리하고 있어요...",
        "광고 느낌을 유지하며 재구성하고 있어요...",
        "거의 완성되었어요..."
    ]
};

let currentLoadingMessageIndex = 0;

function startLoadingAnimation(mode = "generate") {
    const subtitle = document.getElementById('loadingSubtitle');
    const progressFill = document.getElementById('loadingProgressFill');
    
    if (!subtitle || !progressFill) return;
    
    currentLoadingMessageSet = mode === "refine" ? "refine" : "generate";
    currentLoadingMessageIndex = 0;
    const messages = loadingMessagesByMode[currentLoadingMessageSet] || loadingMessagesByMode.generate;
    subtitle.textContent = messages[0];
    
    // 메시지 순환
    loadingAnimationInterval = setInterval(() => {
        currentLoadingMessageIndex = (currentLoadingMessageIndex + 1) % messages.length;
        if (subtitle) {
            subtitle.textContent = messages[currentLoadingMessageIndex];
        }
    }, 3000);
    
    // 진행 바 애니메이션 (0 -> 90% over 45 seconds)
    let progress = 0;
    progressFill.style.width = '0%';
    
    loadingProgressInterval = setInterval(() => {
        if (progress < 90) {
            progress += 2;
            progressFill.style.width = progress + '%';
        }
    }, 1000);
}

function stopLoadingAnimation() {
    if (loadingAnimationInterval) {
        clearInterval(loadingAnimationInterval);
        loadingAnimationInterval = null;
    }
    
    if (loadingProgressInterval) {
        clearInterval(loadingProgressInterval);
        loadingProgressInterval = null;
    }
    
    // 진행 바 100%로 완료 표시
    const progressFill = document.getElementById('loadingProgressFill');
    if (progressFill) {
        progressFill.style.width = '100%';
    }
}

function showGenerationLoadingOverlay(mode = "generate") {
    const loadingOverlay = document.getElementById('generationLoadingOverlay');
    if (!loadingOverlay) return;
    loadingOverlay.classList.remove('hidden');
    startLoadingAnimation(mode);
}

function hideGenerationLoadingOverlay() {
    const loadingOverlay = document.getElementById('generationLoadingOverlay');
    if (!loadingOverlay) return;
    loadingOverlay.classList.add('hidden');
    stopLoadingAnimation();
}
