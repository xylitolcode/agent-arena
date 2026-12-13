"""回放持久化：落盘文件 + PG 元数据索引，按 match_id 查询。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from ..models.db import SessionLocal
from ..models.replay import Replay


def record_replay(match_id: str, seed: int, replay: dict, object_key: str,
                  visibility: str = "public") -> dict:
    """写回放索引行；hash 取终局（末回合）状态指纹。同 match_id 幂等覆盖。"""
    turns = replay.get("turns", [])
    hash_val = turns[-1]["hash"] if turns else ""
    scores = replay.get("results", {}).get("scores", [])

    row = {
        "match_id": match_id,
        "seed": seed,
        "hash_alg": "sha256",
        "hash_val": hash_val,
        "visibility": visibility,
        "object_key": object_key,
        "turns": len(turns),
        "scores": str(scores),
    }
    with SessionLocal() as session:
        stmt = insert(Replay).values(**row)
        stmt = stmt.on_conflict_do_update(index_elements=[Replay.match_id], set_=row)
        session.execute(stmt)
        session.commit()
        return {"match_id": match_id, "hash_val": hash_val, "object_key": object_key, "turns": len(turns)}


def get_replay(match_id: str) -> dict | None:
    with SessionLocal() as session:
        row = session.execute(select(Replay).where(Replay.match_id == match_id)).scalar_one_or_none()
        if row is None:
            return None
        return {
            "match_id": row.match_id,
            "seed": row.seed,
            "hash_alg": row.hash_alg,
            "hash_val": row.hash_val,
            "visibility": row.visibility,
            "object_key": row.object_key,
            "turns": row.turns,
            "scores": row.scores,
            "created_at": row.created_at.isoformat(),
        }
