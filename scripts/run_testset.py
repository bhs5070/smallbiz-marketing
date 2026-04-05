"""
이미지 품질 평가 테스트셋 실행 스크립트
9개 제품 이미지에 대해 파이프라인을 실행하고 결과를 기록한다.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image
from pathlib import Path
from src.generation.image_generation.ad_generator import AdImageGenerator
from src.utils.logging import setup_logging, get_logger

setup_logging()
logger = get_logger(__name__)

TEST_CASES = [
    {
        "image": "01_americano.jpeg",
        "menu_name": "아이스 아메리카노",
        "prompt": "bright cozy cafe interior with wooden table, warm natural daylight, the drink naturally placed on the table",
    },
    {
        "image": "02_croissant.png",
        "menu_name": "크로와상",
        "prompt": "bakery display shelf with warm lighting, rustic wooden counter, fresh morning atmosphere",
    },
    {
        "image": "03_strawberry_cake.png",
        "menu_name": "딸기 케이크",
        "prompt": "elegant patisserie table, white marble surface, soft natural light from window, premium dessert presentation",
    },
    {
        "image": "04_bibimbap.png",
        "menu_name": "비빔밥",
        "prompt": "traditional Korean restaurant table, dark wooden surface, warm interior lighting, banchan side dishes nearby",
    },
    {
        "image": "05_burger.png",
        "menu_name": "버거",
        "prompt": "fast food restaurant counter, clean bright surface, modern interior, casual dining atmosphere",
    },
    {
        "image": "06_coffee_beans.png",
        "menu_name": "원두 패키지",
        "prompt": "specialty coffee shop counter, burlap sack texture, warm ambient lighting, artisan coffee roastery",
    },
    {
        "image": "07_pasta.png",
        "menu_name": "파스타",
        "prompt": "Italian restaurant table, white tablecloth, candlelight dinner atmosphere, elegant dining setting",
    },
    {
        "image": "08_tumbler.png",
        "menu_name": "텀블러",
        "prompt": "modern office desk, clean minimalist workspace, natural daylight from window, lifestyle product shot",
    },
    {
        "image": "09_macaron.png",
        "menu_name": "마카롱 세트",
        "prompt": "French patisserie display, pastel colored background, soft diffused lighting, elegant dessert showcase",
    },
]

TEST_IMAGE_DIR = Path("data/test_images")
OUTPUT_DIR = Path("data/ad_images")

def run_test():
    generator = AdImageGenerator()
    results = []

    for i, case in enumerate(TEST_CASES, 1):
        image_path = TEST_IMAGE_DIR / case["image"]
        if not image_path.exists():
            logger.error("이미지 없음: %s", image_path)
            results.append({"index": i, "error": f"이미지 파일 없음: {image_path}"})
            continue

        logger.info("=" * 60)
        logger.info("테스트 %d/9: %s (%s)", i, case["menu_name"], case["image"])
        logger.info("프롬프트: %s", case["prompt"])
        logger.info("=" * 60)

        try:
            product_image = Image.open(image_path)
            result = generator.generate_ad(
                product_image=product_image,
                menu_name=case["menu_name"],
                template_style="simple",
                aspect_ratio="1:1",
                background_mode="ai",
                background_description=case["prompt"],
                text_overlay=False,
                storage_dir=OUTPUT_DIR,
            )
            results.append({
                "index": i,
                "image": case["image"],
                "menu_name": case["menu_name"],
                "prompt": case["prompt"],
                "success": result.get("success", False),
                "output_file": result.get("filename", "N/A"),
                "cost": result.get("cost", 0),
                "time": result.get("generation_time", 0),
                "error": result.get("error"),
            })
            status = "SUCCESS" if result.get("success") else "FAILED"
            logger.info(
                "테스트 %d 결과: %s | 파일: %s | 비용: $%.4f | 시간: %.1fs",
                i, status,
                result.get("filename", "N/A"),
                result.get("cost", 0),
                result.get("generation_time", 0),
            )
        except Exception as e:
            logger.error("테스트 %d 오류: %s", i, e, exc_info=True)
            results.append({
                "index": i,
                "image": case["image"],
                "menu_name": case["menu_name"],
                "prompt": case["prompt"],
                "success": False,
                "output_file": "N/A",
                "cost": 0,
                "time": 0,
                "error": str(e),
            })

    logger.info("=" * 60)
    logger.info("테스트 완료: %d/9 성공", sum(1 for r in results if r.get("success")))
    for r in results:
        logger.info(
            "  #%d %s: %s | %s | $%.4f | %.1fs",
            r["index"],
            r.get("menu_name", "?"),
            "OK" if r.get("success") else "FAIL",
            r.get("output_file", "N/A"),
            r.get("cost", 0),
            r.get("time", 0),
        )

if __name__ == "__main__":
    run_test()
