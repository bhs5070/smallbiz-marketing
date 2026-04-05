// 설정 및 상수 정의
export const API_BASE = window.location.origin;
export const SCROLL_BOTTOM_THRESHOLD = 80;

// Storage Keys
export const IMAGE_GUIDE_STORAGE_KEY = "hide_image_zoom_guide";
export const ONBOARDING_DONE_KEY = "shoppie_onboarding_done";
export const SERVICE_MODE_KEY = "shoppie_service_mode";
export const RECENT_WORK_KEY = "shoppie_recent_work";
export const GALLERY_STORAGE_KEY = "shoppie_gallery";

// Image Size
export const IMAGE_SIZE = {
    thumb: "thumb",
    full: "full",
};

// Service Mode Configuration
export const SERVICE_MODE_CONFIG = {
    generate: {
        title: "광고 만들기",
        description: "문구를 쓰고 이미지를 홍보용으로 더 눈에 띄게 다듬어요.",
        greeting: "안녕하세요! 우리 가게에 딱 맞는 문구랑 홍보 이미지를 같이 만들어봐요.",
        inputPlaceholder: "예: 봄 시즌 카페 광고 문구 만들어줘 / 이 사진을 더 홍보용으로 보정해줘",
        quickActionLabel: "같이 고민하기로 전환",
        quickActionTarget: "consult",
        quickActionPrefill: "지금 만들고 있는 광고 방향을 상담해줘.",
    },
    consult: {
        title: "같이 고민하기",
        description: "우리 가게에 맞는 홍보 방법을 편하게 물어보고 같이 정리해봐요.",
        greeting: "안녕하세요! 홍보 방향이 막막할 때 편하게 물어봐주세요. 같이 정리해봐요.",
        inputPlaceholder: "예: 우리 동네 비슷한 매장은 어떻게 홍보해? / 인스타에 어떤 게시물을 올리면 좋을까?",
        quickActionLabel: "광고 만들기로 전환",
        quickActionTarget: "generate",
        quickActionPrefill: "상담 내용을 바탕으로 광고 문구와 홍보 이미지를 만들어줘.",
    },
};

// Mode Pending Messages
export const MODE_PENDING_MESSAGES = {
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
