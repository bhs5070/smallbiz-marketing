"""
관리자 계정 생성 스크립트
실행: python scripts/create_admin.py
"""
import sys
import os

# 프로젝트 루트를 path에 추가
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.backend.process_db import engine, SessionLocal
from src.backend import models
from src.utils.security import hash_password


def create_admin():
    # 테이블 생성
    models.Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        # 기존 관리자 확인
        existing = db.query(models.User).filter(models.User.login_id == "admin").first()
        if existing:
            print("관리자 계정이 이미 존재합니다.")
            print(f"  - ID: admin")
            print(f"  - 이름: {existing.name}")
            return

        # 관리자 계정 생성
        admin_user = models.User(
            login_id="admin",
            login_pw=hash_password("admin1234"),  # 기본 비밀번호
            name="관리자",
            industry="cafe",
            region="서울",
            is_admin=True,
        )
        db.add(admin_user)
        db.commit()

        print("=" * 50)
        print("관리자 계정이 생성되었습니다!")
        print("=" * 50)
        print(f"  ID: admin")
        print(f"  비밀번호: admin1234")
        print(f"  (로그인 후 비밀번호를 변경해주세요)")
        print("=" * 50)

    finally:
        db.close()


if __name__ == "__main__":
    create_admin()
