from secrets import token_hex

from fastapi import HTTPException
from psycopg.errors import UniqueViolation

from railway.db import connect
from railway.enums import ClaimState
from railway.models.ledger import append_event
from railway.models.returns import (list_returns, return_by_claim,
                                    return_by_new_seal, return_receipt,
                                    unreturned_claims)
from railway.models.seals import find_bag
from railway.security import matches_proof, proof_hash


def rank_candidates(clue):
    """按退件公开描述给尚未办理退回的交付单排序。"""
    from railway.services.encoding import score_clues

    with connect() as db:
        rows = unreturned_claims(db)
    if not rows:
        return []
    query = {"category": str(clue.category), "color": clue.color,
             "description": clue.description, "train_no": None}
    hits = score_clues(query, rows, minimum=0.0, limit=100)
    by_seal = {row["seal_id"]: row for row in rows}
    return [{**hit, **_context(by_seal[hit["seal_id"]])} for hit in hits]


def _context(row):
    return {field: row[field] for field in
            ("claim_id", "pickup_station", "released_at", "found_on", "category", "color", "description")}


def _locked_claim(db, claim_id):
    claim = db.execute("SELECT * FROM claims WHERE id = %s FOR UPDATE", (claim_id,)).fetchone()
    if not claim:
        raise HTTPException(404, "未找到认领单")
    return claim


def _replay(db, existing, requested_seal):
    if existing["new_seal_id"] == requested_seal:
        # 同一笔退回重试（例如柜台没收到回执）：原样返回已入柜的回执，不重复入柜。
        return return_receipt(db, existing["id"])
    # 同一交付单已换了另一个封签入柜：拒绝，最多只有一个新封签入柜。
    raise HTTPException(409, "该交付单已办理退回，最多只有一个新封签入柜")


def submit_return(body, user):
    """核对原暗记后换新封签回柜；同一交付单至多入柜一个新封签。"""
    try:
        with connect() as db:
            claim = _locked_claim(db, body.claim_id)
            original = find_bag(db, claim["seal_id"], lock=True)
            if claim["status"] != ClaimState.RELEASED:
                raise HTTPException(409, "仅已交付的认领单可办理退回")

            existing = return_by_claim(db, body.claim_id, lock=True)
            if existing:
                return _replay(db, existing, body.new_seal_id)

            if body.new_seal_id == original["seal_id"]:
                raise HTTPException(409, "新封签号须与原封签不同")

            if not matches_proof(original["seal_id"], body.original_mark, original["proof_digest"]):
                append_event(db, original["seal_id"], user["email"], "return_rejected",
                             f"认领单 {body.claim_id} 退回时原暗记不符，封签未更换")
                rejected = True
            else:
                rejected = False
                receipt = _create(db, body, user, original)
        # 原暗记不符的拒绝记录已随事务提交，再对外报错。
        if rejected:
            raise HTTPException(409, "原暗记不符，未换签回柜")
        return receipt
    except UniqueViolation as exc:
        # 并发提交或封签号已被占用：回读已有退回，判断是重试还是冲突。
        with connect() as db:
            existing = return_by_claim(db, body.claim_id)
            if existing:
                return _replay(db, existing, body.new_seal_id)
            raise HTTPException(409, "新封签号已使用，须换新封签") from exc


def _create(db, body, user, original):
    station = user["station_code"]
    db.execute("""
        INSERT INTO sealed_bags (seal_id, origin_station, current_station, train_no,
            found_on, category, color, description, proof_digest, recorded_by)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """, (body.new_seal_id, station, station, original["train_no"], original["found_on"],
          body.category, body.color, body.description,
          proof_hash(body.new_seal_id, body.new_mark), user["email"]))
    code = "RT-" + token_hex(5).upper()
    record = db.execute("""
        INSERT INTO returns (code, claim_id, original_seal_id, new_seal_id,
            returned_station, returned_by)
        VALUES (%s, %s, %s, %s, %s, %s) RETURNING id
    """, (code, body.claim_id, original["seal_id"], body.new_seal_id, station, user["email"])).fetchone()
    append_event(db, original["seal_id"], user["email"], "returned",
                 f"退件单 {code} 换签 {body.new_seal_id}，原封签与交付单留档")
    append_event(db, body.new_seal_id, user["email"], "return_intake",
                 f"{station} 站退回换签入柜，对应原交付单 #{body.claim_id}")
    return return_receipt(db, record["id"])


def receipts():
    with connect() as db:
        return list_returns(db)


def receipt(return_id):
    with connect() as db:
        return return_receipt(db, return_id)


def lookup_new_seal(new_seal_id):
    """柜台按新封签回查对应的原交付单。"""
    with connect() as db:
        row = return_by_new_seal(db, new_seal_id)
        if not row:
            raise HTTPException(404, "该封签不是退件换签的新封签")
        return return_receipt(db, row["id"])
