"""初始化数据库：建表 + 写入首期研究池。

用法：python scripts/init_db.py
"""

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bank_thermometer.config.loader import load_banks  # noqa: E402
from bank_thermometer.repositories import connection  # noqa: E402
from bank_thermometer.repositories.models import BankUniverse, Base  # noqa: E402


def main() -> None:
    engine = connection.get_engine()
    Base.metadata.create_all(engine)
    print("数据库表创建完成。")

    banks = load_banks()["banks"]
    with connection.session_scope(engine) as session:
        for b in banks:
            exists = (
                session.query(BankUniverse)
                .filter(BankUniverse.stock_code == b["stock_code"])
                .one_or_none()
            )
            if exists:
                continue
            session.add(
                BankUniverse(
                    stock_code=b["stock_code"],
                    stock_name=b["stock_name"],
                    bank_type=b["bank_type"],
                    is_active=True,
                )
            )
    print(f"研究池写入完成，共 {len(banks)} 家银行。 (today: {date.today()})")


if __name__ == "__main__":
    main()
