from fastapi import APIRouter, Depends

from railway.schemas import ReturnClue, ReturnRequest
from railway.security import actor, clerk
from railway.services.returns import (lookup_new_seal, rank_candidates,
                                      receipt, receipts, submit_return)

router = APIRouter(prefix="/returns")


@router.get("")
def history(user=Depends(actor)):
    return receipts()


@router.post("/candidates")
def candidates(body: ReturnClue, user=Depends(clerk)):
    # 按退件公开描述，对尚未办理退回的交付单排序。
    return rank_candidates(body)


@router.post("", status_code=201)
def record(body: ReturnRequest, user=Depends(clerk)):
    return submit_return(body, user)


@router.get("/lookup/{new_seal_id}")
def lookup(new_seal_id: str, user=Depends(actor)):
    # 柜台按新封签回查对应的原交付单。
    return lookup_new_seal(new_seal_id)


@router.get("/{return_id}")
def read(return_id: int, user=Depends(actor)):
    return receipt(return_id)
