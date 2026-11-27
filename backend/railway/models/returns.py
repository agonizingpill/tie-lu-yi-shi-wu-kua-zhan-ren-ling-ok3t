from fastapi import HTTPException


def unreturned_claims(db):
    """已交付但尚未办理退回的交付单，连同原封袋公开信息。"""
    return db.execute("""
        SELECT c.id AS claim_id, c.seal_id, c.pickup_station, c.released_at,
               b.category, b.color, b.description, b.train_no, b.found_on
        FROM claims c
        JOIN sealed_bags b ON b.seal_id = c.seal_id
        LEFT JOIN returns r ON r.claim_id = c.id
        WHERE c.status = 'released' AND r.id IS NULL
        ORDER BY c.id
    """).fetchall()


def return_by_claim(db, claim_id, *, lock=False):
    suffix = " FOR UPDATE OF r" if lock else ""
    return db.execute("SELECT * FROM returns r WHERE r.claim_id = %s" + suffix, (claim_id,)).fetchone()


def return_by_new_seal(db, new_seal_id):
    return db.execute("SELECT * FROM returns WHERE new_seal_id = %s", (new_seal_id,)).fetchone()


def return_receipt(db, return_id):
    row = db.execute("""
        SELECT r.id, r.code, r.claim_id, r.original_seal_id, r.new_seal_id,
               r.returned_station, r.returned_at, c.pickup_station, c.released_at,
               nb.found_on, nb.category, nb.color, nb.description, nb.state AS bag_state
        FROM returns r
        JOIN claims c ON c.id = r.claim_id
        JOIN sealed_bags nb ON nb.seal_id = r.new_seal_id
        WHERE r.id = %s
    """, (return_id,)).fetchone()
    if not row:
        raise HTTPException(404, "未找到退件记录")
    return row


def list_returns(db):
    return db.execute("""
        SELECT r.id, r.code, r.claim_id, r.original_seal_id, r.new_seal_id,
               r.returned_station, r.returned_at, c.pickup_station,
               nb.found_on, nb.description, nb.state AS bag_state
        FROM returns r
        JOIN claims c ON c.id = r.claim_id
        JOIN sealed_bags nb ON nb.seal_id = r.new_seal_id
        ORDER BY r.id DESC LIMIT 200
    """).fetchall()
