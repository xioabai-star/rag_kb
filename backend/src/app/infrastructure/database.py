"""SQLite 连接创建与表初始化。"""

from pathlib import Path

import aiosqlite


async def connect_database(
    db_path: Path, schemas: tuple[str, ...] = ()
) -> aiosqlite.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = await aiosqlite.connect(db_path)
    try:
        for schema in schemas:
            await connection.execute(schema)
        await connection.commit()
    except BaseException:
        await connection.close()
        raise
    return connection
